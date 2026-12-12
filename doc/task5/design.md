# Task 5：音频零失步口型修复、端到端亚秒级流式对话与 120fps 零 GC 渲染 技术设计

规格与验收矩阵见 [spec.md](spec.md)，分阶段计划见 [tasks.md](tasks.md)，逐项验收记录见 [checklist.md](checklist.md)，备份/热重载/在线验收/回滚见 [runbook.md](runbook.md)，Task 4 已验收基线见 [doc/task4/design.md](../task4/design.md) 与 [2026-12-12-task4-implemented.md](../handoffs/2026-12-12-task4-implemented.md)。

本文标注三类信息：**已核实代码事实**（三位工程师 Phase 1 只读审计 board `#10`、`#11`、`#12`、`#15` 与 `T5-00` 实跑结果，行号以 `task5_baseline/` 快照为准）、**默认设计值**（`coordinator` 简报与本设计选定的常量）、**估算值**（尚待宿主机实测的性能/时延数字）。

---

## 一、组件职责、文件归属与阶段映射

| 文件 | 归属 | 职责（Task 5 增量） | 阶段 / 规则 / AC |
|---|---|---|---|
| `doc/task5/*.md`、`data/backups/task5_baseline/`、`data/backups/memory.sqlite3.pre_task5.bak` | `planner` | 五文件方案、`14` 份修改前快照与 SQLite 只读热备 | `T5-00` / R01, R02 / AC00 |
| `js/tts-audio-bus.js` | `audio-eng` | `B1` 预取不触碰 `AudioContext`、`B2` 看门狗与 HTML5 池、`B3` 自适应起播与重锚斜坡、`B4` 单源图调度与 `_html5MirrorSources`、`clause0a → clause0b` 续播 | `T5-01`, `T5-02` / R03–R06, R13 / AC02–AC05, AC09 |
| `js/lipsync-engine.js` | `audio-eng` | 常驻 `voiceSourceBus` 双分支图、`B5` `blockSize` 锁定、`B6` 延迟公式、`B7` 起音常量与标定 | `T5-02` / R06–R09 / AC05, AC06 |
| `js/audio-dynamics.js` | `audio-eng` | `hardwareSpeakerStages` 模式、`buildSoftKneeWaveShaperCurve`、`applySpeakerStagesToInt16`、WSOLA 零 GC 缓冲池 | `T5-02` / R06, R16 / AC05, AC11 |
| `llm_client.py` | `backend-eng` | `validate_and_normalize_segment`、`IncrementalSegmentStreamParser`、`chat_stream()`、`StatMtimeCache`、`KeepAliveHTTPSPool` | `T5-03` / R11, R14, R15 / AC08, AC10 |
| `server.py` | `backend-eng` | `POST /api/chat/stream`、keep-alive 帧控、`log_message` 去盘读、`server_close` 关池 | `T5-03` / R02, R12, R15 / AC08, AC10 |
| `rag_retriever.py` | `backend-eng` | 快照签名纳入 `realpath`，重建读取可接 `STAT_MTIME_CACHE`，公开 API 不变 | `T5-03` / R14 / AC10 |
| `js/dialogue-controller.js` | `frontend-eng` | `splitFirstSegmentClause`、`parseNdjsonStreamChunk`、流式消费、段队列与预取、兜底渲染 | `T5-04` / R13 / AC09 |
| `js/live2d-stage.js` | `frontend-eng` | `B8` `computeLipSyncMouthOpenY`、参数索引表、热路径零分配、口型门 `40ms → 33ms` | `T5-05` / R10, R16 / AC07, AC11 |
| `js/physics-engine.js` | `frontend-eng` | 物理零分配与 TypedArray 绑定、惰性遥测 | `T5-05` / R16 / AC11 |
| `index.html`、`style.css` | `frontend-eng` | `#replayAudio preload="none"`、HUD `30Hz` 节流与 DOM 引用缓存 | `T5-02`, `T5-05` / R06, R17 / AC05, AC11 |
| `tests/test_task5_streaming_and_zero_desync.py`（新增）及 `3` 份旧测试的 `5` 个方法对齐 | `verifier` | 新回归套件、旧缺陷断言最小非削弱对齐 | `T5-06` / R01, R02, R18 / AC01, AC12 |
| 宿主机在线验收与生产恢复 | `verifier`（执行）+ `planner`（记录） | 隔离库热重载、真实链路 E2E、恢复生产 | `T5-07` / R02, R19 / AC13 |

