# Task 1：惠惠桌宠大模型结构化对话接入 运行说明

本文档提供 Task 1（DeepSeek OpenAI 兼容结构化对话 + 日语 Qwen3-TTS + `wLipSync` 四轴口型 + 中文字幕 + 8 情绪切换）在 macOS `arm64`（`zsh`）下的离线 Mock 复现、正式密钥运行、只读复核与故障恢复步骤。

> **当前状态（2026-12-10）**：Task 1（`T1-00..T1-07`、`AC00..AC17`）已完成实现并在宿主机（macOS `arm64` / Apple M4 Pro 24 GB）全分层实测通过，涵盖 **Layer 2 Mock 离线全链路 + Apple MLX `8bit` Qwen3-TTS + Chrome `1440×900` 浏览器 AC**，以及 **Layer 3 真实 DeepSeek（`deepseek-chat`）`1~6` 段长句与通篇单情绪/多段多情绪动态编排 + Apple MLX `8bit` Qwen3-TTS + 真实 Chrome `1440×900` 全链路 E2E**（`api_key_configured=true`、`0` 报错、`0` 密钥泄露，证据见 [2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md) 与 [2026-12-10-task1-deepseek-live-verified.md](../handoffs/2026-12-10-task1-deepseek-live-verified.md)）。本机 `curl` 访问 `127.0.0.1` 统一附带 `--noproxy 127.0.0.1`，防止 macOS 系统代理劫持回环流量。

| 步骤 | 环境、工作目录及前置条件 | 独立运行的完整命令 | 观测与证据 |
|---|---|---|---|
| 样本复现（Mock LLM 离线全链路，免外部 API Key） | 宿主机 macOS `zsh`（非沙盒，具备 Apple Metal GPU 访问权限）；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；无需 `DEEPSEEK_API_KEY` | `cd /Users/aqua_night/codex_project/Megumin_Live2D && LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh` | **2026-12-10 已实测通过**：复用 `:18761` Apple MLX `8bit` Worker（`loaded=true`、`load_time_s=1.42s`、`rss_mb=2997.2 MB`），Chrome `1440×900` `10/10` 浏览器 AC 全过（`0` 控制台/异常/网络/HTTP 报错，证据见 [checklist.md](checklist.md)） |
| 正式运行（真实 DeepSeek API + 本机 Qwen3-TTS） | 宿主机 macOS `zsh`；已在未追踪文件 `Megumin_Live2D_Studio/.env`（权限 `0o600`）或当前终端环境变量配置有效 `DEEPSEEK_API_KEY`（兼容 `LLM_API_KEY`）；仅写入运行日志 `Megumin_Live2D_Studio/logs/`（如自拉起 Worker），不触碰任何只读模型/语料目录 | `cd /Users/aqua_night/codex_project/Megumin_Live2D && test -f Megumin_Live2D_Studio/.env -o -n "${DEEPSEEK_API_KEY:-}${LLM_API_KEY:-}" && ./Megumin_Live2D_Studio/start.sh` | **2026-12-10 已实测通过**：临时端口 `:8791` 正式模式（无 `LLM_PROVIDER=mock`，复用 `:18761` MLX `8bit` Worker）验证 `api_key_configured=true`、`2` 轮真实 `deepseek-chat` 多轮 API（`1597ms`/`2014ms`，`fallback=false, retried=false`）+ Chrome `1440×900` 线上 E2E（`1937ms`、`3/3` Qwen3-TTS `8bit` HTTP `200`、`wLipSync` `peakMouthOpenY=0.9253`、`0` 控制台/异常/网络/HTTP 错误、`0` 响应/日志密钥泄露，证据见 [checklist.md](checklist.md) 与 [2026-12-10-task1-deepseek-live-verified.md](../handoffs/2026-12-10-task1-deepseek-live-verified.md)） |
| 只读复核 | 宿主机 `zsh`，Studio 已在 `127.0.0.1:8790` 运行；仅发只读 `GET` 请求核对 Worker 状态、Live2D 模型清单、脱敏 LLM 配置与当前 10 轮会话窗口 | `cd /Users/aqua_night/codex_project/Megumin_Live2D && curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status && echo "" && curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/llm/config && echo "" && curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/chat/history && echo ""` | **2026-12-10 已实测通过**：`/api/status`（`qwen.loaded=true`）、`/api/model`（`19` 动作、`9` 表情）、`/api/llm/config`（脱敏无明文 `api_key`）、`/api/chat/history` 均返回 HTTP `200`（证据见 [checklist.md](checklist.md)） |
| 失败恢复 | 端口 `:8790` / `:18761` 冲突、MLX Worker 异常僵死、缺少 API Key、代理拦截或 LLM JSON 解析降级 | 见下方「4. 失败恢复与排障手册」分场景独立命令块 | **核心路径 2026-12-10 已实测覆盖**：旧 `:8790` 端口排查与优雅切换（§4.1）、`8bit` 精度切换（§4.2）、回环绕过代理与外网代理分流（`AC03`）、缺密钥/超时/断连热恢复与 `fallback` 隔离（`AC12`/`AC13`）均实测通过；其余场景按需执行 |

