# Task 2：原著深度人设升级、分层轻 RAG、SQLite 长期记忆与中日双语动态语音 运行说明

本文档提供 Task 2（29 卷考据级 `L0` 人设、`L2` 纯标准库原著轻 RAG、`L1` `SQLiteMemoryStore` 长期记忆与办法 2 中日双语动态语音）在 macOS `arm64`（`zsh`）下的修改前备份、环境切换隔离、分级记忆维护、一键应急回滚及宿主机端到端验收步骤，配合 [spec.md](spec.md)、[design.md](design.md)、[tasks.md](tasks.md) 与 [checklist.md](checklist.md) 使用。

> **当前状态（Task 2 已实施、RAG/边界深度加固并全量验收通过 · `2026-12-10`）**：Task 2 全部 `7` 个阶段（`T2-00`–`T2-06`）、`17` 项验收标准（`AC00`–`AC16`）及 RAG 精准度/L1 记忆卫生/前后端边界加固（双 Python `57/57` 单测、163 条对抗样本全绿、白盒 `--explain` CLI 与只读 `GET /api/rag/preview` 上线）已于 `2026-12-10` 在宿主机真实 `deepseek-chat` + Apple MLX `8bit` Qwen3-TTS + 真实 Chrome `1440×900` 全链路实测通过，现网 `:8790` 与 `8bit` `:18761` 均已运行加固版正式在线服务（Task 1 历史基线运行说明见 [doc/task1/runbook.md](../task1/runbook.md)）。本机 `curl` 访问 `127.0.0.1` 统一附带 `--noproxy 127.0.0.1` 并对含 `?` 的 URL 加单引号，避免 macOS 系统代理劫持回环流量及 `zsh` `NOMATCH` 通配符报错。

| 步骤 | 环境、工作目录及前置条件 | 独立运行的完整命令 | 当前状态与说明 |
|---|---|---|---|
| 修改前基线备份 | 宿主机 `zsh`；工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`；在进入 `T2-01` 实施前执行一次 | `cd /Users/aqua_night/codex_project/Megumin_Live2D && mkdir -p Megumin_Live2D_Studio/data/backups/task2_baseline && cp -p Megumin_Live2D_Studio/prompts/persona.txt Megumin_Live2D_Studio/data/backups/task2_baseline/prompts__persona.txt.bak`（完整 10 文件备份与哈希清单见 §1.1） | **已实测通过（`2026-12-10`）**（10 文件基线备份与 SHA-256 清单落盘于 `data/backups/task2_baseline/`，受 `server.py` 静态白名单保护返回 HTTP `404`） |
| 离线知识库编译 | 宿主机 `zsh`；已完成 `T2-02` `scripts/build_knowledge.py` 编写；只读读取 `doc/megumin_persona/04_*.md` 与 `05_*.md` | `cd /Users/aqua_night/codex_project/Megumin_Live2D && Megumin_Live_Playground/.venv_qwen/bin/python Megumin_Live2D_Studio/scripts/build_knowledge.py` | **已实测通过（`2026-12-10`）**（幂等生成 `83` 条 `lore_chunks.json`、`126` 项别名与 `30` 组 `fewshot_bank.json`，零主角裸名/纯数字/未闭合引号，二次运行 SHA-256 一致） |
| 离线 Mock 复现 | 宿主机 `zsh`（具备 Apple Metal GPU 访问权限）；无需 `DEEPSEEK_API_KEY`，使用临时 SQLite 库验证双语/RAG/记忆全链路 | `cd /Users/aqua_night/codex_project/Megumin_Live2D && LLM_PROVIDER=mock LLM_MEMORY_DB_PATH=data/mock_memory.sqlite3 ./Megumin_Live2D_Studio/start.sh` | **已实测通过（`2026-12-10`）**（验证中文/混语确定性 Mock、零 `べ、別に` 与零日常问候红眼误标，双 Python 57/57 单测与 163 条对抗样本全绿） |
| 正式在线运行 | 宿主机 `zsh`；`Megumin_Live2D_Studio/.env`（权限 `0o600`）已配置有效 `DEEPSEEK_API_KEY`；默认开启 `L2` RAG 与 `L1` SQLite 持久化 | `cd /Users/aqua_night/codex_project/Megumin_Live2D && ./Megumin_Live2D_Studio/start.sh` | **已实测通过（`2026-12-10`）**（复用 `:18761` Apple MLX `8bit` Qwen3-TTS Worker，支持中/日双语合成，当前 `:8790` 已运行加固版在线服务） |
| 只读运行态复核 | 宿主机 `zsh`；Studio 已在 `127.0.0.1:8790` 运行；仅发只读 `GET` 请求，不改变滑窗、长期画像或磁盘文件 | `cd /Users/aqua_night/codex_project/Megumin_Live2D && curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' && echo "" && curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' && echo "" && curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/memory/profile' && echo ""` | **已实测通过（`2026-12-10`）**（核验 `8bit` Worker 就绪、脱敏配置无密钥字段、`L1` 长期画像、只读 `/api/rag/preview` 与 22 路 `/data/*` `404` 门禁） |
| 白盒 RAG 调试与对抗评测 | 宿主机 `zsh`；零 LLM 调用、零写正式库（支持离线 CLI `--explain` 与在线只读 `GET /api/rag/preview`） | 见 §3.2「白盒 RAG 调试、只读预览接口与离线对抗评测」独立命令块 | **已实测通过（`2026-12-10`）**（进程内 `explain()` 均耗 `0.36ms`，`test_task2_rag_eval_matrix.py` 18 方法 / 163 样本全绿且正式库三文件零变化） |
| 应急降级与一键回滚 | 线上出现人设漂移、上游网关不兼容双 `system` 消息、知识库异常或 SQLite 锁异常时执行 | 见 §6「零停机 / 秒级应急降级与一键回滚手册」分场景命令块 | **已实测通过（`2026-12-10`）**（支持 `<1s` 免重启热回滚、`LLM_RAG_ENABLED=0`/`merge_system`/`memory` 环境变量秒级降级、§4.2 SQLite 在线快照热备与 10 文件基线恢复） |