**已核实代码事实（`T5-00`）**：`task5_baseline/manifest.sha256.json` 记录 `14` 份文件（`server.py` `61204 B`、`llm_client.py` `58133 B`、`rag_retriever.py` `71874 B`、`index.html` `151721 B`、`style.css` `41375 B`、`js/tts-audio-bus.js` `127128 B`、`js/lipsync-engine.js` `34021 B`、`js/audio-dynamics.js` `45160 B`、`js/dialogue-controller.js` `70254 B`、`js/live2d-stage.js` `90730 B`、`js/physics-engine.js` `28979 B`、`tests/test_tts_low_latency.py` `69574 B`、`tests/test_task4_exhausted_and_audio_dynamics.py` `78725 B`、`tests/test_task2_rag_eval_matrix.py` `93708 B`），不含 `.env`。

---

## 二、音频零失步：单源双分支硬件图（R03–R09）

### 2.1 缺陷定位（已核实代码事实，`tts-audio-bus.js` / `lipsync-engine.js` / `audio-dynamics.js` 基线行号）

| 缺陷 | 位置 | 根因 |
|---|---|---|
| `B1` | `tts-audio-bus.js` `synthesizeWav()` L2955–3300（L2994–2997 调 `ensureAudioReady()`）、`_verifyAndHealAudioContext()` L1030–1101、`_teardownCurrentAudioContext()` L845–876、`waitForPlaybackEnd()` L3602–3710 | 预取在段 `0` 播放中触发自愈并拆除 `AudioContext`；拆除时清空 `onended` 不唤醒等待者；等待逻辑忽略 `_streamingActive` 与未 flush 的 WSOLA |
| `B2` | `armWebAudioClockWatchdog()` L2449–2484（`65ms` L2474、`> 0.015` L2469，L2633 每句武装）；`_unlockHtml5MediaSession()` L936–946；`finishRelay()` L1616–1624、`_playWavBlobViaHtml5()` L1342–1356、`stop()` L2144–2154 | 主线程卡顿即判定冻结并降级；池元素 `src` 常驻导致仅首次手势解锁 |
| `B3` | `speakStream()` L2550–2554 | 固定 `0.012s` 起播缓冲，提速段欠载；重锚无拼接斜坡 |
| `B4` | `speakStream()` L2522–2560、`synthesizeWav()` L3228–3260、`playDecodedBuffer()` L3381–3409、`_livePlaybackGainNode` L674–714；`replayAudio` 监听 L569–588 → `_stopHtml5LipSyncMirror()` L1184–1200 | 扬声器/分析双 `AudioBufferSourceNode` + JS `24k → 48k` 双重采样产生漂移；回放元素事件清空共享 `_analysisSources` |
| `B5` | `lipsync-engine.js` L340、`_applyWLipSyncNodeCadence()` L379–388、`setTuning()` L488；`vendor/wlipsync-single.js` 工作线程 `=== blockSize` 严格比较 | 运行期 `256 ↔ 512` 切换使 `65536` 采样环形缓冲整圈回绕，冻结 `1.365s` |
| `B6` | `getAnalysisDelaySec()` L417–419、`_startHtml5LipSyncMirror()` L1206–1266（PCM 跟随 L1259） | 未扣除 `48ms` 管线群延迟；HTML5 镜像也走延迟节点 |
| `B7` | `lipsync-engine.js` L62–63、L157/499/724/727、L262–263/485–487、L381、L761–763/782–784/834–835/922–925 | 起音时间常数偏慢，标定未对齐 `-18 dBFS` 均衡输入 |
| WSOLA GC | `audio-dynamics.js` L229、L265/273、L372、L380、L392/434/438、L397/441、L464/490、L504/533 | 逐块 `new Float32Array` / `slice` / 前缀平方和重建 |

### 2.2 目标音频图（默认设计值，R06、R08）

