# Task 13：惠惠桌宠 L4 全场景无条件出声、看图与对话 Token 消耗深度削峰（80%+ 省费）与热路径 10x–100x 性能优化 验收清单

本清单与 [spec.md](spec.md) 的 `AC00..AC11` 严格 `1:1` 同序且映射规则一致，配合 [design.md](design.md) 与 [tasks.md](tasks.md) 执行。当前处于 **实施验收归档态（`2026-12-16`）**，全部 `12` 项 `AC00..AC11` 均已实测通过并勾选 `[x]`。

- [x] AC00 四文件计划完整性、`128` 只读锚点、Xcode 26 工具链与九道计划门禁自检
  - **映射规则**：计划文件规范
  - **验证方式**：实跑 [tasks.md](tasks.md) 中 `T13_00_GATE` 及历史 `T12-00`..`T4-00` 共九道只读计划门禁脚本。
  - **执行环境与前置条件**：工作目录 `/Users/aqua_night/codex_project/Megumin_Live2D`，显式注入 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer`，全程只读不写业务文件。
  - **预期输出**：九道门禁全部退出码 `0`，末行打印 `ALL_9_PLAN_GATES_OK`。
  - **实测日期与结果**：`2026-12-16` 通过：九道计划门禁全部退出码 `0`，打印 `T13_00_AC00_PLAN_GATE_OK`（`phase=implementation readonly_anchors=128 handoff_rows=24 unchecked_acs=0 backups=14 git_new_commits=0`）与 `ALL_9_PLAN_GATES_OK`。
  - **证据路径**：[tasks.md](tasks.md)、[spec.md](spec.md)、[design.md](design.md)、[checklist.md](checklist.md)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer Megumin_Live_Playground/.venv_qwen/bin/python - <<'AC00_ALL_GATES_PY'
import pathlib, re, subprocess

root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
py = str(root / "Megumin_Live_Playground/.venv_qwen/bin/python")
gates = [
    ("doc/task13/tasks.md", "T13_00_GATE"),
    ("doc/task12/tasks.md", "T12_00_GATE"),
    ("doc/task11/tasks.md", "T11_00_GATE"),
    ("doc/task10/tasks.md", "T10_00_GATE"),
    ("doc/task9/tasks.md", "T9_00_GATE"),
    ("doc/task8/tasks.md", "T8_00_GATE"),
    ("doc/task7/tasks.md", "T7_00_GATE"),
    ("doc/task6/tasks.md", "T6_00_GATE"),
    ("doc/task4/tasks.md", "PY"),
]
for rel, tag in gates:
    txt = (root / rel).read_text(encoding="utf-8")
    m = re.search(rf"<<'{tag}'\n([\s\S]*?)\n{tag}\n", txt)
    assert m is not None, f"missing heredoc {tag} in {rel}"
    r = subprocess.run([py, "-"], input=m.group(1), text=True, capture_output=True)
    assert r.returncode == 0, f"{rel} ({tag}) failed:\n{r.stdout}\n{r.stderr}"
    print(f"PASS {rel}: {r.stdout.strip().splitlines()[-1]}")
print("ALL_9_PLAN_GATES_OK")
AC00_ALL_GATES_PY
```

- [x] AC01 `task13_baseline/` 只读备份、`128` 只读锚点、`realtime_hub.py < 800` 行与安全契约门禁
  - **映射规则**：R01, R02
  - **验证方式**：运行 `suite_task13_perf_token_and_l4_voice.py` 基线与硬锁契约用例，校验 `task13_baseline/manifest.sha256.json`（`>= 12` 份 `0o444` `.bak`，零 `.py`/零 `.env`）、`128` 处只读锚点、`realtime_hub.py < 800` 行、`48+23` 钩子、`23` 个 `#pet*` 静态 ID、`/data/*` 与 `/.env*` `404` 及正式三库只读 `4/7/4` 表。
  - **执行环境与前置条件**：已完成 `T13-01` 备份与 `T13-05` 测试套件落地。
  - **预期输出**：测试退出码 `0`，打印 `T13_AC01_HARDLOCKS_OK`。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python（`3.12.14` & `3.14.6`）退出码 `0`，打印 `T13_AC01_HARDLOCKS_OK`（`hub_lines=795 anchors=128`），`14` 份 `0o444` `.bak`、`/data/*` & `/.env*` `404` 与正式三库只读 `4/7/4` 表全部校验通过。
  - **证据路径**：`Megumin_Live2D_Studio/data/backups/task13_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac01_baseline_backups_128_anchors_and_security
```