输入版本、输出与日志位置：
- **只读输入版本**：Live2D 模型 `classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/Megumin (Explosive Devotion).model3.json`；Qwen3-TTS 权重 `models/qwen3_tts_megumin_ep4_{8bit,6bit,custom}/`；离线试音样本 `Megumin_Live2D_Studio/assets/demo_CN04_excited.wav`（`426,284` 字节）。
- **Task 1 配置文件位置**：`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/config/emotion_map.json`、`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/.env.example`（用户本地密钥写入未追踪的 `Megumin_Live2D_Studio/.env`）。
- **日志与验收证据位置**：Worker 日志位于 `Megumin_Live2D_Studio/logs/worker_qwen.log`（由 Studio 拉起时）或 `Megumin_Live_Playground/logs/worker_qwen.log`（复用既有进程时）；验收记录写入 `doc/task1/checklist.md`。

---

## 1. 样本复现：Mock LLM 离线全链路启动与请求（2026-12-10 已实测通过）

无需联网或真实 `DEEPSEEK_API_KEY`，即可确定性复现 `1~6 段（支持通篇单一情绪或多段多情绪转折，单段约 25~100 日文字符）` 的 `{ja, zh, emotion}` 结构化返回、日语 Qwen3-TTS 流式/预取合成（`max_new_tokens=520`）、`wLipSync` 四轴口型、中文字幕及 10 轮历史裁剪：

```bash
# 终端 A：以 mock 提供方启动统一工作台（默认 http://127.0.0.1:8790/）
cd /Users/aqua_night/codex_project/Megumin_Live2D
LLM_PROVIDER=mock ./Megumin_Live2D_Studio/start.sh
```

```bash
# 终端 B：发送一次确定性多段对话请求并核对结构化响应（2026-12-10 已实测通过）
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS -X POST http://127.0.0.1:8790/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"今天去放爆裂魔法吗？"}'
```

- **实测观测（2026-12-10）**：HTTP `200`，含 `"爆裂"` 关键字时确定性返回 `5` 段 5 情绪长句 `segments`（`max_ja=54`），含 `"累"/"陪"` 时返回 `3` 段通篇单一 `'happy'` 情绪长句（`max_ja=50`，`fallback: false`）；在 Chrome `1440×900` 打开 `http://127.0.0.1:8790/` 实测 `💬 AI 对话模式` 时，第 `1` 段后台预取领先第 `0` 段播毕 `2771ms`、段间衔接 `14ms`、`wLipSync` 口型峰值 `0.9842~0.9919`、多行折行字幕与两侧 HUD `0 px²` 重叠、播毕复位 `00_Wait_01` 且 `3.5s` 后自动淡出（详见证据 [checklist.md](checklist.md)、[2026-12-10-task1-flexible-length-emotions.md](../handoffs/2026-12-10-task1-flexible-length-emotions.md) 与 [2026-12-10-task1-implemented.md](../handoffs/2026-12-10-task1-implemented.md)）。
- **浏览器自动化前置提示（Web Audio Autoplay）**：真人点击发送或按 `Enter` 会由 `DialogueController` 在同步手势栈内解锁 `AudioContext`；若使用 Playwright / CDP / 无头脚本直接调用 `window.__MEGUMIN_STUDIO__.sendChatMessage(...)`，须先模拟一次真实页面点击或在启动 Chrome 时传入 `--autoplay-policy=no-user-gesture-required`。