```mermaid
flowchart LR
    W["worker_qwen.py 24kHz PCM16 (只读)"] --> S12["CPU: Stage1 WSOLA + Stage2 -18 dBFS 有声RMS均衡 (AudioDynamicsSession hardwareSpeakerStages)"]
    S12 --> AB["单个 24kHz AudioBuffer + 单个 AudioBufferSourceNode"]
    AB --> BUS["voiceSourceBus (常驻 GainNode)"]
    BUS --> PRE["Branch A: preAnalysisGain +2.5 dB"]
    PRE --> DLY["netSyncDelayNode = clamp(hwLatency - 0.048 + offset, 0, 0.75)"]
    DLY --> AN["analyser fftSize 512, smoothing 0.08"]
    DLY --> WL["wlipsyncNode blockSize 256 固定"]
    AN --> SINK["silentSink gain 0"]
    WL --> SINK
    SINK --> DEST["destination"]
    BUS --> EG["Branch B: emotionGainNode 10^(dB/20)"]
    EG --> MV["masterVolumeGainNode 0.0..1.5 setTargetAtTime 12ms"]
    MV --> PS["preShaperScaleNode 0.25"]
    PS --> WS["softKneeWaveShaperNode 4097点 -3.0 to -1.0 dBFS, oversample 2x"]
    WS --> DEST
    H5["HTML5 audio / replayAudio (_html5MirrorSources)"] --> ZD["getZeroDelayAnalysisNode (绕过 netSyncDelayNode)"]
    ZD --> AN
```

- **单源同构（R06 / AC05）**：`speakStream` 与 `playDecodedBuffer` 都只创建 `1` 个 `24kHz` `AudioBuffer` + `1` 个源节点接入 `voiceSourceBus`，由浏览器原生重采样；`resampleFloat32` 与 `decodePcmWavFallback` 仍保留导出（`test_task2_rag_eval_matrix.py:test_14` 直接导入，已核实代码事实），但不在 WebAudio 热路径调用。
- **软膝曲线（默认设计值）**：`buildSoftKneeWaveShaperCurve(4097, 4.0)` 覆盖 `±4.0` 线性余量，前置 `0.25` 缩放规避 WebAudio `[-1, 1]` 硬夹逼（`audio-eng` 估算在 `+4.5 dB × 1.5` 峰值下否则约 `0.14 dB` 误差，带余量后与 `applySoftKneeLimiterSample` 偏差估算 `< 0.001 dB`，验收阈值 `< 0.02 dB`）；WAV/HTML5 回退经 `applySpeakerStagesToInt16()` 走同一 CPU 公式。
- **兼容（R02）**：`AudioDynamicsSession` 新增 `hardwareSpeakerStages`（默认 `false`），`new MeguminTTSAudioBus()` 默认 `dynamicAudioEnabled=false, masterVolume=1.0` 不变；`lipSyncEngine.getInputNode()` 作为 `getVoiceSourceBus()` 的别名保留（`index.html:2586` 动作预演依赖，已核实代码事实）；无 `createWaveShaper` 的测试桩环境回退为直连 `destination`。

### 2.3 B1–B3、B5–B7 修复要点（默认设计值）

1. **`B1`（R03 / AC02）**：`synthesizeWav()` 只做 HTTP 拉流 + 内存解码，返回结构不变（`audioBuffer` 在 `audioCtx` 尚未建立时可带 `_pcmFallbackOnly: true`，由 `playDecodedBuffer` 惰性物化）；`_teardownCurrentAudioContext()` 首行 `this._wakePlaybackWaiters('stop')`；`waitForPlaybackEnd()` 的 resolve 条件 = `!_streamingActive && wsolaFlushed && currentTime >= _audibleEndTime`。
2. **`B2`（R04 / AC03）**：删除每句武装的 `65ms` 看门狗；`_needsClockCheck` 仅在首次起播与 `interrupted` 恢复时置 `true`，检测 `>= 220ms` 且 `currentTime === watchT0` 才降级，时钟一旦前进即永久解除；池元素空闲/结束/停止时 `typeof el.removeAttribute === 'function' ? el.removeAttribute('src') : (el.src = '')` 后 `el.load()`（`test_tts_low_latency.py` `MockAudio` L237–300 无 `removeAttribute`，已核实代码事实）；`unlockAudio()` 每次手势重新静音预热全部空闲元素。
3. **`B3`（R05 / AC04）**：首块 `initialLeadSec = speedRate > 1.01 ? 0.068 : 0.032`；中途欠载重锚至 `nowCtx + 0.012` 并对拼接首 `48` 采样施加余弦斜坡（不修改缓存的无损 PCM）。
4. **`B5`（R07 / AC06）**：`_doInit()` 创建节点时一次性 `node.blockSize = 256`，`_applyWLipSyncNodeCadence` 与 `setTuning` 删除全部 `blockSize` 写入。
5. **`B6`（R08 / AC06）**：`getAnalysisDelaySec()` 改为 `clamp(hwOutputLatencySec - 0.048 + syncOffsetSec, 0, 0.75)`；HTML5 镜像经 `connectZeroDelayAnalysisSource()` 直连分析，PCM 跟随使用 `audioEl.currentTime + 0.030`。由此 `test_task2_rag_eval_matrix.py:test_14` 期望值精确对齐为 `220 → 172`、`280 → 232`、`0.28 → 0.232`（`coordinator` board `#13` 裁定）。
6. **`B7`（R09 / AC06）**：`smoothness = rapidMode ? 0.010 : 0.015`；`volAttackTc 0.010`、`gateAttackTc 0.008`、`vowelAttackTc 0.016`、`openAttackTc 0.012`，释放 `0.068..0.085s`；`DEFAULT_MIN_LOG_RMS -2.25`、`DEFAULT_MAX_LOG_RMS -0.80`、`_runningPeak` 下限 `0.085`。