- [x] AC02 `L4` 超级模式全天候随时允许出声（全屏视频/浏览器/游戏/后台音频）、静音锁联动与看屏菜单状态项
  - **映射规则**：R03
  - **验证方式**：在 Swift XCTest、Python 联调与 `jsc` 中测试 `.L4` 在全屏视频（`policy.video="silent_bubble"`）、全屏浏览器/IDE、窗口媒体及预置 `silent_bubble`/`global_muted=true` 切入 `L4` 时的无条件 `allow_voice` / `should_speak == True` 行为，验证看屏子菜单 `fs.allL4` 项与 `ensurePetAudioContextAwakeForSpeech` 唤醒。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + 双 Python + `jsc`。
  - **预期输出**：所有测试 `rc=0`，`L4` 下任意场景 `should_speak == True` 且静音锁自动解除。
  - **实测日期与结果**：`2026-12-16` 通过：Swift XCTest 与双 Python + `jsc` `test_ac02_l4_unconditional_voice_across_video_fullscreen_and_audio_resume` 全绿，全屏视频/浏览器/IDE/窗口媒体均返回 `should_speak=True` 且 `L4` 自动解除静音并唤醒 `AudioContext`。
  - **证据路径**：[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)、[StatusBarController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/StatusBarController.swift)、[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)、[index.html](../../Megumin_Live2D_Studio/index.html)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter "PerceptionProactiveAndHabitTests|MenuStatusBarAndRegionCaptureTests"
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac02_l4_unconditional_voice_across_video_fullscreen_and_audio_resume
```

- [x] AC03 看屏图像单瓦片分辨率分级（`768px`/`896px` vs 按需 `1440px`）、静态帧零视觉请求复用与紧凑视觉输出
  - **映射规则**：R04
  - **验证方式**：在 Swift `PerceptionProactiveAndHabitTests` 与 Python `suite_task13` 中验证 `L4` 自动截帧 `<= 768px` / `<= 220KB`、按需截屏 `1440px`、同窗口 `frameDiffScore < 0.018` 静态帧免传图零视觉调用续接吐槽，以及 `HydrogenVisionClient` `proactive_compact=True`（`maxOutputTokens=320`）。
  - **执行环境与前置条件**：Swift XCTest + 临时隔离 SQLite + Mock 连接池。
  - **预期输出**：测试退出码 `0`，静态帧 `0` 次图像上传与 `0` 次视觉请求，显式带图请求紧凑增量解析正常。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `PerceptionProactiveAndHabitTests` 与双 Python `test_ac03_single_tile_tiering_static_frame_vision_reuse_and_compact_vision` 全绿，静态帧 `0` 次视觉调用成功续接吐槽，带图请求稳定走 `maxOutputTokens=320`。
  - **证据路径**：[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)、[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、`Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter PerceptionProactiveAndHabitTests
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac03_single_tile_tiering_static_frame_vision_reuse_and_compact_vision
```

- [x] AC04 主动吐槽紧凑人设 `PROACTIVE_COMPACT_PERSONA_TEXT` 前缀缓存与 Gemini 档位单通多模态直出
  - **映射规则**：R05
  - **验证方式**：核验常规 `/api/chat` 的 `messages[0]["content"] == persona.txt` 逐字节不变、`deepseek` 主动看图吐槽人设 `<= 1,300` 字（缩减 `> 80%`）且非系统消息保持 `7` 条，以及 `gemini_flash`/`gemini_hydrogen` 带图主动吐槽单次多模态请求直出分段与异常安全回退。
  - **执行环境与前置条件**：隔离测试环境 + Mock 连接池，零外网调用。
  - **预期输出**：测试退出码 `0`，Gemini 档位带图主动吐槽仅发起 `1` 次上游请求。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `test_ac04_compact_proactive_persona_and_gemini_single_pass_multimodal` 全绿；常规对话保持 `persona.txt` 不变，`PROACTIVE_COMPACT_PERSONA_TEXT` `1,131` 字（`-84.7%`），`gemini_flash`/`gemini_hydrogen` 单通 `1` 次请求直出且杂讯自愈/500 安全回退全通。
  - **证据路径**：[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、`Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac04_compact_proactive_persona_and_gemini_single_pass_multimodal