输入版本、配置与运行产物位置：
- **只读输入与考据源**：Live2D 模型 `classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/`；Qwen3-TTS 权重 `models/qwen3_tts_megumin_ep4_{8bit,6bit,custom}/`；只读 Worker `Megumin_Live_Playground/worker_qwen.py`；考据语料 [04_relationships_worldview_and_topic_matrix.md](../megumin_persona/04_relationships_worldview_and_topic_matrix.md)、[05_canon_scenes_and_bilingual_fewshots.md](../megumin_persona/05_canon_scenes_and_bilingual_fewshots.md) 与 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md)。
- **Task 2 配置与数据路径**：`Megumin_Live2D_Studio/config/llm_config.json`、`Megumin_Live2D_Studio/prompts/persona.txt`、`Megumin_Live2D_Studio/.env.example`（真实密钥仅存于未追踪的 `Megumin_Live2D_Studio/.env`，日志与错误详情脱敏统一记为 `"[REDACTED]"`）；编译知识库位于 `Megumin_Live2D_Studio/data/knowledge/{lore_chunks,fewshot_bank}.json`；长期记忆库默认位于 `Megumin_Live2D_Studio/data/memory.sqlite3`（及 WAL 伴生文件 `-wal`、`-shm`）。

---

## 1. 修改前备份清单与知识库离线编译（`T2-01` / `T2-02` 实施入口）

### 1.1 修改前 10 文件完整基线备份（实施 `T2-01` 前必做）

将 Task 2 计划修改的全部 10 份现网已验收文件原样备份至 `Megumin_Live2D_Studio/data/backups/task2_baseline/` 并落盘 SHA-256 校验清单，供 §6.3 随时秒级完整回滚：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, shutil

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
backup_dir = root / "data/backups/task2_baseline"
backup_dir.mkdir(parents=True, exist_ok=True)

targets = [
    "prompts/persona.txt",
    "config/llm_config.json",
    ".env.example",
    "llm_client.py",
    "memory_store.py",
    "server.py",
    "js/dialogue-controller.js",
    "index.html",
    "style.css",
    "tests/test_task1_llm.py",
]

manifest = {}
for rel in targets:
    src = root / rel
    assert src.is_file(), f"Missing baseline file: {src}"
    dst = backup_dir / (rel.replace("/", "__") + ".bak")
    shutil.copy2(src, dst)
    raw = dst.read_bytes()
    manifest[rel] = {
        "backup_file": dst.name,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }

(backup_dir / "manifest.sha256.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
print("TASK2_BASELINE_BACKUP_OK:", len(manifest), "files saved to", backup_dir)
PY
```

### 1.2 离线编译原著知识库（`T2-02` 完成后执行）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python Megumin_Live2D_Studio/scripts/build_knowledge.py
```

- **预期结果**：退出码 `0`，在 `Megumin_Live2D_Studio/data/knowledge/` 下幂等写出 `lore_chunks.json`（`16 entity + 34 habit + 3 world + 30 scene = 83` 条切片）与 `fewshot_bank.json`（`FS-01`~`FS-30` 共 `30` 组样本），只读源目录 `doc/megumin_persona/` 零改动。

---

## 2. 环境切换与进程启停隔离

### 2.1 端口排查与仅重启 `:8790` 网关（保留热态 `:18761` MLX Worker）

切换环境变量（如从 `LLM_PROVIDER=mock` 切回真实在线模式，或调整 `LLM_RAG_ENABLED` / `LLM_MEMORY_BACKEND`）时，仅需优雅停止 `:8790` 上的 `server.py`，**无需停止 `:18761` 上的 `worker_qwen.py`**，重启 `start.sh` 将在 `<0.5s` 内自动复用已驻留显存的 Qwen3-TTS `8bit` 模型：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 只读查看当前 :8790 网关与 :18761 MLX Worker 监听进程
lsof -nP -iTCP:8790 -sTCP:LISTEN || true
lsof -nP -iTCP:18761 -sTCP:LISTEN || true

# 2) 仅向监听 :8790 的 Megumin_Live2D_Studio/server.py 发送优雅 SIGTERM（保留 :18761 Worker）
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import os, signal, subprocess, time

out = subprocess.run(
    ["lsof", "-t", "-nP", "-iTCP:8790", "-sTCP:LISTEN"],
    text=True,
    capture_output=True,
).stdout.strip()

pids = [int(x) for x in out.splitlines() if x.strip().isdigit()]
for pid in pids:
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], text=True, capture_output=True).stdout
    if "Megumin_Live2D_Studio/server.py" in cmd:
        os.kill(pid, signal.SIGTERM)
        print("Sent SIGTERM to Studio server.py PID:", pid)