### 2.4 锁定接口：`audio-eng` → `frontend-eng`（board `#11`，`coordinator` `#13` 裁定为权威）

```js
// MeguminTTSAudioBus
audioBus.supportsStreamContinuation === true;
const r0a = await audioBus.speakStream({ ...payload0a, streaming_interval: 0.25 }, { keepSessionOpen: true, onAudioStart });
// r0a.continuationToken: string（clause0a HTTP 流结束即释放 Worker 单锁，会话/游标/HTML5 接力/_streamingActive 保持打开）
const r0b = await audioBus.speakStream(payload0b, { continuationToken: r0a.continuationToken });
// clause0b 不调用 stop()/lipSyncEngine.reset()，onAudioStart 在 0a+0b 间严格只触发一次；失败时干净收尾 0a
await audioBus.finalizeStreamContinuation(r0a.continuationToken); // 0b 被跳过/打断时幂等收尾，返回 { finalized, url }
// 既有控制面保持签名不变
audioBus.getAudioDynamicsState();
audioBus.setMasterVolume(1.25);
audioBus.setDynamicAudioEnabled(true);
audioBus.unlockAudio({ allowCreate: true });
// MeguminLipSyncEngine
lipSyncEngine.getVoiceSourceBus();
lipSyncEngine.getInputNode();
lipSyncEngine.getZeroDelayAnalysisNode();
lipSyncEngine.connectZeroDelayAnalysisSource(srcNode);
lipSyncEngine.setSpeakerDynamics({ emotionOffsetDb: 4.5, masterVolume: 1.0, immediate: false });
lipSyncEngine.getHardwareGraphState();
lipSyncEngine.setTuning({ gain: 1.0, vowelIntensity: 1.0, rapidMode: false, syncOffsetMs: 0 });
```

`#11` 草案中的 `keepStreamOpen` / `continueStream` 命名作废（board `#13`）。

---

## 三、端到端流式对话（R11–R15）

### 3.1 时序（默认设计值）

```mermaid
sequenceDiagram
    participant UI as "index.html / DialogueController"
    participant GW as "server.py :8790"
    participant LLM as "llm_client.chat_stream"
    participant DS as "DeepSeek SSE (KeepAliveHTTPSPool)"
    participant BUS as "MeguminTTSAudioBus"
    participant WK as "worker_qwen.py :18761 (单锁)"
    UI->>GW: "POST /api/chat/stream {message}"
    GW->>LLM: "chat_stream(..., abort_check)"
    LLM->>DS: "stream: true (复用连接)"
    DS-->>LLM: "delta.content 片段"
    LLM-->>GW: "segment 0 (IncrementalSegmentStreamParser 闭合即出)"
    GW-->>UI: "NDJSON segment index 0"
    UI->>BUS: "clause0a speakStream(streaming_interval 0.25, keepSessionOpen)"
    BUS->>WK: "POST /api/synth/qwen/stream"
    WK-->>BUS: "首块 PCM -> 首个可闻音频"
    DS-->>LLM: "后续片段"
    GW-->>UI: "segment 1..K-1 入队"
    BUS-->>UI: "clause0a HTTP 结束 (单锁释放)"
    UI->>BUS: "clause0b speakStream(continuationToken)"
    UI->>BUS: "单锁空闲时 synthesizeWav(seg1) 预取"
    GW-->>UI: "done (与 /api/chat 元数据一致)"
    GW->>GW: "chat_lock 内判定 should_persist -> append_turn + 异步画像"
```