```

- [x] AC05 常规对话高召回工具路由、`json_object` 快车道、旧历史/装扮块瘦身、三重看屏记忆去重与 L4 延后 L2 整合
  - **映射规则**：R06
  - **验证方式**：测试纯闲聊/看球接话/换装回合走 `tools=None` + `response_format={"type":"json_object"}` 快车道，验证覆盖全部 `10` 个工具的口语测试集 `100%` 命中目标工具定义；验证 `25` 轮历史条数不变但旧轮次字符显著缩减、同一看屏观察不跨层重复堆叠，且 `L4` 连拍期间暂缓云端 `8192`-Token L2 整合。
  - **执行环境与前置条件**：进程内隔离 Studio 实例 + 临时 SQLite 三库。
  - **预期输出**：测试退出码 `0`，`10/10` 工具零漏召回，闲聊快车道零工具冗余。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `test_ac05_high_recall_tool_router_json_fastlane_and_context_dedup` 全绿，`10/10` 工具口语召回 `100%`、闲聊快车道零工具冗余、`25` 轮旧助手去冗余与三重记忆去重、`L4` 延后并在切离 `L4` 后触发云端 L2 整合均验证通过。
  - **证据路径**：[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、[server.py](../../Megumin_Live2D_Studio/server.py)、`Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac05_high_recall_tool_router_json_fastlane_and_context_dedup
```

- [x] AC06 全栈本地热路径加速（`SCShareableContent` 缓存、`ImageIO` 编码、`L4` OCR 跳过、`sanitize_agent_text` LRU、TTS 流式排空）
  - **映射规则**：R07, R08
  - **验证方式**：运行 Swift `PerceptionProactiveAndHabitTests` 与 Python `suite_task13` 热路径基准测试，验证 `SCShareableContent` 缓存与切换失效、`.L4` 视频帧跳过阻塞 OCR（IDE 报错仍检出）、`sanitize_agent_text` 缓存加速 `>= 20×`（脱敏结果 `100%` 等价）、`.env` `STAT_MTIME_CACHE` 命中及 `/api/synth/qwen/stream` 流式零丢包排空。
  - **执行环境与前置条件**：`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` Swift XCTest + 双 Python。
  - **预期输出**：全部热路径性能与一致性断言 `rc=0`。
  - **实测日期与结果**：`2026-12-16` 通过：Swift `PerceptionProactiveAndHabitTests` 与双 Python `test_ac06_hotpath_lru_sanitize_mtime_cache_and_tts_stream_drain` 全绿，`sanitize_agent_text` 实测加速 `79.9x`（Py 3.12）/ `78.0x`（Py 3.14），`STAT_MTIME_CACHE` `50 -> 1` 次读盘，TTS 流式代理零丢包且 `setblocking <= 1`。
  - **证据路径**：[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift)、[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、[server.py](../../Megumin_Live2D_Studio/server.py)。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter PerceptionProactiveAndHabitTests
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac06_hotpath_lru_sanitize_mtime_cache_and_tts_stream_drain
```

