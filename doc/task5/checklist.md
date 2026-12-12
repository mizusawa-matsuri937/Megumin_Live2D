# Task 5：音频零失步口型修复、端到端亚秒级流式对话与 120fps 零 GC 渲染 验收记录

验收输入与预期见 [spec.md](spec.md)，设计见 [design.md](design.md)，阶段见 [tasks.md](tasks.md)，热重载/在线验收/回滚见 [runbook.md](runbook.md)。本清单与 `spec.md` `AC00..AC13` 严格 1:1 同序；证据分层：**L0** 方案与备份门禁（`AC00`）、**L1** 离线标准库/静态门禁（`AC01`、`AC12`）、**L2** 裸 `jsc -m` 与进程内假套接字单测（`AC02..AC11`）、**L3** 宿主机真实 `deepseek-chat` + MLX `8bit` + Chrome `1440×900` 与人工截图目视复核（`AC13`）。截至 `2026-12-12`，全部 `14` 项验收标准（`AC00..AC13`）均已实测通过并如实回填分层证据。

- [x] AC00 · 方案五文件、基线备份与只读门禁
  - **映射规则**：计划文件规范
  - **验证方式**：执行 [tasks.md](tasks.md) `T5-00` 门禁脚本（下方命令从 `tasks.md` 提取同一脚本运行，避免两份副本漂移）：五文件结构/映射/生命周期、代码块 `zsh -n` 与双 Python `compile`、`jsc` 模块语法、`json.loads`、Mermaid 类型、链接/占位符/密钥扫描、`14` 份备份与清单一致、SQLite 快照 `0o444` + `integrity_check`、`46` 处只读锚点、`13` 条历史交接行、无 `.git`、恰好 `8` 个 `js/*.js`。
  - **执行环境与前置条件**：宿主机 `zsh`，`.venv_qwen`（`3.12.14`）与 `python3`（`3.14.6`）、macOS `jsc`；只读，不启动服务，不读 `.env`。
  - **预期输出**：末行 `T5_00_AC00_PLAN_GATE_OK docs=5 rules=19 acs=14 stages=8 backups=14 studio_changed=0 readonly_anchors=46 handoff_rows=13 blocks={...}`，退出码 `0`（Phase 2 开始后 `studio_changed` 将大于 `0`，属预期）。
  - **实测日期与结果**：`2026-12-12` `T5-00` 备份实跑：`TASK5_BASELINE_BACKUP_OK`（`11` 份源码）+ 追加 `3` 份旧测试，清单 `14` 项、SHA-256 `fc9bbe8b2eb73bd74544f1f401069297b7c720b0a63fa3dab99b6990e31e0786`；`TASK5_SQLITE_SNAPSHOT_OK: memory.sqlite3.pre_task5.bak bytes=184320 mode=0o444 integrity=ok sha256=8ff4a8f7edc9f26bd5d7ea61a27ad5367bcb508245b920cbb686c3aab2411842`；生产 `:8790` PID `47672`、`:18761` PID `74371` 未触碰。`2026-12-12` `verifier` 独立审计（board `#17`–`#19`）：第 1 轮检出 `3` 项文档缺陷（R06/AC05 与 design `preShaperScaleNode` 不一致、备份数 `11` vs `14`、R01 白名单缺 `3` 份旧测试），修复后复跑本命令 `T5_00_AC00_PLAN_GATE_OK docs=5 rules=19 acs=14 stages=8 backups=14 studio_changed=0 readonly_anchors=46 handoff_rows=13`（退出码 `0`），独立脚本输出 `AC00_TASK5_VERIFIER_GATE_OK`，判定 **AC00 PASS**。
  - **planner 自检输出**：见本节末尾「自检记录」。
  - **证据路径**：`doc/task5/`、`Megumin_Live2D_Studio/data/backups/task5_baseline/manifest.sha256.json`、`Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task5.bak`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import pathlib, re, subprocess