### 3.2 `POST /api/chat/stream` 协议（已锁定，board `#12`、`#15`）

- **请求**：与 `POST /api/chat` 相同（`{"message": str}`，上限 `65536` 字节，截断 `2000` 字符）。
- **流前错误**（尚未发送 `200` 头）：标准 HTTP 状态 + `application/json; charset=utf-8` + `Connection: close`，体与 `/api/chat` 错误同形 `{"ok":false,"error_code","error","detail","emotion":"neutral"}`。
- **`200` 头**：`Content-Type: application/x-ndjson; charset=utf-8`、`Cache-Control: no-cache`、`X-Accel-Buffering: no`、`Connection: close`、CORS；客户端套接字 `TCP_NODELAY`。
- **事件**（单行紧凑 JSON + `\n`，逐行 flush）：

```json
{"examples": [
  {"type": "segment", "index": 0, "segment": {"ja": "えっ？", "zh": "诶？", "emotion": "surprised", "lang": "ja", "intensity": "mid", "flavor": "default"}},
  {"type": "done", "ok": true, "fallback": false, "retried": false, "provider": "openai_compatible", "model": "deepseek-chat", "segments": [], "turn_count": 4, "latency_ms": 812},
  {"type": "error", "ok": false, "error_code": "UPSTREAM_TIMEOUT", "error": "upstream timeout", "detail": "[REDACTED]", "emotion": "neutral"}
]}
```

- **兜底与持久化（与 `server.py:_handle_chat_post` L1295–1386 逐条一致，已核实代码事实）**：`should_persist = (not fallback) and (not disconnected) and req_epoch == chat_epoch and req_clear_epoch == memory_clear_epoch`（`chat_lock` 内判定）；`turn_count` 持久化时为 `min(max_history_turns, len(store)+1)`，否则 `len(store)`；双重失败时不发 `segment`，仅发 `done`（`fallback:true, retried:true`，`segments:[{"ja":"","zh":<≤240 字清洗文本>,"emotion":"neutral","lang":"zh"}]`），不持久化、不提取，前端渲染 `done.segments[0].zh` 且不启动 TTS；过期 epoch 仍发 `done` 不持久化；客户端断开立即关闭上游（`SO_LINGER(1,0)`，不回池）且不再写出；仅在 `done` 写出并 flush 成功后才 `append_turn()` + `_bg_extract(expected_clear_gen=req_clear_gen)`。
- **流式唯一差异（已核实代码事实 + 默认设计值）**：`/api/chat` 在前 `max_segments` 任一段非法时整轮重试（L1415–1418）；流式段落一经下发不可撤回，故 Attempt 1 已产出 `>= 1` 个合法段时，后续非法段或截断尾部丢弃，合法前缀即最终结果（`retried:false, fallback:false`）并按此持久化；仅当 Attempt 1 产出 `0` 合法段才执行纠错重试与纯文本兜底。

### 3.3 锁定 Python 接口（`llm_client.py`，board `#12`）

```python
def validate_and_normalize_segment(seg, index=0, valid_emotions=None):
    """-> tuple[dict[str, str] | None, str]；由 parse_and_validate_segments() 与流式解析器共用"""

class IncrementalSegmentStreamParser:
    def __init__(self, max_segments=6, valid_emotions=None): ...
    def feed(self, delta_text): ...   # -> list[dict]，跨片段 <think> 剥离、围栏、顶层 "segments" 定位、字符串/转义/括号深度
    def finish(self): ...             # -> list[dict]
    # 属性：raw_text、segments、errors

class StatMtimeCache:
    def __init__(self, max_entries=128): ...
    def get_or_load(self, path, loader, *, namespace="default"): ...  # -> (value, hit)；键 (namespace, realpath) 存 ((st_mtime_ns, st_size), value)
    def invalidate(self, path=None): ...
    def stats(self): ...

class KeepAliveHTTPSPool:
    def __init__(self, idle_timeout_s=60.0, max_per_bucket=4, max_total=16): ...
    def request(self, method, url, *, body=None, headers=None, timeout=30.0): ...   # -> (status, headers, body)
    def open_stream(self, method, url, *, body=None, headers=None, timeout=30.0): ...  # -> PooledStreamResponse(readline/read/finish/abort)
    def close_all(self): ...
    def stats(self): ...  # created / reused / stale_retries / idle

# StatelessLLMClient 新增
#   chat_stream(user_message, context_messages=(), config=None, persona_text=None,
#               dynamic_context="", abort_check=None, on_upstream_ready=None) -> Iterator[dict]
#   close() -> None
```