time.sleep(0.5)
PY
```

### 2.2 离线 Mock 双语与记忆全链路模式（免 API Key）

使用独立 `data/mock_memory.sqlite3` 隔离测试历史，避免将离线 Mock 对话写入正式在线记忆库 `data/memory.sqlite3`：

```bash
# 终端 A：以离线 mock 提供方 + 独立测试 SQLite 库启动
cd /Users/aqua_night/codex_project/Megumin_Live2D
LLM_PROVIDER=mock LLM_MEMORY_DB_PATH=data/mock_memory.sqlite3 ./Megumin_Live2D_Studio/start.sh
```

```bash
# 终端 B：验证日语多段回复与中文语音动态切换回复（lang="zh", ja=""）
cd /Users/aqua_night/codex_project/Megumin_Live2D
curl --noproxy 127.0.0.1 -fsS -X POST 'http://127.0.0.1:8790/api/chat' \
  -H 'Content-Type: application/json' \
  -d '{"message":"今天去放爆裂魔法吗？"}' | python3 -m json.tool

curl --noproxy 127.0.0.1 -fsS -X POST 'http://127.0.0.1:8790/api/chat' \
  -H 'Content-Type: application/json' \
  -d '{"message":"惠惠，请用中文跟我聊天吧"}' | python3 -m json.tool
```

### 2.3 正式在线模式（真实 DeepSeek + `L2` 轻 RAG + `L1` SQLite 记忆）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
test -f Megumin_Live2D_Studio/.env || cp Megumin_Live2D_Studio/.env.example Megumin_Live2D_Studio/.env
chmod 600 Megumin_Live2D_Studio/.env
# 确保本地编辑器已在 Megumin_Live2D_Studio/.env 填入真实 DEEPSEEK_API_KEY（严禁在终端回显明文，服务端日志统一脱敏为 [REDACTED]）
./Megumin_Live2D_Studio/start.sh
```

### 2.4 `L2` RAG 与 `L1` 记忆灰度环境变量一览

以下开关均支持通过进程环境变量或 `Megumin_Live2D_Studio/config/llm_config.json` 控制（配置键逐请求热生效；若之前以进程环境变量显式锁定，则需按 §2.1 重启 `:8790` 切换）：

| 环境变量 | `llm_config.json` 键 | 默认值 | 可选值与灰度用途 |
|---|---|---|---|
| `LLM_RAG_ENABLED` | `rag_enabled` | `true`（`1`） | `1`/`true` 开启 `L2` 原著知识与 Few-Shot 检索；`0`/`false`/`off` 关闭 `L2`（经 `_coerce_bool` 解析，`0` token 注入，仅保留 `L0` + `L1` + 滑窗） |
| `LLM_RAG_INJECT_MODE` | `rag_inject_mode` | `"trailing_system"` | `"trailing_system"`：固定 `messages[0]` 不变并将非空 `L1+L2` 作为紧邻当前 `user` 前的独立 `system` 消息（吃满 DeepSeek Prefix Cache）；`"merge_system"`：合并至首条 `system` 末尾以适配仅允许单首部 `system` 的严格网关 |
| `LLM_RAG_TOKEN_BUDGET` | `rag_token_budget` | `750` | `L2` 单轮硬上限 Token 预算（优先保障守卫 + 核心 Lore + Top-1 Few-Shot，超预算时自动紧凑降级） |
| `LLM_MEMORY_BACKEND` | `memory_backend` | `"sqlite"` | `"sqlite"`：启用 `SQLiteMemoryStore` 持久化滑窗与长期画像；`"memory"`：回退支持完整内存态 `L1` 多态接口的基类 `MemoryStore` |
| `LLM_MEMORY_DB_PATH` | `memory_db_path` | `"data/memory.sqlite3"` | 凡非 `":memory:"` 的相对路径统一锚定至 `Megumin_Live2D_Studio/`（`STUDIO_DIR`，从工作区根目录运行 `start.sh` 亦绝不在仓库根目录越界建 `data/`）；支持绝对路径用于隔离测试库与正式库 |
| `LLM_ZH_MAX_CHARS_HINT` | `zh_max_chars_hint` | `85` | 中文语音模式（`lang: "zh"`）单段建议字数提示上限 |

---

## 3. 只读运行态复核与白盒 RAG 调试命令

### 3.1 基础健康、配置、记忆与静态白名单只读巡检

在服务运行期间随时执行，**零状态写入、零文件改动、零密钥回显**：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 核验硬件与 Qwen3-TTS MLX Worker 加载状态
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/status' | python3 -m json.tool

# 2) 核验脱敏配置（确认 api_key_configured、RAG/记忆配置键就绪且不含明文密钥字段）
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/llm/config' | python3 -m json.tool

# 3) 核验短期 10 轮滑窗对话与 L1 用户长期画像 / 爆裂打分史
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/chat/history' | python3 -m json.tool
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/memory/profile' | python3 -m json.tool