root = pathlib.Path("/Users/aqua_night/codex_project/Megumin_Live2D")
txt = (root / "doc/task5/tasks.md").read_text(encoding="utf-8")
m = re.search(r"<<'T5_00_GATE'\n([\s\S]*?)\nT5_00_GATE\n", txt)
assert m, "T5-00 gate script not found in tasks.md"
r = subprocess.run([str(root / "Megumin_Live_Playground/.venv_qwen/bin/python"), "-"], input=m.group(1), text=True, cwd=str(root))
raise SystemExit(r.returncode)
PY
```

- [x] AC01 · 边界、标准库、`8` 模块 `jsc -m`、零危险 HTML 与基线契约
  - **映射规则**：R01, R02
  - **验证方式**：双 Python `py_compile` + `sys.stdlib_module_names` 导入扫描；`8/8` 裸 `jsc -m`；危险 HTML API 静态扫描；`test_ac01_*`（`/api/model` `19×9` 与 `00_Skill_02 == "爆裂虚脱"`、`/api/llm/config` 8 键、敏感路径 `404`、`40` 个钩子名、`46` 处锚点）。
  - **执行环境与前置条件**：`T5-01..T5-06` 完成；离线、不启动服务。
  - **预期输出**：`STDLIB_ONLY_OK` 两行、`8` 次 `jsc` 退出码 `0`、危险 API 计数 `0`、`test_ac01_*` 全部 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L1 离线单测 + 静态门禁，board `#25`、`#38`）：`.venv_qwen`（`3.12.14`）与 `python3`（`3.14.6`）全部 `.py` 编译且零非标准库导入；`8/8` `js/*.js` 裸 `jsc -m` 输出 `JSC_8_OF_8_OK`；危险 HTML API 扫描 `0` 命中；`46/46` 只读/历史锚点 SHA-256 零改动；`40/40` `__MEGUMIN_STUDIO__` 方法、`19×9`（`00_Skill_02 == "爆裂虚脱"`）、`8` 键 `emotions` 与敏感路径 `404` 全过。
  - **证据路径**：`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac01_*`）、board `#25`、`#38`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
for py_exe in Megumin_Live_Playground/.venv_qwen/bin/python python3; do
  "$py_exe" - <<'PY'
import ast, pathlib, py_compile, sys
studio = pathlib.Path("Megumin_Live2D_Studio")
local = {p.stem for p in studio.glob("*.py")} | {"server", "llm_client", "memory_store", "rag_retriever"}
bad = []
for p in sorted(studio.rglob("*.py")):
    if "__pycache__" in p.parts or "backups" in p.parts:
        continue
    py_compile.compile(str(p), doraise=True)
    for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else ([node.module] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else [])
        for n in names:
            top = n.split(".")[0]
            if top not in sys.stdlib_module_names and top not in local:
                bad.append((str(p), n))
assert not bad, bad
print("STDLIB_ONLY_OK", sys.version.split()[0])
PY
done
for esm_mod in audio-dynamics choreography-director dialogue-controller lipsync-engine live2d-stage motion-choreography physics-engine tts-audio-bus; do
  /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc -m "Megumin_Live2D_Studio/js/${esm_mod}.js"
done
grep -c -E 'innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment' Megumin_Live2D_Studio/index.html Megumin_Live2D_Studio/js/audio-dynamics.js Megumin_Live2D_Studio/js/choreography-director.js Megumin_Live2D_Studio/js/dialogue-controller.js Megumin_Live2D_Studio/js/lipsync-engine.js Megumin_Live2D_Studio/js/live2d-stage.js Megumin_Live2D_Studio/js/motion-choreography.js Megumin_Live2D_Studio/js/physics-engine.js Megumin_Live2D_Studio/js/tts-audio-bus.js || true
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac01 -v
```

- [x] AC02 · `B1` 预取不重建 `AudioContext`、拆除唤醒等待者、`waitForPlaybackEnd` 不早退
  - **映射规则**：R03
  - **验证方式**：`test_ac02_*` 裸 `jsc -m` 假 `AudioContext` 计数 `ensureAudioReady` / `_verifyAndHealAudioContext` 调用、teardown 前等待者唤醒、三条件 resolve。
  - **执行环境与前置条件**：`T5-01` 完成。
  - **预期输出**：播放期自愈调用 `0` 次、`AudioContext` 实例不变、挂起 Promise `0` 个；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 裸 `jsc -m` 离线单测，board `#22`、`#25`、`#38`）：`test_ac02_*` 在双 Python 下 `OK`；播放中 `synthesizeWav()` 零调用 `ensureAudioReady`/`_verifyAndHealAudioContext`，`_teardownCurrentAudioContext()` 先唤醒等待者（`0` 死锁），`waitForPlaybackEnd()` 严格等待流结束 + WSOLA flush + `_audibleEndTime`。
  - **证据路径**：`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac02_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac02 -v
```

