"""G4 training loop, appended to the verified upstream imports and CLI by setup_training."""
import math
import random
from pathlib import Path
import numpy as np
import torch.nn.functional as F
from recipe import split, schedule, counts


def fixed_speaker(model, dataset, device):
    model.speaker_encoder.requires_grad_(False).eval()
    with torch.no_grad(), torch.autocast(device_type=device.type, enabled=False):
        mel = dataset.reference_mel().to(device=device, dtype=torch.float32)
        embedding = model.speaker_encoder(mel).detach().float().clone()
    assert embedding.ndim == 2 and embedding.shape[0] == 1
    assert torch.isfinite(embedding).all() and embedding.norm() > 0
    return embedding


def embed(talker, batch, target_speaker_embedding):
    input_text_ids = batch["text"]
    text = talker.text_projection(talker.get_text_embeddings()(input_text_ids))
    codec = talker.get_input_embeddings()(batch["codec"])
    codec = torch.where(batch["speaker"].unsqueeze(-1), target_speaker_embedding, codec)
    combined = text + codec * batch["codec_on"].unsqueeze(-1)
    for j, layer in enumerate(talker.code_predictor.get_input_embeddings(), 1):
        combined = combined + layer(batch["codes"][:, :, j]) * batch["frames"].unsqueeze(-1)
    return combined


def loss_for(talker, batch, speaker):
    inputs = embed(talker, batch, speaker)
    # Shift exactly once. Explicit targets avoid a second causal-LM shift in Transformers.
    out = talker(inputs_embeds=inputs[:, :-1], attention_mask=batch["attention"][:, :-1],
                 output_hidden_states=True, use_cache=False, return_dict=True)
    targets = batch["labels"][:, 1:]
    main = F.cross_entropy(out.logits.float().flatten(0, 1), targets.flatten(), ignore_index=-100)
    hidden = out.hidden_states[0][-1][batch["frames"][:, 1:]]
    codes = batch["codes"][batch["frames"]]
    # Each of the 15 predictor heads targets its own codebook at the same frame.
    parts = [hidden.unsqueeze(1), talker.get_input_embeddings()(codes[:, :1])]
    layers = talker.code_predictor.get_input_embeddings()
    parts.extend(layers[j-1](codes[:, j:j+1]) for j in range(1, 15))
    sub = talker.code_predictor.forward_finetune(
        inputs_embeds=torch.cat(parts, dim=1), use_cache=False, return_dict=True)
    subloss = F.cross_entropy(sub.logits.float().flatten(0, 1), codes[:, 1:].reshape(-1))
    loss = main + 0.3 * subloss
    if not torch.isfinite(loss).item():
        raise FloatingPointError("Non-finite loss")
    return loss


@torch.no_grad()
def validate(accelerator, talker, loader, speaker):
    talker.eval()
    losses = []
    for batch in loader:
        with accelerator.autocast():
            losses.append(loss_for(talker, batch, speaker).item())
    return math.fsum(losses)/len(losses)


