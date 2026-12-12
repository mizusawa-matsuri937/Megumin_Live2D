# Third-Party Notices

This directory vendors runtime libraries and acoustic calibration assets used by **Megumin Live2D Studio** so the application works reliably offline on local `127.0.0.1` without external CDN failures.

## Vendored Files

| File | Project | Version | License | Source / Upstream Repository | Size / SHA-256 (prefix) |
|---|---|---|---|---|---|
| `wlipsync-single.js` | **wLipSync** (`mrxz/wLipSync`) | `1.3.1` | **MIT License** | Repo: https://github.com/mrxz/wLipSync<br>CDN: `https://cdn.jsdelivr.net/npm/wlipsync@1/dist/wlipsync-single.js` | 21,456 B · `54b6d6a67fa2a933` |
| `profile.json` | **wLipSync / uLipSync MFCC Profile** | `example/profile.json` (`1.3.1`) | **MIT License** | Repo: https://github.com/mrxz/wLipSync/blob/main/example/profile.json<br>(Semantically identical to `moeru-ai/airi` `packages/model-driver-lipsync/src/shared/wlipsync/profile.json`) | 35,461 B · `4ee3af43fe3c9c47` |
| `pixi.min.js` | **PixiJS** (`pixijs/pixijs`) | `6.5.10` | **MIT License** | Repo: https://github.com/pixijs/pixijs<br>CDN: `https://cdn.jsdelivr.net/npm/pixi.js@6.5.10/dist/browser/pixi.min.js` | 460,333 B · `403f2f2ee8145fa1` |
| `cubism4.min.js` | **pixi-live2d-display** (`guansss/pixi-live2d-display`) | `0.4.0` | **MIT License** | Repo: https://github.com/guansss/pixi-live2d-display<br>CDN: `https://cdn.jsdelivr.net/npm/pixi-live2d-display@0.4.0/dist/cubism4.min.js` | 119,922 B · `af1267e6d52759b2` |
| `live2dcubismcore.min.js` | **Live2D Cubism Core** (Redistributable Code) | Cubism SDK for Web | **Live2D Proprietary Software License Agreement** | EULA: https://www.live2d.com/eula/live2d-proprietary-software-license-agreement_en.html<br>Source: `https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js` | 207,155 B · `25ae938cb4fe282c` |

## Architectural References & Acknowledgments

- **hecomi/uLipSync** (MIT License, https://github.com/hecomi/uLipSync): Original Unity MFCC real-time lip-sync algorithm and calibration profile schema ported to WebAssembly/AudioWorklet by `mrxz/wLipSync`.
- **moeru-ai/airi** (`@proj-airi/model-driver-lipsync`, MIT License, https://github.com/moeru-ai/airi): Reference Live2D/VRM vowel driver pattern (winner + runner-up vowel emphasis, AEIOUS->AEIOU remapping, shared Web Audio graph architecture).
- **wass08/wawa-lipsync** (MIT License, https://github.com/wass08/wawa-lipsync): Reference browser multi-band FFT + spectral-centroid real-time viseme fallback design for environments without `AudioWorklet` / WASM.