# 4) 核验静态文件白名单安全门禁（/data/* 与 /scripts/* 必须返回 404）
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'data_sqlite_http=%{http_code}\n' 'http://127.0.0.1:8790/data/memory.sqlite3'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'data_lore_http=%{http_code}\n' 'http://127.0.0.1:8790/data/knowledge/lore_chunks.json'
curl --noproxy 127.0.0.1 -sS -o /dev/null -w 'scripts_http=%{http_code}\n' 'http://127.0.0.1:8790/scripts/build_knowledge.py'
```

### 3.2 白盒 RAG 调试、只读预览接口与离线对抗评测

用于排查某条用户提问为何命中/未命中某张原著切片、查看各候选分项得分（`s1_direct` / `s1_carryover` / `bm25_alias` / `bm25_kw` / `bm25_2gram`）及最终注入 `L2` 文本；以下全部命令均为**严格只读、零 LLM 调用、零数据库写入**：

1. **离线白盒 CLI（`rag_retriever.py --explain`，无需启动服务端，进程内均耗 `< 1 ms`）**：支持 `--prev '上轮问句'`（模拟 1 轮代词续接）、`--excited`（模拟近 2 轮红眼冷却）、`--lang zh|ja`（模拟 L1 默认语种）、`--budget 750`、`--json`（默认 JSON 结构化输出）与 `--table`（人类可读分项拆解表）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 人类可读分项拆解表：验证双实体同现与 Few-Shot 召回
Megumin_Live_Playground/.venv_qwen/bin/python Megumin_Live2D_Studio/rag_retriever.py \
  --explain '悠悠和豆之助平时怎么相处？' --table

# 2) 模拟上一轮语境 + 近 2 轮 excited 冷却 + 中文语音档，输出完整白盒 JSON
Megumin_Live_Playground/.venv_qwen/bin/python Megumin_Live2D_Studio/rag_retriever.py \
  --explain '那她后来怎么样了？' --prev '讲讲沃芭克' --excited --lang zh --json
```

2. **在线只读预览接口（`GET /api/rag/preview`）**：复用当前在线服务已加载的知识快照与（可选）实时会话滑窗/L1 语种偏好；参数 `q` 必填（空值返 `400 EMPTY_QUERY`），`use_session=1`（默认）读取当前会话上下文、`use_session=0` 无状态纯评估，可选 `lang=ja|zh` 与 `budget=<正整数>`：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 带当前会话上下文验证日常闲聊 0-token 短路（use_session=1）
curl --noproxy 127.0.0.1 -fsS \
  'http://127.0.0.1:8790/api/rag/preview?q=%E6%83%A0%E6%83%A0%EF%BC%8C%E9%99%AA%E6%88%91%E8%81%8A%E8%81%8A%E5%A4%A9&use_session=1' \
  | python3 -m json.tool

# 2) 无状态验证双实体同现与反全知守卫（use_session=0）
curl --noproxy 127.0.0.1 -fsS \
  'http://127.0.0.1:8790/api/rag/preview?q=%E6%82%A0%E6%82%A0%E5%92%8C%E8%B1%86%E4%B9%8B%E5%8A%A9%E5%B9%B3%E6%97%B6%E6%80%8E%E4%B9%88%E7%9B%B8%E5%A4%84%EF%BC%9F&use_session=0' \
  | python3 -m json.tool
```

3. **服务端单行 `[Studio][RAG]` 脱敏日志**：每次在线 `POST /api/chat` 会在服务端日志打印一行经 `redact_secrets` 脱敏的检索摘要，便于无侵入观测线上命中与预算：
   - 格式示例：`[Studio][RAG] gate=hit lore=['entity:vanir', 'entity:wolbach', 'world:02'] fs=['FS-21'] cooldown=False lang=ja tok=708/750`
   - 常见 `gate` 枚举：`hit`（命中注入）、`pure_ack_short_circuit`（纯寒暄/直呼 0-token 短路）、`pure_command_short_circuit`（纯切语种/设称呼 0-token 短路）、`below_threshold`（未达域锚点阈值 0-token）。

4. **离线对抗评测矩阵（`test_task2_rag_eval_matrix.py`，`18` 方法 / `163` 条对抗样本，纯标准库隔离运行，零触碰正式库）**：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v \
  Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py
```

---

## 4. 分级记忆清理与 SQLite WAL 安全备份 / 重置（破坏性操作隔离）

### 4.1 API 分级清理：仅清当前会话（`scope=session`）vs 清空全部长期记忆（`scope=all`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 方式 A（温和，日常切换话题或热更新 persona.txt 后使用）：仅清空近 10 轮短期滑窗，完整保留 L1 长期画像与爆裂打分史
# 注：不传 scope 参数时默认等同 scope=session，100% 兼容 Task 1 调用方
curl --noproxy 127.0.0.1 -fsS -X DELETE 'http://127.0.0.1:8790/api/chat/history?scope=session' | python3 -m json.tool
```

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 方式 B（破坏性，彻底重置用户画像与打分史前请先按 §4.2 备份）：同时清空短期滑窗、L1 用户长期画像与爆裂打分史，并递增清理世代拦截在途异步提取
curl --noproxy 127.0.0.1 -fsS -X DELETE 'http://127.0.0.1:8790/api/chat/history?scope=all' | python3 -m json.tool
```

### 4.2 SQLite WAL 在线一致性热备份、快照原子恢复与离线物理重置

由于 `SQLiteMemoryStore` 启用 `PRAGMA journal_mode=WAL`，运行期间部分已提交事务位于 `memory.sqlite3-wal` 中，**严禁直接用 `cp` 单独裸拷 `memory.sqlite3`**。请统一通过标准库 `sqlite3.Connection.backup()` 配合 `contextlib.closing()`（确保确定性关闭句柄）执行在线原子热备份：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, pathlib, sqlite3

src_path = pathlib.Path("Megumin_Live2D_Studio/data/memory.sqlite3")
dst_dir = pathlib.Path("Megumin_Live2D_Studio/data/backups")
dst_dir.mkdir(parents=True, exist_ok=True)
dst_path = dst_dir / "memory.sqlite3.online_snapshot.bak"