def save_checkpoint(model, base, folder, target_speaker_embedding):
    base, folder = Path(base), Path(folder)
    stage = folder.with_name(folder.name + ".partial")
    stage.mkdir()
    for item in base.iterdir():
        if item.name == "speech_tokenizer":
            shutil.copytree(item, stage/item.name)
        elif item.is_file() and not item.name.startswith(".") and item.suffix in {".txt", ".json", ".model", ".tiktoken", ".jinja"} and not item.name.endswith(".index.json"):
            shutil.copy2(item, stage/item.name)
    assert (stage/"speech_tokenizer/config.json").is_file()
    config = json.loads((base/"config.json").read_text())
    config.update(tts_model_type="custom_voice")
    config["talker_config"].update(spk_id={"megumin": 3000}, spk_is_dialect={"megumin": False})
    (stage/"config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False))
    state = {}
    for name, tensor in model.state_dict().items():
        if name.startswith(("speaker_encoder", "speech_tokenizer")):
            continue
        dtype = torch.bfloat16 if tensor.is_floating_point() else tensor.dtype
        state[name] = tensor.detach().to(device="cpu", dtype=dtype, copy=True).contiguous()
    weight = state["talker.model.codec_embedding.weight"]
    weight[3000].copy_(target_speaker_embedding[0].to(device="cpu", dtype=weight.dtype))
    assert weight.dtype == torch.bfloat16 and weight[3000].float().norm().isfinite()
    save_file(state, str(stage/"model.safetensors"), metadata={"format":"pt"})
    stage.rename(folder)


def train(args):
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    accelerator = Accelerator(gradient_accumulation_steps=args.grad_accum, mixed_precision="bf16")
    if accelerator.num_processes != 1:
        raise ValueError("This recipe targets one GPU")
    rows = [json.loads(line) for line in Path(args.train_jsonl).read_text().splitlines()]
    train_rows, val_rows, sampled = split(rows, args.seed, args.target, args.max_mult)
    out = Path(args.output_model_path)
    out.mkdir(parents=True, exist_ok=True)
    plan = {"args": vars(args)}
    for key, part in [("train", train_rows), ("val", val_rows), ("sampled", sampled)]:
        plan[key] = {"ids": [r["uid"] for r in part], "counts": counts(part)}
        print(key, len(part), plan[key]["counts"], flush=True)
    (out/"split.json").write_text(json.dumps(plan, indent=2))
    qwen = Qwen3TTSModel.from_pretrained(args.init_model_path, torch_dtype=torch.float32,
                                       attn_implementation="sdpa")
    model = qwen.model
    assert all(p.dtype == torch.float32 for p in model.parameters() if p.is_floating_point())
    model.requires_grad_(False)
    model.talker.requires_grad_(True)
    model.to(accelerator.device)
    dataset = JapaneseDataset(sampled, qwen.processor, model.config, args.empty_prob, args.seed)
    valid = JapaneseDataset(val_rows, qwen.processor, model.config)
    assert valid.ref_path == dataset.ref_path
    target_speaker_embedding = fixed_speaker(model, dataset, accelerator.device)
    print("Fixed speaker FP32 norm", target_speaker_embedding.norm().item(), flush=True)

    def loader(ds, shuffle):
        return DataLoader(ds, batch_size=args.batch_size, shuffle=shuffle,
                          generator=torch.Generator().manual_seed(args.seed),
                          num_workers=0, collate_fn=ds.collate_fn)
    optimizer = AdamW(model.talker.parameters(), lr=args.lr, weight_decay=0.01)
    # Single device. Calls to talker and code_predictor use explicit Accelerator autocast.
    optimizer, train_loader, val_loader = accelerator.prepare(optimizer, loader(dataset, True), loader(valid, False))
    steps = math.ceil(len(train_loader)/args.grad_accum)
    total = steps*args.num_epochs
    updates = 0
    metrics = []
    backup = Path(args.backup) if args.backup else None
    if backup:
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out/"split.json", backup/"split.json")
    for epoch in range(args.num_epochs):
        model.talker.train()
        losses = []
        optimizer.zero_grad(set_to_none=True)
        for step, batch in enumerate(train_loader):
            with accelerator.accumulate(model.talker):
                with accelerator.autocast():
                    loss = loss_for(model.talker, batch, target_speaker_embedding)
                losses.append(loss.item())
                # Accelerate divides by grad_accum even on the last partial group.
                width = min(args.grad_accum, len(train_loader) - (step//args.grad_accum)*args.grad_accum)
                accelerator.backward(loss * (args.grad_accum/width))
                if accelerator.sync_gradients:
                    norm = accelerator.clip_grad_norm_(model.talker.parameters(), 1.0)
                    if not torch.isfinite(norm):
                        raise FloatingPointError("Non-finite gradients")
                    updates += 1
                    lr = args.lr * schedule(updates, total, args.warmup, args.min_ratio)
                    for group in optimizer.param_groups:
                        group["lr"] = lr
                    optimizer.step()
                    optimizer.zero_grad(set_to_none=True)
                    if updates == 1:
                        states = [s for s in optimizer.state.values() if "exp_avg" in s]
                        assert states and all(s["exp_avg"].dtype == s["exp_avg_sq"].dtype == torch.float32 for s in states)
                    if updates == 1 or updates % 50 == 0:
                        print(f"update {updates}/{total} loss={loss.item():.5f} lr={lr:.4g}", flush=True)
        assert updates == (epoch+1)*steps
        val_loss = validate(accelerator, model.talker, val_loader, target_speaker_embedding)
        entry = dict(epoch=epoch, train_loss=math.fsum(losses)/len(losses), val_loss=val_loss,
                     updates=updates, lr=lr)
        print(json.dumps(entry), flush=True)
        folder = out/f"checkpoint-epoch-{epoch}"
        save_checkpoint(model, args.init_model_path, folder, target_speaker_embedding)
        metrics.append(entry)
        tmp = out/"metrics.tmp"
        tmp.write_text(json.dumps(metrics, indent=2, allow_nan=False))
        tmp.replace(out/"metrics.json")
        if backup:
            stage = backup/(folder.name+".partial")
            shutil.copytree(folder, stage)
            stage.rename(backup/folder.name)
            shutil.copy2(out/"metrics.json", backup/"metrics.json")
            print("Backed up", folder.name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ["init_model_path", "output_model_path", "train_jsonl"]:
        parser.add_argument("--"+arg, required=True)
    parser.add_argument("--backup", default="")
    for name, default in dict(num_epochs=6, batch_size=1, grad_accum=4, seed=42, target=30,
                              max_mult=3, lr=2e-6, warmup=0.05, min_ratio=0.1, empty_prob=0.10).items():
        parser.add_argument("--"+name, type=type(default), default=default)
    train(parser.parse_args())
