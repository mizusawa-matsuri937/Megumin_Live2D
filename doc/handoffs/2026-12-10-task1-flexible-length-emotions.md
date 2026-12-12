# 2026-12-10 · Task 1 回答篇幅扩充与单/多情绪动态编排（T1-07 / AC17）实测通过 交接

- 当前范围、阶段与完成项：
  - **`T1-07` 增量调优与全量复验已完成（`T1-00..T1-07`、`AC00..AC17` 全部通过）**：针对用户实测反馈「回答偏短且固定包含两种情绪」，在不触碰任何只读目录的前提下，完成 `doc/task1/` 四文件与 `runbook.md` 同步更新、`Megumin_Live2D_Studio/` 配置/人设/后端/前端/单测增量实施，以及宿主机真实 DeepSeek `deepseek-chat` 云端 API + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 端到端实测闭环。

- 已有改动、分支与提交：
  - 当前根目录 `/Users/aqua_night/codex_project/Megumin_Live2D` 未初始化 Git（无 `.git`），按 `doc/project-config.md` 策略在工作区落盘改动并追加 `doc/handoffs/` 交接记录（历史交接 `baseline-to-task1`、`task1-plan-finalized`、`task1-implemented`、`task1-deepseek-live-verified` 全部原封保留）。
  - 本轮 `T1-07` 代码与配置改动（全部严格限定于 `Megumin_Live2D_Studio/`）：
    - `config/llm_config.json`：`max_tokens` `1024 -> 2048`、`max_segments` `3 -> 6`、`ja_max_chars_hint` `40 -> 100`。
    - `prompts/persona.txt`：升级为含自由篇幅规则、单/多情绪去锚定指令及 `3` 组异构 JSON 示例（示例 A：3 段通篇单一情绪 `"happy"`；示例 B：5 段 5 情绪递进 `surprised -> angry -> proud -> excited -> shy`；示例 C：1 段简明 `"neutral"`）的系统提示词。
    - `llm_client.py`：同步默认值 `2048 / 6 / 100`，支持 `LLM_MAX_SEGMENTS`（及 `LLM_JA_MAX_CHARS_HINT`、`env_file` 关键字别名）动态覆盖，在 `GET /api/llm/config`（`to_public_dict()`）暴露 `max_segments` 与 `ja_max_chars_hint`，新增 `build_retry_correction_prompt(max_segments)` 动态注入 `1~{max_segments}`，并将 `generate_mock_segments()` 升级为覆盖单情绪 3 段长句、5 段 5 情绪戏剧转折、1 段简明回应与傲娇双段长句的确定性样例（`43 <= len(ja) <= 54`）。
    - `js/dialogue-controller.js` 与 `style.css`：`_buildTtsPayload()` 显式携带 `max_new_tokens: 520`（处于只读 `worker_qwen.py` `[80, 600]` 夹逼区间内，提供约 `41.6s` 单段音频余量防 `80~100` 字日语长句截断）；`#stageSubtitleBar` 增加 `max-height: 36vh; overflow-y: auto;` 极端长字幕保护（窄屏断点 `max-height: 32vh`）。
    - `tests/test_task1_llm.py`：扩充至 `18` 个纯标准库单元/回环桩测试。
  - 只读目录（`classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`Megumin_Dataset_Verified/`、`Megumin_Voice*`、`*.zip`）SHA-256 校验零改动。

- 验收与证据（`2026-12-10`，分层独立实测）：
  - **Tier 1 — 单元测试、只读完整性与重开 AC 脚本（`.venv_qwen` Python `3.12.14`）**：
    - `unittest discover`：`Ran 18 tests in 5.758s — OK`（退出码 `0`）；4 个前端 ES Modules `jsc -m` 退出码 `0`。
    - `AC01`（`AC01_STDLIB_AND_READONLY_HASH_OK files= 4`）、`AC02`（`AC02_PROVIDER_4URLS_MAX2048_TIMEOUT30_OK`，验证 `max_tokens=2048, max_segments=6, ja_max_chars_hint=100`）、`AC05`（`AC05_SEGMENTS_6MAX_AND_LONG_JA_OK total_stub_calls= 7 max_mock_ja= 54`，验证 `7 -> 6` 截断与纯括号重试）、`AC07`（`AC07_PERSONA_3EXAMPLES_AND_DYNAMIC_RELOAD_OK examples= 3 sha256= 09f9b95f66b2`）、`T1-01`、`T1-07` 与 `T1-00`/`AC00` 全部退出码 `0`。
  - **Tier 2 — 离线 `mock` 单/多情绪确定性验证（`AC17` 子场景 1）**：
    - 输出 `AC17_MOCK_SINGLE_AND_MULTI_EMOTION_OK calm= ['happy', 'happy', 'happy'] max_ja= 50 drama= ['surprised', 'angry', 'proud', 'excited', 'shy'] drama_max_ja= 54`（退出码 `0`）。
  - **Tier 3 — 宿主机真实 DeepSeek `deepseek-chat` 云端 API + Apple MLX `8bit` + Chrome `1440×900` 全链路 E2E（`AC17` 子场景 2 & 3）**：
    - **通篇单一情绪长句实测**（清空旧 `MemoryStore` 后直连 `deepseek-chat`）：`AC17` 脚本实测返回 `5` 段全程 `['happy', 'happy', 'happy', 'happy', 'happy']`（唯一情绪数 `== 1`，`ja_lens=[53, 60, 71, 70, 62]`）；独立温柔陪伴实测（`4434ms`、`fallback=false, retried=false`）同样返回 `5` 段全程 `'happy'` 的丰满自然日语长句（`ja_lens=[81, 64, 81, 84, 79]`，零舞台动作括号）。
    - **多段多层次情绪转折实测**：`AC17` 脚本实测返回 `5` 段 `['surprised', 'angry', 'proud', 'excited', 'shy']`（`5` 种不同情绪，`ja_lens=[49, 48, 59, 39, 54]`）；独立爆裂魔法反驳实测（`3475ms`、`fallback=false, retried=false`）返回 `4` 段 `['angry', 'proud', 'excited', 'shy']`（`ja_lens=[66, 83, 70, 68]`）。
    - **真实 Chrome `1440×900` 线上 UI 实测**：`AC17` 浏览器脚本返回 `{"ok": true, "ttsSegments": 4, "maxNewTokens": 520, "maxSubHeight": 128, "overlapArea": 0}`；真实点击 `#btnChatSend` 触发 `5` 段回复（`4050ms`，`surprised -> angry -> proud -> neutral -> shy`，`ja_lens=[36, 76, 82, 69, 71]`），`5/5` 次 Qwen3-TTS `8bit` 请求全部携带 `lang="ja"` 与 `max_new_tokens=520`，`wLipSync` WASM AudioWorklet 峰值 `peak_mouth_open_y=0.9842`，多行折行字幕最高 `151px` 且全程 `561` 帧采样与 `#telemetryCard` / `.hud-bottom-right` 保持 **`0 px²` 重叠**，播毕归位 `00_Wait_01` / `openY=0`；全程 `console_errors=0, exceptions=0, log_errors=0, non_200=0, failed_requests=0`（截图存档：`/Users/aqua_night/.gemini/antigravity/brain/885c087d-2c61-4838-a226-b0f9304c522c/shot_wave3_live_dialogue.png`），`144` 行服务端日志扫描 `0` 密钥泄露。

