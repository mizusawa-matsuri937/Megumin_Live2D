# 2026-12-10 · Task 1 结构化对话方案终审定稿（AC00 通过） 交接

- 当前范围、阶段与完成项：
  - **Task 1 方案编制与终审阶段（`T1-00` / `AC00` 已完成并勾选通过）**：已完成 `doc/task1/{spec,design,tasks,checklist,runbook}.md` 及项目底座（`README.md`、`doc/project-config.md`、`doc/handoffs/`）共 10 份文档的编制与 3 轮多智能体对抗审查闭环（11 智能体协同编制 + `verifier`、`rev-codebase`、`rev-concurrency`、`rev-llm-edge`、`rev-verifiability` 五视角专审，第 3 轮全员 `0 [BLOCKER] / 0 [MAJOR] / 0 [MINOR]` 通过）。
  - **实施阶段状态（严格未提前执行）**：`T1-01..T1-06` 与业务验收项 `AC01..AC16` 全部保持未勾选（`- [ ]`、`计划，未执行`），未写入任何 Task 1 业务代码。

- 已有改动、分支与提交：
  - 当前根目录 `/Users/aqua_night/codex_project/Megumin_Live2D` 未初始化 Git（无 `.git`），按 `doc/project-config.md` 策略在工作区直接落盘方案与追加式 `doc/handoffs/` 记录。
  - 本阶段更新范围仅限 `README.md` 与 `doc/`（保留上一份基线交接 [2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md) 原封不动）；`Megumin_Live2D_Studio/` 保持基线实测通过状态，只读目录 `classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`Megumin_Dataset_Verified/`、`Megumin_Voice*` 及 `*.zip` 零改动。

- 验收与证据：
  - **计划门禁实测（`2026-12-10`，`macOS arm64 + zsh`）**：
    - `doc/task1/tasks.md` `T1-00` 与 `doc/task1/checklist.md` `AC00` 校验脚本现网实跑退出码 `0`：验证 `spec.md` 固定 5 个二级标题顺序（`目标`、`范围`、`规则`、`AC测试`、`假设`）、`R01..R15` 全量映射 `AC01..AC16`、`T1-01..T1-05` 实施阶段并集 100% 覆盖 `R01..R15` 与 `AC01..AC16`、`checklist.md` 与 `spec.md` 的 `AC00..AC16` 严格 1:1 同序对应、全部文档零模板占位符且相对链接 100% 有效、业务阶段与业务 AC 零提前勾选。
    - 可复现性与语法核验：全套文档 `bash` 代码块及表格内联命令全部通过 `zsh -o BANG_HIST -o NOMATCH -n`（退出码 `0`，均含显式 `cd /Users/aqua_night/codex_project/Megumin_Live2D` 与回环 `--noproxy 127.0.0.1`），全部内嵌与子进程 Python 脚本通过 `ast.parse`，全部 `javascript` 验收脚本通过 macOS `jsc` 语法解析，全部 JSON 示例合法且静态密钥正则扫描 `0` 命中。

- 已作决定（编码前经 3 轮对抗审查锁定的关键设计防线）：
  1. **出站主机名代理分流与三分支 `base_url` 归一化（`R02`、`R03`）**：严格校验 `http`/`https` scheme 与非空 `netloc`；目标主机名为回环（`127.0.0.1`、`localhost`、`::1`，覆盖 `:18761` TTS Worker、本地测试桩与本地 Ollama）统一走 `ProxyHandler({})` 直连绕过系统代理，外部域名（如 `api.deepseek.com`）走默认 `urllib.request.urlopen` + `ssl.create_default_context()` 继承系统代理；`base_url` 按 `urlsplit.path` 三分支确定性拼接（已含 `/chat/completions` 原样保留、空路径补 `/v1/chat/completions`、含 `/v1` 或 `/v1beta/openai` 等非空版本路径补 `/chat/completions`）。
  2. **按请求动态配置、`LLM_ENV_FILE` 隔离与 401/异常脱敏（`R03`、`R07`、`AC13`）**：每请求动态重读 `llm_config.json`、`LLM_ENV_FILE`（默认 `Megumin_Live2D_Studio/.env`，严禁回写污染 `os.environ`）与 `prompts/persona.txt`（免重启即时生效，自定义人设漏写 `"json"` 时内存自动追加 JSON 尾注）；测试统一通过子进程 + `LLM_ENV_FILE` 临时文件隔离而绝不触碰或删除工作区真实 `.env`；错误 `detail` 与日志统一对 `Bearer` / 密钥前缀做 `[REDACTED]` 正则脱敏。
  3. **仅限 HTTP 200 内容校验失败的 1 次重试与 DOM `textContent` 防 XSS（`R04`、`R05`、`R12`）**：仅在 HTTP `200` 外层合法 JSON 下 `choices` 为空或 `segments` 结构/括号清洗后校验失败时重试 `1` 次（超时、网络异常、HTTP `4xx`/`5xx` 零重试以防双倍超时阻塞，空响应重试时填充 `"<empty response>"` 防上游 `400`）；前端 `#stageSubtitleBar`、聊天气泡与错误提示一律使用 `createElement` + `textContent` 渲染并补齐 `escapeHtml` 引号转义，彻底阻断 `fallback` 原始文本 XSS。
  4. **Web Audio 手势同步锁定、`AutoplayBlockedError` 防死锁与预取异常收口（`R08`、`R09`、`R13`）**：`DialogueController.sendMessage()` 在 `await fetch('/api/chat')` 之前的同步手势栈内立即触发 `audioBus.ensureAudioReady()`（内部对 `audioCtx.resume()` 设 `800ms` 有界超时；若仍非 `'running'` 则禁止音源入队并快抛 `AutoplayBlockedError` 自动转入 `1.8s` 纯字幕推进，消除冻结时钟下 `waitForPlaybackEnd` 二次永久挂起）；后台 `prefetchPromise` 创建瞬间通过 `settle()` 收口异常，杜绝快速 `500` 触发 `unhandledrejection`；`audioBus.stop()` 主动唤醒 `_playbackWaiters` 并与双模式切换互斥打断。
  5. **AudioWorklet 停止尾音门闩、Python 3.12 流式缓冲排空与舞台无重叠布局（`R14`、`R15`）**：`MeguminLipSyncEngine.reset()` 新增 `_mutedUntilSpeaking = true` 门闩（下次 `isSpeaking === true` 解除），防止 `stop()` 后 `wlipsyncNode.volume` 异步平滑残余在 `130ms` 重新顶开嘴巴；`server.py` 流式代理结合 `if not resp.fp.peek(1):` 排空 `io.BufferedReader` 用户态缓冲，并在 `_is_client_disconnected()` 中加 `hasattr(conn, "fileno")` 与 `select` 可读保护（兼容真实套接字与进程内 `io.BytesIO` 测试桩），在 `chat_lock` 内写出成功后再 `append_turn`；`#stageSubtitleBar` 采用 `left: 436px; right: 24px; bottom: 48px;` 避开左下 `#telemetryCard`（`max-width: 410px`）与右下 `.hud-bottom-right`。