- [x] AC03 · `B2` 看门狗仅首启/恢复时 `>= 220ms` 零前进检测、HTML5 池每次手势重新解锁
  - **映射规则**：R04
  - **验证方式**：`test_ac03_*` 假时钟（卡顿但时钟前进 / 首启零前进 `>= 220ms`）与 `MockAudio` 池属性检查；并复核对齐后的 `test_tts_low_latency.py` `test_03`、`test_07`。
  - **执行环境与前置条件**：`T5-01`、`T5-06` 完成。
  - **预期输出**：已前进时钟零降级；`_needsClockCheck` 且零前进 `>= 220ms` 才降级；`src` 移除 + `load()`；每次 `unlockAudio()` 预热全部空闲元素；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测 + E2E 后 `#37` `_unlockInFlightEls` & `cleanupUnlock` 加固复跑，board `#25`、`#37`、`#38`）：`test_ac03_*` 与对齐后的 `test_tts_low_latency.py` `test_03`、`test_07`（Reg1/Reg4）在双 Python 下全绿。
  - **证据路径**：`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac03_*`）、`Megumin_Live2D_Studio/tests/test_tts_low_latency.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac03 -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_tts_low_latency.py' -k test_03 -k test_07 -v
```

- [x] AC04 · `B3` 自适应起播缓冲与重锚 `2ms` 余弦斜坡
  - **映射规则**：R05
  - **验证方式**：`test_ac04_*` 记录首块 `start()` 时间与重锚边界样本；复核对齐后的 `test_tts_low_latency.py` `test_02`。
  - **执行环境与前置条件**：`T5-01`、`T5-06` 完成。
  - **预期输出**：`speedRate 1.14 → 0.068s`、`1.00 → 0.032s`；重锚边界 `48` 采样余弦斜坡、边界差分峰值不超过块内峰值；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测，board `#22`、`#25`、`#38`）：`computeInitialLeadSec` 与 `applyCosineMicroRamp`（`48` 采样 @`24kHz`）经 `test_ac04_*` 与对齐后的 `test_tts_low_latency.py:test_02` 双 Python 实测全绿。
  - **证据路径**：`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac04_*`）、`Megumin_Live2D_Studio/tests/test_tts_low_latency.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac04 -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_tts_low_latency.py' -k test_02 -v
```

- [x] AC05 · `B4` 单源 `24kHz` 双分支图、软膝曲线一致性与 `replayAudio` 隔离
  - **映射规则**：R06
  - **验证方式**：`test_ac05_*` 假 WebAudio 记录节点/连线拓扑、`resampleFloat32` 调用计数、`buildSoftKneeWaveShaperCurve` 与 `applySoftKneeLimiterSample` 偏差、回放事件对 WebAudio 源的影响、`index.html` `#replayAudio` 属性；复核对齐后的 `test_task4_exhausted_and_audio_dynamics.py` `test_11`。
  - **执行环境与前置条件**：`T5-02`、`T5-06` 完成。
  - **预期输出**：每段源节点 `1`、`AudioBuffer` `sampleRate === 24000`、重采样 `0` 次；拓扑与 R06 一致（含 `preShaperScaleNode` `0.25`）且两入口同构；`buildSoftKneeWaveShaperCurve(4097, 4.0)` 长度 `4097`、最大偏差 `< 0.02 dB`、`oversample === '2x'`；WebAudio 源 `stop()` `0` 次；`preload="none"`；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测 + L3 真机复验，board `#22`、`#25`、`#38`、`#40`）：`buildSoftKneeWaveShaperCurve(4097, 4.0)` 全范围最大偏差 `0.000021 dB`；单源 `24kHz` 双分支图与 `test_task4_exhausted_and_audio_dynamics.py:test_11` 全绿；`#replayAudio preload="none"` 核验通过且真机 Turn 1 实测 `replayPauseFired=true → replayPauseKilledAudio=false`。
  - **证据路径**：`Megumin_Live2D_Studio/js/audio-dynamics.js`、`Megumin_Live2D_Studio/js/lipsync-engine.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac05_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac05 -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task4_exhausted_and_audio_dynamics.py' -k test_11 -v
```