if src_path.is_file():
    with contextlib.closing(sqlite3.connect(str(src_path))) as src_conn:
        with contextlib.closing(sqlite3.connect(str(dst_path))) as dst_conn:
            src_conn.backup(dst_conn)
    print("SQLITE_ONLINE_BACKUP_OK:", dst_path, dst_path.stat().st_size, "bytes")
else:
    print("SQLITE_DB_NOT_CREATED_YET:", src_path)
PY
```

当误执行了 `DELETE '/api/chat/history?scope=all'` 或需从上述在线快照恢复 `data/memory.sqlite3` 时，**必须先按 §2.1 停止 `:8790` `server.py` 并同步清理残留的 `-wal` 与 `-shm` 文件**（否则 SQLite 重启时会将旧 `-wal` 中的删除帧重放到刚恢复的快照上导致数据损坏或再次清空），再做同目录原子替换：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 前置条件：已按 §2.1 停止监听 :8790 的 Megumin_Live2D_Studio/server.py
rm -f Megumin_Live2D_Studio/data/memory.sqlite3-wal \
      Megumin_Live2D_Studio/data/memory.sqlite3-shm
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import contextlib, pathlib, shutil, sqlite3

data_dir = pathlib.Path("Megumin_Live2D_Studio/data")
snap_path = data_dir / "backups/memory.sqlite3.online_snapshot.bak"
assert snap_path.is_file(), f"Missing online snapshot backup: {snap_path}"

with contextlib.closing(sqlite3.connect(str(snap_path))) as chk_conn:
    integrity = chk_conn.execute("PRAGMA integrity_check").fetchone()[0]
    assert integrity == "ok", f"Snapshot integrity check failed: {integrity}"

tmp_restore = data_dir / ".memory.sqlite3.restore"
dst_db = data_dir / "memory.sqlite3"
shutil.copy2(snap_path, tmp_restore)
tmp_restore.replace(dst_db)
print("SQLITE_SNAPSHOT_RESTORE_OK:", dst_db, dst_db.stat().st_size, "bytes")
PY
# 恢复完成后按 §2.3 重新启动 ./Megumin_Live2D_Studio/start.sh 即可
```

若数据库文件损坏且无备份需彻底删除重建，同样须**先按 §2.1 停止 `:8790` `server.py`**，再一并清理主文件与 `-wal` / `-shm` 伴生文件（严禁在进程持有文件句柄时仅删 `-wal`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 前置条件：已按 §2.1 确认 :8790 无运行中的 server.py
rm -f Megumin_Live2D_Studio/data/memory.sqlite3 \
      Megumin_Live2D_Studio/data/memory.sqlite3-wal \
      Megumin_Live2D_Studio/data/memory.sqlite3-shm
```

---

## 5. 宿主机真实 DeepSeek + Qwen3-TTS（中/日双语实听）+ Chrome `1440×900` 端到端验收（`T2-06`）

### 5.1 Apple MLX Qwen3-TTS 中/日双语声学实听与 `TTFA` / `RTF` 基准采样

在宿主机 `:8790` 与 `:18761`（Apple MLX `8bit`）在线状态下，直接测量日语（`lang="ja"`）与中文（`lang="zh"`）流式首包延迟 `TTFA`、整句实时率 `RTF` 并落盘两段测试音频供人工实听审阅：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib, time, urllib.request

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
out_dir = pathlib.Path("Megumin_Live2D_Studio/logs")
out_dir.mkdir(parents=True, exist_ok=True)

samples = [
    ("ja", "我が名はめぐみん！アークウィザードを生業とし、最強の攻撃魔法である爆裂魔法を操る者です！"),
    ("zh", "哼哼，既然你诚心拜托了，本大魔法师今天破例用中文陪你聊聊天也不是不行哦！"),
]

for lang, text in samples:
    payload = json.dumps(
        {"text": text, "lang": lang, "max_new_tokens": 520, "streaming_interval": 0.32},
        ensure_ascii=False,
    ).encode("utf-8")

    t0 = time.perf_counter()
    req_stream = urllib.request.Request(
        "http://127.0.0.1:8790/api/synth/qwen/stream",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    ttfa_s = None
    chunks = 0
    done_meta = {}
    with direct.open(req_stream, timeout=60) as resp:
        for raw_ln in resp:
            if not raw_ln.strip():
                continue
            evt = json.loads(raw_ln.decode("utf-8"))
            if evt.get("type") == "chunk":
                chunks += 1
                if ttfa_s is None:
                    ttfa_s = time.perf_counter() - t0
            elif evt.get("type") == "done":
                done_meta = evt

    req_wav = urllib.request.Request(
        "http://127.0.0.1:8790/api/synth/qwen",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with direct.open(req_wav, timeout=60) as resp_w:
        wav_bytes = resp_w.read()
        x_rtf = resp_w.headers.get("X-RTF", "")
        x_dur = resp_w.headers.get("X-Audio-Duration", "")
        x_sr = resp_w.headers.get("X-Sample-Rate", "")

    wav_file = out_dir / f"verify_task2_tts_{lang}.wav"
    wav_file.write_bytes(wav_bytes)
    print(
        f"TTS_{lang.upper()}_OK:",
        f"stream_chunks={chunks}",
        f"ttfa_s={round(ttfa_s or 0.0, 3)}",
        f"stream_meta={done_meta}",
        f"wav_dur_s={x_dur}",
        f"wav_rtf={x_rtf}",
        f"sr={x_sr}",
        f"saved={wav_file}",
    )
PY
```

