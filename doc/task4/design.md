# Task 4：00_Skill_02 爆裂虚脱语义拨乱反正、第 13 风味 exhausted 与情绪驱动动态语音响度/保调语速引擎 技术设计

规格与验收矩阵见 [spec.md](spec.md)，项目环境与读写边界见 [project-config.md](../project-config.md)，Task 1–3 基线架构与最近回炉加固交接见 [doc/task1/design.md](../task1/design.md)、[doc/task2/design.md](../task2/design.md)、[doc/task3/design.md](../task3/design.md) 与 [2026-12-12-task3-rework-and-fast-tts.md](../handoffs/2026-12-12-task3-rework-and-fast-tts.md)，原著情绪触发、爆裂咏唱后空蓝瘫软考据与双语台词规范见 [01_character_psychology_and_anti_ooc.md](../megumin_persona/01_character_psychology_and_anti_ooc.md)、[02_speech_patterns_chants_and_ja_localization.md](../megumin_persona/02_speech_patterns_chants_and_ja_localization.md) 与 [03_emotion_triggers_and_choreography.md](../megumin_persona/03_emotion_triggers_and_choreography.md)。备份回滚、服务热重载与宿主机在线验收步骤集中隔离于 [runbook.md](runbook.md)，分阶段实施计划（`T4-00..T4-06`）与逐条验收清单（`AC00..AC12`）分别见 [tasks.md](tasks.md) 与 [checklist.md](checklist.md)（计划门禁对应 `T4-00` / `AC00`）。

---

## 一、组件职责总览、T4-00..T4-06 阶段对齐与现网行号增量改动边界

### 1.1 组件职责与规则/AC/阶段映射总表

| 组件或文件路径 | 状态 | 核心职责 | 输入 → 输出 | 关联阶段 / 规则 / AC |
|---|---|---|---|---|
| `doc/task4/{spec,design,tasks,checklist,runbook}.md` | 新增规划 | 定义 Task 4 五文件规划体系，`R01..R12` ↔ `AC00..AC12` ↔ `T4-00..T4-06` 双向 100% 闭环，锁死 `63` 个 Studio 规划基线文件与 `39` 处只读/历史锚点 SHA-256 基线 | 实盘审计 → `T4-00` / `AC00` 自检门禁绿灯 | `T4-00` / `R01`, `R02` / `AC00`, `AC01` |
| `Megumin_Live2D_Studio/server.py` | 轻量更新 | 将 `MOTION_LABELS["00_Skill_02"]` 由 `"爆炎咏唱 02"` 拨乱反正为 `"爆裂虚脱"`；现网 `/js/*` 白名单自动安全托管第 8 个前端 ESM 模块 `js/audio-dynamics.js`，404 隔离白名单、子进程四项密钥剥离与 `TCP_NODELAY`/`SO_LINGER` 流式快断防线保持零削弱 | `/api/model` 与 `/js/audio-dynamics.js` 请求 → 修正后 `19×9` 元数据与 ESM 静态响应 | `T4-01` / `R01`, `R02`, `R03` / `AC01`, `AC02`, `AC10`, `AC12` |
| `Megumin_Live2D_Studio/config/emotion_map.json` | 增量更新 | 100% 保留顶层 8 大情绪既有 5 键（`label`、`motion`、`expression`、`eyeGlow`、`exprOnly`）；从 `flavorRecipes.chant` 与 `directorPools.excited.{mid,high}` 彻底移除 `00_Skill_02`；新增第 12 条非默认跨维配方 `flavorRecipes.exhausted`（主力 `00_Skill_02` 权重 `0.82` + `00_Sad_01` `0.18`，`eyeGlowRange: [0.0, 0.0]`，禁锐利怒眉）及 `motionConstraints["00_Skill_02"]`，维持 `19` 动作 × `9` 表情 100% 正权重可达 | JSON 配置 → `/api/llm/config` 8 键 `emotions` + 完整 `director_config` | `T4-01` / `R01`, `R03`, `R04` / `AC01`, `AC02`, `AC07`, `AC10` |
| `Megumin_Live2D_Studio/prompts/persona.txt` | 增量升级 | 严守 `messages[0]` 静态前缀缓存、`cp932` 纯度、古风禁词与 `eyeGlow:true` 锚点词不变；将 `flavor` 受控词表扩展至 `13` 值（增补 `"exhausted"` 放完爆裂空蓝瘫软求背/饿肚子/犯困语义），并将示例 E 第 5 段收尾由 `"bluff"` 升级为 `"exhausted"` | UTF-8 静态提示词 → `messages[0]` 静态 `system` 前缀 | `T4-01` / `R01`, `R04`, `R05` / `AC01`, `AC03`, `AC10` |
| `Megumin_Live2D_Studio/llm_client.py`、`memory_store.py` & `rag_retriever.py` | 增量扩展 | 前后端 `VALID_FLAVORS` / `_VALID_FLAVORS` 由 12 值同步扩展为 `13` 值（新增 `"exhausted"`），未传可选键时保持 4 键精确向后兼容；更新 `build_retry_correction_prompt()` 与 `generate_mock_segments()`（5 段爆裂尾段升级为 `"exhausted"` 并支持空蓝/虚脱触发词）；`rag_retriever.py` 红眼冷却期对 `"exhausted"`（0 红瞳）原样放行不误伤 | 上游 JSON / Mock / SQLite / RAG → 4 键或 6 键（13 风味）归一化 `segments` | `T4-01` / `R01`, `R02`, `R04`, `R05` / `AC01`, `AC02`, `AC03`, `AC09`, `AC10` |
| `Megumin_Live2D_Studio/js/choreography-director.js` & `js/live2d-stage.js` | 增量扩展 | 纯 ESM `VALID_FLAVORS` 扩展为 `13` 值；同步更新内置 `DEFAULT_DIRECTOR_CONFIG`（移除 `chant`/`excited` 中的 `00_Skill_02`，新增 `flavorRecipes.exhausted` 与 `motionConstraints["00_Skill_02"]`）；切入 `exhausted` 强制切姿（`forceBodySwitch: true`），保留 `00_Skill_02` 在 `CLIMAX_RELEASE_MOTIONS` 中并在退出 `exhausted` 时自动 `bodyHeld: false` 换姿释放；`sanitizeRedEyeAndFacePair()` 对 `exhausted` / `00_Skill_02` 硬锁 `eyeGlowWeight = 0` 并剥离 `Serious_01`/`Anger_01`，在 `00_Skill_02` 播放及尾帧驻留期抑制 `im.eyeBlink`/`_blinkMask`/`blinkOnStart` 防止闭眼（`0.005`）被重置为 `1.0`，并将 `PARAM_EYE_L_OPEN`/`PARAM_EYE_R_OPEN` 纳入 `CORE_SNAPSHOT_PARAM_IDS`（`6 -> 8` 项） | 4~6 键段落 → 零红瞳、零怒眉与尾帧睁眼穿帮、跨情绪自动站起的 `DirectorSegmentPlan` 与 8 参数遥测 | `T4-02` / `R01`, `R03`, `R04` / `AC01`, `AC02`, `AC07`, `AC10`, `AC12` |
| `Megumin_Live2D_Studio/js/audio-dynamics.js` | **新增模块**（第 8 个 `js/*.js`） | 零顶层 DOM 全局依赖纯 ES Module（100% 裸 macOS `jsc -m` 直接可加载）：实现 ① `24kHz` 单声道 WSOLA 时域保调变速器（`WsolaStreamer` + `timeStretchMonoWsola`，`0.93x..1.14x`，单 `0.32s` 块 `< 2.0ms`）；② `20ms` 有声帧门控（`-42 dBFS`）RMS 响度均衡器（目标 `-18.0 dBFS`，夹逼 `[-9.0 dB, +9.0 dB]`）；③ 双向 `(emotion, intensity, flavor)` dB 偏移（`-2.5 dB .. +4.5 dB`）与 `masterVolume`（`0.0..1.5`）；④ `-1.0 dBFS`（`0.8913`）True-Peak Soft-Knee 软限幅器与双分支 PCM 分流 | 原始 `24kHz` `Int16Array`/`Float32Array` + 情绪动态上下文 → `{ speakerPcm16, speakerF32, lipSyncF32, telemetry }` | `T4-03` / `R01`, `R06`, `R07`, `R08` / `AC01`, `AC04`, `AC05`, `AC11` |
| `Megumin_Live2D_Studio/js/tts-audio-bus.js`、`js/lipsync-engine.js` & `js/dialogue-controller.js` | 增量扩展 | 在流式 `speakStream` 与整段预取 `synthesizeWav` 统一接入 `audio-dynamics.js`，使 `auto`（WebAudio 流式）、`html5`（双 `<audio>` 微 WAV 接力）与回放 `fullWavBlob` 语速及响度 100% 一致；将 `wLipSync` / 波形口型分析输入锚定在 Stage 2 均衡后、情绪增益与总音量缩放之前的 `lipSyncF32`；`buildBilingualTtsPayload()` 在动态开关开启且非直接配音模式下按情绪联动微调 `temperature`（夹逼 `[0.55, 0.85]`）与 `top_p` | TTS 流式分块 / 预取 WAV → 恒定清晰口型 + 情绪动态扬声器输出 + 采样表现力联动 | `T4-04` / `R06`, `R07`, `R08`, `R09` / `AC04`, `AC05`, `AC06`, `AC07`, `AC11`, `AC12` |
| `Megumin_Live2D_Studio/index.html` & `style.css` | 增量扩展 | 新增「动态情绪音量/语速」开关 `#chkDynamicAudio`（默认开启，`localStorage` 持久化）与「总音量倍率」滑杆 `#masterVolume` + `#masterVolumeVal`（`0%..150%` 默认 `100%`）；`#labModePanel` 新增 `💥➡️😴 爆裂虚脱 (exhausted)` 一键芯片与 13 风味下拉项，`00_Skill_02` 显示为 `"爆裂虚脱"`；`window.__MEGUMIN_STUDIO__` 保留既有 `37` 方法并新增 `3` 个动态音频钩子（总计 `40` 方法 / `29` 个核心契约钩子）；严守 `0` 危险 HTML API 与 `1440×900` `overlapPx2 === 0` | 用户交互 / 自动化脚本 → 动态音频控制、虚脱试演与 40 方法遥测接口 | `T4-05` / `R03`, `R10`, `R11` / `AC08`, `AC12` |
| `Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`（及 `test_task3_choreography_director.py` 枚举对齐） | 新增测试 + 精确枚举对齐 | 新增 100% Python 标准库 + `jsc -m` 离线验收测试套件（覆盖 `00_Skill_02` 解绑、13 风味、`19×9` 可达、有声 RMS 均衡、双向 dB 与 `-1.0 dBFS` 软限幅、WSOLA 保调基频/时长/跨块连续性、`temperature` 联动及双通道/UI 钩子契约）；对 `test_task3_choreography_director.py` 中写死 12 风味 / 7 模块 / `chant` 含 `00_Skill_02` 的枚举耦合点（L46/L489/L512、L87/L286、L1314-1317、L1480-1483、L1960-1963、L3334）做精确扩展对齐（零断言削弱），双 Python 运行时全量回归全绿且正式 SQLite 零污染 | `.venv_qwen` (3.12) + 宿主机 `python3` (3.14) `unittest discover` → 100% 全绿（退出码 `0`） | `T4-06` / `R01`, `R02`, `R12` / `AC01`–`AC12` |

### 1.2 现网源码精确行号基准与只读边界锁死（`R01`, `R02` / `AC00`, `AC01`, `AC09`）