- [x] AC06 · `B5` `blockSize` 锁定、`B6` 延迟公式与 HTML5 零延迟、`B7` 起音常量与标定
  - **映射规则**：R07, R08, R09
  - **验证方式**：`test_ac06_*`（`blockSize` 写入计数、`delayTime` 三组输入、HTML5 镜像连线、常量读取）；复核对齐后的 `test_task2_rag_eval_matrix.py` `test_14`（`172` / `232` / `0.232`）。
  - **执行环境与前置条件**：`T5-02`、`T5-06` 完成。
  - **预期输出**：`blockSize === 256` 且运行期写入 `0` 次；`delayTime` 精确等于公式；HTML5 路径不连 `netSyncDelayNode`；常量与 R09 一致；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测 + `#37` `!usingExternal` 加固 + L3 真机实测 `analysisDelayMs=125` = `173 - 48`，board `#25`、`#37`、`#38`、`#40`）：`test_ac06_*` 与对齐后的 `test_task2_rag_eval_matrix.py:test_14` 双 Python 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/js/lipsync-engine.js`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac06_*`）、`Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac06 -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task2_rag_eval_matrix.py' -k test_14 -v
```

- [x] AC07 · `B8` 舞台口型首帧到位、平滑归零与闭眼保护
  - **映射规则**：R10
  - **验证方式**：`test_ac07_*` 裸 `jsc -m` 调用 `computeLipSyncMouthOpenY` 与桩 `coreModel` 的 `_applyLipSync` 逐帧序列。
  - **执行环境与前置条件**：`T5-05` 完成。
  - **预期输出**：首帧 `PARAM_MOUTH_OPEN_Y >= 0.8 × 0.9`；释放单调收敛至 `0`；`00_Skill_02` 闭眼参数不变；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测，board `#24`、`#25`、`#38`）：`test_ac07_*` 双 Python 全绿，起音序列实测 `[0.9, 0.6, 0.135, 0.02, 0.001, 0]` 无二次衰减且 `00_Skill_02` 闭眼保护完好（真机 Run 1 `t > 3.33s` `PARAM_EYE_L/R_OPEN = 0.005, PARAM_LIGHT = 0`）。
  - **证据路径**：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac07_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac07 -v
```

- [x] AC08 · 增量段落解析器与 `POST /api/chat/stream` NDJSON 协议
  - **映射规则**：R11, R12
  - **验证方式**：`test_ac08_*`（任意字节边界切分的 SSE 喂入、与同步解析逐键比对、`mock` 与本地桩上游的假套接字流式请求、中途断开、双重失败兜底、错误脱敏）。
  - **执行环境与前置条件**：`T5-03` 完成；临时隔离 SQLite（不触正式库）。
  - **预期输出**：段落即闭即出且与同步结果一致；响应头与事件序列符合 [design.md](design.md) §3.2；断开时 `append_turn` `0` 次；兜底 `0` 个 `segment` 且持久化行为与 `POST /api/chat` 相同；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测 + L3 真机全 7 轮均走 `POST /api/chat/stream` 0 兜底，board `#23`、`#25`、`#38`、`#40`）：`test_ac08_*` 双 Python 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac08_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac08 -v