- **`StatMtimeCache`（R14 / AC10）**：服务 `parse_dotenv_file`（L291–316）、`load_emotion_map`（L335–341）、`load_persona_text`（L344–354）、`load_runtime_config`（L419–588）；`server.py` `log_message` → `_redact_error`（L589–595）每请求调用 `get_runtime_config()` 的两次盘读因此消除（已核实代码事实）。缺失文件绕过缓存；可变字典返回防御性副本；`.env` 值只存在于缓存对象，不写 `os.environ`、不进日志。`rag_retriever.py` 已有 `(st_mtime_ns, st_size)` 无锁 `_RagIndexSnapshot`（L870–950），仅在签名中加入 `realpath`。
- **`KeepAliveHTTPSPool`（R15 / AC10）**：分桶 `(scheme, host, port, proxy_key)`；连接时 `TCP_NODELAY`；缓存 `ssl.SSLContext`（替代 L1236 每轮新建）；复用前 `select` 存活预检，仅对“复用的陈旧套接字”透明重连一次（新连接/超时不重试）；回环直连，外网用 `urllib.request.getproxies()` + `proxy_bypass(host)`（HTTP 绝对 URI 代理、HTTPS `set_tunnel` `CONNECT`）。`_call_openai_compatible`（L1201–1315）经最小 `OpenerDirector` + `_PooledTransportHandler` 分发，保证 `test_task1_llm.py:429` 对 `OpenerDirector.open` 的 spy 与 `:595` 代理分流断言零改动通过（已核实代码事实）。
- **`HTTP/1.1` 帧控（R15 / AC10）**：`StudioHandler.protocol_version = "HTTP/1.1"` 现网已设（L509），但非流式路径硬编码 `Connection: close`（L634、L671、L693、L704、L1069、L1081、L1591、L1603）；新增 `_should_keep_alive(force_close=False)`：流式端点（`/api/chat/stream`、`/api/synth/qwen/stream`）、全部 `>= 400` 响应、`HTTP/1.0` 或请求带 `Connection: close` 时强制关闭；`2xx` 非流式 HTTP/1.1 发送 `Connection: keep-alive`、`Keep-Alive: timeout=15, max=100`、精确 `Content-Length` 并 `wfile.flush()`；`getattr` 兜底保证 `StudioHandler.__new__` + `io.BytesIO` 假套接字测试（`test_task3_backend_rework.py:865-887`、`test_task1_llm.py:907`）零改动；`/api/synth/qwen/stream` 保留 `http.client.HTTPConnection("127.0.0.1", wport, timeout=300)` + `Connection: close`。

### 3.4 前端流式消费与 `clause0a/0b`（R13 / AC09，board `#10` + `#13`）

```js
// dialogue-controller.js 纯函数导出（裸 jsc -m 可测）
export function splitFirstSegmentClause(rawText, { minTotalLen = 25, minSplitLen = 8, maxSplitLen = 26 } = {}) { /* -> { split, clause0a, clause0b, splitIndex } */ }
export function parseNdjsonStreamChunk(carry, chunkText) { /* -> { events, carry }，跨块半行与 CRLF 安全 */ }
```

- **微切规则（默认设计值）**：`text.length <= 24` 不切；否则取首个停顿标点 `[。！？!?、，…]`，要求前缀长度 `idx + 1 ∈ [8, 26]`；吞并紧随的重复停顿标点与闭合括号 `[」』”）)]` 防止孤立标点；`clause0a` 与 `clause0b`（`length >= 2`）都须含可发音字符；`clause0a + clause0b === text`。
- **消费流程**：默认 `POST /api/chat/stream`；HTTP `404` 回退 `POST /api/chat`；`200` 但无 `resp.body.getReader` 或 `Content-Type` 为 `application/json` 时走既有 `resp.json()` 路径（兼容 `test_task2/3/4` 的 mock `fetchImpl`，已核实代码事实）。段 `0` 到达 → `director.resetTurnState({ keepCooldown: true })` + `director.planSegment(seg, { segmentIndex, segmentCount, exprOnly: false, commit: true })`（`choreography-director.js` 零改动）→ 预载动作；`audioBus.supportsStreamContinuation === true` 且可切时按 §2.4 发 `clause0a`（`streaming_interval: Math.min(base, 0.25)`）/`clause0b`；段 `1..K-1` 入异步队列，`clause0b` HTTP 结束即对段 `1` 发起 `synthesizeWav` 预取（段 `1` 未到则挂起 `pendingPrefetchIdx`）；`done` 追加本地历史并只触发一次 `onTurnReply`；兜底 `done` 渲染 `zh` 不发 TTS；`interrupt()` 取消 reader、中止预取、`finalizeStreamContinuation`、停止总线并递增 `turnId`。