- 环境与运行入口：
  - 工作目录：`/Users/aqua_night/codex_project/Megumin_Live2D`（macOS `arm64`，`zsh`）
  - 启动脚本：`./Megumin_Live2D_Studio/start.sh`（Studio `:8790`，Qwen3 MLX Worker `:18761`；离线 Mock 模式：`LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh`）
  - 详细运行、只读复核、浏览器 Autoplay 自动化前置与故障恢复见 [doc/task1/runbook.md](../task1/runbook.md)

- 遗留问题与下一步：
  1. 直接复制根目录 [README.md](../../README.md) 底部的「新对话启动指令」开启实施会话。
  2. 先核对工作区实际文件与 `T1-00`/`AC00` 状态，随后严格按 [doc/task1/tasks.md](../task1/tasks.md) 顺序逐阶段编码并实测验证 `T1-01` → `T1-02` → `T1-03` → `T1-04` → `T1-05` → `T1-06`。
  3. 宿主机完成 Mock 模式全量 `AC01..AC16` 确定性实测（如用户已在环境变量或 `Megumin_Live2D_Studio/.env` 配置真实 `DEEPSEEK_API_KEY`，同步完成线上 DeepSeek 实测并分离记录证据），按真实结果更新 `tasks.md`、`checklist.md`、`README.md` 并追加下一份实施交接。

- 接手文件：
  - 项目入口与配置：[README.md](../../README.md)、[doc/project-config.md](../project-config.md)、[2026-12-10-baseline-to-task1.md](2026-12-10-baseline-to-task1.md)
  - Task 1 定稿方案与运行说明：[doc/task1/spec.md](../task1/spec.md)、[doc/task1/design.md](../task1/design.md)、[doc/task1/tasks.md](../task1/tasks.md)、[doc/task1/checklist.md](../task1/checklist.md)、[doc/task1/runbook.md](../task1/runbook.md)
  - 待增量改造与新增目标目录：[Megumin_Live2D_Studio/](../../Megumin_Live2D_Studio/)（现有 [server.py](../../Megumin_Live2D_Studio/server.py)、[index.html](../../Megumin_Live2D_Studio/index.html)、[style.css](../../Megumin_Live2D_Studio/style.css)、[live2d-stage.js](../../Megumin_Live2D_Studio/js/live2d-stage.js)、[tts-audio-bus.js](../../Megumin_Live2D_Studio/js/tts-audio-bus.js)、[lipsync-engine.js](../../Megumin_Live2D_Studio/js/lipsync-engine.js)）