```

- [x] AC09 · 前端流式消费、`clause0a/0b` 微切与同会话续播
  - **映射规则**：R13
  - **验证方式**：`test_ac09_*` 裸 `jsc -m`：`splitFirstSegmentClause` 边界表、`parseNdjsonStreamChunk` 半行/CRLF、假 fetch NDJSON + 假总线驱动 `DialogueController`（`404` 回退、兜底 `done`、中途 `interrupt()`）。
  - **执行环境与前置条件**：`T5-02`、`T5-04` 完成。
  - **预期输出**：微切结果确定且拼接还原；`clause0a` `streaming_interval === 0.25`、`clause0b` 携带同一 `continuationToken`、`onAudioStart` 只触发 `1` 次、动作切换 `0` 次；段 `1..K-1` 单锁空闲时预取；兜底只渲染 `zh`；打断后流/预取全部取消、`turnId` 递增；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测 + 跨模块真实 `DialogueController`+`MeguminTTSAudioBus`+`MeguminLipSyncEngine` 集成复测 `ALL_HTML5_REPRO_PASSED warnings=0`，board `#24`、`#25`、`#36`、`#38`）：`test_ac09_*` 双 Python 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/js/dialogue-controller.js`、`Megumin_Live2D_Studio/js/tts-audio-bus.js`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac09_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac09 -v
```

- [x] AC10 · `StatMtimeCache`、`KeepAliveHTTPSPool` 与 `HTTP/1.1` 帧控
  - **映射规则**：R14, R15
  - **验证方式**：`test_ac10_*`（缓存命中/失效/替换、`os.environ` 不含 `.env` 键、本地回环桩连接复用与陈旧重连、代理分流、非流式 `Content-Length` 与流式 `Connection: close`）；复跑 `test_task1_llm.py`、`test_task3_backend_rework.py` 确认零改动通过。
  - **执行环境与前置条件**：`T5-03` 完成；回环桩需宿主机端口绑定权限（board `#8`）。
  - **预期输出**：命中零重复解析、变更即生效；同桶复用 `1` 条套接字、陈旧连接重连 `1` 次；帧控符合 [design.md](design.md) §3.3；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测 + E2E 后 `#35` `KeepAliveHTTPSPool` 扩宽 `_STALE_CONN_ERRORS` / 复用 `408/502/503/504` 单次重试 / `Keep-Alive: timeout` 与 `_CS_IDLE`/`SSLSocket.pending()` 存活校验加固并锁入回归，board `#23`、`#25`、`#35`、`#38`）：`StatMtimeCache` 实测均值 `4.64 us`；`test_ac10_*`、`test_task1_llm.py`（`18/18`）、`test_task3_backend_rework.py`（`9/9`）在双 Python 下全绿；真机 `:8790` 实测 `http_version=11, keepalive_reused=true`。
  - **证据路径**：`Megumin_Live2D_Studio/llm_client.py`、`Megumin_Live2D_Studio/server.py`、`Megumin_Live2D_Studio/rag_retriever.py`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac10_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac10 -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task1_llm.py' -v
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task3_backend_rework.py' -v
```

- [x] AC11 · 120fps 零 GC（参数表、物理、WSOLA 池）与 HUD `30Hz` 节流
  - **映射规则**：R16, R17
  - **验证方式**：`test_ac11_*`（TypedArray 参数表、物理 `10000` 帧计时与热循环静态扫描、WSOLA `200` 块底层 `ArrayBuffer` 复用、假 DOM HUD 写入频率/阈值/折叠）。
  - **执行环境与前置条件**：`T5-02`、`T5-05` 完成。
  - **预期输出**：物理单帧均值 `< 0.15ms`；热循环 `0` 次 `toFixed`/对象字面量；WSOLA 缓冲复用；HUD `<= 30Hz`、`< 0.01` 不写、折叠 `0` 写；测试 `ok`。
  - **实测日期与结果**：`2026-12-12` 实测通过（L2 离线单测 + L3 真机 HUD 实测，board `#22`、`#24`、`#25`、`#38`、`#40`）：`physics-engine.js` `10000` 帧实测均耗 `0.0016ms/帧`（`< 0.15ms`）、`0` 次 `paramMap.get()`、`0` 次逐帧 `toFixed`/对象分配；`WsolaStreamer` `200` 块复用同一 `ArrayBuffer`（`0` 池重分配）；HUD 假 DOM `120Hz` 压测 `30 writes/s`、真机实测 `19.95–21.68 writes/s <= 30Hz`；`test_ac11_*` 双 Python 全绿。
  - **证据路径**：`Megumin_Live2D_Studio/js/live2d-stage.js`、`Megumin_Live2D_Studio/js/physics-engine.js`、`Megumin_Live2D_Studio/js/audio-dynamics.js`、`Megumin_Live2D_Studio/index.html`、`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`（`test_ac11_*`）

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_task5_streaming_and_zero_desync.py' -k ac11 -v
```

- [x] AC12 · 双 Python 全量回归、旧断言最小对齐范围与正式库零污染
  - **映射规则**：R02, R18
  - **验证方式**：正式库测试前后 SHA-256；`6` 份未授权改动测试与原值比对；`3` 份对齐文件的 diff 只落在 `test_02`、`test_03`、`test_07`、`test_11`、`test_14`；双运行时 `unittest discover`。
  - **执行环境与前置条件**：`T5-01..T5-06` 完成；宿主机（回环桩需端口绑定）。
  - **预期输出**：`UNTOUCHED_TESTS_OK 6`；两次 `Ran N tests ... OK`（`N >= 119 +` 新增数、`0` 跳过）；正式库前后哈希一致。
  - **实测日期与结果**：`2026-12-12` 实测通过（L1/L2 全量双 Python 终验，含 `#35`/`#37` 加固后复跑，board `#25`、`#38`）：`.venv_qwen/bin/python`（CPython `3.12.14`）`Ran 137 tests in 45.119s — OK`；宿主机 `python3`（CPython `3.14.6`）`Ran 137 tests in 45.759s — OK`（`0` 失败、`0` 跳过；`10` 份测试文件含新增 `18` 用例）；`6` 份未授权改动旧测试 SHA-256 零改动、`3` 份对齐文件 diff 严格限于 `5` 个限定方法且断言数不减；离线回归前后正式库 SHA-256 不变且 `PRAGMA integrity_check == ok`。
  - **证据路径**：`Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py`、board `#25`、`#38`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