---

## 四、120fps 零 GC 渲染与 HUD（R10、R16、R17）

### 4.1 已核实代码事实（基线行号）

- `live2d-stage.js` `_applyLipSync` L1348–1444，L1383 `lerp(baseOpenY, tp.PARAM_MOUTH_OPEN_Y, w)` 在目标与权重同时从 `0` 爬升时形成 `O(t²)` 衰减（`B8`）；`00_Skill_02` 闭眼保护位于 L223–233、L714–718、L1235–1246、L1316–1318、L1910–1916，`_applyLipSync` 不写 `PARAM_EYE_*`；参数读写 `defaultReadCoreParam`/`defaultWriteCoreParam` L181–208；模型加载 L658–691 仅建对象 `paramList` 与字符串 `paramMap`；逐帧分配：`stepOverlaysAndLightGate` L340–347/369、`updateNaturalMovements`/`beforeModelUpdate` L763–770/793–800、`_applyLipSync` L1424–1432（`7×` `toFixed(4)`）；口型应用门 L1439 为 `40ms`。
- `physics-engine.js`：`AnchorTracker.step` L406/425–429、`stepPostPhysics` L799–806/L831（模板字符串键）、`_evalWind` L666/693/833、`states.get()` L824/849/858/887、`_read/_write/_add` L535–560、`lastSnapshot` + `12×` `toFixed(4)` L716/730–736/884–895、`notifyPoseCut` L490。
- `index.html`：`#replayAudio` L664 现为 `preload="auto"`；`syncLipSyncTuning` L1177–1188（不触碰 `blockSize`）；`#telemetryCard` L99–123，`.collapsed` 隐藏 `.telemetry-body`（`style.css:566`），切换 L3783–3786；`onLipSyncFrame` L1369–1386 每帧 `5×` `getElementById` 与 `15` 次无条件 DOM 写入。

### 4.2 设计（默认设计值）

- **`B8`（R10 / AC07）**：导出 `computeLipSyncMouthOpenY({ baseOpenY, targetOpenY, blendWeight, speaking, prevBlendWeight })`——起音（`speaking || w > prevW + 1e-4`）取 `Math.max(lerp(baseOpenY, targetOpenY, w), targetOpenY)`，释放取 `lerp(baseOpenY, targetOpenY, w)` 平滑归零；应用门 `w > 0.002 || (speaking && target > 0.002)`；口型门 `40ms → 33ms`（`coordinator` board `#13` 批准）。
- **参数表（R16 / AC11）**：加载时一次性建立 `Int16Array` `_hotParamIdx`/`_paramIndexById`、`Float32Array` `_paramMins`/`_paramMaxs`/`_paramDefs`、`Uint8Array` `_paramRoles`；热路径直写 `cm._model.parameters.values[idx]`，缺失时回退 `get/setParameterValueByIndex`（`vendor/cubism4.min.js` 中 `setParameterValueByIndex` 即写该 `Float32Array`，已核实代码事实）；复用叠加累加器与选项对象，`lastAppliedMouth` 原地写 `Math.round(v * 10000) * 1e-4`。
- **物理（R16 / AC11）**：`bindParamMap()` 绑定 `12` 骨骼输入 + `12` 身体输出；预分配 `Float64Array(12)` `_q`/`_v`、`Int8Array(12)` `_parentIdx`/`_liftFromIdx`、标量 `_windX`/`_windY` 与 `AnchorTracker.relTilt`、`Float32Array(12)` `_lastOut`、`Float32Array(5)` `_nativeOut`；遥测对象仅在 `getTelemetry()` / `lastSnapshot` getter 中惰性构建。
- **WSOLA 池（R16 / AC11）**：`_inPool`、`_prefixSqPool`、`_outPool` 预分配并以 `copyWithin` 压缩；`AudioDynamicsSession` 内部 `{ zeroCopy: true }`，公开 `pushChunk` 默认仍返回安全拷贝（兼容既有测试）。
- **HUD（R17 / AC11）**：DOM 引用一次缓存；`#telemetryCard.collapsed`、元素隐藏或 `document.hidden` 时跳过；`>= 33ms` 节流（`speakingNow` 边沿或展开点击时立即刷新）、逐字段数值变化 `>= 0.01` 才写，静默收敛写 `0.00`。