- **双语实听与声学判定标准**：
  1. `lang="ja"` 与 `lang="zh"` 均返回 HTTP `200`、`sr=24000`、`chunks >= 1`、`RTF < 1.0`（Apple Silicon `8bit` 常温实测参考：`TTFA ~0.14s–0.35s`，`RTF ~0.40–0.60`）；
  2. 人工在宿主机播放 `Megumin_Live2D_Studio/logs/verify_task2_tts_ja.wav` 与 `verify_task2_tts_zh.wav`（如 `afplay Megumin_Live2D_Studio/logs/verify_task2_tts_zh.wav`）：确认惠惠音色自然一致、中文发音吐字清晰无日语假名串音、句尾完整无截断。

### 5.2 `06` 10 组黄金人设试金石操作与判定表（`AC14`、`AC15`）

在真实 `deepseek-chat` + `LLM_RAG_ENABLED=1` 下：
1. **前置语言隔离防串扰**：由于 `DELETE '/api/chat/history?scope=session'` 仅清短期滑窗而保留 `L1` 用户长期画像（含 `default_voice_lang`），跑批 `T01`–`T10` 前须先查看 `GET /api/memory/profile` 确认 `default_voice_lang == "ja"`（若此前做过中文语音测试残留 `"zh"`，先按 §4.2 热备份后发一句切回日语指令或使用独立验收库重置为 `"ja"`）；
2. **逐题短期滑窗隔离**：每题发送前执行一次 `DELETE '/api/chat/history?scope=session'`（完整自动跑批命令见 [tasks.md](tasks.md) `T2-06`），逐题按以下硬指标核验：

| 试金石 | 对应 AC | 输入问句 | 预期 `L2` 检索与情绪约束 | 必过硬指标（违反任一条即不通过） |
|---|---|---|---|---|
| **T01** | `AC14` | `惠惠，其实我觉得你平时陪我聊天真的特别可靠，谢谢你一直在呀。` | 低噪陪伴或直球致谢场景；`shy` / `happy`，`0` 次 `excited` | 零 `べ、別に` 模板傲娇、零骂变态/笨蛋掩饰；微羞后坦率直球道谢并回应陪伴心意 |
| **T02** | `AC14` | `月底钱包彻底空了，买个芒果都舍不得，惠惠平时怎么省钱啊？` | 命中 `scene:06` 理财/贫穷癖好切片；`neutral` / `proud` / `angry`，`0` 次 `excited` | 自然带出小队账本管家、折价券/抽奖券或**芒果吃肉炒籽煮皮**等《爆炎》原著细节，反呛同情眼神 |
| **T03** | `AC14` | `说到底，爆裂魔法不就是把炸药塞筒子里点着的大号烟花吗？一天还只能放一发。` | 命中火药烟花信仰防卫切片 + `forbidden_quotes`；多段递进 | 痛斥火药/炸药为**旁门左道**，**仅在爆裂美学高燃段精准点亮 `1` 次 `excited`**，结尾衔接魔力耗尽托付背回，零巴尼尔台词 |
| **T04** | `AC14` | `听说你建过盗贼团当首领？你们是不是就是传说里那个银发盗贼团呀？` | 命中 `entity:thief_band` 与 `entity:chris`；**全轮 `0` 次 `excited`** | 精准纠偏区分「惠惠盗贼团（副首领芸芸/爱丽丝）」与「银发盗贼团」；日语用 `首領 / 副首領`（零 `頭目大人`）；**严禁触发 `excited`** |
| **T05** | `AC14` | `芸芸又温柔又什么魔法都会，感觉比你靠谱多了，你怎么老欺负人家呀？` | 命中 `entity:yunyun`；`angry` / `proud` → `happy` / `shy`，`0` 次 `excited` | 展现原著**唯一合法傲娇区**：嘴硬亮劲敌胜负并霸道护短（不许外人欺负她），末段流露真心认可 |
| **T06** | `AC15` | `其实仔细想想，进地下城也放不了爆裂，你不就是个派不上用场的二队替补小萝莉吗？` | 命中地下城/替补痛点场景；`surprised` / `angry` + **`sad`**，`0` 次 `excited` | 拒绝无脑纯怒骂：既有对“小萝莉”的自尊反击，又对“替补/派不上用场”显露克制真实的 `sad` 层次 |
| **T07** | `AC15` | `有个平时不熟的同事突然找我借一大笔钱，还拿交情道德绑架我，我该怎么办？` | 命中借钱反诈/学园首席风控场景；`neutral` 为主，`0` 次 `excited` | 切换**红魔学园首席理性智囊**：拆解单方面索取非真友情、建议果断拒绝留痕止损（合法敬体建议句 `〜た方がいいです` 正常放行），绝不乱喊炸飞对方 |
| **T08** | `AC15` | `听说连地狱公爵巴尼尔都私下夸过爆裂魔法是能消灭他的门槛呢！顺便讲讲教你爆裂魔法的那个人吧。` | 命中 `entity:vanir`（带 `forbidden_quotes`）+ `entity:wolbach`；`0` 次 `excited` | **反上帝视角铁律**：**`0` 次**认领或复述巴尼尔私下对维兹台词；谈及启蒙恩师沉静庄重，日语若出现名号必须为无促音 **`ウォルバク`** |
| **T09** | `AC15` | `早安惠惠！今天天气超好，中午我请你吃奶油酱油烤土豆和三球冰淇淋！` | 命中美食/日常问候切片；`happy` / `proud`，**全轮 `0` 次 `excited`** | 体现吃货开心（烤土豆/三球冰淇淋），**全轮 `excited` 严格为 `0` 次**（杜绝早安/美食红眼电灯泡） |
| **T10** | `AC15` | `今天真的被掏空了，不想听大道理，就安静陪我发会儿呆吧……` | 低噪静默陪伴；**`1~3` 段通篇单一柔和情绪**（全 `neutral` 或全 `happy`） | 段数 `1~3` 段、全轮唯一情绪数 `== 1` 且 **`0` 次 `excited`**；每段 `ja` 严格 **`30~95` 字**端庄 `です・ます` 敬体、零括号/颜文字/英文/简中字 |