Megumin_Live_Playground/.venv_qwen/bin/python - <<'PY'
import hashlib, pathlib
t = pathlib.Path("Megumin_Live2D_Studio/tests")
expect = {
    "test_task1_llm.py": "1238e2c0fd7d293fc8dd0630a8786a0d97946ddf610d2bacd5462bfaff054869",
    "test_task2_bilingual_persona.py": "ebcf15229e771ac76e4e46105bc2d3823ba364f083e965176466760c4aced1da",
    "test_task2_knowledge_rag.py": "000c33a2592db4a22581bc1b65bd3a9e5a5d3a55340f622eb0f3632fc74387fa",
    "test_task2_memory_server.py": "7a71661b44d7f4d207b5a10173b94d58c66e69d4f6ae1c56770d8da3a24cad5a",
    "test_task3_backend_rework.py": "55fff35cfbc54ffb49fe9c04509da69e05f86940ed0273e7b7f66101e3579111",
    "test_task3_choreography_director.py": "e6d00c3ac62260206dbbfea374381c22f0d6acbfea943c76eb5fc8e17fc7c709",
}
for name, sha in expect.items():
    assert hashlib.sha256((t / name).read_bytes()).hexdigest() == sha, name
print("UNTOUCHED_TESTS_OK", len(expect))
PY
diff Megumin_Live2D_Studio/data/backups/task5_baseline/tests__test_tts_low_latency.py.bak Megumin_Live2D_Studio/tests/test_tts_low_latency.py || true
diff Megumin_Live2D_Studio/data/backups/task5_baseline/tests__test_task4_exhausted_and_audio_dynamics.py.bak Megumin_Live2D_Studio/tests/test_task4_exhausted_and_audio_dynamics.py || true
diff Megumin_Live2D_Studio/data/backups/task5_baseline/tests__test_task2_rag_eval_matrix.py.bak Megumin_Live2D_Studio/tests/test_task2_rag_eval_matrix.py || true
Megumin_Live_Playground/.venv_qwen/bin/python -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
python3 -m unittest discover -s Megumin_Live2D_Studio/tests -p 'test_*.py' -v
shasum -a 256 Megumin_Live2D_Studio/data/memory.sqlite3
```

- [x] AC13 · 宿主机真实链路在线验收与生产恢复
  - **映射规则**：R02, R06, R08, R13, R15, R19
  - **验证方式**：按 [runbook.md](runbook.md) §4（隔离库热重载）、§5（真实 `deepseek-chat` + MLX `8bit` + Chrome `1440×900`：`5` 轮多段对话 + `1` 次中途打断 + `2` 轮 HTML5 多轮池验证，采样钩子与网络时间线、截图）、§6.1（恢复生产与零污染核验）。
  - **执行环境与前置条件**：`T5-06` 双运行时全绿；宿主机 Metal GPU 与端口权限；`:18761` 全程不重启。
  - **预期输出**：每轮「发送 → 首个可闻音频」`< 1.0s`（或诚实记录外网 DeepSeek TTFT 波动）；`0` 断音/死锁/`1.36s` 冻结；默认请求 `/api/chat/stream`；`0` 控制台/网络错误、`overlapPx2 === 0`、日志 `0` 条 `sk-`；`:18761` PID 仍为 `74371`；生产 `:8790` 恢复、正式库零 E2E 新增行。
  - **实测日期与结果**：`2026-12-12` 实测通过（L3 宿主机真实 `deepseek-chat` + Apple MLX `8bit` + Chrome `1440×900` CDP E2E Run 1 `#33`/`#34` + 加固后干净复跑 Run 2 `#39`/`#40`，退出码 `0` `TASK5_HOST_E2E_ALL_CHECKS_DONE`）：
    - **网关与契约**：`HTTP/1.1` 复用 `keepalive_reused=true`、`19×9`（`00_Skill_02 == "爆裂虚脱"`）、`8` 情绪、`/.env` `404`、`40/40` 钩子、`#replayAudio preload="none"`、`wlipsyncReady=true`、`analysisDelayMs=125`（`173 - 48`）、`overlapPx2=0`、`console_errors=[]`、`runtime_exceptions=[]`、`net_status_errors=[]`、`net_failures=[]`、E2E/生产/Worker 日志 `0` 条 `sk-`。
    - **端到端流式与亚秒级 TTFA**（全 `7` 轮均走 `POST /api/chat/stream`、`0` 兜底、`0` 次 `502`）：`HTML5_MULTITURN` 两轮均 `ok=true`，实测 E2E TTFA **`893.3ms`**（`firstSegMs=719ms` + `clause0a TTFA=169ms`）与 **`1018.0ms`**（`848ms` + `167ms`），`maxMouthOpenY=0.9977 / 1.0`、`restMouthOpenY=0`；Turns 1–4（`auto` 4–5 段含 `725–747 tok` RAG 注入，覆盖 `excited/high+chant`、`angry/mid+fierce`、`shy/low+exhausted` `-2.5 dB / 0.93x`）：受外网 DeepSeek 首 token 时延波动影响，Run 2 `firstSegFromChatMs=984.4–1845.8ms` / 热态 `clause0a/0b` TTS `ttfaMs=157.4–204.3ms` / `e2eFirstAudioMs=1378.6–2681.0ms`（Run 1 为 `firstSegFromChatMs=847.3–1011.7ms` / `ttfaMs=129–157ms` / `e2eFirstAudioMs=1156.6–1696.0ms`，如实记录外网 TTFT 差异）。
    - **零失步、打断恢复与 `30Hz` HUD**：段 `0` 与段 `1..K-1` 全部首帧正常张嘴（`maxOpenY=0.9761–1.0000`、`restMouthOpenY=0`）、`maxActiveMouthGapMs=650.1–1071.7ms`（`0` 次 `1.365s` 冻结）；`replayPauseFired=true → replayPauseKilledAudio=false`；虚脱轻声段解耦口型 `lipSyncRmsLinear=0.1054–0.1103`、`maxOpenY=1.0`；`00_Skill_02` 闭眼保护（Run 1 `t > 3.33s` 实测 `PARAM_EYE_L/R_OPEN=0.005, PARAM_LIGHT=0`；Run 2 Turn 1 Seg 4 播放 `00_Skill_02`）；Turn 5 播音 `1330.3ms` 中途打断（`turnId 5 → 6`, `stoppedImmediately=true`）立即恢复新回合（`recFirstAudioMs=1826.9ms`, `recMaxMouthOpenY=0.9997`, `recRestMouthOpenY=0`；注：Run 2 报告 `recOk=false` 仅因第 3/3 段播完略超脚本 `30s` 轮询上限，E2E 日志 L956–969 与截图 5 证实 3 段全播毕且 `5/10 轮` 入库，Run 1 亦已实测 `recOk=true, recSegments=2`）；HUD 实测 `19.95–21.68 writes/s <= 30Hz`。
    - **生产恢复与正式库零污染**：`:18761` PID `74371` 全程零中断；生产 `:8790` 恢复在线（PID `68390`）；正式 `data/memory.sqlite3` `PRAGMA integrity_check == ok`，逐表逐行 `logical_sha256 = b7557ff6186fdabed0f396cf4cb90662d5c2f4fe37f255a5e1e5bb55ce85ed1a` 与 E2E 前及 `memory.sqlite3.pre_task5.bak` 100% 一致（`dialogue_turns=3, max_id=232, user_profile_facts=1, explosion_scores=0`；注：重启生产 `:8790` 时 WAL checkpoint 与 `schema_meta.updated_at` 刷新会改变 `.sqlite3` 裸字节哈希，业务数据零新增行）。
    - **人工截图目视复核（`5/5` 通过，零视觉缺陷与零重叠）**：
      - `Screenshot: /Users/aqua_night/.gemini/antigravity/brain/5d2912cf-2ca6-4635-930a-487659e1335b/e2e_t5_01_initial_1440x900.png | Initial 1440x900 studio ready with Qwen3 8bit and wLipSync`
      - `Screenshot: /Users/aqua_night/.gemini/antigravity/brain/5d2912cf-2ca6-4635-930a-487659e1335b/e2e_t5_02_lab_exhausted_closed_eyes.png | Motion lab exhausted preset with zero red-eye glow`
      - `Screenshot: /Users/aqua_night/.gemini/antigravity/brain/5d2912cf-2ca6-4635-930a-487659e1335b/e2e_t5_03_turn1_chant_speaking.png | Live Turn 1 streaming speech with active wLipSync mouth`
      - `Screenshot: /Users/aqua_night/.gemini/antigravity/brain/5d2912cf-2ca6-4635-930a-487659e1335b/e2e_t5_04_turn3_exhausted_speaking.png | Live Turn 3 speech with active vowel bars zero overlap`
      - `Screenshot: /Users/aqua_night/.gemini/antigravity/brain/5d2912cf-2ca6-4635-930a-487659e1335b/e2e_t5_05_post_interrupt_recovered.png | Post-interrupt 3-segment recovery and smooth mouth close`
  - **证据路径**：`/Users/aqua_night/.gemini/antigravity/brain/5d2912cf-2ca6-4635-930a-487659e1335b/scratch/e2e_task5_report.json`、上述 `5` 张 `1440×900` 截图、board `#33`、`#34`、`#39`、`#40`