- 已作决定（四位一体去锚定与长句护航方案）：
  1. **破解 Few-Shot 单例与历史窗口双重锚定**：将 `persona.txt` 由单一「2 短段 + 2 情绪」示例升级为 3 组结构异构示例（3 段单一情绪 / 5 段 5 情绪递进 / 1 段简明），并在人设热更新后通过 `DELETE /api/chat/history` 清除 `MemoryStore` 内残留的旧双段回复，使 `deepseek-chat` 能随语境自由输出通篇单一情绪或 4~6 段丰富情绪变化。
  2. **放宽段数与 Token 上限但不对合法台词做字数硬拒**：`max_segments=6`、`ja_max_chars_hint=100`、`max_tokens=2048` 消除截断与零碎切句，同时 `parse_and_validate_segments()` 保持不因单段超 `100` 字误触发重试降级。
  3. **零改动只读 Worker 的前端 TTS 音频余量扩展**：在 `DialogueController._buildTtsPayload()` 显式传 `max_new_tokens: 520`（利用 `worker_qwen.py` 原生 `[80, 600]` 范围，将单段合成上限从默认 `28.8s` 提升至 `41.6s`），既保护 `80~100` 字日语长句不丢尾音，又保持只读 `worker_qwen.py` 分毫不改。
  4. **同情绪动作连贯保持与多行字幕向上生长防碰撞**：复用 `MeguminLive2DStage.applyEmotion()` 的 `this.playingMotion?.name !== targetMotion` 幂等判定，通篇单一情绪的 3~5 段长回复连贯维持循环动作不从第 0 帧抽动重置；`#stageSubtitleBar` 底部锚定向上折行并加 `max-height: 36vh; overflow-y: auto;` 兜底。

- 环境与运行入口：
  - 当前宿主机在线状态（已刷新就绪并清空测试历史）：
    - Studio Web 网关：`http://127.0.0.1:8790/`（`PID 3010`，正式在线 `openai_compatible` / `deepseek-chat` 模式，`max_segments=6, max_tokens=2048, api_key_configured=true`，当前 `turn_count=0`）
    - Qwen3 MLX Worker：`http://127.0.0.1:18761`（`PID 74371`，Apple MLX `8bit`，`loaded=true`，`rss_mb=2997.2 MB`）
  - 重启或排障命令见 [README.md](../../README.md) 与 [doc/task1/runbook.md](../task1/runbook.md)

- 遗留问题与下一步：
  - Task 1（`T1-00..T1-07`、`AC00..AC17`）已无遗留缺陷；用户可直接刷新或打开 `http://127.0.0.1:8790/` 体验更长篇幅、通篇单一情绪或多段丰富情绪转折的实时惠惠语音对话（若浏览器仍保留旧前端缓存页面，普通刷新一次页面即可加载新版 `dialogue-controller.js` 与 `style.css`）。
  - 后续若规划独立新特性（如持久化长期记忆 SQLite/Mem0/RAG 或麦克风语音输入 ASR/VAD），按项目工作流规范新建 `doc/task2/` 四文件方案推进。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[doc/handoffs/README.md](README.md)
  - Task 1 全套文档：[doc/task1/spec.md](../task1/spec.md)、[doc/task1/design.md](../task1/design.md)、[doc/task1/tasks.md](../task1/tasks.md)、[doc/task1/checklist.md](../task1/checklist.md)、[doc/task1/runbook.md](../task1/runbook.md)
  - 核心实现文件：[llm_config.json](../../Megumin_Live2D_Studio/config/llm_config.json)、[persona.txt](../../Megumin_Live2D_Studio/prompts/persona.txt)、[llm_client.py](../../Megumin_Live2D_Studio/llm_client.py)、[server.py](../../Megumin_Live2D_Studio/server.py)、[dialogue-controller.js](../../Megumin_Live2D_Studio/js/dialogue-controller.js)、[style.css](../../Megumin_Live2D_Studio/style.css)、[test_task1_llm.py](../../Megumin_Live2D_Studio/tests/test_task1_llm.py)