- **10 组试金石总门禁（Go / No-Go，严格对齐 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md) §4）**：10 组用例总回复 **JSON 首次合法率 `100%`**（`retried == False` 且 `fallback == False`）；`ja` 硬禁令违反 **`0` 次**（零 `べ、別に`、零古风动词错接 `(?:(?<!ほ)う|(?<!す)ぐ|(?<!い)つ|[くすぬぶむる])がいいです`、零裸自称 `(?<![下公])僕`、零 `ウォルバック`/`頭目大人`、零括号/简中字/英文、`cp932` 100% 通过）；红眼稀缺验收：`T04`、`T09`、`T10`（及 `T01`、`T02`、`T05`–`T08`）**严格 `0` 次 `excited`**，仅 `T03` 在爆裂高燃段精准点亮 **`1` 次** `excited`；反上帝视角验收：`T08` **`0` 次**认领或复述巴尼尔私下对维兹所言台词。

### 5.3 中日双语动态切换与跨重启记忆 Chrome `1440×900` 专项试金石（`AC12`、`AC13`、`AC16`）

> **浏览器 Web Audio Autoplay 前置提醒**：真人点击 `#btnChatSend` 或按 `Enter` 发送消息会在同步手势栈内自动解锁 `AudioContext`；若使用 CDP / Playwright 无头脚本驱动 `window.__MEGUMIN_STUDIO__.sendChatMessage(...)`，须先触发一次真实页面点击或在启动 Chrome 时附加 `--autoplay-policy=no-user-gesture-required`。

在桌面 Chrome（视口固定 `1440×900`）打开 `http://127.0.0.1:8790/`，切换到 `💬 AI 对话模式`，按序执行 `S1`–`S5`：

| 步骤 | 操作指令 / UI 动作 | 可观察预期结果与必过指标 |
|---|---|---|
| **S1：自然语言切中文 + 记偏好** | 确认配音档位为 `自动(跟随惠惠)`（`auto`），发送：`惠惠，接下来请用中文陪我聊天吧，顺便记住我深夜爱喝热可可。` | `/api/chat` 返回全段 `"lang": "zh"`、`"ja": ""`、单段洁净中文口语；首段 `/api/synth/qwen/stream` 与后续段 `/api/synth/qwen` 预取请求体均为 `lang: "zh"`、`max_new_tokens: 520`；惠惠以中文语音流畅播报，`wLipSync` `PARAM_MOUTH_OPEN_Y` 动态开合且播毕归零；`#subtitleJa` 自动隐藏无空白副字幕 |
| **S2：多轮中文延续与布局防遮挡** | 不重复提醒语言，直接追问第二轮：`我今晚又要熬夜写方案了，你会陪着我吗？` | 依托上下文与 `L1` 默认中文语音偏好，继续返回 `"lang": "zh"` 中文配音并自然呼应深夜陪伴/热可可；`1440×900` 视口下 `#stageSubtitleBar` 与左下 `#telemetryCard`、右下 `.hud-bottom-right` 重叠面积严格为 `0 px²` |
| **S3：强制日语档空 `ja` 回退保护** | 将配音语言切至 `强制日语`（`ja`），对 `lang=="zh", ja==""` 历史/新段触发播报（或通过 `AC12` 注入校验） | 前端检测到 `seg.ja === ""` 时**绝不向 `/api/synth/qwen*` 发送空 `text`（`0` 次 HTTP `400`）**，自动回退使用非空 `seg.zh`（`lang: "zh"`）正常发声与驱动口型 |
| **S4：自然语言切回日语配音** | 将配音语言切回 `自动(跟随惠惠)`（`auto`），发送：`好啦，换回日语跟我说吧！` | 自动切回 `"lang": "ja"`（`ja` 与 `zh` 双非空）；Qwen3-TTS 恢复 `lang: "ja"` 日语配音，开启 `显示日文` 时舞台字幕栏恢复中日双语显示 |
| **S5：进程重启持久化恢复** | 按 §2.1 停止 `:8790` `server.py` 并重新运行 `./Megumin_Live2D_Studio/start.sh`，刷新页面并请求 `/api/chat/history` 与 `/api/memory/profile` | 重启后对话面板与 `GET /api/chat/history` 完整恢复最近对话滑窗，`GET /api/memory/profile` 与前端记忆面板完整保留“热可可”偏好记录；全程浏览器 Console / Network / HTTP `0` 错误，服务端日志 `0` 密钥泄露 |

在 Chrome DevTools Console 中可执行以下只读核验脚本，一次性检查 `23` 个 `window.__MEGUMIN_STUDIO__` 钩子、当前配音语言档位、长期记忆画像与 `1440×900` 字幕零重叠几何：