- [x] AC07 平衡 JSON 包络提取自愈、主动触发负载应用身份自包含与无头 Swift 菜单单测零 `SIGTRAP`
  - **映射规则**：R09
  - **验证方式**：测试首尾夹杂杂讯与围栏的模型返回被 `extract_balanced_segments_json` 一次自愈提取（`retried == False`）；测试不调 `/api/perception/screen` 时 `ProactiveTriggerPayload` 自包含 `appName`/`bundleId` 准确落入真实 `scene_key`；在无 WindowServer 沙盒与宿主机下运行 `MenuStatusBarAndRegionCaptureTests`。
  - **执行环境与前置条件**：双 Python + 沙盒/宿主机 Swift XCTest。
  - **预期输出**：测试全部 `rc=0`，零二次重试、零场景丢失、零数组越界崩溃。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python `test_ac07_balanced_json_self_heal_and_self_contained_trigger_scene`（同步与流式均 `retried=False`、`scene_key=com.colliderli.iina:video` 准确归档）与宿主机/无头沙盒 `MenuStatusBarAndRegionCaptureTests` 全部零崩溃通过。
  - **证据路径**：[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)、[PetContracts.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift)、`Megumin_Desktop_Pet/Tests/MeguminDesktopPetTests/MenuStatusBarAndRegionCaptureTests.swift`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac07_balanced_json_self_heal_and_self_contained_trigger_scene
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet --filter MenuStatusBarAndRegionCaptureTests
```

- [x] AC08 「`11` 张看图 + `1` 段对话」全链路 Token 消耗削减基准（原始削减 `>= 65%`，等效计费削减 `>= 80%`）
  - **映射规则**：R10
  - **验证方式**：运行 `suite_task13` 中可复现的 `11` 帧看球连拍（`7` 动态帧 + `4` 静态帧）+ `1` 轮 `25` 轮历史背景用户跟进对话基准测试，输出对比报告并硬断言原始总字符/Token 降幅 `>= 65%`、等效计费 Token 降幅 `>= 80%`。
  - **执行环境与前置条件**：隔离测试实例 + 定量 Token 计量连接池。
  - **预期输出**：测试退出码 `0`，打印精确前后 Token 账单且满足 `>= 65%` / `>= 80%` 硬阈值。
  - **实测日期与结果**：`2026-12-16` 通过：Task 12 基线 `23` 次调用 / `104,005` 原始与计费 tok；Task 13 DeepSeek `19` 次调用 / `27,013` 原始 tok（**-74.0%**）/ `15,795` 计费 tok（**-84.8%**）；Task 13 Gemini（`gemini_flash`）含图单通+闲聊 `8` 次（`<= 9`）+ `4` 次零视觉静态续接 = 总 `12` 次（`-47.8%`）/ `27,556` 原始 tok（**-73.5%**）/ `16,339` 计费 tok（**-84.3%**），双档均超额满足 `>= 65%` / `>= 80%`。
  - **证据路径**：`Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac08_eleven_images_plus_one_chat_token_reduction_benchmark
```

- [x] AC09 跨端状态机一致性回归（`L4 <-> 专注静音` 双向互锁、`AudioContext` 唤醒、双通道流式稳定性）
  - **映射规则**：R03, R06, R09
  - **验证方式**：通过裸 `jsc` + Python + Swift 联合验证 `L4` 与 `专注静音` 状态切换互锁、前端 `AudioContext` 挂起恢复、以及工具回合与快车道闲聊交替时的流式分段输出一致性。
  - **执行环境与前置条件**：macOS `jsc` + 双 Python + Swift XCTest。
  - **预期输出**：全部跨端一致性断言 `rc=0`。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python + 裸 `jsc` `test_ac09_cross_end_l4_mute_interlock_and_streaming_stability` 与 Swift 互锁单测全部通过，无死锁、无幽灵静音，快车道/工具回合交替流式输出稳定。
  - **证据路径**：[index.html](../../Megumin_Live2D_Studio/index.html)、[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py)、`Megumin_Live2D_Studio/tests/suite_task13_perf_token_and_l4_voice.py`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest -v Megumin_Live2D_Studio.tests.suite_task13_perf_token_and_l4_voice.TestTask13PerfTokenAndL4Voice.test_ac09_cross_end_l4_mute_interlock_and_streaming_stability
```