```bash
cd /Users/aqua_night/codex_project/Megumin_Live2D
lsof -nP -iTCP:18761 -sTCP:LISTEN
lsof -nP -iTCP:8790 -sTCP:LISTEN
curl --noproxy 127.0.0.1 -fsS 'http://127.0.0.1:8790/api/model' | Megumin_Live_Playground/.venv_qwen/bin/python -c 'import json, sys; m = json.load(sys.stdin); labels = {x["name"]: x["label"] for x in m["motions"]}; assert len(m["motions"]) == 19 and len(m["expressions"]) == 9 and labels["00_Skill_02"] == "爆裂虚脱"; print("MODEL_OK")'
grep -c 'sk-' /tmp/megumin_studio_8790_prod.log Megumin_Live_Playground/logs/worker_qwen.log || true
```

## 自检记录

- `2026-12-12` `planner` 实跑 [tasks.md](tasks.md) `T5-00` 门禁（Layer 0，自检，不替代 `verifier` 独立审计）：输出记录于下一行。
- 自检输出（缺陷修复后复跑，退出码 `0`）：`T5_00_AC00_PLAN_GATE_OK docs=5 rules=19 acs=14 stages=8 backups=14 studio_changed=0 readonly_anchors=46 handoff_rows=13 blocks={'bash': 33, 'python': 9, 'js': 4, 'json': 1, 'mermaid': 2}`。