---

## 五、错误恢复、兼容与取舍

| 场景 | 处理 | 规则 / AC |
|---|---|---|
| 播放中预取 | 只解码不建图；`AudioContext` 自愈延后到无活动源时 | R03 / AC02 |
| `AudioContext` 被浏览器回收（`interrupted`） | `_needsClockCheck = true`，下句起播走 `220ms` 零前进检测；拆除前唤醒等待者 | R03, R04 / AC02, AC03 |
| `clause0b` 失败/被打断 | `finalizeStreamContinuation()` 幂等收尾，已排程的 `clause0a` 音频不截断 | R13 / AC09 |
| `/api/chat/stream` 不存在（旧网关） | 前端收到 `404` 回退 `/api/chat` | R13 / AC09 |
| 流中上游超时 | 已发 `200` 时以 `error` 事件收尾且不持久化；未发头时走标准错误响应 | R12 / AC08 |
| 浏览器中止请求 | `select` + `BrokenPipeError` 立即感知，关闭上游，不持久化 | R11, R12 / AC08 |
| 池中陈旧连接 | 复用前预检；仅复用连接出错时重连一次 | R15 / AC10 |
| 测试桩缺 WebAudio 能力 | 无 `createWaveShaper` / `removeAttribute` 时功能降级而非抛错 | R02 / AC12 |
| 旧缺陷断言冲突 | 仅 `test_tts_low_latency.py`（`test_02`、`test_03`、`test_07` Reg1/Reg4）、`test_task4_exhausted_and_audio_dynamics.py`（`test_11`）、`test_task2_rag_eval_matrix.py`（`test_14`）由 `verifier` 对齐到新行为，不删用例、不减断言 | R02, R18 / AC12 |

**取舍**：保留 `ThreadingHTTPServer` + NDJSON 而非 WebSocket（R01，零依赖）；WaveShaper 软膝而非 `DynamicsCompressorNode`（后者参数不可精确复现 CPU 公式，无法满足 `< 0.02 dB` 回放一致性）；流式丢弃非法尾段而非整轮重试（已下发段不可撤回，换取亚秒级首音）。

**估算值（待 `AC13` 宿主机实测）**：`clause0a` TTFA 约 `115..165ms`（简报估算）；端到端「发送 → 首个可闻音频」目标 `< 1.0s`，主要取决于 DeepSeek 首 token 时延；`StatMtimeCache` 命中 `< 0.02ms`；物理单帧 `< 0.15ms`；WSOLA 稳态 GC 分配下降 `> 90%`。

---

## 六、阶段、规则与 AC 交叉索引

| 阶段 | 内容 | 规则 | AC |
|---|---|---|---|
| `T5-00` | 方案与基线备份 | R01, R02 | AC00 |
| `T5-01` | `B1`–`B3` 音频总线修复 | R03, R04, R05 | AC02, AC03, AC04 |
| `T5-02` | 单源双分支图、`B4`–`B7`、WSOLA 零 GC、`#replayAudio preload="none"` | R06, R07, R08, R09, R16 | AC05, AC06, AC11 |
| `T5-03` | 后端流式、`StatMtimeCache`、连接池与 `HTTP/1.1` | R11, R12, R14, R15 | AC08, AC10 |
| `T5-04` | 前端流式消费与 `clause0a/0b` | R13 | AC09 |
| `T5-05` | `B8`、参数表、物理零分配、HUD 节流 | R10, R16, R17 | AC07, AC11 |
| `T5-06` | 新测试套件、旧断言对齐、双 Python 全量回归 | R01, R02, R18 | AC01, AC12 |
| `T5-07` | 宿主机在线验收与生产恢复 | R02, R19 | AC13 |