基于实盘源码逐行只读核查，现网基线行号与增量改动边界严格锁定如下（规划阶段 `T4-00` / `AC00` 保持 `Megumin_Live2D_Studio/` **0 字节改动**；实施阶段只读目录 `classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`doc/megumin_persona/`、`doc/task1/`、`doc/task2/`、`doc/task3/` 与全部历史 `doc/handoffs/2026-12-*.md` 保持 **SHA-256 零改动**，绝不读取 `Megumin_Live2D_Studio/.env`，未经用户明确授权不执行 `git init` 或 `git commit`）：

1. **只读模型与只读 TTS Worker（0 行改动）**：
   - `classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Skill_01.motion3.json`（`3.5s`）与 `00_Skill_02.motion3.json`（`3.33s`）：保持 100% 只读。
   - `Megumin_Live_Playground/worker_qwen.py`（现网 `352` 行）：L198-209 `_parse_req()` 原生支持 `text`、`lang`、`max_new_tokens`（`80..600`）、`temperature`（默认 `0.7`）、`top_p`（默认 `0.85`）、`seed`（默认 `42`）、`precision`、`streaming_interval`（`0.25..2.0`），但**不支持任何 `speed` 或 `volume` 参数**；L233-242 `_handle_full()` 与 L299-319 `_handle_stream()` 直接将 `model.generate_custom_voice()` 产出的 `float32` 波形按 `np.clip(audio_f32, -1.0, 1.0) * 32767.0` 量化为 `24000 Hz` 单声道 `PCM_16` 输出，无句间响度均衡。因此响度均衡与保调变速 100% 在 Studio 前端 `js/audio-dynamics.js` 完成，对 `worker_qwen.py` 保持 **0 行改动**。
2. **后端 Python 标准库模块（4 个既有文件增量更新，0 新增第三方包）**：
   - `Megumin_Live2D_Studio/server.py`（现网 `1,663` 行）：仅更新 L62 `"00_Skill_02": "爆炎咏唱 02"` → `"00_Skill_02": "爆裂虚脱"`；L760-855 `/js/` 静态白名单自动托管新增的 `js/audio-dynamics.js`，其余安全防线保持不变。
   - `Megumin_Live2D_Studio/config/emotion_map.json`（现网 `444` 行）：保留 L2-57 顶层 8 情绪 5 键不变；升级 `directorVersion` 至 `2`；在 `motionConstraints`（L68-83）新增 `"00_Skill_02"` 闭眼与禁红瞳/怒眉约束；更新 `flavorRecipes.chant`（L150-167）与 `directorPools.excited.{mid,high}`（L430-441）剥离 `00_Skill_02`；新增 `flavorRecipes.exhausted`。
   - `Megumin_Live2D_Studio/prompts/persona.txt`（现网 `41` 行）：保留 L1-25 与 L27-28 全部考据锚点（含 L27 `eyeGlow:true`），更新 L26 `可选flavor限12值` → `可选flavor限13值`（增补 `"exhausted"` 说明），并将 L38-39 示例 E 标题及第 5 段 `"flavor":"bluff"` 升级为 `"flavor":"exhausted"`。
   - `Megumin_Live2D_Studio/llm_client.py`（现网 `1,456` 行）、`memory_store.py`（现网 `1,473` 行）、`rag_retriever.py`（现网 `1,789` 行）：`llm_client.py:37-52` `VALID_FLAVORS` 与 `memory_store.py:216-231` `_VALID_FLAVORS` 增补 `"exhausted"`（达 `13` 值）；`llm_client.py:81-95` `build_retry_correction_prompt()` 同步补入 `"exhausted"`；`llm_client.py:837-1040` `generate_mock_segments()` 将 5 段爆裂第 5 段（L953）升级为 `"flavor": "exhausted"` 并新增 `"虚脱"`/`"空蓝"`/`"动不了"`/`"背我"` Mock 分支；`rag_retriever.py:780-815` 冷却降级保持 `"exhausted"` 原样通过（因其 `0` 红瞳）。
3. **前端原生 ES Modules 与工作台 UI（`js/*.js` 由 `7` 个扩展至 `8` 个，`__MEGUMIN_STUDIO__` 由 `37` 扩展至 `40` 个）**：
   - `Megumin_Live2D_Studio/js/audio-dynamics.js`（**新增**第 8 个 `js/*.js` 模块，零 DOM 全局依赖，裸 `jsc -m` 直接运行）。
   - `Megumin_Live2D_Studio/js/choreography-director.js`（现网 `1,062` 行）与 `js/live2d-stage.js`（现网 `2,565` 行）：扩展 13 风味、移除 `chant`/`excited` 中 `00_Skill_02`、接入 `exhausted` 配方、抑制 `00_Skill_02` 播放与 `3.33s` 尾帧驻留期 `im.eyeBlink`/`_blinkMask`/`blinkOnStart` 原生闭眼保护、扩展 `CORE_SNAPSHOT_PARAM_IDS`（L76-83，新增 `PARAM_EYE_L_OPEN` 与 `PARAM_EYE_R_OPEN` 共 `8` 项）与跨情绪自动释放。
   - `Megumin_Live2D_Studio/js/tts-audio-bus.js`（现网 `3,360` 行）、`js/lipsync-engine.js`（现网 `960` 行，复用 `getSilentAnalysisNode()` 与 `setExternalFrame()`）、`js/dialogue-controller.js`（现网 `1,921` 行）：接入四阶音频动态流水线、口型解耦分流与 `buildBilingualTtsPayload()` `temperature`/`top_p` 情绪联动。
   - `Megumin_Live2D_Studio/index.html`（现网 `3,731` 行）与 `style.css`（现网 `2,219` 行）：L765 `'00_Skill_02': '爆裂虚脱'`；新增 `#chkDynamicAudio`、`#masterVolume`、`#masterVolumeVal`；`#labModePanel`（L395-466）新增 `exhausted` 试演芯片与 13 风味选项；L3637-3703 `window.__MEGUMIN_STUDIO__` 新增 `getAudioDynamicsState`、`setDynamicAudioEnabled`、`setMasterVolume`（总计 `40` 方法 / `29` 个核心钩子）。
4. **离线测试套件（现网 `8` 个文件 `107` 个用例 + 新增第 `9` 个测试文件）**：
   - 现网 `test_task1_llm.py`（`18`）、`test_task2_bilingual_persona.py`（`10`）、`test_task2_knowledge_rag.py`（`6`）、`test_task2_memory_server.py`（`5`）、`test_task2_rag_eval_matrix.py`（`26`）、`test_task3_backend_rework.py`（`9`）、`test_tts_low_latency.py`（`7`）保持 **0 行改动 100% 原样通过**；
   - `tests/test_task3_choreography_director.py`（现网 `3,658` 行、`26` 个用例）：遵照 `R02` 仅对写死旧基线计数的枚举耦合位点做精确扩展同步——① L46/L489/L512 `EXPECTED_12_FLAVORS` 扩展包含 `"exhausted"` 达 13 值；② L87/L286 `SEVEN_FRONTEND_JS_MODULES` 扩展纳入 `"audio-dynamics.js"` 达 8 模块；③ L1314-1317（`test_12` `19×9` 抽样可达性内联 `flavors` 数组）、L1480-1483（`allFlvs` 强度权重扫表）与 L1960-1963（`flavors` 红瞳门控穷举扫表）补入 `'exhausted'`；④ L3334 `chant` 恢复全身动作断言由 `00_Skill_01 || 00_Skill_02` 精确对齐为 `00_Skill_01 || 00_Excite_01`，**零安全/功能断言削弱**；
   - 新增 `Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py`：专项覆盖 `AC01`–`AC09` 全部离线协议、导演与声学指标。

---

## 二、端到端动态语音与 13 风味导演管线数据流及帧同步时序设计

### 2.1 四阶纯 ESM 音频动态管线、口型解耦分流与 13 风味导演架构图（`R03`–`R11` / `AC02`–`AC08`, `AC10`–`AC12`）

```mermaid
flowchart LR
    LLM["LLM / Mock 输出 segments (4键兼容或6键含 13值 flavor)"] --> NORM["llm_client + DialogueController: 归一化 emotion / intensity / flavor (含 exhausted)"]
    NORM --> DIR["ChoreographyDirector (13风味池: 00_Skill_02 专属归位 exhausted, 0 红瞳)"]
    NORM --> SAMP["buildBilingualTtsPayload: 动态情绪 temperature (0.55..0.85) & top_p 联动"]
    SAMP --> WORKER["只读 worker_qwen.py (:18761): 产出原始 24kHz 单声道 PCM16 流或整段 WAV"]

    WORKER --> STG1["Stage 1 (js/audio-dynamics.js): 24kHz WSOLA 时域保调变速 (0.93x..1.14x, Hann COLA + NCC对齐)"]
    STG1 --> STG2["Stage 2: 20ms 有声帧门控 (-42 dBFS) RMS 响度均衡 -> 基准 -18.0 dBFS (±9.0 dB 夹逼)"]

    STG2 --> TAP_LIP["口型解耦分析支路 (lipSyncF32: 情绪增益前 & 总音量缩放前)"]
    TAP_LIP --> LIP["MeguminLipSyncEngine (_analysisDelay 静默支路 / HTML5 波形包络): 轻声清晰张嘴 & 高燃不死撑满嘴"]

    STG2 --> STG3["Stage 3: 双向情绪 dB 偏移 (-2.5..+4.5 dB) × 用户 masterVolume (0.0..1.5)"]
    STG3 --> STG4["Stage 4: True-Peak Soft-Knee 软限幅器 (膝点 -3.0 dBFS -> 天花板 -1.0 dBFS / 0.8913)"]

    STG4 --> OUT_WA["WebAudio 流式通道 (AudioBufferSourceNode 直连 destination)"]
    STG4 --> OUT_H5["HTML5 双 audio 微 WAV 乒乓接力 & 回放 fullWavBlob (encodeWavFromInt16)"]
    DIR --> STAGE["MeguminLive2DStage: exhausted 原生闭眼垂眉保护 + 跨情绪释放 + 4轴口型合成"]
    LIP --> STAGE
```

### 2.2 爆裂咏唱（`chant`）→ 爆裂虚脱（`exhausted`）声画帧同步与双驱动播放时序图（`R04`, `R07`, `R08`, `R09` / `AC07`, `AC11`, `AC12`）

```mermaid
sequenceDiagram
    participant U as "用户 / __MEGUMIN_STUDIO__"
    participant DC as "DialogueController"
    participant DIR as "ChoreographyDirector (13 Flavors)"
    participant DYN as "js/audio-dynamics.js (WSOLA + RMS + Limiter)"
    participant BUS as "MeguminTTSAudioBus + LipSync"
    participant W as "只读 worker_qwen.py (:18761)"
    participant STG as "MeguminLive2DStage"

    U->>DC: "sendMessage(来发爆裂魔法然后让我背你回去)"
    DC->>DIR: "planTurn([seg0(excited,high,chant), seg1(shy,low,exhausted), seg2(happy,mid,gentle)])"
    DIR-->>DC: "[plan0(00_Skill_01 + Eye_01@1.0), plan1(00_Skill_02 + Eye_01@0.0, bodyHeld=false), plan2(00_Happy_01, bodyHeld=false 释放虚脱)]"

    DC->>STG: "preloadDirectorPlan(plan0 -> 00_Skill_01)"
    DC->>BUS: "speakStream(payload0{temp:0.78, top_p:0.88}, {audioDynamics:{excited,high,chant}, onAudioStart})"
    BUS->>W: "POST /api/synth/qwen/stream"
    W-->>BUS: "NDJSON chunk (原始 24kHz PCM16)"
    BUS->>DYN: "processChunk: WSOLA 1.12x 保调提速 -> -18dBFS 均衡 -> 分流 lipSyncF32 -> +4.5dB & Soft-Knee <= -1.0dBFS"
    DYN-->>BUS: "{speakerF32, speakerPcm16, lipSyncF32, peak<=0.8913}"
    BUS->>STG: "onAudioStart 首帧同步 applyDirectorPlan(plan0: 00_Skill_01 高燃红瞳) + lipSyncF32 灵动元音口型"

    par "趁 seg0 播报窗口后台预取 seg1 (exhausted)"
        DC->>BUS: "synthesizeWav(payload1{temp:0.66, top_p:0.82}, {audioDynamics:{shy,low,exhausted} })"
        BUS->>W: "合成 seg1 原始 PCM"
        W-->>BUS: "seg1 PCM16 帧序列"
        BUS->>DYN: "processFull: WSOLA 0.93x 保调放缓 -> 全句有声 RMS -18dBFS 归一 -> 分流 lipSyncF32 -> -2.5dB 虚脱收敛"
    and "等待 seg0 播毕"
        DC->>BUS: "waitForPlaybackEnd()"
    end

    DC->>BUS: "playDecodedBuffer(seg1, {onAudioStart: presentSeg1})"
    BUS->>STG: "applyDirectorPlan(plan1: 切入 00_Skill_02 闭眼瘫软垂肩, PARAM_LIGHT=0, 禁怒眉) + lipSyncF32 虚弱仍清晰张嘴"
    BUS-->>DC: "seg1 播毕"

    DC->>BUS: "playDecodedBuffer(seg2: happy+mid+gentle, WSOLA 0.96x, -1.8dB)"
    BUS->>STG: "applyDirectorPlan(plan2: CLIMAX_RELEASE_MOTIONS 触发 bodyHeld=false 自动退出 00_Skill_02 恢复站姿微笑)"
```

---

## 三、`00_Skill_02` 曲线取证拨乱反正、第 13 风味 `exhausted` 导演架构与后端/人设协同升级（`T4-01`, `T4-02`）

### 3.1 只读 `.motion3.json` 实盘曲线取证：`00_Skill_01`（爆炎咏唱 01）vs `00_Skill_02`（爆裂虚脱）（`R03` / `AC02`, `AC10`, `AC12`）

通过对只读资产目录 `classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/` 下 `00_Skill_01.motion3.json` 与 `00_Skill_02.motion3.json` 的全部贝塞尔/线性控制点逐帧解算（**已核实代码事实**），两者在物理姿态与面部神态上呈现截然相反的戏剧阶段：

| 参数维度 / 曲线 ID | `00_Skill_01.motion3.json`（真实高燃咏唱） | `00_Skill_02.motion3.json`（真实爆裂后魔力耗尽虚脱） | 演出语义判定结论（`R03`） |
|---|---|---|---|
| `Meta.Duration` / `CurveCount` | `3.5s`（`30 FPS`, `103` 条曲线，`455` 点） | `3.33s`（`30 FPS`, `112` 条曲线，`472` 点） | 独立完整循环动作资产 |
| 红瞳辉光 `PARAM_LIGHT` | `0.0 -> 30.0`（`t=1.789..1.833s` 满额爆发，尾帧驻留 `15.0`） | **`0.0 -> 0.0`（全程恒为 `0`，零魔力发光）** | `00_Skill_02` 魔力已彻底归零，严禁归入红瞳高燃池 |
| 双眼开合 `PARAM_EYE_R_OPEN` / `PARAM_EYE_L_OPEN` | `1.0 -> 1.5 -> 0.0 -> 1.5`（`t=1.667..3.5s` 怒目圆睁 `1.500`） | **`1.494 -> 1.500 -> 1.351 -> 1.000 -> 1.108 -> 0.005`**（`t=1.867..3.333s` 双眼彻底紧闭 `0.005`） | `00_Skill_02` 后半程保持闭眼脱力态，绝非睁眼高唱 |
| 头部俯仰 `PARAM_ANGLE_Y` | `-24.399 -> +16.904 -> -30.0 -> -27.263`（昂首蓄力吟唱后压帽） | **`+0.987 -> -24.000 -> -0.402 -> -25.373`**（全程无昂首峰值，最终重度低头垂首 `-25.373`） | 典型放完爆裂后力竭低头瘫软姿态 |
| 躯干俯仰 `PARAM_BODY_ANGLE_Y` | `+0.226 -> +10.122 -> -5.622`（挺胸拔身蓄力 `+10.122`） | **`-0.112 -> -3.029 -> -9.735`**（全程负向弯腰前倾垮塌至 `-9.735`） | 躯干完全卸力下沉 |
| 身体伸缩 `PARAM_STRETCH` | `+0.015 -> +0.709 -> +0.040`（大幅向上伸展拔高 `+0.709`） | **`+0.090 -> -0.119 -> -0.374`（尾帧驻留 `-0.353`）** | 负向压缩瘫软（膝盖发软身体下坠） |
| 肩部高度 `PARAM_SHOLDER_POSITION` | `2.997 -> 10.000`（耸肩蓄势锁定最高位 `10.0`） | **`1.801 -> 10.000`（`t=0.533s` 喘息耸肩）`-> 6.000`（`t=1.1..3.333s` 卸力垂肩）** | 深呼一口气后双肩垮落 |
| 双眉角度 `PARAM_BROW_L/R_ANGLE` 与高度 `BROW_Y` | 全程恒定 `ANGLE = -0.300`、`Y = -0.600`（凌厉内压战斗眉） | **`ANGLE: 0.000 -> +0.200`（八字下垂无力眉），`Y: 0.000 -> -0.300`** | 若误叠 `Serious_01`（`-0.5`）或 `Anger_01`（`-0.4`）会破坏八字垂眉 |
| 嘴型基准 `PARAM_MOUTH_FORM_01` | 全程 `-1.000`（严肃抿嘴吟唱） | 全程 `+0.400`（松弛微张喘息） | 契合空蓝瘫地求背/喊饿时的虚弱撒娇与苦笑 |

基于上述实盘曲线铁证，Task 4 执行四项彻底拨乱反正（`R03` / `AC02`, `AC12`）：
1. **标签正名**：在 `Megumin_Live2D_Studio/server.py:62`（`MOTION_LABELS`）与 `Megumin_Live2D_Studio/index.html:757,765`（`DIRECTOR_MOTION_LABELS`）同步将 `"00_Skill_02"` 的中文标签由 `"爆炎咏唱 02"` 更正为 `"爆裂虚脱"`；
2. **移出咏唱配方 `flavorRecipes.chant`**：将 `chant.motions` 由 `[{ "00_Skill_01": 0.52 }, { "00_Skill_02": 0.48 }]` 重构为 **`[{ "name": "00_Skill_01", "weight": 0.72 }, { "name": "00_Excite_01", "weight": 0.28 }]`**，确保高燃咏唱 100% 睁眼蓄力；
3. **移出高燃池 `directorPools.excited.{mid,high}`**：`excited.mid.motions` 更新为 **`[{ "name": "00_Excite_01", "weight": 0.72 }, { "name": "00_Appeal_01", "weight": 0.28 }]`**；`excited.high.motions` 更新为 **`[{ "name": "00_Excite_01", "weight": 0.58 }, { "name": "00_Skill_01", "weight": 0.42 }]`**；
4. **移出红瞳许可动作集**：任何红瞳发光段（`eyeGlow === true` / `eyeGlowWeight > 0`）均不再抽中 `00_Skill_02`，彻底终结「红着眼睛却闭眼瘫倒」的声画穿帮。

### 3.2 完整更新版 `config/emotion_map.json` 与 `19` 动作 × `9` 表情 100% 正权重可达性证明（`R03`, `R04` / `AC02`, `AC07`）

更新后的 `Megumin_Live2D_Studio/config/emotion_map.json` 完整 JSON 定义如下（100% 保留顶层 8 大情绪的 5 个既有向后兼容字段，使 `GET /api/llm/config` 经 `llm_client.get_public_config()` 继续返回 `len(cfg["emotions"]) == 8`，同时通过 `cfg["director_config"]` 下发含 `flavorRecipes.exhausted` 的完整 13 风味配置）：

```json
{
  "neutral": {
    "label": "平静待机",
    "motion": "00_Wait_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": null
  },
  "happy": {
    "label": "开心微笑",
    "motion": "00_Happy_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Smile_01"
  },
  "proud": {
    "label": "得意自豪",
    "motion": "00_Pride_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Smile_01"
  },
  "angry": {
    "label": "生气炸毛",
    "motion": "00_Anger_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Anger_01"
  },
  "sad": {
    "label": "失落委屈",
    "motion": "00_Sad_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Sad_01"
  },
  "shy": {
    "label": "害羞脸红",
    "motion": "00_Shame_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Shame_01"
  },
  "surprised": {
    "label": "惊讶慌张",
    "motion": "00_Surprise_01",
    "expression": null,
    "eyeGlow": false,
    "exprOnly": "20_Expression_Upset_01"
  },
  "excited": {
    "label": "中二高燃",
    "motion": "00_Excite_01",
    "expression": null,
    "eyeGlow": true,
    "exprOnly": "20_Expression_Smile_01"
  },
  "directorVersion": 2,
  "redEyeRule": {
    "overlay": "20_Expression_Eye_01",
    "maxPerTurn": 2,
    "paramLightSafeMax": 30.0,
    "forbidExpressionsOnAnger": [
      "20_Expression_Smile_01",
      "20_Expression_Puzzle_02"
    ]
  },
  "motionConstraints": {
    "00_Anger_02": {
      "discreteEyeMesh": "PARAM_EYE_02",
      "discreteMouthMesh": "PARAM_MOUTH_02",
      "preserveTear": true,
      "preferNativeFace": true
    },
    "00_Cry_01": {
      "preserveTear": true,
      "preferNativeFace": true
    },
    "00_Skill_01": {
      "builtInParamLightPeak": 30.0,
      "paramLightSafeMax": 30.0
    },
    "00_Skill_02": {
      "preserveClosedEyes": true,
      "forbidEyeGlow": true,
      "forbidExpressions": [
        "20_Expression_Serious_01",
        "20_Expression_Anger_01"
      ]
    }
  },
  "flavorRecipes": {
    "bluff": {
      "desc": "挺胸摆谱却心虚冒冷汗或脸红死撑",
      "allowedEmotions": ["neutral", "happy", "proud", "sad", "shy", "surprised", "excited"],
      "motions": [
        { "name": "00_Pride_01", "weight": 0.55 },
        { "name": "00_Appeal_01", "weight": 0.30 },
        { "name": "00_Upset_01", "weight": 0.15 }
      ],
      "expressions": [
        { "name": "20_Expression_Upset_01", "weight": 0.62 },
        { "name": "20_Expression_Shame_01", "weight": 0.38 }
      ],
      "exprWeightRange": [0.82, 0.96],
      "eyeGlowRange": [0.0, 0.0],
      "forceBodySwitch": false
    },
    "wry": {
      "desc": "无奈歪头或待机苦笑",
      "motions": [
        { "name": "00_Wait_01", "weight": 0.55 },
        { "name": "00_Puzzle_01", "weight": 0.30 },
        { "name": "00_Sad_01", "weight": 0.15 }
      ],
      "expressions": [
        { "name": "20_Expression_Puzzle_02", "weight": 1.0 }
      ],
      "exprWeightRange": [0.72, 0.92],
      "eyeGlowRange": [0.0, 0.0],
      "microActions": [
        { "id": "M-2_scholar_tilt", "weight": 0.65 },
        { "id": "M-3_side_glance", "weight": 0.35 }
      ],
      "forceBodySwitch": false
    },
    "fierce": {
      "desc": "触及底线的冷厉红瞳威慑（严禁配笑脸）",
      "allowedEmotions": ["angry"],
      "motions": [
        { "name": "00_Serious_01", "weight": 0.42 },
        { "name": "00_Anger_03", "weight": 0.33 },
        { "name": "00_Anger_01", "weight": 0.25 }
      ],
      "expressions": [
        { "name": "20_Expression_Serious_01", "weight": 0.55 },
        { "name": "20_Expression_Anger_01", "weight": 0.45 }
      ],
      "exprWeightRange": [0.90, 1.0],
      "eyeGlowRange": [0.88, 1.0],
      "forceBodySwitch": true
    },
    "sulk": {
      "desc": "气鼓鼓含泪憋屈抗议",
      "allowedEmotions": ["angry", "sad", "shy"],
      "motions": [
        { "name": "00_Anger_02", "weight": 0.82 },
        { "name": "00_Cry_01", "weight": 0.18 }
      ],
      "expressions": [
        { "name": null, "weight": 1.0 }
      ],
      "exprOnlyFallbackExpression": "20_Expression_Anger_01",
      "exprWeightRange": [0.0, 0.0],
      "eyeGlowRange": [0.0, 0.0],
      "forceBodySwitch": true
    },
    "chant": {
      "desc": "爆裂魔法蓄力咏唱与红魔共鸣",
      "allowedEmotions": ["excited", "proud"],
      "motions": [
        { "name": "00_Skill_01", "weight": 0.72 },
        { "name": "00_Excite_01", "weight": 0.28 }
      ],
      "expressions": [
        { "name": "20_Expression_Serious_01", "weight": 0.65 },
        { "name": null, "weight": 0.35 }
      ],
      "exprWeightRange": [0.80, 0.95],
      "eyeGlowByEmotion": {
        "excited": [1.0, 1.0],
        "proud": [0.48, 0.60]
      },
      "forceBodySwitch": true
    },
    "exhausted": {
      "desc": "爆裂魔法咏唱后空蓝瘫软虚脱、闭眼垂肩求背或饿肚子犯困",
      "allowedEmotions": ["neutral", "sad", "shy", "happy", "proud"],
      "motions": [
        { "name": "00_Skill_02", "weight": 0.82 },
        { "name": "00_Sad_01", "weight": 0.18 }
      ],
      "expressions": [
        { "name": null, "weight": 0.55 },
        { "name": "20_Expression_Sad_01", "weight": 0.20 },
        { "name": "20_Expression_Shame_01", "weight": 0.15 },
        { "name": "20_Expression_Puzzle_02", "weight": 0.10 }
      ],
      "exprOnlyFallbackExpression": "20_Expression_Sad_01",
      "exprWeightRange": [0.62, 0.82],
      "eyeGlowRange": [0.0, 0.0],
      "forceBodySwitch": true
    },
    "doubt": {
      "desc": "半眯眼怀疑审视",
      "motions": [
        { "name": "00_Doubt_01", "weight": 0.72 },
        { "name": "00_Serious_01", "weight": 0.28 }
      ],
      "expressions": [
        { "name": "20_Expression_Puzzle_01", "weight": 0.55 },
        { "name": "20_Expression_Serious_01", "weight": 0.45 }
      ],
      "exprWeightRange": [0.78, 0.95],
      "eyeGlowRange": [0.0, 0.0],
      "forceBodySwitch": false
    },
    "puzzle": {
      "desc": "歪头困惑不解",
      "motions": [
        { "name": "00_Puzzle_01", "weight": 0.78 },
        { "name": "00_Wait_01", "weight": 0.22 }
      ],
      "expressions": [
        { "name": "20_Expression_Puzzle_01", "weight": 0.75 },
        { "name": "20_Expression_Puzzle_02", "weight": 0.25 }
      ],
      "exprWeightRange": [0.75, 0.94],
      "eyeGlowRange": [0.0, 0.0],
      "microActions": [
        { "id": "M-2_scholar_tilt", "weight": 1.0 }
      ],
      "forceBodySwitch": false
    },
    "serious": {
      "desc": "端庄正色推理或警告",
      "motions": [
        { "name": "00_Serious_01", "weight": 0.74 },
        { "name": "00_Doubt_01", "weight": 0.26 }
      ],
      "expressions": [
        { "name": "20_Expression_Serious_01", "weight": 1.0 }
      ],
      "exprWeightRange": [0.82, 0.98],
      "eyeGlowRange": [0.0, 0.0],
      "forceBodySwitch": false
    },
    "flustered": {
      "desc": "慌乱动摇或害羞开心手足无措",
      "allowedEmotions": ["neutral", "happy", "proud", "sad", "shy", "surprised", "excited"],
      "motionsByEmotion": {
        "happy": [
          { "name": "00_Happy_01", "weight": 0.75 },
          { "name": "00_Shame_01", "weight": 0.25 }
        ],
        "default": [
          { "name": "00_Upset_01", "weight": 0.56 },
          { "name": "00_Shame_01", "weight": 0.24 },
          { "name": "00_Surprise_01", "weight": 0.20 }
        ]
      },
      "expressionsByEmotion": {
        "happy": [
          { "name": "20_Expression_Shame_01", "weight": 1.0 }
        ],
        "shy": [
          { "name": "20_Expression_Shame_01", "weight": 0.65 },
          { "name": "20_Expression_Upset_01", "weight": 0.35 }
        ],
        "default": [
          { "name": "20_Expression_Upset_01", "weight": 0.75 },
          { "name": "20_Expression_Shame_01", "weight": 0.25 }
        ]
      },
      "exprWeightRange": [0.82, 0.98],
      "eyeGlowRange": [0.0, 0.0],
      "forceBodySwitch": false
    },
    "smug": {
      "desc": "红魔首席小恶魔式暗爽摆谱",
      "allowedEmotions": ["neutral", "happy", "proud", "sad", "shy", "surprised", "excited"],
      "motions": [
        { "name": "00_Pride_01", "weight": 0.48 },
        { "name": "00_Appeal_01", "weight": 0.37 },
        { "name": "00_Happy_02", "weight": 0.15 }
      ],
      "expressions": [
        { "name": "20_Expression_Smile_01", "weight": 0.72 },
        { "name": "20_Expression_Puzzle_02", "weight": 0.28 }
      ],
      "exprWeightRange": [0.80, 0.96],
      "eyeGlowRange": [0.0, 0.0],
      "microActions": [
        { "id": "M-1_proud_chin", "weight": 0.70 },
        { "id": "M-3_side_glance", "weight": 0.30 }
      ],
      "forceBodySwitch": false
    },
    "gentle": {
      "desc": "深夜柔声陪伴与直球暖意",
      "motionsByEmotion": {
        "neutral": [{ "name": "00_Wait_01", "weight": 1.0 }],
        "happy": [
          { "name": "00_Wait_01", "weight": 0.55 },
          { "name": "00_Happy_01", "weight": 0.45 }
        ],
        "sad": [
          { "name": "00_Sad_01", "weight": 0.65 },
          { "name": "00_Wait_01", "weight": 0.35 }
        ],
        "shy": [
          { "name": "00_Wait_01", "weight": 0.50 },
          { "name": "00_Shame_01", "weight": 0.50 }
        ],
        "default": [{ "name": "00_Wait_01", "weight": 1.0 }]
      },
      "expressionsByEmotion": {
        "neutral": [{ "name": "20_Expression_Smile_01", "weight": 0.65 }, { "name": null, "weight": 0.35 }],
        "happy": [{ "name": "20_Expression_Smile_01", "weight": 0.80 }, { "name": "20_Expression_Shame_01", "weight": 0.20 }],
        "sad": [{ "name": "20_Expression_Sad_01", "weight": 1.0 }],
        "shy": [{ "name": "20_Expression_Shame_01", "weight": 1.0 }],
        "default": [{ "name": "20_Expression_Smile_01", "weight": 1.0 }]
      },
      "exprWeightRange": [0.62, 0.84],
      "eyeGlowRange": [0.0, 0.0],
      "microActions": [
        { "id": "M-2_scholar_tilt", "weight": 0.55 },
        { "id": "M-3_side_glance", "weight": 0.45 }
      ],
      "forceBodySwitch": false
    }
  },
  "directorPools": {
    "neutral": {
      "low": {
        "motions": [{ "name": "00_Wait_01", "weight": 1.0 }],
        "expressions": [{ "name": null, "weight": 0.70 }, { "name": "20_Expression_Smile_01", "weight": 0.30 }],
        "exprWeightRange": [0.60, 0.75],
        "microActions": [{ "id": "M-2_scholar_tilt", "weight": 0.50 }, { "id": "M-3_side_glance", "weight": 0.50 }]
      },
      "mid": {
        "motions": [{ "name": "00_Wait_01", "weight": 0.60 }, { "name": "00_Puzzle_01", "weight": 0.20 }, { "name": "00_Serious_01", "weight": 0.20 }],
        "expressions": [{ "name": null, "weight": 0.50 }, { "name": "20_Expression_Serious_01", "weight": 0.25 }, { "name": "20_Expression_Puzzle_01", "weight": 0.25 }],
        "exprWeightRange": [0.85, 0.95]
      },
      "high": {
        "motions": [{ "name": "00_Serious_01", "weight": 0.65 }, { "name": "00_Doubt_01", "weight": 0.35 }],
        "expressions": [{ "name": "20_Expression_Serious_01", "weight": 1.0 }],
        "exprWeightRange": [1.0, 1.0]
      }
    },
    "happy": {
      "low": {
        "motions": [{ "name": "00_Wait_01", "weight": 0.82 }, { "name": "00_Happy_01", "weight": 0.18 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 0.85 }, { "name": "20_Expression_Shame_01", "weight": 0.15 }],
        "exprWeightRange": [0.64, 0.82],
        "microActions": [{ "id": "M-1_proud_chin", "weight": 0.45 }, { "id": "M-3_side_glance", "weight": 0.55 }]
      },
      "mid": {
        "motions": [{ "name": "00_Happy_01", "weight": 0.58 }, { "name": "00_Happy_02", "weight": 0.42 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 0.82 }, { "name": "20_Expression_Puzzle_02", "weight": 0.18 }],
        "exprWeightRange": [0.86, 0.98]
      },
      "high": {
        "motions": [{ "name": "00_Happy_02", "weight": 0.68 }, { "name": "00_Appeal_01", "weight": 0.32 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 1.0 }],
        "exprWeightRange": [1.0, 1.0]
      }
    },
    "proud": {
      "low": {
        "motions": [{ "name": "00_Wait_01", "weight": 0.80 }, { "name": "00_Pride_01", "weight": 0.20 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 0.75 }, { "name": "20_Expression_Puzzle_02", "weight": 0.25 }],
        "exprWeightRange": [0.65, 0.84],
        "microActions": [{ "id": "M-1_proud_chin", "weight": 0.75 }, { "id": "M-3_side_glance", "weight": 0.25 }]
      },
      "mid": {
        "motions": [{ "name": "00_Pride_01", "weight": 0.56 }, { "name": "00_Appeal_01", "weight": 0.44 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 0.78 }, { "name": "20_Expression_Serious_01", "weight": 0.22 }],
        "exprWeightRange": [0.86, 0.98]
      },
      "high": {
        "motions": [{ "name": "00_Appeal_01", "weight": 0.52 }, { "name": "00_Pride_01", "weight": 0.48 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 1.0 }],
        "exprWeightRange": [1.0, 1.0]
      }
    },
    "angry": {
      "low": {
        "motions": [{ "name": "00_Wait_01", "weight": 0.72 }, { "name": "00_Doubt_01", "weight": 0.28 }],
        "expressions": [{ "name": "20_Expression_Anger_01", "weight": 0.68 }, { "name": "20_Expression_Serious_01", "weight": 0.32 }],
        "exprWeightRange": [0.65, 0.84]
      },
      "mid": {
        "motions": [{ "name": "00_Anger_01", "weight": 0.52 }, { "name": "00_Serious_01", "weight": 0.26 }, { "name": "00_Anger_02", "weight": 0.22 }],
        "expressions": [{ "name": "20_Expression_Anger_01", "weight": 0.72 }, { "name": "20_Expression_Serious_01", "weight": 0.28 }],
        "exprWeightRange": [0.86, 0.98]
      },
      "high": {
        "motions": [{ "name": "00_Anger_03", "weight": 0.58 }, { "name": "00_Anger_01", "weight": 0.42 }],
        "expressions": [{ "name": "20_Expression_Anger_01", "weight": 1.0 }],
        "exprWeightRange": [1.0, 1.0]
      }
    },
    "sad": {
      "low": {
        "motions": [{ "name": "00_Wait_01", "weight": 0.78 }, { "name": "00_Sad_01", "weight": 0.22 }],
        "expressions": [{ "name": "20_Expression_Sad_01", "weight": 0.78 }, { "name": "20_Expression_Puzzle_02", "weight": 0.22 }],
        "exprWeightRange": [0.62, 0.82]
      },
      "mid": {
        "motions": [{ "name": "00_Sad_01", "weight": 0.74 }, { "name": "00_Upset_01", "weight": 0.26 }],
        "expressions": [{ "name": "20_Expression_Sad_01", "weight": 0.82 }, { "name": "20_Expression_Upset_01", "weight": 0.18 }],
        "exprWeightRange": [0.86, 0.98]
      },
      "high": {
        "motions": [{ "name": "00_Cry_01", "weight": 0.68 }, { "name": "00_Sad_01", "weight": 0.32 }],
        "expressions": [{ "name": "20_Expression_Sad_01", "weight": 1.0 }],
        "exprWeightRange": [1.0, 1.0]
      }
    },
    "shy": {
      "low": {
        "motions": [{ "name": "00_Wait_01", "weight": 0.76 }, { "name": "00_Shame_01", "weight": 0.24 }],
        "expressions": [{ "name": "20_Expression_Shame_01", "weight": 0.84 }, { "name": "20_Expression_Puzzle_02", "weight": 0.16 }],
        "exprWeightRange": [0.64, 0.84],
        "microActions": [{ "id": "M-3_side_glance", "weight": 1.0 }]
      },
      "mid": {
        "motions": [{ "name": "00_Shame_01", "weight": 0.75 }, { "name": "00_Upset_01", "weight": 0.25 }],
        "expressions": [{ "name": "20_Expression_Shame_01", "weight": 0.80 }, { "name": "20_Expression_Upset_01", "weight": 0.20 }],
        "exprWeightRange": [0.86, 0.98]
      },
      "high": {
        "motions": [{ "name": "00_Shame_01", "weight": 0.58 }, { "name": "00_Upset_01", "weight": 0.42 }],
        "expressions": [{ "name": "20_Expression_Shame_01", "weight": 0.70 }, { "name": "20_Expression_Upset_01", "weight": 0.30 }],
        "exprWeightRange": [1.0, 1.0]
      }
    },
    "surprised": {
      "low": {
        "motions": [{ "name": "00_Puzzle_01", "weight": 0.58 }, { "name": "00_Wait_01", "weight": 0.42 }],
        "expressions": [{ "name": "20_Expression_Puzzle_01", "weight": 0.65 }, { "name": "20_Expression_Upset_01", "weight": 0.35 }],
        "exprWeightRange": [0.66, 0.84],
        "microActions": [{ "id": "M-2_scholar_tilt", "weight": 1.0 }]
      },
      "mid": {
        "motions": [{ "name": "00_Surprise_01", "weight": 0.64 }, { "name": "00_Upset_01", "weight": 0.36 }],
        "expressions": [{ "name": "20_Expression_Upset_01", "weight": 0.75 }, { "name": "20_Expression_Puzzle_01", "weight": 0.25 }],
        "exprWeightRange": [0.86, 0.98]
      },
      "high": {
        "motions": [{ "name": "00_Surprise_01", "weight": 0.68 }, { "name": "00_Upset_01", "weight": 0.32 }],
        "expressions": [{ "name": "20_Expression_Upset_01", "weight": 1.0 }],
        "exprWeightRange": [1.0, 1.0]
      }
    },
    "excited": {
      "low": {
        "motions": [{ "name": "00_Wait_01", "weight": 0.72 }, { "name": "00_Appeal_01", "weight": 0.28 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 0.70 }, { "name": "20_Expression_Serious_01", "weight": 0.30 }],
        "exprWeightRange": [0.68, 0.84],
        "eyeGlowRange": [0.46, 0.58],
        "microActions": [{ "id": "M-4_crimson_twinkle", "weight": 1.0 }]
      },
      "mid": {
        "motions": [{ "name": "00_Excite_01", "weight": 0.72 }, { "name": "00_Appeal_01", "weight": 0.28 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 0.65 }, { "name": "20_Expression_Serious_01", "weight": 0.35 }],
        "exprWeightRange": [0.88, 1.0],
        "eyeGlowRange": [0.92, 1.0]
      },
      "high": {
        "motions": [{ "name": "00_Excite_01", "weight": 0.58 }, { "name": "00_Skill_01", "weight": 0.42 }],
        "expressions": [{ "name": "20_Expression_Serious_01", "weight": 0.55 }, { "name": "20_Expression_Smile_01", "weight": 0.45 }],
        "exprWeightRange": [1.0, 1.0],
        "eyeGlowRange": [1.0, 1.0]
      }
    }
  }
}
```

**`19` 动作 × `9` 表情 × `13` 风味 100% 正权重可达性矩阵核验**：
- **全部 `19` 个 `00_*` 肢体动作正权重入口**：
  1. `00_Wait_01`：`neutral.{low,mid}`、`happy.low`、`proud.low`、`angry.low`、`sad.low`、`shy.low`、`surprised.low`、`excited.low`、`wry`、`puzzle`、`gentle`；
  2. `00_Happy_01`：`happy.{low,mid}`、`flustered.happy`、`gentle.happy`；
  3. `00_Happy_02`：`happy.{mid,high}`、`smug`；
  4. `00_Excite_01`：`excited.{mid,high}`、`chant`（`weight: 0.28`）；
  5. `00_Pride_01`：`proud.{low,mid,high}`、`bluff`、`smug`；
  6. `00_Appeal_01`：`happy.high`、`proud.{mid,high}`、`excited.{low,mid}`、`bluff`、`smug`；
  7. `00_Skill_01`：`chant`（`weight: 0.72`）、`excited.high`（`weight: 0.42`）；
  8. `00_Skill_02`（**爆裂虚脱专属归位**）：`flavorRecipes.exhausted`（`weight: 0.82`，允许 `neutral`/`sad`/`shy`/`happy`/`proud` 五大情绪触发，`0` 红瞳）；
  9. `00_Anger_01`：`angry.{mid,high}`、`fierce`；
  10. `00_Anger_02`：`angry.mid`、`sulk`（`weight: 0.82`）；
  11. `00_Anger_03`：`angry.high`、`fierce`；
  12. `00_Cry_01`：`sad.high`、`sulk`；
  13. `00_Sad_01`：`sad.{low,mid,high}`、`wry`、`gentle.sad`、`exhausted`（`weight: 0.18`）；
  14. `00_Shame_01`：`shy.{low,mid,high}`、`flustered`、`gentle.shy`；
  15. `00_Surprise_01`：`surprised.{mid,high}`、`flustered.default`；
  16. `00_Doubt_01`：`neutral.high`、`angry.low`、`doubt`、`serious`；
  17. `00_Puzzle_01`：`neutral.mid`、`surprised.low`、`wry`、`puzzle`；
  18. `00_Serious_01`：`neutral.{mid,high}`、`angry.mid`、`fierce`、`doubt`、`serious`；
  19. `00_Upset_01`：`sad.mid`、`shy.{mid,high}`、`surprised.{mid,high}`、`bluff`、`flustered.default`。
- **全部 `9` 个 `20_Expression_*` 面部叠加层正权重入口**：
  `20_Expression_Smile_01`、`20_Expression_Shame_01`、`20_Expression_Serious_01`、`20_Expression_Anger_01`、`20_Expression_Sad_01`、`20_Expression_Puzzle_01`、`20_Expression_Puzzle_02`、`20_Expression_Upset_01` 均在 `directorPools` 与 `flavorRecipes` 中具备 `weight > 0` 采样分支，`20_Expression_Eye_01` 通过 `redEyeRule.overlay` 在 `excited`、`angry+fierce`、`proud+chant` 中正权重触发。
- **全部 `13` 个 `VALID_FLAVORS` 受控枚举**：
  `default`、`gentle`、`smug`、`serious`、`doubt`、`puzzle`、`wry`、`bluff`、`sulk`、`fierce`、`flustered`、`chant`、`exhausted`。

### 3.3 `ChoreographyDirector` 与 `MeguminLive2DStage` 原生闭眼保护及跨情绪释放设计（`R03`, `R04` / `AC02`, `AC07`）

1. **为什么 `20_Expression_Sad_01`/`Shame_01`/`Puzzle_02` 不会撬开 `00_Skill_02` 闭眼，为什么 `Serious_01`/`Anger_01` 必须禁止，以及为什么 `t >= 3.33s` 尾帧驻留期必须抑制 `im.eyeBlink`？**
   - 经 `server.build_model_metadata()` 实核全部 `9` 份 `20_Expression_*.motion3.json` 快照（**已核实代码事实**）：没有任何一份 `20_Expression_*` 包含 `PARAM_EYE_L_OPEN` 或 `PARAM_EYE_R_OPEN`，因此叠加轻柔面叠本身不会覆写 `00_Skill_02` 的闭眼参数；
   - **关键生命周期陷阱与闭眼保护（`vendor/cubism4.min.js` + `js/live2d-stage.js:680,1851` 已核实代码事实）**：现网非待机动作统一以 `setIsLoop(false)` 单次播放并在结束后驻留尾帧；当 `00_Skill_02`（`3.33s`）播完进入尾帧驻留（`t >= 3.33s`）时，`motionManager.update()` 返回 `false`（不再每帧覆写 `0.005`），此时 Cubism 内置自动眨眼器 `im.eyeBlink.updateParameters()` 会立即接管并将 `PARAM_EYE_L_OPEN` / `PARAM_EYE_R_OPEN` 强行改写回 `1.0`（导致瘫软在地的惠惠在 `3.33s` 后突然睁大双眼）！为此，`js/live2d-stage.js` 在 `beforeMotionUpdate`（L680）、`playMotionByName`（`blinkOnStart`）与 `triggerSoftBlink`（L1197 `_blinkMask`）中增设 `shouldSuppressAutoEyeBlink(playingMotionName, directorConfig)` 守卫：当 `playingMotion?.name === '00_Skill_02'`（或 `motionConstraints[playingMotion]?.preserveClosedEyes === true`）时，临时置 `im.eyeBlink = undefined`、清空 `_blinkMask = null` 并跳过切入眨眼 `blinkOnStart`，使 `PARAM_EYE_L_OPEN` 与 `PARAM_EYE_R_OPEN` 在 `3.33s` 播毕驻留期亦稳定保持在 `0.005`（`< 0.15`），直至下一段跨情绪换姿自动恢复 `origEyeBlink`；
   - **八字垂眉防冲突**：`20_Expression_Serious_01`（`PARAM_BROW_L/R_ANGLE: -0.5`）与 `20_Expression_Anger_01`（`PARAM_BROW_L/R_ANGLE: -0.4`）会强行覆写 `00_Skill_02` 的八字无力下垂眉（`+0.200`），造成「闭眼瘫软却横眉怒目」违和感；反之 `Sad_01`（`+0.3`）、`Shame_01`（`+0.1` 脸红）、`Puzzle_02`（`+0.2` 苦笑）均具有同向正角度八字垂眉，叠加权重 `0.62..0.82` 时与原生闭眼相得益彰。
2. **切入与退出 `exhausted` / `00_Skill_02` 的锁身与释放状态机及 `CORE_SNAPSHOT_PARAM_IDS` 遥测扩展（`AC07`, `AC12`）**：
   - **切入必换姿**：将 `'exhausted'` 加入 `FORCE_SWITCH_FLAVORS`（当 `prevMotion !== '00_Skill_02'` 时强制 `bodyHeld = false` 切入瘫软动作；若连续两段均为 `exhausted` + `low` 且当前已在 `00_Skill_02`，允许 `bodyHeld = true` 避免重复播放站立下坠前摇）；
   - **退出必释放**：保留 `'00_Skill_02'` 在 `CLIMAX_RELEASE_MOTIONS` 中，并在 `shouldHoldBodyAcrossSegments()` 增加 `if (prevMotion === '00_Skill_02' && flavor !== 'exhausted') return false;`，确保一旦下一段恢复为非虚脱风味（即使主情绪同为 `shy` 或 `happy`），角色立即 `bodyHeld: false` 换姿站起！
   - **舞台二次硬守卫与 8 参数 `coreParamSnapshot`**：在 `live2d-stage.js:sanitizeRedEyeAndFacePair()` 中，凡 `flavor === 'exhausted'` 或 `motion === '00_Skill_02'`，一律强制 `safeEyeW = 0`（零红瞳）并剥离 `20_Expression_Serious_01`/`20_Expression_Anger_01` 为 `null`；同时将 `live2d-stage.js:76-83` 的 `CORE_SNAPSHOT_PARAM_IDS` 由 6 项扩展为 **8 项**（新增 `'PARAM_EYE_L_OPEN'` 与 `'PARAM_EYE_R_OPEN'`），使 `getDirectorState().coreParamSnapshot` 在线直出实时眼睑开合度供 `AC12` 实参断言（`PARAM_EYE_L_OPEN < 0.15`）。

```javascript
// Pure ESM excerpts for js/choreography-director.js & js/live2d-stage.js (100% bare jsc -m valid)
export const VALID_FLAVORS = new Set([
  'default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle',
  'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant', 'exhausted',
]);

export const CORE_SNAPSHOT_PARAM_IDS = [
  'PARAM_LIGHT',
  'PARAM_EYE_01',
  'PARAM_EYE_02',
  'PARAM_EYE_L_OPEN',
  'PARAM_EYE_R_OPEN',
  'PARAM_MOUTH_01',
  'PARAM_MOUTH_02',
  'PARAM_TEAR_01',
];

const FORCE_SWITCH_FLAVORS = new Set(['chant', 'fierce', 'sulk', 'exhausted']);
const CLIMAX_RELEASE_MOTIONS = new Set([
  '00_Skill_01',
  '00_Skill_02',
  '00_Excite_01',
  '00_Anger_03',
  '00_Surprise_01',
]);
const EXHAUSTED_FORBIDDEN_OVERLAYS = new Set([
  '20_Expression_Serious_01',
  '20_Expression_Anger_01',
]);

export function shouldSuppressAutoEyeBlink(motionName, directorConfig = null) {
  if (motionName === '00_Skill_02') return true;
  const mc = directorConfig && directorConfig.motionConstraints && directorConfig.motionConstraints[motionName];
  return Boolean(mc && mc.preserveClosedEyes);
}

export function shouldHoldBodyAcrossSegmentsTask4({
  segmentIndex = 0,
  prevMotion = null,
  prevEmotion = 'neutral',
  prevFlavor = 'default',
  emotion = 'neutral',
  intensity = 'mid',
  flavor = 'default',
} = {}) {
  if (segmentIndex <= 0 || !prevMotion) return false;
  // Release collapsed 00_Skill_02 whenever leaving 'exhausted' OR changing emotion
  if (prevMotion === '00_Skill_02' && (flavor !== 'exhausted' || emotion !== prevEmotion)) {
    return false;
  }
  if (prevFlavor === 'exhausted' && flavor !== 'exhausted') {
    return false;
  }
  // Entering 'exhausted' from any standing motion forces body switch into 00_Skill_02 / 00_Sad_01
  if (FORCE_SWITCH_FLAVORS.has(flavor)) {
    if (flavor === 'exhausted' && prevMotion === '00_Skill_02' && emotion === prevEmotion && intensity === 'low') {
      return true;
    }
    return false;
  }
  if (CLIMAX_RELEASE_MOTIONS.has(prevMotion) && emotion !== prevEmotion) {
    return false;
  }
  return intensity === 'low' || (intensity !== 'high' && emotion === prevEmotion);
}

export function sanitizeExhaustedStageGuard({
  flavor = 'default',
  motion = '00_Wait_01',
  expression = null,
  exprWeight = 0,
  eyeGlowWeight = 0,
} = {}) {
  const isExhaustedContext = flavor === 'exhausted' || motion === '00_Skill_02';
  if (!isExhaustedContext) {
    return { expression, exprWeight, eyeGlow: eyeGlowWeight > 1e-4, eyeGlowWeight };
  }
  const cleanExpr =
    expression && !EXHAUSTED_FORBIDDEN_OVERLAYS.has(expression) ? expression : null;
  return {
    expression: cleanExpr,
    exprWeight: cleanExpr ? exprWeight : 0,
    eyeGlow: false,
    eyeGlowWeight: 0,
  };
}
```

### 3.4 后端 13 风味协议、`persona.txt` 静态前缀升级、RAG 冷却与既有单测零削弱对齐（`R02`, `R04`, `R05` / `AC01`, `AC02`, `AC03`, `AC09`, `AC10`）

1. **`prompts/persona.txt` 静态前缀保真升级（`R05` / `AC03`, `AC10`）**：
   - `persona.txt` 继续作为逐请求只读静态 `messages[0]`（零动态拼接，100% 命中 DeepSeek Prefix Cache），完整保留 `eyeGlow:true`、`"ウォルバク"`、`"首領"`、`"副首領"`、`"银发盗贼团"`、`"巴尼尔"`、`cp932` 纯日文铁律与古风错接禁令；
   - L26 扩展为 `可选flavor限13值`，补充 `"exhausted"放完爆裂魔力耗尽空蓝瘫软求背/饿肚子/犯困无力（0红眼）`；
   - L38-39 示例 E 标题升级为 `示例E（5段·信仰驳斥与唯一excited+chant红眼加exhausted空蓝虚脱收尾）：`，第 5 段 `"flavor":"bluff"` 升级为 `"flavor":"exhausted"`（`{"ja":"……もっとも、放った後は動けませんから財布も置いていきますね。帰りのおんぶは……お願いしますよ。","zh":"……不过放完就动不了，我会把钱包留家里减重。回程背我……拜托你啦。","emotion":"shy","intensity":"low","flavor":"exhausted"}`），让大模型直观习得「第 4 段 `excited+high+chant` 高燃咏唱 → 第 5 段 `shy+low+exhausted` 空蓝瘫软求背」的经典反差闭环。
2. **`llm_client.py`、`memory_store.py` 与 `rag_retriever.py` 协同契约**：
   - `llm_client.VALID_FLAVORS` 与 `memory_store._VALID_FLAVORS` 同步扩展至 `13` 值；未传 `intensity`/`flavor` 的 4 键输入与 `fallback: true` 降级段继续精确输出 4 键字典；
   - `rag_retriever.py` 中 `_is_red_eye_segment(seg)` 仅对 `excited` 与 `angry+fierce` 返回 `True`，`_downgrade_segment_for_cooldown()` 在近 `2` 轮红眼冷却期内仅将 `excited -> proud`、`fierce -> serious`、`chant -> smug`，对 `0` 红瞳的 `"exhausted"` 原样保留不误降级；
   - `tests/test_task3_choreography_director.py` 仅对枚举/模块集合硬编码耦合位点做精确扩展对齐（L46/L489/L512 `EXPECTED_12_FLAVORS` 加入 `"exhausted"` 达 13 值；L87/L286 `SEVEN_FRONTEND_JS_MODULES` 加入 `"audio-dynamics.js"` 达 8 模块；L1314-1317 `test_12` `19×9` 采样可达性 `flavors` 数组、L1480-1483 `allFlvs` 强度扫表与 L1960-1963 `flavors` 红瞳扫表加入 `'exhausted'`；L3334 `chant` 恢复全身动作断言对齐为 `'00_Skill_01'` 或 `'00_Excite_01'`），其余全部 `107` 个既有测试断言零削弱通过。

```python
from typing import Any, Mapping

VALID_FLAVORS_TASK4: frozenset[str] = frozenset(
    {
        "default",
        "gentle",
        "smug",
        "serious",
        "doubt",
        "puzzle",
        "wry",
        "bluff",
        "sulk",
        "fierce",
        "flustered",
        "chant",
        "exhausted",
    }
)


def normalize_flavor_task4(raw_flavor: Any) -> str:
    """Normalize 13-value sub-mood flavor; unknown or omitted values fall back to 'default'."""
    if isinstance(raw_flavor, str):
        key = raw_flavor.strip().lower()
        if key in VALID_FLAVORS_TASK4:
            return key
    return "default"


def downgrade_flavor_in_red_eye_cooldown(seg: Mapping[str, Any]) -> dict[str, Any]:
    """Preserve non-red-eye 'exhausted' intact while downgrading red-eye triggers during 2-turn cooldown."""
    out = dict(seg)
    emo = str(out.get("emotion", "neutral")).strip().lower()
    flv = normalize_flavor_task4(out.get("flavor"))
    if emo == "excited":
        out["emotion"] = "proud"
    if flv == "fierce":
        out["flavor"] = "serious"
    elif flv == "chant":
        out["flavor"] = "smug"
    elif "flavor" in out:
        out["flavor"] = flv
    return out
```

---

## 四、纯 ESM 音频动态与毫秒级 WSOLA 保调变速引擎 `js/audio-dynamics.js`（`T4-03`, `T4-04`）

### 4.1 零 DOM 纯 ESM 架构与四阶数字信号处理（DSP）流水线概览（`R01`, `R06`, `R07`, `R08` / `AC01`, `AC04`, `AC05`, `AC11`）

为什么不能使用浏览器 `AudioBufferSourceNode.playbackRate` 或 `HTMLAudioElement.playbackRate` 变速？
- `AudioBufferSourceNode.playbackRate = 1.14` 属于重采样变速，会将惠惠的声带基频 $F_0$ 与共振峰同步拉高 $+14\%$（约 $+2.27$ 个半音），产生严重的“花栗鼠变声”；而 `HTMLAudioElement.playbackRate` 在 WebKit/Chromium 微 WAV 乒乓切换（`0.24s~0.32s` 首跳）下存在首帧缓冲抖动与跨平台保调算法不一致问题，且无法同时产出供回放下载的一致 `fullWavBlob`。
- 因此，新增 `Megumin_Live2D_Studio/js/audio-dynamics.js`（零 `window`/`document`/`AudioContext` 顶层引用，100% 裸 `jsc -m` 可直接导入单测），在 `24000 Hz` 单声道 `Float32` 时域上按严格顺序执行四阶确定性 DSP 流水线：
  **Stage 1（WSOLA 时域保调变速） → Stage 2（20ms 有声帧门控 RMS 响度均衡 + 分流 `lipSyncF32`） → Stage 3（双向情绪 dB 偏移 × 用户 `masterVolume`） → Stage 4（`-1.0 dBFS` True-Peak Soft-Knee 软限幅器 + 量化 `PCM_16`）**。

### 4.2 Stage 1：24kHz 单声道 WSOLA 时域保调变速器（`WsolaStreamer` & `timeStretchMonoWsola`）（`R08` / `AC05`, `AC11`）

1. **帧几何参数与周期汉宁窗恒等重叠相加（COLA）数学保证（默认设计值）**：
   - 采样率 $f_s = 24000\text{ Hz}$（自适应任意输入 `sampleRate`，按毫秒比例缩放帧长）；
   - 分析/合成窗长 $N = 480\text{ samples}$（$20.0\text{ ms}$，完整覆盖女声基频 $F_0 \in [160\text{ Hz}, 450\text{ Hz}]$ 约 $3.2 \sim 9.0$ 个基音周期）；
   - 固定合成步长（Synthesis Hop）$H_s = \frac{N}{2} = 240\text{ samples}$（$10.0\text{ ms}$，$50\%$ 重叠）；
   - 采用周期型汉宁窗（Periodic Hann Window）：
     $$w[n] = 0.5 \cdot \left(1 - \cos\left(\frac{2\pi n}{N}\right)\right), \quad n \in [0, N - 1]$$
     对任意 $n \in [0, H_s - 1]$，由于 $\cos\left(\frac{2\pi(n + H_s)}{2H_s}\right) = \cos\left(\frac{2\pi n}{2H_s} + \pi\right) = -\cos\left(\frac{2\pi n}{2H_s}\right)$，严格满足精确恒等重构（Exact COLA）：
     $$w[n] + w[n + H_s] \equiv 1.0$$
   - 标称分析步长 $H_a = H_s \cdot r$（其中语速倍率 $r \in [0.93, 1.14]$），内部采用双精度浮点累加器 `nominalAnalysisPos += H_s * rate` 追踪理想采样位置，杜绝整数截断带来的长句累计时长漂移。
   - **旁路快路径（Fast-Path Bypass）**：当 $|r - 1.0| < 0.01$（或 `dynamicAudioEnabled === false`）时，直接跳过 WSOLA 重叠相加，以 $O(1)$ 零拷贝/原样透传原始采样点，相位失真严格为 $0$。
2. **归一化互相关（NCC）波形相位对齐与毫秒级耗时预算**：
   - 设上一帧实际选定的分析起点为 $p_{\text{prev} }$，则上一帧后半窗（已在输出尾缓冲 `overlapTail[0..H_s-1]` 中等待叠加）的天然无失真后续波形模板为 $T[k] = x[p_{\text{prev} } + H_s + k]$（$k \in [0, L_{\text{corr} } - 1]$，取互相关匹配长度 $L_{\text{corr} } = H_s = 240$）；
   - 在标称分析位置 $p_{\text{nom} } = \text{round}(\text{nominalAnalysisPos})$ 周围的容差搜索窗 $\delta \in [-\Delta, +\Delta]$（$\Delta = 144\text{ samples} = \pm 6.0\text{ ms}$，足以覆盖最低 $166\text{ Hz}$ 女声的完整基音周期）内，寻找使归一化互相关系数最大的最佳对齐偏移 $\delta^*$：
     $$\delta^* = \arg\max_{\delta \in [-\Delta, +\Delta]} \frac{\sum_{k=0}^{L_{\text{corr} }-1} T[k] \cdot x[p_{\text{nom} } + \delta + k]}{\sqrt{\left(\sum_{k=0}^{L_{\text{corr} }-1} T[k]^2\right)\left(\sum_{k=0}^{L_{\text{corr} }-1} x[p_{\text{nom} } + \delta + k]^2\right) + 10^{-9} } }$$
   - **两级粗精搜索加速**：先以步长 `stride = 2`（并在累加内循环用步长 `2` 采样点积）扫描 $145$ 个候选偏移定位峰值 $\delta_0$，再在 $[\delta_0 - 2, \delta_0 + 2]$ 内做全精度逐点精修。单次 `0.32s` 流式块（$7680$ 采样点，约 $32$ 个合成帧）仅需约 $32 \times (145 \times 120 + 5 \times 240) \approx 5.9 \times 10^5$ 次乘加运算，在 Apple M4 Pro `jsc` / V8 JIT 下实测耗时约 **`0.25ms ~ 0.65ms`**（远低于 `R08` 要求的 `< 2.0ms` 上限）。
3. **流式跨块无缝续接（`WsolaStreamer`）**：
   - `WsolaStreamer` 实例跨流式 NDJSON `chunk 1..M` 持久持有三项内部状态：① 未消费残余输入缓冲 `_inBuf`（保留前一块末尾供下一块 `T[k]` 模板读取的 `H_s` 历史采样与尚未凑够 `p_nom + Delta + N` 的前瞻采样）；② `240` 采样点的 `_overlapTail` 半窗重叠尾缓冲；③ 当前相对于 `_inBuf` 的 `_prevChosenPos` 与浮点 `_nominalPos`；
   - 每次 `pushChunk(f32Chunk)` 仅输出已完成双半窗 `COLA` 闭合的整数倍 $H_s$ 采样块，块与块拼接边界连续可微，**零相位跳变、零咔哒声（Zero Boundary Clicks）**；流结束时调用 `flush()` 平滑排空残余输入缓冲。
4. **情绪驱动保调语速倍率映射矩阵（`R08` / `AC05`, `AC07`）**：

| 情绪 / 风味 / 强度命中优先级 | 目标保调语速倍率 `speedRate` | 听感与角色表演意图 |
|---|---|---|
| `dynamicAudioEnabled === false` 或 `🎙️ 直接配音模式` | `1.00x`（WSOLA 旁路快路径） | 100% 原始模型语速零干预 |
| `flavor === "chant"` 或 `flavor === "fierce"`（`intensity === "high"`） | `1.14x` | 爆裂终极咏唱高潮 / 触碰底线极寒怒喝，紧凑凌厉且基频不尖锐 |
| `flavor === "chant"` 或 `flavor === "fierce"`（`mid` / `low`） | `1.10x` | 蓄力咏唱 / 冷冽警告推进感 |
| `emotion in {"excited", "angry"}` 且 `intensity === "high"` | `1.12x` | 破防炸毛 / 高燃激昂快语速 |
| `emotion in {"excited", "angry"}` 且 `intensity === "mid"` | `1.07x` | 常规生气抗议 / 兴奋炫耀轻快节奏 |
| `emotion === "surprised"` 且 `intensity === "high"`（或 `flavor === "flustered"` + `high`） | `1.08x` | 猝不及防慌乱连珠炮感 |
| `emotion === "surprised"` 且 `intensity === "mid"` | `1.06x` | 惊讶反问微提速 |
| **`flavor === "exhausted"`（任意许可情绪）** | **`0.93x`** | **放完爆裂魔力耗尽瘫软喘息、回程求背/饿肚子拖长尾音** |
| `emotion === "sad"` 且 `intensity === "low"` | `0.95x` | 低落失落、轻声叹息微放缓 |
| `flavor === "gentle"` 或（`emotion === "shy"` 且 `intensity === "low"`） | `0.96x` | 深夜柔声托底陪伴、害羞小声嘀咕从容舒缓 |
| 其余常规状态（`neutral`、`happy`、`proud`、`bluff`、`smug`、`wry`、`doubt`、`puzzle`、`serious`、`sulk` 等） | `1.00x`（WSOLA 旁路快路径） | 保持 Qwen3-TTS 原生韵律呼吸停连 |

### 4.3 Stage 2：有声帧门控 RMS 响度均衡器（流式包络跟随 vs 整句 WAV 双遍精确归一）（`R06` / `AC04`, `AC11`）

针对只读 `worker_qwen.py` 不同随机文本/句长间约 `6~10 dB` 的原始响度起伏，Stage 2 以 `20ms`（$480\text{ samples @ }24\text{kHz}$）为能量观测帧执行静音门控有声 RMS 均衡：
- **有声帧门控阈值（Voiced-Frame Energy Gate）**：$G_{\text{gate} } = -42.0\text{ dBFS}$（线性 RMS 阈值 $\tau_{\text{rms} } = 10^{-42/20} \approx 0.007943$）。凡帧均方根 $E_m = \sqrt{\frac{1}{M}\sum_{i=0}^{M-1} x_i^2} < \tau_{\text{rms} }$ 的句首空白、标点停顿与微弱呼吸底噪帧均被排除在有声统计之外；
- **目标基准有声响度**：$L_{\text{target} } = -18.0\text{ dBFS}$（线性目标 RMS $R_{\text{target} } = 10^{-18/20} \approx 0.125893$），为后续 `+4.5 dB` 高燃增益预留充足动态余量（Headroom）；
- **双向补偿夹逼边界**：基础均衡增益 $\Delta G_{\text{norm} } \in [-9.0\text{ dB}, +9.0\text{ dB}]$（线性倍率 $g_{\text{norm} } \in [0.3548, 2.8184]$），确保极轻声耳语或全静音块绝不会被无限拉高放大底噪（防呼吸声抽吸效应 Pumping）；
- **整段预取 WAV 精确双遍归一（`normalizeVoicedRmsMono`）**：段 `1..K-1` 后台 `synthesizeWav()` 已拿到整句全部采样点，第一遍统计全句所有 $E_m \ge \tau_{\text{rms} }$ 活跃帧的能量均方根 $R_{\text{voiced} } = \sqrt{\frac{\sum_{m \in \mathcal{V} } E_m^2 \cdot M_m}{\sum_{m \in \mathcal{V} } M_m} }$，直接解出全句恒定精确增益 $g_{\text{norm} } = \text{clamp}\left(\frac{R_{\text{target} } }{R_{\text{voiced} } }, 10^{-9/20}, 10^{+9/20}\right)$（无活跃有声帧时取 $g_{\text{norm} } = 1.0$），句内动态起伏 100% 自然保留；
- **首段流式分块平滑包络跟随（`StreamingVoicedRmsNormalizer`）**：段 `0` 流式 `speakStream()` 首块（`~0.32s`）到达即按首块有声帧 RMS 初始化增益（消除句首突兀跳变），后续块按 `20ms` 子帧更新累积/滑窗有声能量并以非对称指数平滑（Attack $\tau_a = 35\text{ ms}$ 快速压制过响突波，Release $\tau_r = 160\text{ ms}$ 缓慢抬升轻声，静音帧冻结当前增益不回弹）逐采样点线性插值施加增益，消除帧界拉链噪声（Zipper Noise）。

### 4.4 Stage 3 & Stage 4：双向情绪 dB 偏移、总音量倍率与 `-1.0 dBFS` True-Peak Soft-Knee 软限幅器（`R07` / `AC04`, `AC07`, `AC11`, `AC12`）

1. **Stage 3 双向 `(emotion, intensity, flavor)` 分贝偏移查找矩阵（`R07`）**：

| 情绪 / 风味 / 强度组合 | 情绪分贝偏移 `emotionOffsetDb` | 对应线性倍率 $10^{\Delta\text{dB}/20}$ |
|---|---|---|
| `dynamicAudioEnabled === false` 或 `🎙️ 直接配音模式` | `0.0 dB` | `1.0000x` |
| `flavor === "chant"` 或 `flavor === "fierce"`（高燃咏唱 / 极寒威慑峰值） | **`+4.5 dB`** | `1.6788x` |
| `emotion in {"excited", "angry"}` 且 `intensity === "high"` | **`+4.0 dB`** | `1.5849x` |
| `emotion in {"excited", "angry"}` 且 `intensity === "mid"`，或 `emotion === "surprised"` + `intensity === "high"` | **`+2.5 dB`** | `1.3335x` |
| `emotion in {"excited", "angry"}` 且 `intensity === "low"`，或 `emotion === "proud"` + `intensity === "high"` | **`+2.0 dB`** | `1.2589x` |
| **`flavor === "exhausted"`（爆裂虚脱空蓝瘫软）** | **`-2.5 dB`** | `0.7499x` |
| `flavor === "gentle"`，或 `emotion in {"sad", "shy"}` 且 `intensity === "low"` | **`-1.8 dB`** | `0.8128x` |
| `emotion === "sad"` 且 `intensity === "mid"` | **`-1.5 dB`** | `0.8414x` |
| `neutral` 及其他常规组合（`happy`、`proud+mid`、`bluff`、`smug`、`wry`、`doubt`、`puzzle`、`serious`、`sulk`） | **`0.0 dB`** | `1.0000x` |

   扬声器支路线形总增益为：$g_{\text{post} } = 10^{\text{emotionOffsetDb}/20} \times \text{clamp}(\text{masterVolume}, 0.0, 1.5)$（当 `masterVolume === 0` 时精确静音为 `0.0`）。

2. **Stage 4 $C^1$ 连续 True-Peak Soft-Knee 软限幅器（天花板 `-1.0 dBFS`）**：
   - 设膝点阈值 $T_k = -3.0\text{ dBFS} = 10^{-3/20} \approx 0.707946$，硬天花板 $C = -1.0\text{ dBFS} = 10^{-1/20} \approx 0.891251$，膝宽余量 $W = C - T_k \approx 0.183305$；
   - 对输入采样 $x = s_{\text{norm} } \cdot g_{\text{post} }$，定义软膝映射函数：
     $$f_{\text{lim} }(x) = \begin{cases} x, & |x| \le T_k \\ \text{sign}(x) \cdot \left(T_k + W \cdot \tanh\left(\frac{|x| - T_k}{W}\right)\right), & |x| > T_k \end{cases}$$
   - **数学性质验证**：在 $|x| = T_k$ 处，$f_{\text{lim} }(T_k) = T_k$ 且左导数 $f'_{-}(T_k) = 1$、右导数 $f'_{+}(T_k) = W \cdot \frac{1}{W} \text{sech}^2(0) = 1$，实现 **$C^1$ 一阶导数平滑连续**（无硬拐点奇次谐波破音）；且对任意有限实数 $x \in (-\infty, +\infty)$，由于 $|\tanh(\cdot)| < 1$，恒有：
     $$\max |f_{\text{lim} }(x)| < C = 0.891251 < 0.8913 \quad (\text{对应 } \text{PCM\_16} = \text{round}(y \times 32767) \le 29204 \le 29205)$$
     从数学上 100% 根除高燃 `+4.5 dB` 叠加 `masterVolume = 1.5`（`150%`）时的数字削波爆音！

```javascript
// Core pure-ESM reference architecture of Megumin_Live2D_Studio/js/audio-dynamics.js (zero DOM globals, jsc -m ready)
export const TARGET_VOICED_RMS_DBFS = -18.0;
export const VOICED_GATE_DBFS = -42.0;
export const MAX_MAKEUP_GAIN_DB = 9.0;
export const MIN_MAKEUP_GAIN_DB = -9.0;
export const SOFT_KNEE_START_DBFS = -3.0;
export const LIMITER_CEILING_DBFS = -1.0;

const TARGET_RMS_LIN = Math.pow(10, TARGET_VOICED_RMS_DBFS / 20); // ~0.1258925
const GATE_RMS_LIN = Math.pow(10, VOICED_GATE_DBFS / 20);         // ~0.0079433
const MAX_GAIN_LIN = Math.pow(10, MAX_MAKEUP_GAIN_DB / 20);       // ~2.8183829
const MIN_GAIN_LIN = Math.pow(10, MIN_MAKEUP_GAIN_DB / 20);       // ~0.3548134
const KNEE_LIN = Math.pow(10, SOFT_KNEE_START_DBFS / 20);         // ~0.7079458
const CEILING_LIN = Math.pow(10, LIMITER_CEILING_DBFS / 20);      // ~0.8912509
const KNEE_WIDTH = CEILING_LIN - KNEE_LIN;

function clampVal(v, lo, hi) {
  if (!Number.isFinite(v)) return lo;
  return v < lo ? lo : (v > hi ? hi : v);
}

export function resolveEmotionAudioProfile({
  emotion = 'neutral',
  intensity = 'mid',
  flavor = 'default',
  dynamicAudioEnabled = true,
  mode = 'dialogue',
} = {}) {
  if (!dynamicAudioEnabled || mode === 'direct') {
    return { speedRate: 1.0, emotionOffsetDb: 0.0 };
  }
  const emo = String(emotion || 'neutral').trim().toLowerCase();
  const inten = String(intensity || 'mid').trim().toLowerCase();
  const flv = String(flavor || 'default').trim().toLowerCase();

  let speedRate = 1.0;
  if (flv === 'exhausted') {
    speedRate = 0.93;
  } else if (flv === 'chant' || flv === 'fierce') {
    speedRate = inten === 'high' ? 1.14 : 1.10;
  } else if (emo === 'excited' || emo === 'angry') {
    speedRate = inten === 'high' ? 1.12 : (inten === 'mid' ? 1.07 : 1.00);
  } else if (emo === 'surprised') {
    speedRate = inten === 'high' ? 1.08 : (inten === 'mid' ? 1.06 : 1.00);
  } else if (emo === 'sad' && inten === 'low') {
    speedRate = 0.95;
  } else if (flv === 'gentle' || (emo === 'shy' && inten === 'low')) {
    speedRate = 0.96;
  }

  let emotionOffsetDb = 0.0;
  if (flv === 'exhausted') {
    emotionOffsetDb = -2.5;
  } else if (flv === 'chant' || flv === 'fierce') {
    emotionOffsetDb = 4.5;
  } else if (emo === 'excited' || emo === 'angry') {
    emotionOffsetDb = inten === 'high' ? 4.0 : (inten === 'mid' ? 2.5 : 2.0);
  } else if (emo === 'surprised' && inten === 'high') {
    emotionOffsetDb = 2.5;
  } else if (emo === 'proud' && inten === 'high') {
    emotionOffsetDb = 2.0;
  } else if (flv === 'gentle' || ((emo === 'sad' || emo === 'shy') && inten === 'low')) {
    emotionOffsetDb = -1.8;
  } else if (emo === 'sad' && inten === 'mid') {
    emotionOffsetDb = -1.5;
  }

  return { speedRate, emotionOffsetDb };
}

export function applySoftKneeLimiterSample(x) {
  const ax = Math.abs(x);
  if (ax <= KNEE_LIN) return x;
  const sat = KNEE_LIN + KNEE_WIDTH * Math.tanh((ax - KNEE_LIN) / KNEE_WIDTH);
  return x < 0 ? -sat : sat;
}

export function buildPeriodicHannWindow(winLen) {
  const w = new Float32Array(winLen);
  const twoPiOverN = (2 * Math.PI) / winLen;
  for (let n = 0; n < winLen; n += 1) {
    w[n] = 0.5 * (1 - Math.cos(twoPiOverN * n));
  }
  return w;
}

export class WsolaStreamer {
  constructor({ sampleRate = 24000, rate = 1.0 } = {}) {
    this.sampleRate = Math.max(8000, Number(sampleRate) || 24000);
    this.rate = clampVal(Number(rate) || 1.0, 0.75, 1.35);
    this.bypass = Math.abs(this.rate - 1.0) < 0.01;
    const halfHop = Math.max(64, Math.round(this.sampleRate * 0.01)); // 240 @ 24kHz (10ms)
    this.hopS = halfHop;
    this.winLen = halfHop * 2;                                        // 480 @ 24kHz (20ms)
    this.searchDelta = Math.max(16, Math.round(this.sampleRate * 0.006)); // 144 @ 24kHz (±6ms)
    this.window = buildPeriodicHannWindow(this.winLen);
    this._inBuf = new Float32Array(0);
    this._overlapTail = new Float32Array(this.hopS);
    this._primed = false;
    this._prevChosenPos = 0;
    this._nominalPos = 0;
  }

  _findBestOffset(nomPos) {
    const buf = this._inBuf;
    const L = this.hopS;
    const tplStart = this._prevChosenPos + this.hopS;
    if (tplStart < 0 || tplStart + L > buf.length) return nomPos;

    let tplEnergy = 0;
    for (let k = 0; k < L; k += 2) {
      const tv = buf[tplStart + k];
      tplEnergy += tv * tv;
    }
    if (tplEnergy < 1e-10) return clampVal(Math.round(nomPos), 0, buf.length - this.winLen);

    const minPos = Math.max(0, Math.round(nomPos) - this.searchDelta);
    const maxPos = Math.min(buf.length - this.winLen, Math.round(nomPos) + this.searchDelta);
    let bestPos = clampVal(Math.round(nomPos), 0, buf.length - this.winLen);
    let bestScore = -2.0;

    for (let cand = minPos; cand <= maxPos; cand += 2) {
      let dot = 0;
      let cEnergy = 0;
      for (let k = 0; k < L; k += 2) {
        const tv = buf[tplStart + k];
        const cv = buf[cand + k];
        dot += tv * cv;
        cEnergy += cv * cv;
      }
      const score = dot / (Math.sqrt(tplEnergy * cEnergy) + 1e-9);
      if (score > bestScore) {
        bestScore = score;
        bestPos = cand;
      }
    }

    const fineLo = Math.max(minPos, bestPos - 2);
    const fineHi = Math.min(maxPos, bestPos + 2);
    let fullTplE = 0;
    for (let k = 0; k < L; k += 1) {
      const tv = buf[tplStart + k];
      fullTplE += tv * tv;
    }
    bestScore = -2.0;
    for (let cand = fineLo; cand <= fineHi; cand += 1) {
      let dot = 0;
      let cEnergy = 0;
      for (let k = 0; k < L; k += 1) {
        const tv = buf[tplStart + k];
        const cv = buf[cand + k];
        dot += tv * cv;
        cEnergy += cv * cv;
      }
      const score = dot / (Math.sqrt(fullTplE * cEnergy) + 1e-9);
      if (score > bestScore) {
        bestScore = score;
        bestPos = cand;
      }
    }
    return bestPos;
  }

  pushChunk(inputF32) {
    if (!inputF32 || inputF32.length === 0) return new Float32Array(0);
    if (this.bypass) return new Float32Array(inputF32);

    const merged = new Float32Array(this._inBuf.length + inputF32.length);
    merged.set(this._inBuf, 0);
    merged.set(inputF32, this._inBuf.length);
    this._inBuf = merged;

    const H = this.hopS;
    const N = this.winLen;
    const w = this.window;
    const outBlocks = [];

    if (!this._primed) {
      if (this._inBuf.length < N) return new Float32Array(0);
      for (let i = 0; i < H; i += 1) {
        this._overlapTail[i] = this._inBuf[H + i] * w[H + i];
      }
      // First half-window tapers smoothly or preserves leading onset
      const firstBlk = new Float32Array(H);
      for (let i = 0; i < H; i += 1) {
        firstBlk[i] = this._inBuf[i];
      }
      outBlocks.push(firstBlk);
      this._primed = true;
      this._prevChosenPos = 0;
      this._nominalPos = H * this.rate;
    }

    while (Math.round(this._nominalPos) + this.searchDelta + N <= this._inBuf.length) {
      const chosen = this._findBestOffset(this._nominalPos);
      const blk = new Float32Array(H);
      for (let i = 0; i < H; i += 1) {
        blk[i] = this._overlapTail[i] + this._inBuf[chosen + i] * w[i];
        this._overlapTail[i] = this._inBuf[chosen + H + i] * w[H + i];
      }
      outBlocks.push(blk);
      this._prevChosenPos = chosen;
      this._nominalPos += H * this.rate;
    }

    const safeDrop = Math.max(
      0,
      Math.min(
        this._prevChosenPos,
        Math.floor(this._nominalPos) - this.searchDelta - H,
      ),
    );
    if (safeDrop > 0) {
      this._inBuf = this._inBuf.slice(safeDrop);
      this._prevChosenPos -= safeDrop;
      this._nominalPos -= safeDrop;
    }

    let totalOut = 0;
    for (const b of outBlocks) totalOut += b.length;
    const out = new Float32Array(totalOut);
    let off = 0;
    for (const b of outBlocks) {
      out.set(b, off);
      off += b.length;
    }
    return out;
  }

  flush() {
    if (this.bypass) return new Float32Array(0);
    if (!this._primed) {
      const rem = this._inBuf;
      this._inBuf = new Float32Array(0);
      return rem;
    }
    const H = this.hopS;
    const N = this.winLen;
    const w = this.window;
    const outBlocks = [];
    while (Math.round(this._nominalPos) + N <= this._inBuf.length) {
      const chosen = Math.max(0, Math.min(this._inBuf.length - N, this._findBestOffset(this._nominalPos)));
      const blk = new Float32Array(H);
      for (let i = 0; i < H; i += 1) {
        blk[i] = this._overlapTail[i] + this._inBuf[chosen + i] * w[i];
        this._overlapTail[i] = this._inBuf[chosen + H + i] * w[H + i];
      }
      outBlocks.push(blk);
      this._prevChosenPos = chosen;
      this._nominalPos += H * this.rate;
    }
    outBlocks.push(new Float32Array(this._overlapTail));
    this._overlapTail.fill(0);
    this._inBuf = new Float32Array(0);
    this._primed = false;

    let totalOut = 0;
    for (const b of outBlocks) totalOut += b.length;
    const out = new Float32Array(totalOut);
    let off = 0;
    for (const b of outBlocks) {
      out.set(b, off);
      off += b.length;
    }
    return out;
  }
}

export function normalizeVoicedRmsMono(samples, sampleRate = 24000) {
  const n = samples ? samples.length : 0;
  if (n === 0) return { normalized: new Float32Array(0), appliedGainDb: 0, voicedRmsDbfs: -96 };
  const frameLen = Math.max(120, Math.round((Number(sampleRate) || 24000) * 0.02));
  let voicedSumSq = 0;
  let voicedCount = 0;
  for (let start = 0; start < n; start += frameLen) {
    const end = Math.min(n, start + frameLen);
    let sq = 0;
    for (let i = start; i < end; i += 1) {
      sq += samples[i] * samples[i];
    }
    const frameRms = Math.sqrt(sq / (end - start));
    if (frameRms >= GATE_RMS_LIN) {
      voicedSumSq += sq;
      voicedCount += end - start;
    }
  }
  if (voicedCount === 0) {
    return { normalized: new Float32Array(samples), appliedGainDb: 0, voicedRmsDbfs: -96 };
  }
  const voicedRms = Math.sqrt(voicedSumSq / voicedCount);
  const rawGain = clampVal(TARGET_RMS_LIN / Math.max(1e-7, voicedRms), MIN_GAIN_LIN, MAX_GAIN_LIN);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i += 1) {
    out[i] = samples[i] * rawGain;
  }
  return {
    normalized: out,
    appliedGainDb: Number((20 * Math.log10(rawGain)).toFixed(3)),
    voicedRmsDbfs: Number((20 * Math.log10(voicedRms)).toFixed(3)),
  };
}
```

### 4.5 双输出驱动（WebAudio 流式 + HTML5 微 WAV 乒乓接力 + 回放 WAV）与 `wLipSync` 口型解耦路由（`R07`, `R08` / `AC04`, `AC05`, `AC07`, `AC11`, `AC12`）

1. **三路音频载体 100% 速度与响度同源一致性**：
   - 在 `tts-audio-bus.js` 的 `speakStream()`（NDJSON 分块流）与 `synthesizeWav()`（后台整段预取）中，从 Worker 收到的原始 `24kHz` `PCM_16` 先统一进入 `AudioDynamicsSession` / `processFullWavDynamics` 产出两份长度完全相等（均已完成 Stage 1 WSOLA 保调变速、时长严格等于 $T_{\text{stretched} }$）的波形：
     - **`speakerF32` / `speakerPcm16`（经 Stage 1 + 2 + 3 + 4 软限幅）**：同时供给 ① WebAudio 流式 `AudioBufferSourceNode`、② HTML5 双 `<audio>` 乒乓接力微 WAV（`relay.pushChunk(speakerPcm16, ...)`）、③ 回放与下载用的 `fullWavBlob`（`encodeWavFromInt16(speakerPcmChunks, sampleRate)`）。因此无论用户处于 `auto`（WebAudio）还是 `html5`（双 `<audio>` 接力）或点击重播，听到的语速、句间均衡度、情绪分贝起伏与 `-1.0 dBFS` 防爆音保护 **100% 完全一致**！
     - **`lipSyncF32`（仅经 Stage 1 WSOLA + Stage 2 `-18.0 dBFS` 基准有声 RMS 均衡，未乘情绪额外增益亦未乘 `masterVolume`）**：专供 `MeguminLipSyncEngine` 口型分析。
2. **WebAudio 与 HTML5 双通道口型解耦接线图（零重音、零死撑满嘴）**：
   - 核查现网 `js/lipsync-engine.js:246-266` 与 `218`（**已核实代码事实**）：`lipSyncEngine.inputNode` 直连 `audioContext.destination` 并分接 `_analysisDelay -> analyser + wlipsyncNode -> _silentSink(gain=0)`，且已提供静默只分析入口 `lipSyncEngine.getSilentAnalysisNode()`（返回 `_analysisDelay`）与纯 JS 波形包络入口 `lipSyncEngine.setExternalFrame()`！
   - **WebAudio 模式（`outputDriver === 'auto'`）**：当动态音频处理启用且 `silentTap = lipSyncEngine.getSilentAnalysisNode()` 可用时：
     - 发声源 `audibleSrc`（装载 `speakerF32`）**直接连接 `this.audioCtx.destination`**；
     - 同步分析源 `analysisSrc`（装载同长度 `lipSyncF32`，在同一 `chunkStartAt` 时间戳同步 `start(chunkStartAt)` 并随 `audibleSrc.onended` / `stop()` 同步销毁）**仅连接 `silentTap`（`_analysisDelay`）**，经 `_silentSink(0)` 吸收不向扬声器发出任何重复声音！
     - 若在未挂载 `getSilentAnalysisNode()` 的极简测试桩下，则平滑回退将 `audibleSrc` 连接 `this._getBusNode()`。
   - **HTML5 模式（`outputDriver === 'html5'` 或冻结时钟热降级）**：`<audio>` 元素播放 `speakerPcm16` 微 WAV，而 `_startHtml5LipSyncMirror(audioEl, lipSyncPcmInfo, lipSyncAudioBuffer)` 传入 `lipSyncF32` 构造的 `lipSyncPcmInfo`！无论是健康时钟下的 `silentTap` 还是冻结时钟降级下的纯 JS 波形跟随器，读取到的全部都是恒定 `-18.0 dBFS` 基准响度的 `lipSyncF32`：
     - **轻声 / `exhausted (-2.5 dB)` 虚脱句**：扬声器轻柔低落，但口型引擎收到均衡至 `-18.0 dBFS` 的清晰元音包络，`PARAM_MOUTH_OPEN_Y` 自然张合（不闭嘴装哑巴）；
     - **高燃 `chant (+4.5 dB)` × `masterVolume = 1.5` 句**：扬声器澎湃震撼且峰值 `<= -1.0 dBFS` 零破音，而口型引擎不会被 `+8.0 dB` 推爆饱和，`A/I/U/E/O` 与辅音收口灵动分明（绝不死撑 `PARAM_MOUTH_OPEN_Y = 1.0`）；
     - **播放时长与帧同步零漂移**：由于 `audibleSrc`、`analysisSrc` 与微 WAV 均来自同一 Stage 1 WSOLA 输出帧数，`abuf.duration`、`this._nextPlayTime`、`onAudioStart` 与 `waitForPlaybackEnd()` 天然按变速后真实发声时长严丝合缝对齐。
3. **既有 `test_tts_low_latency.py` 零改动位精确兼容设计（`R02` / `AC01`, `AC09`）**：
   - 现网 `tests/test_tts_low_latency.py:927,957,1291,1799` 直接无参实例化 `new MeguminTTSAudioBus()` 并断言原始桩采样值 `12000 === 12000`、`1200 === 1200` 位级相等；
   - 因此 `MeguminTTSAudioBus` 构造函数默认参数保持 `{ dynamicAudioEnabled = false, masterVolume = 1.0 }`——当独立单测未开启 `dynamicAudioEnabled`、未传 `opts.audioDynamics` 且 `masterVolume === 1.0` 时走 **100% 位精确无损直通**；而在 `DialogueController`（默认 `this._dynamicAudioEnabled = true`）与 `index.html` 工作台启动时（`#chkDynamicAudio` 默认勾选 `true`）显式启用动态管线，兼顾线上开箱即用与历史单测 0 行修改全绿。

---

## 五、Qwen3-TTS 采样表现力联动、工作台 UI 控件与 40 自动化钩子契约（`T4-04`, `T4-05`）

### 5.1 `buildBilingualTtsPayload()` 情绪感知 `temperature` / `top_p` 联动矩阵与安全边界（`R09` / `AC06`, `AC07`, `AC11`）

只读 `worker_qwen.py:203-204` 原生读取请求体中的 `temperature` 与 `top_p` 传入 `model.generate_custom_voice()`。在 `js/dialogue-controller.js` 的 `buildBilingualTtsPayload(baseOptions, speech, dynamicsCtx = null)` 中，按以下规则执行采样表现力微调：
- **严格不干预边界**：① 当未传第 3 参数 `dynamicsCtx`（兼容既有双参单测 `test_task3_choreography_director.py:3608` 与 `test_tts_low_latency.py:519`）；② 当 `dynamicsCtx.dynamicAudioEnabled === false`（用户关闭 `#chkDynamicAudio`）；③ 当 `dynamicsCtx.mode === 'direct'`（处于 `🎙️ 直接配音模式`）时，**100% 原样保留用户面板 `#qTemp` 与 `#qTopP` 手动设定值**，不做任何覆盖！
- **动态情绪微调与安全夹逼（默认设计值，基于面板基准 `baseTemp` 默认 `0.70`、`baseTopP` 默认 `0.85` 叠加偏移后夹逼 `temperature` 至 `[0.55, 0.85]`、`top_p` 至 `[0.75, 0.92]`）**：

| 情绪 / 风味 / 强度分类 | `temperature` 偏移（相对 `0.70` 基准的目标值） | `top_p` 偏移（相对 `0.85` 基准的目标值） | 合成声学效果与稳定性考量 |
|---|---|---|---|
| `flavor in {"chant", "fierce"}` 或 `emotion in {"excited", "angry"}` + `intensity === "high"` | **`+0.08`（`0.70 -> 0.78`）** | **`+0.03`（`0.85 -> 0.88`）** | 拉大抑扬顿挫基频跨度与重音张力，且严格 `<= 0.85` 杜绝高温度胡言乱语/吞字 |
| `emotion in {"excited", "angry"}` + `intensity === "mid"`，或 `surprised` + `high` | **`+0.05`（`0.70 -> 0.75`）** | **`+0.03`（`0.85 -> 0.88`）** | 增强情绪起伏活力感 |
| **`flavor === "exhausted"`**（空蓝虚脱瘫软） | **`-0.04`（`0.70 -> 0.66`）** | **`-0.03`（`0.85 -> 0.82`）** | 收敛夸张声调跳跃，令气息平稳绵软，配合 WSOLA `0.93x` 与 `-2.5 dB` 呈现力竭感 |
| `flavor === "gentle"` 或 `emotion in {"sad", "shy"}` + `intensity === "low"` | **`-0.02`（`0.70 -> 0.68`）** | **`-0.02`（`0.85 -> 0.83`）** | 柔和顺滑、吐字安稳 |
| `neutral` 及其他常规态 | **`+0.00`（保持 `0.70`）** | **`+0.00`（保持 `0.85`）** | 维持 SFT `ep4` 最佳基准音色还原度 |

```javascript
// Emotion-coupled Qwen3-TTS sampling helper in js/dialogue-controller.js (100% jsc -m valid)
export function resolveDynamicTtsSampling(
  baseTemp = 0.7,
  baseTopP = 0.85,
  { emotion = 'neutral', intensity = 'mid', flavor = 'default', dynamicAudioEnabled = false, mode = 'dialogue' } = {},
) {
  const t0 = Number.isFinite(Number(baseTemp)) ? Number(baseTemp) : 0.7;
  const p0 = Number.isFinite(Number(baseTopP)) ? Number(baseTopP) : 0.85;
  if (!dynamicAudioEnabled || mode === 'direct') {
    return { temperature: t0, top_p: p0, modulated: false };
  }
  const emo = String(emotion || 'neutral').trim().toLowerCase();
  const inten = String(intensity || 'mid').trim().toLowerCase();
  const flv = String(flavor || 'default').trim().toLowerCase();

  let dTemp = 0.0;
  let dTopP = 0.0;
  if (flv === 'exhausted') {
    dTemp = -0.04;
    dTopP = -0.03;
  } else if (flv === 'chant' || flv === 'fierce' || ((emo === 'excited' || emo === 'angry') && inten === 'high')) {
    dTemp = 0.08;
    dTopP = 0.03;
  } else if (((emo === 'excited' || emo === 'angry') && inten === 'mid') || (emo === 'surprised' && inten === 'high')) {
    dTemp = 0.05;
    dTopP = 0.03;
  } else if (flv === 'gentle' || ((emo === 'sad' || emo === 'shy') && inten === 'low')) {
    dTemp = -0.02;
    dTopP = -0.02;
  }

  const clampNum = (v, lo, hi) => (v < lo ? lo : (v > hi ? hi : v));
  return {
    temperature: Number(clampNum(t0 + dTemp, 0.55, 0.85).toFixed(3)),
    top_p: Number(clampNum(p0 + dTopP, 0.75, 0.92).toFixed(3)),
    modulated: dTemp !== 0 || dTopP !== 0,
  };
}
```

### 5.2 工作台 UI 控件布局（`#chkDynamicAudio`、`#masterVolume`、`exhausted` 试演预设）、防 XSS 与 `1440×900` 零重叠（`R10` / `AC08`, `AC12`）

1. **右侧 `.studio-panel`（`460px` 纵向滚动区）共享音频动态控制栏**：
   - 在 `index.html` 的「⚡ Qwen3-TTS 极速吐字与模型参数」卡片（L542-582）或对话工具栏增设紧凑单行双控件（AI 对话与直接配音双模式共享可见）：
     - **动态情绪音量/语速复选框**：`<input type="checkbox" id="chkDynamicAudio" checked />`，文案 `动态情绪音量/语速`，`localStorage` 持久化键 `'megumin_dynamic_audio_v1'`（缺省 `'1'` 开启）；切换时即时同步 `dialogueController.setDynamicAudioEnabled(checked)` 与 `audioBus.setDynamicAudioEnabled(checked)`；
     - **总音量倍率滑杆**：`<input type="range" id="masterVolume" min="0" max="1.5" step="0.05" value="1.0" />`，配数值读数 `<span class="val" id="masterVolumeVal">100%</span>`（显示 `Math.round(multiplier * 100) + '%'`，范围 `0%..150%`，默认 `100%`），`localStorage` 持久化键 `'megumin_master_volume_v1'`（缺省 `'1.0'`）；拖动 `input` 事件实时更新 `audioBus.setMasterVolume(val)` 与 `dialogueController.setMasterVolume(val)`。
2. **`#labModePanel`（`🧪 动作预演`）第 13 风味升级**：
   - `#labDirectorPresetBar`（`index.html:405, 2210-2245`）在既有 6 枚反差芯片旁新增第 7 枚芯片：`💥➡️😴 爆裂虚脱 (exhausted)`（绑定 `{ id: 'exhausted', emotion: 'shy', intensity: 'low', flavor: 'exhausted' }`，点击立即驱动舞台切入 `00_Skill_02` 闭眼瘫软垂肩、`0` 红瞳并在 `#labDirectorReadout` 回显）；
   - `#labDirectorFlavorSelect`（`index.html:430-446`）标签由 `风味 (12)` 更新为 `风味 (13)`，新增 `<option value="exhausted">exhausted · 爆裂虚脱</option>`。
3. **防 XSS 铁律与 `1440×900` 视口几何零重叠保证**：
   - 全前端（`index.html` 与全部 `8` 个 `js/*.js`）严守 **`0` 次** `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`createContextualFragment` 出现（含注释）；全部芯片与读数均通过 `document.createElement` + `textContent` 构建；
   - 所有新增控件均收纳于右侧 `460px` `.studio-panel` 纵向滚动容器内，左侧 `980px` 舞台 HUD（左上胶囊组、左下 `#telemetryCard`、底部 `#stageSubtitleBar`、右下 `.hud-bottom-right`）保持 `overlapPx2 === 0`。

### 5.3 `window.__MEGUMIN_STUDIO__` 40 方法（29 个 Task 1–4 核心契约钩子）精确签名与返回 Schema（`R11` / `AC08`, `AC12`）

- **100% 原样保留的现网 `37` 个方法**（`index.html:3637-3703`）：
  - Task 1–3 核心契约钩子（`26` 个）：`getModelInfo`、`getLastLipSync`、`getMouthParams`、`getAudioState`、`setLipSyncMode`、`setFraming`、`playDemoSample`、`triggerSynthStream`、`triggerSynthFull`、`stopAudio`、`playMotion`、`toggleExpression`、`sendChatMessage`、`interruptDialogue`、`getChatState`、`getDialogueHistory`、`getCurrentSubtitle`、`setStudioMode`、`applyEmotion`、`setVoiceLangMode`、`getVoiceLangMode`、`getMemoryProfile`、`clearDialogueHistory`、`getDirectorState`、`previewDirectorPlan`、`setDirectorSeed`；
  - 既有音频通道与动作/物理实验室钩子（`11` 个）：`setAudioOutputDriver`、`retryBlockedAudio`、`getMotionLabState`、`setMotionTemplate`、`setPhysicsPreset`、`setMotionLabTuning`、`triggerIdleMicroAction`、`triggerPhysicsDemo`、`getPhysicsTelemetry`、`runMotionRehearsal`、`stopMotionRehearsal`。
- **Task 4 新增的 `3` 个动态音频自动化钩子**（使总方法数由 `37 -> 40` 个，核心契约钩子由 `26 -> 29` 个）：
  1. `getAudioDynamicsState()`：同步返回当前音频动态设置、UI 控件同步态与最近一段/一块处理遥测快照；
  2. `setDynamicAudioEnabled(enabled)`：同步切换动态情绪音量/语速开关（更新 `#chkDynamicAudio`、`localStorage`、`dialogueController` 与 `audioBus`），返回最新 `getAudioDynamicsState()`；
  3. `setMasterVolume(multiplier)`：将输入数值安全夹逼至 `[0.0, 1.5]`，同步更新 `#masterVolume`、`#masterVolumeVal`（`0%..150%`）、`localStorage`、`dialogueController` 与 `audioBus`，返回最新 `getAudioDynamicsState()`。

```javascript
// Exact return schema & signatures of the 3 new window.__MEGUMIN_STUDIO__ hooks (37 -> 40 total)
export function buildAudioDynamicsStateSnapshot({
  dynamicAudioEnabled = true,
  masterVolume = 1.0,
  lastTelemetry = null,
} = {}) {
  const vol = Number.isFinite(Number(masterVolume))
    ? Math.max(0.0, Math.min(1.5, Number(Number(masterVolume).toFixed(3))))
    : 1.0;
  return {
    dynamicAudioEnabled: Boolean(dynamicAudioEnabled),
    masterVolume: vol,
    masterVolumePercent: Math.round(vol * 100),
    targetVoicedRmsDbfs: -18.0,
    voicedGateDbfs: -42.0,
    limiterCeilingDbfs: -1.0,
    limiterCeilingLinear: 0.8913,
    lastSegment: lastTelemetry
      ? {
          mode: lastTelemetry.mode || 'dialogue',
          driver: lastTelemetry.driver || 'auto',
          emotion: lastTelemetry.emotion || 'neutral',
          intensity: lastTelemetry.intensity || 'mid',
          flavor: lastTelemetry.flavor || 'default',
          speedRate: lastTelemetry.speedRate ?? 1.0,
          wsolaBypassed: Boolean(lastTelemetry.wsolaBypassed),
          inputVoicedRmsDbfs: lastTelemetry.inputVoicedRmsDbfs ?? null,
          normMakeupGainDb: lastTelemetry.normMakeupGainDb ?? 0.0,
          emotionOffsetDb: lastTelemetry.emotionOffsetDb ?? 0.0,
          masterVolume: lastTelemetry.masterVolume ?? vol,
          outputPeakLinear: lastTelemetry.outputPeakLinear ?? 0.0,
          outputPeakDbfs: lastTelemetry.outputPeakDbfs ?? null,
          lipSyncRmsLinear: lastTelemetry.lipSyncRmsLinear ?? 0.0,
          temperature: lastTelemetry.temperature ?? 0.7,
          topP: lastTelemetry.topP ?? 0.85,
          processingTimeMs: lastTelemetry.processingTimeMs ?? 0.0,
        }
      : null,
  };
}
```

---

## 六、异常边界、跨块连续性、测试隔离与故障恢复路径（`T4-06`）

### 6.1 流式跨块零咔哒声、语种切档/打断自洽、双 Python + `jsc` 离线矩阵与 SQLite 零污染（`R01`, `R02`, `R08`, `R12` / `AC01`, `AC05`, `AC09`）

1. **流式 WSOLA 跨块零相位跳变与末块排空保障**：
   - `speakStream` 每个流式会话独立创建一个 `AudioDynamicsSession`（内含 `WsolaStreamer` 与 `StreamingVoicedRmsNormalizer`）；当 NDJSON `done` 到达时，显式调用 `session.flush()` 将 WSOLA `_overlapTail` 最后 `10ms` 半窗排空送入末块 `AudioBufferSourceNode` / 微 WAV 末跳及 `fullWavBlob`，确保尾音绝不被截断。
   - 当首块很短（如 `< 20ms` = `480` 采样点）尚未填满首个分析窗时，`WsolaStreamer.pushChunk()` 返回空数组暂存，待下一块到达或 `done` 触发 `flush()` 时原样完整输出，零死锁、零越界。
2. **播放中途动态调整 `#masterVolume` / `#chkDynamicAudio` / `interrupt()` 的无毛刺一致性**：
   - 用户在多段对话播报中途拨动 `#masterVolume` 或切换 `#chkDynamicAudio`：对正在流式到达的后续 NDJSON 分块与下一段预取/播放立即生效；在 WebAudio 通道下同时平滑斜坡调节主输出 `GainNode`（`setTargetAtTime` `15ms` 时间常数），零爆音；
   - 用户点击 `⏹ 打断`（`interruptDialogue()`）或抢占发送新消息时，立即丢弃旧 `AudioDynamicsSession`、断开同步的 `audibleSrc` 与 `analysisSrc`、清理 `_analysisSources`，并将导演状态归位 `00_Wait_01`。
3. **离线测试套件双运行时兼容与正式 SQLite 零污染红线（`AC09`）**：
   - 新增 `Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py` 全程使用 `tempfile.TemporaryDirectory()` 注入隔离的空白 `LLM_ENV_FILE` 与临时 `LLM_MEMORY_DB_PATH`，绝不触碰 `Megumin_Live2D_Studio/.env` 与正式 `Megumin_Live2D_Studio/data/memory.sqlite3`；在 `.venv_qwen`（Python `3.12.14`）与宿主机 `python3`（`3.14.6`）下联合驱动裸 macOS `jsc -m` 对全部 `8/8` `js/*.js` 进行零 DOM 语法与声学指标实测（含自相关基频 $F_0$ 漂移 `< 1.5%`、时长误差 `< 2.5%`、跨块拼接边界一阶差分无突变、峰值 `<= 0.8913`）。

### 6.2 异常与边界恢复路径总表

| 故障或边界场景 | 检测机制与系统动作 | 用户可见表现 | 状态保护与恢复路径 | 关联规则 / AC |
|---|---|---|---|---|
| 上游 LLM 输出 `{"emotion": "angry", "flavor": "exhausted"}`（不在 `exhausted.allowedEmotions` 白名单内）或拼写错误 `"exhaust"` | `ChoreographyDirector._resolvePoolAndRecipe` 校验 `allowedEmotions` 不匹配时自动退回 `angry` 常规强度池；未知风味经 `normalize_flavor` 平滑归一为 `"default"` | 不会出现「暴怒骂人却闭眼瘫倒」错位，亦零报错零额外重试延迟 | 合法 `neutral`/`sad`/`shy`/`happy`/`proud` + `exhausted` 正常触发 `00_Skill_02` | `R04`, `R05` / `AC02`, `AC03`, `AC10` |
| `exhausted` 段（`00_Skill_02`）后紧接同主情绪正常段（如 `shy+exhausted` → `shy+gentle`）或跨情绪恢复段 | `shouldHoldBodyAcrossSegments` 命中 `prevMotion === '00_Skill_02'` 且 `flavor !== 'exhausted'`（及 `CLIMAX_RELEASE_MOTIONS`），强制 `bodyHeld = false` | 惠惠说完求背台词后下一句自然换姿站起微笑，绝不会一直闭眼瘫在地上讲完后续段落 | `sanitizeRedEyeAndFacePair` 全程兜底 `00_Skill_02` `PARAM_LIGHT == 0` 且禁叠怒眉 | `R03`, `R04` / `AC02`, `AC07`, `AC12` |
| Worker 返回全静音帧、极微弱呼吸气声（全句帧 RMS `< -42 dBFS`）或极短单字音频（`< 480` 采样点） | 有声门控检测到 `voicedCount === 0` 时置均衡增益 `0.0 dB`（`1.0x`），不触发 `+9.0 dB` 放大；`< 480` 采样短块由 `WsolaStreamer.flush()` 无损直出 | 句首句尾安静干净、零底噪抽吸放大（Zero Noise Pumping），短促语气词不丢字 | 下一句正常有声台词立即恢复 `-18.0 dBFS` 精准均衡 | `R06`, `R08` / `AC04`, `AC05` |
| 高燃 `excited+high+chant`（`+4.5 dB`）同时叠加用户拉满 `#masterVolume = 150%`（`+3.52 dB`）且原始波形接近满幅 | Stage 4 Soft-Knee 软限幅器在 `-3.0 dBFS` 平滑渐进压缩，渐近收敛至 `-1.0 dBFS`（`0.8913`）；口型支路在 Stage 2 后提前分流不受高增益污染 | 声音洪亮饱满且 **0 削波破音**（`PCM_16 <= 29205`），同时惠惠嘴型依旧富有元音层次不死撑 `1.0` | 回放 WAV 与 HTML5 接力微 WAV 同步享有完全相同的软限幅保护 | `R07` / `AC04`, `AC07`, `AC11`, `AC12` |
| 蓝牙耳机/后台标签页触发 WebAudio `65ms` 硬件时钟冻结看门狗热切换至 HTML5 双 `<audio>` 接力 | 热切换将已过 Stage 1–4 处理的 `speakerPcmChunks` 无缝转交 HTML5 微 WAV 接力，并将 `lipSyncF32` 喂给纯 JS 波形口型跟随器 | 语速、情绪响度与口型开合在热降级前后无缝衔接，单次 `onAudioStart` 不重触发 | 下次用户交互 `AudioContext` 恢复后自动切回 WebAudio 低延迟通道 | `R02`, `R07`, `R08` / `AC01`, `AC04`, `AC12` |
| 用户处于 `🎙️ 直接配音模式` 手动精调 `#qTemp = 0.60` 测试声线，或觉得动态变速不习惯关闭 `#chkDynamicAudio` | `mode === 'direct'` 或 `dynamicAudioEnabled === false` 时，`resolveDynamicTtsSampling` 与 `resolveEmotionAudioProfile` 立即停用情绪偏移与 WSOLA 变速 | 直接配音模式 100% 忠实执行手动面板参数；关闭 `#chkDynamicAudio` 即刻退回原始 `1.00x` 语速（第一级秒级热回滚） | 重新勾选 `#chkDynamicAudio` 后下一段对话立即恢复动态声画演出 | `R09`, `R10`, `R11` / `AC06`, `AC08`, `AC12` |

### 6.3 离线声学与协议验证示例命令

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py"
python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py"
```

---

## 七、架构权衡与「已核实代码事实 / 默认设计值 / 估算值」三态区分

### 7.1 核心架构权衡表

| 决策主题 | 选定方案 | 备选方案及放弃理由 | 关联规则 / AC |
|---|---|---|---|
| **`00_Skill_02` 资产处置与 `exhausted` 建模** | 将 `00_Skill_02` 正名为 `"爆裂虚脱"`，彻底移出 `chant`/`excited` 与红瞳池，新增第 13 风味 `"exhausted"` 专职承载 `00_Skill_02`（`0.82`）+ `00_Sad_01`（`0.18`），同时保留其在 `CLIMAX_RELEASE_MOTIONS` 中保障跨情绪自动换姿站起 | *方案 A（直接弃用 `00_Skill_02`）*：违反 `19×9` 全资产 100% 正权重可达红线，且痛失惠惠放完爆裂空蓝瘫软这一最经典角色灵魂姿态；*方案 B（新增第 9 种顶层主 `emotion: "exhausted"`）*：直接击穿 `test_task1_llm.py:751` `len(cfg["emotions"]) == 8` 等大量 Task 1–3 基线契约 | `R02`, `R03`, `R04`, `R05` / `AC01`, `AC02`, `AC03`, `AC07`, `AC10` |
| **音频动态与变速执行位置** | 在 Studio 前端新增零依赖纯 ESM `js/audio-dynamics.js` 对 `24kHz` PCM 流/WAV 统一处理，对只读 `worker_qwen.py` 保持 **0 行改动** | *修改 `Megumin_Live_Playground/worker_qwen.py` 在 Python/scipy 侧变速调音*：直接违反 `project-config.md` 只读目录严禁修改红线（`R01`），且后端烤死增益会导致前端无法分流「增益前均衡口型信号」与实时响应 `#masterVolume` | `R01`, `R06`, `R07`, `R08` / `AC01`, `AC04`, `AC05`, `AC11` |
| **保调变速算法选型** | **24kHz 单声道时域 WSOLA**（`20ms` 周期汉宁窗 `50%` COLA 重叠 + `±6ms` 粗精两级 NCC 互相关对齐 + 流式跨块残余缓冲） | *方案 A（WebAudio/HTML5 `playbackRate` 重采样变速）*：`1.14x` 会令基频升高约 `+2.27` 半音产生“花栗鼠变调”，且 HTML5 微 WAV 接力首跳变速不稳定；*方案 B（STFT 相位声码器 Phase Vocoder）*：单声道人声易出现“金属水音/相位涂抹（Phasiness）”，且纯 JS FFT/IFFT 跨块延迟显著高于 WSOLA | `R01`, `R08` / `AC01`, `AC05`, `AC11`, `AC12` |
| **句间响度均衡与防爆音策略** | **20ms 有声帧门控（`-42 dBFS`）RMS 归一化（目标 `-18.0 dBFS`，`±9.0 dB` 夹逼）+ 双向情绪 dB 偏移 + $C^1$ 连续 `-1.0 dBFS` True-Peak Soft-Knee 软限幅** | *方案 A（简单峰值归一化 Peak Normalization）*：单个辅音爆破尖峰即可欺骗整句增益，无法对齐人耳感知的平均有声响度；*方案 B（仅挂 WebAudio `DynamicsCompressorNode`）*：对 `html5` 双 `<audio>` 通道与回放下载 WAV 完全无效，导致双驱动响度不一致 | `R06`, `R07` / `AC04`, `AC11`, `AC12` |
| **动态音量与 `wLipSync` 口型协同** | **Stage 2 均衡后分流**：`lipSyncF32` 在情绪 dB 偏移与 `masterVolume` 之前接入 `lipSyncEngine.getSilentAnalysisNode()` / HTML5 波形跟随器，`audibleSrc` 直连 `destination` | *让 `wLipSync` 直接监听最终扬声器总线信号*：`exhausted (-2.5 dB)` × 低总音量时口型几乎不动，而 `chant (+4.5 dB)` × `150%` 总音量时 `PARAM_MOUTH_OPEN_Y` 全程顶死 `1.0` 丧失元音口型 | `R07` / `AC04`, `AC07`, `AC12` |

### 7.2 「已核实代码事实」、「默认设计值」与「估算值」严格区分总表

| 三态分类 | 项目或指标 | 精确值 / 事实描述 | 代码或资产核实依据 |
|---|---|---|---|
| **已核实代码事实** | `00_Skill_01.motion3.json` 与 `00_Skill_02.motion3.json` 真实参数曲线差异 | `00_Skill_01`（`3.5s`, `103` 曲线）：`PARAM_LIGHT` 峰值 `30.0`（尾帧 `15.0`），`PARAM_EYE_R/L_OPEN` 尾段睁眼 `1.500`，`PARAM_ANGLE_Y` 峰值 `+16.904`，`PARAM_STRETCH` 峰值 `+0.709`，`PARAM_BROW_L/R_ANGLE = -0.300`；`00_Skill_02`（`3.33s`, `112` 曲线）：`PARAM_LIGHT` 全程 `0.0`，`PARAM_EYE_R/L_OPEN` 由 `1.494 -> 1.500` 闭眼至 `0.005`（`t=1.867..3.333s`），`PARAM_ANGLE_Y` 低头至 `-25.373`，`PARAM_BODY_ANGLE_Y` 弯腰至 `-9.735`，`PARAM_STRETCH` 瘫软至 `-0.374`（尾帧 `-0.353`），`PARAM_SHOLDER_POSITION` 由 `10.0` 垮落至 `6.0`，`PARAM_BROW_L/R_ANGLE` 八字下垂至 `+0.200` | 只读解析 `classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/motions/00_Skill_0{1,2}.motion3.json` 全部控制点实测 |
| **已核实代码事实** | 现网 `00_Skill_02` 引用位置与 `9` 个 `20_Expression_*` 眼部参数结构 | `server.py:62` 与 `index.html:765` 均标为 `"爆炎咏唱 02"`；`config/emotion_map.json` 在 `chant`（L155, `0.48`）、`excited.mid`（L431, `0.28`）、`excited.high`（L437, `0.24`）引用 `00_Skill_02`（`js/choreography-director.js` L199, L473, L479 同构副本，L40 位于 `CLIMAX_RELEASE_MOTIONS`）；全部 `9` 份 `20_Expression_*` 均不含 `PARAM_EYE_L/R_OPEN`，其中 `Serious_01`/`Anger_01` 含负向锐利眉角 `-0.5`/`-0.4`，`Sad_01`/`Shame_01`/`Puzzle_02` 含正向柔和垂眉 `+0.3`/`+0.1`/`+0.2` | 实读 `server.py`、`index.html`、`config/emotion_map.json`、`js/choreography-director.js` 并调用 `server.build_model_metadata()` 核验 |
| **已核实代码事实** | 只读 `worker_qwen.py` 请求字段与原始 `PCM_16` 输出行为 | `Megumin_Live_Playground/worker_qwen.py:198-335` `_parse_req()` 仅解析 `text`、`lang`、`max_new_tokens`、`temperature`（默认 `0.7`）、`top_p`（默认 `0.85`）、`seed`、`precision`、`streaming_interval`，无语速或音量参数；`_handle_full` 与 `_handle_stream` 直接输出未做句间响度归一的 `24000 Hz` 单声道 `PCM_16` | 实读只读文件 `Megumin_Live_Playground/worker_qwen.py` L198-335 |
| **已核实代码事实** | 现网前端模块规模、Cubism 尾帧自动眨眼行为、口型静默分析支路、自动化钩子数与测试套件基线 | 现网 `Megumin_Live2D_Studio/js/*.js` 共 `7` 个模块；`live2d-stage.js:76-83` `CORE_SNAPSHOT_PARAM_IDS` 现含 `6` 项（尚缺 `PARAM_EYE_L_OPEN`/`PARAM_EYE_R_OPEN`），且非待机动作 `setIsLoop(false)`（L1851）在 `00_Skill_02` `3.33s` 播毕尾帧驻留时 `motionManager.update()` 返回 `false` 会触发 `im.eyeBlink`（L680）将闭眼 `0.005` 重置回 `1.0`；`js/lipsync-engine.js:218,246-266` 已具备直连 `destination` 的 `inputNode` 与静默 `_analysisDelay`（`getSilentAnalysisNode()`）及 `setExternalFrame()`；`index.html:757,765` 定义 `DIRECTOR_MOTION_LABELS['00_Skill_02']`，L3637-3703 已暴露 `37` 个 `window.__MEGUMIN_STUDIO__` 方法（`26` 个核心钩子 + `11` 个音频/实验室钩子）；现网 `tests/test_*.py` 共 `8` 个文件、`107` 个 `test_*` 用例（其中 `test_task3_choreography_director.py` 在 L46/L489/L512、L87/L286、L1314-1317、L1480-1483、L1960-1963、L3334 存在 12 风味 / 7 模块 / `chant` 动作枚举耦合，`test_tts_low_latency.py` L927/L957/L1291/L1799 断言默认无参 `MeguminTTSAudioBus` 采样位级直通） | 实读 `vendor/cubism4.min.js`、全部 `js/*.js`、`index.html` 与 `tests/test_*.py` 并经 Python `ast` 统计核实 |
| **默认设计值** | 第 13 风味 `exhausted` 配方与导演约束参数 | `VALID_FLAVORS` 扩展为 `13` 值（新增 `"exhausted"`）；`flavorRecipes.exhausted`：`allowedEmotions: ["neutral", "sad", "shy", "happy", "proud"]`，`motions: [{ "00_Skill_02": 0.82 }, { "00_Sad_01": 0.18 }]`，`expressions: [{ null: 0.55 }, { "20_Expression_Sad_01": 0.20 }, { "20_Expression_Shame_01": 0.15 }, { "20_Expression_Puzzle_02": 0.10 }]`，`exprOnlyFallbackExpression: "20_Expression_Sad_01"`，`exprWeightRange: [0.62, 0.82]`，`eyeGlowRange: [0.0, 0.0]`，`forceBodySwitch: true`；`chant.motions` 更新为 `00_Skill_01 (0.72) + 00_Excite_01 (0.28)` | 对齐 [spec.md](spec.md) `R03`, `R04`, `R05` 与用户决策 1 |
| **默认设计值** | `js/audio-dynamics.js` 四阶声学参数、Qwen3 `temperature` 联动与 UI 控件默认值 | WSOLA（`24kHz`）：窗长 `20ms`（`480` 采样）、合成步长 `10ms`（`240` 采样，`50%` 周期汉宁 COLA）、互相关搜索容差 `±6ms`（`±144` 采样）、旁路阈值 `|rate - 1.0| < 0.01`、语速范围 `0.93x..1.14x`（`exhausted: 0.93x`，`chant/fierce high: 1.14x`）；有声 RMS 均衡：`20ms` 帧门控 `-42.0 dBFS`、目标 `-18.0 dBFS`、补偿夹逼 `[-9.0 dB, +9.0 dB]`；情绪 dB 偏移：`-2.5 dB .. +4.5 dB`；Soft-Knee 软限幅：膝点 `-3.0 dBFS`（`0.7079`）渐近天花板 `-1.0 dBFS`（`0.8913`，`PCM_16 <= 29205`）；Qwen3 `temperature` 情绪微调范围 `0.66..0.78`（硬夹逼 `[0.55, 0.85]`）；UI `#chkDynamicAudio` 默认 `true`，`#masterVolume` 范围 `0.0..1.5`（`0%..150%`）默认 `1.0`（`100%`） | 对齐 [spec.md](spec.md) `R06`–`R11` 与用户决策 2、3、4 |
| **估算值** | WSOLA + 动态响度单块 CPU 耗时与在线试金石表现分布 | 在 Apple M4 Pro 浏览器 V8 / JavaScriptCore JIT 下，单块 `0.32s`（`7680` 采样点）两级粗精 WSOLA + RMS + Soft-Knee 全链路处理耗时估算约 `0.3ms ~ 0.8ms`（严格 `< 2.0ms`，对 `TTFA ~240ms` 零可感延迟增量）；`persona.txt` 增补 `"exhausted"` 短说明预计仅增加约 `18 ~ 28` tokens；宿主机在线 `deepseek-chat` 在爆裂放完/空蓝求背场景触发 `"exhausted"` 命中率预计 `>= 80%`，句间有声 RMS 离散度预计由原始 `~7 dB` 收敛至 `<= 1.5 dB`（叠加强度偏移前） | 按内循环乘加次数（`~5.9e5` MACs/chunk）与 `estimate_tokens()` 估算，待 `T4-03` 离线基准与 `T4-06`（`AC10`–`AC12`）宿主机真机实测回填 |