- [x] AC10 独立端口 `:8791` + `/tmp` 隔离三库真机 `MeguminDesktopPet.app` E2E 与正式环境零扰动
  - **映射规则**：R02, R11
  - **验证方式**：重打包 `MeguminDesktopPet.app`，在 `:8791` + `/tmp` 隔离三库 + 独立 `MEGUMIN_USER_DEFAULTS_SUITE` 下执行真机 E2E（验证全屏视频场景下 `L4` `should_speak == true`、省流看图续接、免点气泡省流对话与 `SIGTERM` 优雅退出），测试前后对比在线 `:8790`/`:18761` PID 与正式三库 SHA-256。
  - **执行环境与前置条件**：宿主机 `macOS 26.5.1` GUI 会话，在线 `:8790` 与 `:18761` 保持运行不中断。
  - **预期输出**：`:8791` 真机 E2E 全部通过并干净清理；在线 `:8790` 与 `:18761` PID 未变且健康响应 `200`；正式三库 SHA-256 零变化。
  - **实测日期与结果**：`2026-12-16` 通过：重编签名 `MeguminDesktopPet.app`（`2,938,592B`, SHA-256 `ef2359f78bfbcfbe...`, `codesign --verify --deep --strict` `rc=0`）；`:8791` 真机 E2E 全通、`SIGTERM rc=0`（`22ms`）且 `/tmp` 与 `:8791` 干净回收；在线 `:8790`（PID `67820`, `/api/status` `200`）与 `:18761`（PID `42204`, `/health` `200`）及正式三库 SHA-256 零字节变动。
  - **证据路径**：`Megumin_Desktop_Pet/build/MeguminDesktopPet.app`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:8790 -iTCP:18761 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8790/api/health | head -c 200 && echo
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:18761/health | head -c 200 && echo
```

- [x] AC11 双 Python 全量回归（`233 + 39 + 10 + 6 + 7 + Task13`）、Swift XCTest、`8` 裸 `jsc -m`、九道门禁与第 `25` 份交接归档
  - **映射规则**：R11, R12
  - **验证方式**：双 Python 全量运行 `14` 份 `test_*.py` 与 `suite_task{9,10,11,12,13}*.py`，运行全部 Swift XCTest 与 `8` 模块 `jsc -m`；核验 [README.md](../../README.md) 顶部与中部目录表同步、[project-config.md](../project-config.md) 与 `doc/handoffs/` 第 `25` 行归档落盘，复跑 `AC00` 九道门禁与 `git rev-list` 零新提交检查。
  - **执行环境与前置条件**：全部业务阶段 `T13-01..T13-07` 已完成。
  - **预期输出**：全部测试与九道门禁退出码 `0`，`git` 基线 `1fcb5d8` 零新提交。
  - **实测日期与结果**：`2026-12-16` 通过：双 Python 全量回归 `304×2`（`[233+39+10+6+7+9]×2`）+ 宿主机 Swift `97/97`（合计 `705/705 OK`）、`8/8` 裸 `jsc -m`、九道门禁 `ALL_9_PLAN_GATES_OK` 全部 `rc=0`，第 `25` 份交接归档与 `README.md`/`project-config.md` 同步完成，`git rev-list 1fcb5d8..HEAD --count == 0`。
  - **证据路径**：[README.md](../../README.md)、[project-config.md](../project-config.md)、[doc/handoffs/README.md](../handoffs/README.md)、`doc/handoffs/2026-12-16-task13-implemented.md`。

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
git rev-list 1fcb5d875a66a8a5e3cfac8c20a1ae376cda84bc..HEAD --count
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path Megumin_Desktop_Pet
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py'
/Users/aqua_night/.local/bin/python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py'
```
