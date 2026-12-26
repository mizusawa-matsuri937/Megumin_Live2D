"""FP32 Apple GPU acoustic flow and vocoder for the pinned JP-Extra architecture.

All operations preserve the full sequence context. Only the finite-receptive-field
vocoder is evaluated in overlapping windows. No model quantization or audio cache.
"""
import math

import mlx.core as mx
import numpy as np


def array(tensor):
    return mx.array(tensor.detach().cpu().numpy())


def conv(module, *, same=False, transpose=False):
    weight = array(module.weight)
    bias = 0 if module.bias is None else array(module.bias)
    if transpose:
        weight = weight.transpose(1, 2, 0)
        stride, padding = module.stride[0], module.padding[0]
        return lambda x: mx.conv_transpose1d(
            x, weight, stride=stride, padding=padding) + bias
    if weight.shape[-1] == 1:
        weight = weight[:, :, 0].T
        return lambda x: mx.addmm(bias, x, weight)
    weight = weight.transpose(0, 2, 1)
    padding = weight.shape[1] // 2 if same else module.padding[0]
    dilation = module.dilation[0]
    return lambda x: mx.conv1d(x, weight, padding=padding, dilation=dilation) + bias


def norm(module):
    gamma, beta = array(module.gamma), array(module.beta)
    return lambda x: mx.fast.layer_norm(x, gamma, beta, 1e-5)


class Attention:
    def __init__(self, attn):
        self.qkv = [conv(c) for c in (attn.conv_q, attn.conv_k, attn.conv_v)]
        self.projection = conv(attn.conv_o)
        self.keys = mx.pad(array(attn.emb_rel_k), [(0, 0), (0, 1), (0, 0)])
        self.values = array(attn.emb_rel_v)

    def __call__(self, x, key_index, value_index, mask):
        frames = x.shape[1]
        q, k, v = (op(x).reshape(frames, 2, 96).transpose(1, 0, 2) for op in self.qkv)
        q = q / math.sqrt(96)
        # Outside the trained +/-4-frame window the relative bias is exactly 0.
        local_bias = mx.take_along_axis(q @ self.keys.swapaxes(-1, -2), key_index, axis=2)
        scores = mx.softmax(q @ k.swapaxes(-1, -2) + local_bias, axis=-1)
        local = mx.take_along_axis(scores, value_index, axis=2) * mask
        y = scores @ v + local @ self.values
        return self.projection(y.transpose(1, 0, 2).reshape(1, frames, 192))


class Coupling:
    def __init__(self, layer, speaker):
        self.pre, self.post = conv(layer.pre), conv(layer.post)
        enc = layer.enc
        self.condition = array(enc.spk_emb_linear(speaker))
        self.layers = [
            (Attention(a), norm(n1), conv(f.conv_1, same=True), conv(f.conv_2, same=True), norm(n2))
            for a, n1, f, n2 in zip(enc.attn_layers, enc.norm_layers_1,
                                    enc.ffn_layers, enc.norm_layers_2)
        ]

    def __call__(self, x, indices):
        # Each reverse transformer coupling is preceded by a channel flip.
        a, b = mx.split(x[:, :, ::-1], 2, axis=-1)
        h = self.pre(a)
        for i, (attn, norm1, f1, f2, norm2) in enumerate(self.layers):
            if i == 2:
                h = h + self.condition
            h = norm1(h + attn(h, *indices))
            h = norm2(h + f2(mx.maximum(f1(h), 0)))
        return mx.concatenate([a, b - self.post(h)], axis=-1)


def leaky(x, slope=0.1):
    return mx.maximum(x, slope * x)


class AcousticModel:
    def __init__(self, net):
        # Avoid retaining very large temporary allocations alongside the Qwen worker.
        mx.set_cache_limit(256 * 1024 * 1024)
        speaker = net.emb_g.weight.detach().reshape(1, 1, -1)
        self.flows = [Coupling(f, speaker) for f in reversed(net.flow.flows[::2])]
        dec = net.dec
        self.pre = conv(dec.conv_pre)
        self.condition = array(dec.cond(speaker.transpose(1, 2))).transpose(0, 2, 1)
        self.ups = [conv(m, transpose=True) for m in dec.ups]
        self.blocks = [[(conv(a), conv(b)) for a, b in zip(m.convs1, m.convs2)]
                       for m in dec.resblocks]
        self.post = conv(dec.conv_post)

    def decode(self, z):
        h = self.pre(z) + self.condition
        for i, upsample in enumerate(self.ups):
            h = upsample(leaky(h))
            out = 0
            for block in self.blocks[i * 3:i * 3 + 3]:
                y = h
                for first, second in block:
                    y = y + second(leaky(first(leaky(y))))
                out = out + y
            h = out / 3
        return mx.tanh(self.post(leaky(h, 0.01))).reshape(-1)

    def infer(self, z, stream, uncut=False):
        latent = mx.array(z.transpose(0, 2, 1))
        n = latent.shape[1]
        pos = mx.arange(n, dtype=mx.int32)
        offsets = pos[None, :] - pos[:, None]
        keys = mx.where(mx.abs(offsets) <= 4, offsets + 4, 9)[None]
        values = pos[:, None] + mx.arange(-4, 5, dtype=mx.int32)[None]
        valid = ((values >= 0) & (values < n))[None]
        indices = (keys, mx.clip(values, 0, n - 1)[None], valid)
        for flow in self.flows:
            latent = flow(latent, indices)
        if uncut:
            yield np.asarray(self.decode(latent))
            return
        # Bound temporary convolution buffers even when a long WAV is requested.
        # Discard context, never crossfade or resample adjacent latent windows.
        start = 0
        while start < n:
            width = 32 if stream and not start else 96
            end = n if n - start <= width + 24 else start + width
            left, right = max(0, start - 16), min(n, end + 16)
            waveform = self.decode(latent[:, left:right])
            yield np.asarray(waveform[(start - left) * 512:(end - left) * 512])
            start = end