---

## 2. 正式运行：配置 `DEEPSEEK_API_KEY` 启动真实大模型对话（2026-12-10 已实测通过）

```bash
# 1) 方式 A：从脱敏模板创建 .env 并收紧权限至 600 后填入真实密钥（.env.example 默认 DEEPSEEK_API_KEY= 为空；sk-xxx 等占位词会被视为未配置）
cd /Users/aqua_night/codex_project/Megumin_Live2D
test -f Megumin_Live2D_Studio/.env || cp Megumin_Live2D_Studio/.env.example Megumin_Live2D_Studio/.env
chmod 600 Megumin_Live2D_Studio/.env
# 使用本地编辑器将 Megumin_Live2D_Studio/.env 中的 DEEPSEEK_API_KEY= 填入真实密钥后保存（切勿在命令行回显或提交明文；亦可通过环境变量 export DEEPSEEK_API_KEY=... 免 .env 文件启动）

# 2) 启动正式服务（不带 LLM_PROVIDER=mock，默认按请求读取 config/llm_config.json 中的 openai_compatible + deepseek-chat）
cd /Users/aqua_night/codex_project/Megumin_Live2D
./Megumin_Live2D_Studio/start.sh
```

- **实测观测（2026-12-10，临时端口 `:8791` 独立实测通过）**：
  - `GET /api/llm/config` 返回 `provider: "openai_compatible"`、`model: "deepseek-chat"`、`endpoint: "https://api.deepseek.com/v1/chat/completions"`、`api_key_configured: true`、`emotions: 8`，且响应体与 `46` 行服务端日志均确认零密钥泄露（`status_has_sk=False`、`cfg_has_sk=False`、`cfg_has_api_key_field=False`、`log_has_sk=False`、`log_has_bearer=False`）。
  - 两轮真实多轮 API 冒烟（`1597ms` / `2014ms`，`fallback=false, retried=false`，Turn 2 准确回忆 Turn 1 晴天一日一发爆裂魔法约定）与真实 Chrome `1440×900` 线上 E2E（状态胶囊 `"deepseek-chat · 已就绪"`，`1937ms` 返回 `3` 段回复，`3/3` Qwen3-TTS `8bit` HTTP `200`，`wLipSync` `peakMouthOpenY=0.9253`，`#stageSubtitleBar` 与双侧 HUD 零重叠，播毕复位 `00_Wait_01` 且 `+4.0s` 淡出，`0` 控制台/异常/网络/HTTP 报错）全部通过（详见 [2026-12-10-task1-deepseek-live-verified.md](../handoffs/2026-12-10-task1-deepseek-live-verified.md)）。
- **Mock 模式切换提示**：若当前已在 `:8790` 运行由 `LLM_PROVIDER=mock` 启动的实例，因进程环境变量优先级高于 `config/llm_config.json`，请先停止该旧进程，再执行不带 `LLM_PROVIDER=mock` 的 `./Megumin_Live2D_Studio/start.sh` 即可在 `:8790` 切换为真实 DeepSeek 在线对话（自动复用已就绪的 `:18761` MLX Worker）。
- **人设/篇幅热更新清历史提示**：在运行中的服务上修改 `prompts/persona.txt` 或 `config/llm_config.json` 后，建议执行一次 `curl --noproxy 127.0.0.1 -fsS -X DELETE http://127.0.0.1:8790/api/chat/history`（或点击界面「清空」）清除 `MemoryStore` 中的旧对话轮次，避免上下文窗口内旧的短句/双段历史继续锚定后续回复风格。

---

## 3. 只读复核命令（2026-12-10 已实测通过）