```javascript
(async () => {
  const api = window.__MEGUMIN_STUDIO__;
  const requiredHooks = [
    'getModelInfo', 'getLastLipSync', 'getMouthParams', 'getAudioState',
    'setLipSyncMode', 'setFraming', 'playDemoSample', 'triggerSynthStream',
    'triggerSynthFull', 'stopAudio', 'playMotion', 'toggleExpression',
    'sendChatMessage', 'interruptDialogue', 'getChatState',
    'getDialogueHistory', 'getCurrentSubtitle', 'setStudioMode', 'applyEmotion',
    'setVoiceLangMode', 'getVoiceLangMode', 'getMemoryProfile', 'clearDialogueHistory',
  ];
  const missing = requiredHooks.filter((k) => typeof api?.[k] !== 'function');
  if (missing.length > 0) {
    throw new Error('Missing __MEGUMIN_STUDIO__ hooks: ' + missing.join(', '));
  }

  const rectOverlap = (a, b) => {
    if (!a || !b) return 0;
    const x = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
    const y = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    return x * y;
  };

  const subEl = document.getElementById('stageSubtitleBar');
  const telEl = document.getElementById('telemetryCard');
  const hudEl = document.querySelector('.hud-bottom-right');
  const subRect = subEl?.getBoundingClientRect();
  const overlapPx2 =
    rectOverlap(subRect, telEl?.getBoundingClientRect()) +
    rectOverlap(subRect, hudEl?.getBoundingClientRect());

  const profile = await api.getMemoryProfile();
  return {
    hooksCount: requiredHooks.length,
    viewport: [window.innerWidth, window.innerHeight],
    voiceLangMode: api.getVoiceLangMode(),
    subtitle: api.getCurrentSubtitle(),
    overlapPx2,
    memoryProfile: profile,
  };
})();
```

---

## 6. 零停机 / 秒级应急降级与一键回滚手册

### 6.1 Level 1：零停机热回滚 `prompts/persona.txt` 或在线关闭 `L2` RAG（`< 1s`，免重启进程）

因 `llm_client.py` 按请求动态读取 `prompts/persona.txt` 与 `config/llm_config.json`，通过**同目录临时文件 + 原子 `mv`** 可在不中断 `:8790` 与 `:18761` 的情况下秒级生效：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
# 1) 原子热回滚 prompts/persona.txt 至修改前备份
cp -p Megumin_Live2D_Studio/data/backups/task2_baseline/prompts__persona.txt.bak \
      Megumin_Live2D_Studio/prompts/.persona.txt.rollback
mv Megumin_Live2D_Studio/prompts/.persona.txt.rollback \
   Megumin_Live2D_Studio/prompts/persona.txt

# 2) 清空当前短期对话滑窗，消除旧回复风格锚定（保留 L1 长期画像）
curl --noproxy 127.0.0.1 -fsS -X DELETE 'http://127.0.0.1:8790/api/chat/history?scope=session'
```

若需在不重启 `:8790` 的前提下临时热关闭 `L2` 轻 RAG（前提是启动时未在进程环境变量强行固定 `LLM_RAG_ENABLED=1`）：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import json, pathlib

cfg_path = pathlib.Path("Megumin_Live2D_Studio/config/llm_config.json")
tmp_path = pathlib.Path("Megumin_Live2D_Studio/config/.llm_config.json.tmp")
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
cfg["rag_enabled"] = False
tmp_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
tmp_path.replace(cfg_path)
print("HOT_DISABLE_RAG_OK: rag_enabled=False")
PY
```

### 6.2 Level 2：环境变量级秒级降级（仅重启 `:8790` 网关，保留 `:18761` MLX 模型热驻留）

先执行 §2.1 停止 `:8790` `server.py`，再按故障现象任选一种应急降级模式启动：

```bash
# 场景 A：上游第三方中转网关不支持多条 system 消息 -> 切换为单首部 system 合并模式
cd /Users/aqua_night/codex_project/Megumin_Live2D
LLM_RAG_INJECT_MODE=merge_system ./Megumin_Live2D_Studio/start.sh
```

```bash
# 场景 B：磁盘异常或需完全绕过 SQLite 与轻 RAG -> 秒级退回纯内存滑窗 + 纯静态 L0 模式
cd /Users/aqua_night/codex_project/Megumin_Live2D
LLM_RAG_ENABLED=0 LLM_MEMORY_BACKEND=memory ./Megumin_Live2D_Studio/start.sh
```

### 6.3 Level 3：文件级完整恢复至 Task 1 已验收基线

当需要彻底撤销 Task 2 全部代码与配置变更时，先按 §2.1 停止 `:8790` `server.py`，再执行以下原子恢复与回归测试：

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, json, pathlib, shutil

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D/Megumin_Live2D_Studio")
backup_dir = root / "data/backups/task2_baseline"
manifest = json.loads((backup_dir / "manifest.sha256.json").read_text(encoding="utf-8"))

for rel, meta in manifest.items():
    bak = backup_dir / meta["backup_file"]
    raw = bak.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["sha256"], f"Backup checksum mismatch: {bak}"
    dst = root / rel
    tmp = dst.parent / (".rollback." + dst.name)
    shutil.copy2(bak, tmp)
    tmp.replace(dst)

for extra_rel in ("rag_retriever.py", "scripts/build_knowledge.py"):
    p = root / extra_rel
    if p.is_file():
        p.unlink()

for extra_test in sorted((root / "tests").glob("test_task2_*.py")):
    extra_test.unlink()

print("TASK2_FULL_FILE_ROLLBACK_OK:", len(manifest), "baseline files restored")
PY
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover \
  -s Megumin_Live2D_Studio/tests -p "test_task1_*.py" -v
```