在服务运行期间执行，不改变会话记忆、模型精度或任何磁盘文件：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 核对本机硬件与 Qwen3 MLX Worker 就绪状态
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/status | python3 -m json.tool

# 2) 核对精修校服版 Live2D 元数据（应为 Megumin_School_Outfit，19 动作，9 表情）
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/model | python3 -c '
import json, sys
d = json.load(sys.stdin)
print("id=", d["id"], "motions=", len(d["motions"]), "expressions=", len(d["expressions"]))
'

# 3) 核对 LLM 脱敏配置（确认无 api_key 明文字段）与当前对话历史轮数
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/llm/config | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/chat/history | python3 -m json.tool
```

---

## 4. 失败恢复与排障手册（按需使用；核心恢复路径 2026-12-10 已实测覆盖）

### 4.1 端口 `:8790` 已被占用（`Address already in use`）
- **故障信号**：启动 `start.sh` 报 `OSError: [Errno 48] Address already in use`。
- **恢复步骤**：先只读查看占用进程，确认属于旧的 `Megumin_Live2D_Studio/server.py` 后优雅终止，或临时改用 `--port 8791`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -sTCP:LISTEN
# 确认 PID 为旧的 Megumin_Live2D_Studio/server.py 后发送 SIGTERM（或改用 ./Megumin_Live2D_Studio/start.sh --port 8791）
```

### 4.2 Qwen3 MLX Worker（`:18761`）未就绪或需释放显存/重载
- **故障信号**：`/api/status` 返回 `qwen.reachable: false` 或 `qwen.error` 非空（常见原因：在无 Metal GPU 的受限沙盒中启动，或模型被手动卸载）。
- **恢复步骤**：确保在宿主机真实终端启动；若 Worker 在线但未加载，直接通过网关热加载，无需重启整个服务：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS -X POST http://127.0.0.1:8790/api/engine/qwen/load \
  -H "Content-Type: application/json" \
  -d '{"precision":"8bit"}'
```

### 4.3 本机开启 Clash / Surge 代理导致访问 `127.0.0.1` 报 `400` / `502` 或访问 DeepSeek 超时
- **故障信号**：命令行 `curl http://127.0.0.1:8790/...` 返回代理 `400 Bad Request`，或 `POST /api/chat` 连接 `https://api.deepseek.com` 超时（30s）。
- **恢复步骤**：
  1. 本机命令行测试务必加 `--noproxy 127.0.0.1`；`server.py` 与 `llm_client.py` 内部对所有回环目标（`127.0.0.1`、`localhost`、`::1`，含 `:18761` TTS Worker 与本地 Ollama/测试桩）均已固定走 `ProxyHandler({})` 直连绕过系统代理。
  2. 非回环外部域名（如 `https://api.deepseek.com`）由默认 `urllib.request.urlopen` 处理：若宿主机代理端口失效，检查终端 `env | grep -i proxy` 是否指向已关闭的本地代理端口，修正或取消无效代理变量后重试。

### 4.4 缺少 `DEEPSEEK_API_KEY`、修改人设 `persona.txt` 或上游偶发非 JSON 降级
- **故障信号**：UI 字幕提示未配置密钥/魔力连接异常，或单次响应标记 `fallback: true`（仅显示中文字幕、不播报日语 TTS）。
- **恢复步骤**：
  1. 核对 `GET /api/llm/config` 中 `api_key_configured` 是否为 `true`；服务端按请求动态读取 `Megumin_Live2D_Studio/.env`（或 `LLM_ENV_FILE`）、`config/llm_config.json` 与 `prompts/persona.txt`，因此在 `.env` 填入真实 `DEEPSEEK_API_KEY` 或保存修改后的 `persona.txt` 后**无需重启 `start.sh`**，下一条请求即刻生效（若调整了人设篇幅或情绪风格，同步调用 `DELETE /api/chat/history` 或点击 UI `清空` 以消除 `MemoryStore` 旧轮次风格锚定）。
  2. 单次 `fallback: true` 已被后端自动重试与清洗机制隔离，不会污染 10 轮 JSON 上下文，直接发送下一句对话即可自动恢复正常多段语音播报。
