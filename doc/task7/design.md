# Task 7：惠惠 11 套主服装变装衣橱、常服 3 槽配饰状态机、14 模型专属物理与 AI 傲娇/自主换装系统 技术设计

规格与验收矩阵见 [spec.md](spec.md)，分阶段实施计划见 [tasks.md](tasks.md)，逐项验收核对清单见 [checklist.md](checklist.md)，备份、热重载、在线 E2E 与应急回滚手册见 [runbook.md](runbook.md)。工程底座与边界约束见 [project-config.md](../project-config.md)，Task 6 已验收 14 套 KonoFan 同源模型与补腿基线见 [doc/task6/design.md](../task6/design.md) 与 [2026-12-13-task6-implemented.md](../handoffs/2026-12-13-task6-implemented.md)，Task 5 单源双分支零失步音频图与端到端流式对话基线见 [doc/task5/design.md](../task5/design.md)。

本文所有信息严格按三态区分标注：

- **已核实代码/资产事实**（简称「已核实」）：来自 `t7-forensics` 只读取证报告（board `#48`：裸 `jsc` + `Live2DCubismCore` `5.1.0` 对 `classified/Megumin/` 下 `14` 套模型的参数/顶点位移极性/`Part` 与 `ArtMesh` 拓扑/世界坐标包围盒/动作曲线逐帧解算，以及 `Megumin_Live2D_Studio/` 源码与 `11` 份测试文件 `151` 用例行级耦合扫描）、Task 6 验收报告 `Megumin_Live2D_Studio/data/task6_review/report.json` 及本作者只读源码复核。
- **默认设计值**：经 `t7-spec`、`t7-design`、`t7-ops` 在 board `#49`–`#51` 锁定的路由契约、状态机常量、镜头取景参数、特效粒子池容量、提示词门控阈值、`48` 项自动化契约钩子与 `12` 项基线备份清单。
- **估算值**：有待实施期在宿主机 Apple Silicon M4 Pro + Chrome `1440×900` WebGL 环境实测确认的单帧耗时、模型切换遮蔽窗口与真实 `deepseek-chat` 傲娇照换统计比例。

当前阶段：本轮为 **Planning-Only（仅规划交付）** 会话（`R01, R16 / AC00`）——仅完成 `doc/task7/` 五文件方案与入口交接归档并通过 `T7-00` / `AC00` 确定性门禁；业务实施阶段 `T7-01..T7-08` 与验收项 `AC01..AC14` 均保持 `计划，未执行`，规划期内 `Megumin_Live2D_Studio/`（含 `data/backups/`）、`classified/`、`tools/task6/`、`doc/task1/`–`doc/task6/` 及既有 `16` 份历史交接文档保持 `0` 字节改动。

---

## 一、总体架构、模块职责边界与 12 文件基线备份清单（R01, R02, R16 / AC00, AC01, AC12, AC14）

### 1.1 `js/*.js` 模块数决策：严格保持 `8` 个纯 ESM 模块（已核实约束 + 锁定决策）

1. **决定性硬约束（已核实，board `#48` §7）**：历史只读门禁文件 `doc/task6/tasks.md` 的 `T6-00` 第 `351` 行硬编码断言 `assert len(list((studio / "js").glob("*.js"))) == 8, "must keep exactly 8 js modules"`。由于 `R01` 严禁修改 `doc/task1/`–`doc/task6/` 且要求历史门禁持续退出码 `0`，若在 `Megumin_Live2D_Studio/js/` 下新增第 `9` 个 `.js` 文件将直接破坏 `T6-00`，并额外波及 `test_task3_choreography_director.py:88-97,292`、`test_task4_exhausted_and_audio_dynamics.py:64-73,292-293,1704`、`test_task5_streaming_and_zero_desync.py:46,321-322` 与 `test_task6_leg_graft.py:63-72,1151-1152` 四处 `EXPECTED_8_JS_MODULES` 断言。
2. **模块内聚划分（默认设计值，board `#49`–`#51` 锁定）**：`Megumin_Live2D_Studio/js/*.js` 严格保持 **`8` 个文件不变（`8 -> 8`）**。其中音频与口型底座 `3` 个模块（`audio-dynamics.js`、`lipsync-engine.js`、`tts-audio-bus.js`）保持 **SHA-256 零改动**；变装状态机、12 组合遮罩、镜头缓动、零 GC 换装特效与程序化魔力音效内聚至舞台主控 `js/live2d-stage.js`，`14` 模型专属物理链内聚至 `js/physics-engine.js` 与 `js/motion-choreography.js`，专属动作能力门控内聚至 `js/choreography-director.js`，着装上下文上报与非自断 `costume_action` 协同内聚至 `js/dialogue-controller.js`。全部 `8` 个模块保持顶层零 `window`/`document` 依赖，100% 通过裸 macOS `jsc -m` 加载校验（`R01 / AC01, AC12`）。
3. **配置与持久层零侵入决策（已核实约束 + 锁定决策，board `#50`–`#51`）**：
   - 未触碰的旧单测 `test_task3_choreography_director.py:1253-1270`（属于 `UNTOUCHED_6_TEST_SHA256`）会递归遍历 `config/emotion_map.json` 中全部 `"motions"` / `"motionsByEmotion"` 并断言每个动作名必须存在于无参 `server.build_model_metadata()`（即 `Megumin_School_Outfit` 的 `19` 动作）；`test_task4:705-710` 同时断言 `DEFAULT_DIRECTOR_CONFIG` 与 `config/emotion_map.json` 逐键 `JSON.stringify` 相等。因此 **`config/emotion_map.json` 保持 100% 零改动**，载体专属动作（`00_Excite_02`、`102_めぐみん`）由 `js/choreography-director.js` 按当前激活载体动态注入。
   - `test_task2_rag_eval_matrix.py:700-738` 严格校验 `SQLiteMemoryStore` 四表（`schema_meta`、`dialogue_turns`、`user_profile_facts`、`explosion_scores`）脏库降级恢复，且 `user_profile_facts.category` 带有 SQLite `CHECK` 枚举约束（`memory_store.py:169-175`）。因此 **`memory_store.py` 与 `data/memory.sqlite3` 表结构保持 100% 零改动**：前端服装/槽位/镜头/特效偏好持久化于 `localStorage`，后端会话级最近换装与傲娇婉拒台账维护于 `StudioHTTPServer` 内存会话状态（随 `DELETE /api/chat/history` 同步清理，`R10 / AC09`）。

### 1.2 总体系统架构与调用流（默认设计值）

```mermaid
flowchart TD
    subgraph Assets["只读模型资产层 classified/Megumin (14 套同源模型, 0 字节落盘改动)"]
        A1["01_Standard_Variants (4 套常服变体载体)"]
        A2["02_Casual_Seasonal (校服 + 冬装 + 泳装 + 浴巾 + 睡衣)"]
        A3["03_Event_Limited (咖啡店员 + 晚礼服 + 传说冒险者 + 女仆 + 新年和服)"]
    end

    subgraph Backend["Python 标准库统一网关 Megumin_Live2D_Studio (双 Python 3.12 / 3.14)"]
        S1["server.py: COSTUME_CATALOG (11 主服装 -> 14 载体) + GET /api/costumes"]
        S2["server.py: GET /api/model (无参默认校服 19x9; ?costume & ?carrier 扩展)"]
        S3["server.py: GET /models/{carrierId}/{rel} 分段防穿越 + Native-5 内存曲线排序/Maid 4B 修补"]
        S4["server.py: POST /api/chat(/stream) costume_state 校验 + L0 着装块 + L1 会话换装/婉拒台账"]
        L1["llm_client.py: IncrementalSegmentStreamParser 顶层 costume_action 流式捕获 + 白名单归一化"]
        P1["prompts/persona.txt: 着装实时感知 + 90%~100% 害羞嘴硬照换(禁 べ、別に) + 情境自主换装规则"]
    end

    subgraph Frontend["前端 Vanilla ESM 工作台 (严格保持 8 个 js/*.js 模块 + 48 个契约钩子)"]
        U1["index.html + style.css: 换装衣橱卡片 + 常服 3 槽栏 + 全身/半身按钮 + 特效挑选器 (1440x900 零重叠)"]
        J1["js/live2d-stage.js: planSlotTransition + 12 组合 Part/Drawable 遮罩 + switchSeq 热切 + 缓动镜头 + 零GC特效池"]
        J2["js/physics-engine.js + motion-choreography.js: 14 模型 PHYSICS_PROFILES + halfSpan 量程缩放 + 槽位掩码"]
        J3["js/choreography-director.js: 动态载体动作池 (解锁 00_Excite_02 / 102_めぐみん, 切回收敛 19x9)"]
        J4["js/dialogue-controller.js: 手动换装立即 interrupt() vs AI 当轮 costume_action 零自断协同"]
        J5["tts-audio-bus.js + lipsync-engine.js + audio-dynamics.js (SHA-256 零改动, 常驻单源双分支硬件音频图)"]
    end

    A1 --> S3
    A2 --> S3
    A3 --> S3
    S1 --> U1
    S2 --> J1
    S3 --> J1
    P1 --> L1
    S4 --> L1
    U1 --> J1
    U1 --> J4
    J4 -->|"POST /api/chat/stream (含 costume_state)"| S4
    L1 -->|"NDJSON segment 0ms 直出 + done.costume_action"| J4
    J4 -->|"手动换装先 interrupt(); AI 换装不中断本轮语音"| J1
    J1 --> J2
    J1 --> J3
    J4 --> J5
    J5 -->|"lipSyncEngine.update() 跨模型热切无缝接续"| J1
```

### 1.3 文件职责与 `task7_baseline/` 精确 `12` 文件备份清单（默认设计值，board `#51` 锁定）

在 `T7-01` 修改任何 `Megumin_Live2D_Studio/` 文件之前，先将下列 **`12` 份受控源码与待最小对齐测试文件** 以只读 `0o444` `.bak` 快照加 `manifest.sha256.json` 备份至 `Megumin_Live2D_Studio/data/backups/task7_baseline/`，并采用 `sqlite3.Connection.backup()` 生成正式记忆库一致性只读热备 `Megumin_Live2D_Studio/data/backups/memory.sqlite3.pre_task7.bak`（`0o444`，`PRAGMA integrity_check == ok`，均受 `server.py` `/data/*` `404` 白名单保护，`R02 / AC01`）：

| 序号 | Studio 相对路径（`task7_baseline/` `12` 项） | 备份文件名（`.bak` `0o444`） | Task 7 增量职责边界 | 阶段 / 规则 / AC |
|---|---|---|---|---|
| 1 | `server.py` | `server.py.bak` | `11->14` 只读服装注册表、`GET /api/costumes`、`GET /api/model` 查询扩展、`/models/<carrierId>/<rel>`（兼容别名 `/model/<carrierId>/<rel>`）分段防穿越路由、Native-5 内存 `.motion3.json` 排序与 `Maid` `4B` `drawOrder` 内存修补、`costume_state` 校验与 `L0/L1` 着装/连续请求门控注入 | `T7-01`, `T7-06` / R02, R03, R10, R11 / AC01, AC02, AC09, AC10 |
| 2 | `llm_client.py` | `llm_client.py.bak` | `IncrementalSegmentStreamParser` 顶层 `"costume_action"` 前置/后置流式捕获（`segment` 闭合 `0ms` 直出不变）、`validate_and_normalize_costume_action()`、`plan_slot_transition()`、`mock` 模式确定性换装/婉拒/自主换装分支 | `T7-06` / R10, R11 / AC09, AC10 |
| 3 | `prompts/persona.txt` | `prompts__persona.txt.bak` | 增量追加紧凑着装感知与顶层 `costume_action` 输出协议（`90%–100%` 害羞嘴硬照换、禁 `BAD_JA_WORDS` `'べ、別に'`、连续要求 `100%` 妥协、情境自主换装准则；保留既有 `6` 条 JSON 示例与全部 `10` 项考据锚点） | `T7-06` / R10, R11 / AC09, AC10 |
| 4 | `index.html` | `index.html.bak` | 右栏「👗 换装衣橱」卡片、常服 `3` 槽互斥配饰栏、舞台右上 `全身 / 半身` 镜头切换按钮、换装特效选择器 + 试演按钮 + 合成音效开关、`localStorage` 状态恢复、`window.__MEGUMIN_STUDIO__` 超集扩展（`40 -> 48`） | `T7-04`, `T7-05`, `T7-07` / R07–R09, R12 / AC06–AC08, AC11 |
| 5 | `style.css` | `style.css.bak` | 衣橱网格、常服 3 槽锁止态胶囊、镜头与特效控制栏样式，保证 `1440×900` 视口 `overlapPx2 === 0` | `T7-07` / R07, R08, R09, R14 / AC06, AC11, AC13 |
| 6 | `js/live2d-stage.js` | `js__live2d-stage.js.bak` | `DEFAULT_STANDARD_SLOTS`、`planSlotTransition()`、`12` 组合 `Part`/`Drawable` 零 GC 遮罩 + `BeastEars+Eyepatch` 眼罩网格锚定、`switchSeq` 互斥热切与 `destroy({children:true,texture:true,baseTexture:true})`、`-1798.0` 脚底对齐 `full`/`half` `>=250ms` 缓动镜头、`102_めぐみん` `0.1s` Wink 保持与 `PARAM_LIGHT` 放行、`CostumeVfxPool`（`4+1` 预设）与纯 WebAudio 合成音效 | `T7-02`–`T7-05` / R04, R06–R09, R15 / AC03, AC05–AC08 |
| 7 | `js/physics-engine.js` | `js__physics-engine.js.bak` | `14` 模型实测 `PHYSICS_PROFILES`、`MAX_BODY_DOFS=20` 定容 TypedArray 缓冲、`Legendary_Adventurer` `halfSpan`（`10.0`）量程缩放、和服袖摆双臂角速度耦合、常服槽位 `Uint8Array` 动态自由度掩码 | `T7-03` / R05, R15 / AC04, AC07 |
| 8 | `js/motion-choreography.js` | `js__motion-choreography.js.bak` | `PHYSICS_OUTPUT_PARAM_IDS` 扩展至 `14` 模型全部二阶物理输出参数并集；`DISCRETE_SWITCH_PARAM_RE` 纳入冬装 `PARAM_CLOAK_CHANGE_[LR]` 离散显隐开关 | `T7-03` / R05, R06 / AC04, AC05 |
| 9 | `js/choreography-director.js` | `js__choreography-director.js.bak` | `setAvailableMotions()` 按激活载体动态解锁 `00_Excite_02`（兽耳常服）与 `102_めぐみん`（晚礼服），切回其余 `12` 模型自动收敛为标准 `19×9` | `T7-03` / R06 / AC05 |
| 10 | `js/dialogue-controller.js` | `js__dialogue-controller.js.bak` | 请求体附带 `getCostumeState()`、消费 `done.costume_action` / 同步回包 `costume_action` 触发非自断协同换装（`fromAiTurn: true`），与手动换装 `interrupt()` 严格分流 | `T7-04`, `T7-06` / R08, R10, R11 / AC07, AC09, AC10 |
| 11 | `tests/test_task4_exhausted_and_audio_dynamics.py` | `tests__test_task4_exhausted_and_audio_dynamics.py.bak` | 仅方法 `test_12_ui_controls_exhausted_preset_zero_unsafe_html_and_40_hooks` 内部 `L1746-1747` 将精确 `40` 相等对齐为 `EXPECTED_40_STUDIO_HOOKS` 子集 + 总数 `48`（顶层常量 `EXPECTED_40_STUDIO_HOOKS` 零改动） | `T7-08` / R02, R12, R13 / AC01, AC11, AC12 |
| 12 | `tests/test_task5_streaming_and_zero_desync.py` | `tests__test_task5_streaming_and_zero_desync.py.bak` | 仅 `L80-83` `ALIGNED_LEGACY_METHODS` 登记 `test_12_...` 与 `L353` `test_ac01` 钩子集合断言同步对齐为 `EXPECTED_40_STUDIO_HOOKS` 子集 + 总数 `48` | `T7-08` / R02, R12, R13 / AC01, AC11, AC12 |

**新增文件（不计入修改前备份，共 `1` 个 Studio 测试文件 + `doc/task7/` 五文件 + 交接文档）**：
- `Megumin_Live2D_Studio/tests/test_task7_costume_system.py`：100% Python 标准库 + 裸 `jsc -m` 离线回归套件（`test_ac01_*`..`test_ac12_*`，`T7-08 / R13 / AC12`）。
- 保持 **SHA-256 零改动** 的 Studio 核心文件：`memory_store.py`、`rag_retriever.py`、`scripts/build_knowledge.py`、`config/emotion_map.json`、`config/llm_config.json`、`.env.example`、`start.sh`、`js/{audio-dynamics,lipsync-engine,tts-audio-bus}.js`、`vendor/*`、`assets/*` 以及其余 **`9` 份既有测试文件**（`UNTOUCHED_9_TEST_SHA256`）。

---

## 二、后端 11 套主服装目录、安全白名单路由与 Native-5 内存规范化（R01, R02, R03 / AC01, AC02）

### 2.1 `11` 套主服装 → `14` 套同源承载模型完整映射表（已核实资产数据 + 锁定 ID）

全部 `14` 套模型共享统一 Cubism 画布不变量（已核实，board `#48` §1）：`CanvasWidth = 3000`、`CanvasHeight = 4500`、`PixelsPerUnit = 1.0`、`Origin = (1500, 2250)`、`.model3.json` `Layout = null`。

| 衣橱序号 | 主服装 ID (`outfitId`) | 中文名称 | 分类目录 | 底层承载模型 ID (`carrierId`) | `.model3.json` 精确文件名（注意双点 `..` / `]` / `'`） | 参数 / Part / Drawable | 动作 × 表情（专属动作） | 实测 `min_y_default` / `floor_align_dy` | 资产状态（Task 6 基线） |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `standard` | 红魔冒险者常服 | `01_Standard_Variants` | `Megumin_No_Hat_or_Cape`（裸基底默认） | `Megumin (Unknown).model3.json` | `102 / 17 / 166` | `19 × 9`（无） | `-1797.62 / -0.38` | Task 6 选项 A 补腿 |
| 1 | `standard` | 红魔冒险者常服 | `01_Standard_Variants` | `Megumin_Standard` | `Megumin (Standard).model3.json` | `102 / 18 / 183` | `19 × 9`（无） | `-1797.62 / -0.38` | Task 6 选项 A 补腿 |
| 1 | `standard` | 红魔冒险者常服 | `01_Standard_Variants` | `Megumin_Standard_Eyepatch` | `Megumin (Unknown).model3.json` | `103 / 18 / 185` | `19 × 9`（无） | `-1797.62 / -0.38` | Task 6 选项 A 补腿 |
| 1 | `standard` | 红魔冒险者常服 | `01_Standard_Variants` | `Megumin_Standard_BeastEars_Variant` | `Megumin (Unknown).model3.json` | `106 / 18 / 184` | `20 × 9`（`00_Excite_02`） | `-1797.62 / -0.38` | Task 6 选项 A 补腿 |
| 2 | `school_outfit` | 红魔之里校服（默认） | `02_Casual_Seasonal` | `Megumin_School_Outfit` | `Megumin (Explosive Devotion).model3.json` | `103 / 18 / 186` | `19 × 9`（无） | `-1797.62 / -0.38` | R03 只读锚点（现役基准） |
| 3 | `winter_outfit` | 冬日白斗篷雪地靴装 | `02_Casual_Seasonal` | `Megumin_Winter_Outfit` | `Megumin (Winter Layers).model3.json` | `102 / 17 / 223` | `19 × 9`（无） | `-1800.15 / +2.15` | Task 6 `W2` 冬靴补腿 |
| 4 | `swimsuit` | 夏日荷叶边泳装 | `02_Casual_Seasonal` | `Megumin_Swimsuit` | `Megumin (Beachgoer).model3.json` | `100 / 17 / 167` | `19 × 9`（无） | `-1801.68 / +3.68` | Task 6 赤脚补腿 |
| 5 | `bath` | 温泉浴巾装 | `02_Casual_Seasonal` | `Megumin_Bath` | `Megumin (Squeaky Clean).model3.json` | `102 / 17 / 157` | `19 × 9`（无） | `-1801.66 / +3.66` | Task 6 赤脚补腿 + 交叉臂修复 |
| 6 | `pajamas` | 居家宽松睡衣 | `02_Casual_Seasonal` | `Megumin_Pajamas` | `Megumin (Pajama Party).model3.json` | `97 / 17 / 170` | `19 × 9`（无） | `-1793.49 / -4.51` | Native-5 只读（内存规范化） |
| 7 | `cafe_worker` | 咖啡厅侍者制服 | `03_Event_Limited` | `Megumin_Cafe_Worker` | `Megumi, a cafe worker..model3.json` | `101 / 17 / 179` | `19 × 9`（无） | `-1773.09 / -24.91` | Native-5 只读（内存规范化） |
| 8 | `evening_dress` | 星夜舞台晚礼服 | `03_Event_Limited` | `Megumin_Evening_Dress_Star_Show` | `Megumi is the star of tonight's show..model3.json` | `102 / 17 / 168` | `20 × 9`（`102_めぐみん`） | `-1779.29 / -18.71` | Native-5 只读（内存规范化） |
| 9 | `legendary_adventurer` | 传说大魔法师盛装 | `03_Event_Limited` | `Megumin_Legendary_Adventurer` | `Megumi, the legendary adventurer..model3.json` | `108 / 18 / 225` | `19 × 9`（无） | `-1764.92 / -33.08` | Native-5 只读（内存规范化） |
| 10 | `maid` | 红魔哥特女仆装 | `03_Event_Limited` | `Megumin_Maid_Matching_Pose` | `Matching pose] Megumi.model3.json` | `109 / 18 / 192` | `19 × 9`（无） | `-1786.18 / -11.82` | Native-5 只读（内存修补） |
| 11 | `new_year_kimono` | 新年振袖行灯袴和服 | `03_Event_Limited` | `Megumin_New_Year_Kimono` | `New Year's card game] Megumi.model3.json` | `101 / 19 / 217` | `19 × 9`（无） | `-1787.20 / -10.80` | Task 6 全宽袖振袖 + 足袋草履 |

### 2.2 `GET /api/costumes` 目录契约与 `GET /api/model` 向后兼容扩展（R02, R03 / AC01, AC02）

1. **`GET /api/costumes` 响应 Schema（默认设计值）**：一次返回 `11` 套主服装定义、`14` 套承载模型静态几何与 URL 元数据、常服 `3` 槽默认状态及 `5` 组换装特效预设，供前端衣橱初始化与 AI 着装描述共用：

```json
{
  "ok": true,
  "default_outfit": "school_outfit",
  "standard_default_slots": {
    "headgear": "none",
    "cape": "off",
    "eyepatch": "off"
  },
  "vfx_presets": [
    {"id": "crimson_magic_circle", "label": "红魔爆炎魔法阵", "duration_ms": 900, "swap_peak_ms": 350},
    {"id": "starry_smoke", "label": "星光魔力烟雾", "duration_ms": 900, "swap_peak_ms": 350},
    {"id": "flame_burst", "label": "深红烈焰迸发", "duration_ms": 880, "swap_peak_ms": 340},
    {"id": "petal_swirl", "label": "绯樱花瓣旋风", "duration_ms": 920, "swap_peak_ms": 360},
    {"id": "none", "label": "无特效瞬切", "duration_ms": 0, "swap_peak_ms": 0}
  ],
  "outfits": [
    {
      "id": "standard",
      "name": "红魔冒险者常服",
      "category": "01_Standard_Variants",
      "category_label": "常服与配饰衍生",
      "summary": "红魔族标志性绯红短裙冒险装（右腿白绷带、左腿深灰紫长袜与暖橙棕皮靴），支持魔导帽/兽耳、披风与封印眼罩自由穿脱。",
      "supports_slots": true,
      "default_carrier": "Megumin_No_Hat_or_Cape",
      "carriers": [
        "Megumin_No_Hat_or_Cape",
        "Megumin_Standard",
        "Megumin_Standard_Eyepatch",
        "Megumin_Standard_BeastEars_Variant"
      ],
      "debut_motion": "00_Appeal_01",
      "exclusive_motions": ["00_Excite_02"]
    },
    {
      "id": "school_outfit",
      "name": "红魔之里校服",
      "category": "02_Casual_Seasonal",
      "category_label": "日常与季节",
      "summary": "红魔之里魔法学园制服配深红披风、胸前蝴蝶结与爆炎长筒皮靴。",
      "supports_slots": false,
      "default_carrier": "Megumin_School_Outfit",
      "carriers": ["Megumin_School_Outfit"],
      "debut_motion": "00_Pride_01",
      "exclusive_motions": []
    }
  ],
  "carriers": {
    "Megumin_School_Outfit": {
      "id": "Megumin_School_Outfit",
      "outfit_id": "school_outfit",
      "name": "惠惠 · 红魔校服（爆炎皮靴版）",
      "model_url": "/models/Megumin_School_Outfit/Megumin%20(Explosive%20Devotion).model3.json",
      "min_y_default": -1797.62,
      "floor_align_dy": -0.38,
      "head_center_y": 1492.63,
      "waist_y": 100.0,
      "motions_count": 19,
      "expressions_count": 9,
      "exclusive_motions": []
    }
  }
}
```

2. **`GET /api/model` 向后兼容铁律（已核实陷阱 2，board `#48` §1）**：
   - `tests/test_task1_llm.py:782-784`（`UNTOUCHED_6_TEST_SHA256` 锁定）断言无参 `GET /api/model` 返回 `id == "Megumin_School_Outfit"`；`test_task3_backend_rework.py:672`、`test_task3_choreography_director.py:1202`、`test_task4:415`、`test_task5:335` 均无参调用 `server.build_model_metadata()` 并断言 `len(motions) == 19`、`len(expressions) == 9`、`00_Skill_02 == "爆裂虚脱"`。
   - **契约规则**：
     - 当 `build_model_metadata()` 无参调用或 `GET /api/model` 无查询参数时，**100% 原样返回 `Megumin_School_Outfit` 旧契约**（`modelUrl: "/models/Megumin%20(Explosive%20Devotion).model3.json"`，`19×9`）。
     - 当传入 `?costume=<outfitId>&carrier=<carrierId>`（或仅 `?costume=<outfitId>` 取该服装 `default_carrier`，或仅 `?carrier=<carrierId>` 反查所属 `outfitId`）时：严格校验 `outfitId` 属于 `11` 套主服装白名单、`carrierId` 属于 `14` 套承载模型白名单且从属关系匹配（不匹配或含未知参数值一律返回 HTTP `404` JSON），成功时返回该 `carrierId` 的实时解析元数据（`modelUrl: "/models/<carrierId>/<encoded_model3_filename>"`，`BeastEars` 含 `00_Excite_02` 共 `20` 动作，`Evening_Dress` 含 `102_めぐみん` 共 `20` 动作，其余 `12` 套为 `19` 动作；`MOTION_LABELS` 新增 `"00_Excite_02": "兽耳兴奋亮相"`、`"102_めぐみん": "星夜眨眼定格"`）。

### 2.3 分段防路径穿越静态路由与 Native-5 内存零落盘规范化（R01, R03 / AC02）

1. **双点文件名陷阱防护（已核实陷阱 1，board `#48` §1）**：`Cafe_Worker`、`Evening_Dress`、`Legendary_Adventurer` 三个模型的 `.model3.json`、`.moc3`、`.physics3.json` 原始文件名均含连续双点 `..`（例如 `Megumi, a cafe worker..model3.json`），且存在单引号 `'`、右方括号 `]` 与日文 `102_めぐみん.motion3.json`。因此**严禁使用裸子串 `".." in rel_path` 判断路径穿越**，必须对单次与二次 URL 解码后的相对路径按 `/` 分段检查 `seg in ("", ".", "..")` 或 `seg.startswith(".")` 或 `seg.lower().endswith(".bak")`，再结合 `os.path.realpath()` 前缀闭合与后缀白名单（`.moc3`、`.model3.json`、`.physics3.json`、`.motion3.json`、`.png`）拦截一切越界请求。
2. **路由兼容与别名**：
   - `GET /models/<carrierId>/<relPath>`（主规范路由）与 `GET /model/<carrierId>/<relPath>`（等价别名路由）：首段命中 `14` 个 `carrierId` 白名单时，严格在该载体目录下解析 `<relPath>`。
   - `GET /models/<relPath>`（首段非 `carrierId` 时）：保持既有 `Megumin_School_Outfit` 默认静态文件解析，确保历史 `/models/Megumin%20(Explosive%20Devotion).model3.json` 100% 兼容。
3. **Native-5 只读模型内存动态规范化（已核实资产约束，`report.json` L36–37 & `tools/task6/preview_server.py` L70–113）**：
   - `Megumin_Pajamas`、`Megumin_Cafe_Worker`、`Megumin_Evening_Dress_Star_Show`、`Megumin_Legendary_Adventurer`、`Megumin_Maid_Matching_Pose` 五套原生全身模型受 Task 6 `PROTECTED_6_MODELS` 目录树 SHA-256 锁死（`test_task6_leg_graft.py:131-138`），且 `R01` 严禁触碰 `classified/` 任何磁盘字节。
   - 然而其原始 `.motion3.json` 的 `Curves` 未按 Cubism 4 `Model -> Parameter -> PartOpacity` 顺序排列（若直接下发，`vendor/cubism4.min.js` 的 `CubismMotion.prototype.doUpdateParameters` 三段顺序扫描会丢弃 `1305..1397` 条参数曲线），且 `5` 个垂手动作（`00_Doubt_01`、`00_Happy_01`、`00_Puzzle_01`、`00_Upset_01`、`00_Wait_01`）的 `PARAM_ARM_*_ORDER` 为 `0`；此外 `Megumin_Maid_Matching_Pose` 的 `Matching pose] Megumi.moc3` 在偏移 `0x14E1C` 处 `ArtMesh240` `kf1 drawOrder` 为 `710.0`（交叉臂时需提升至 `810.0`）。
   - 由于 `test_task3/4/5` 的 AST 标准库白名单禁止 `server.py` 跨目录导入仓库根 `tools/task6/`，`server.py` 直接内置 ~45 行纯标准库内存转换函数，在响应这 `5` 套模型的 `.motion3.json` 与 `Maid` `.moc3` 时**仅在内存字节流中完成排序与 `4 B` 修补**，磁盘文件 `0` 字节写入：

```python
import os
import struct
import urllib.parse

ALLOWED_MODEL_ASSET_SUFFIXES = (
    ".moc3",
    ".model3.json",
    ".physics3.json",
    ".motion3.json",
    ".png",
)

NATIVE5_CARRIER_IDS = frozenset({
    "Megumin_Pajamas",
    "Megumin_Cafe_Worker",
    "Megumin_Evening_Dress_Star_Show",
    "Megumin_Legendary_Adventurer",
    "Megumin_Maid_Matching_Pose",
})

ARM_ORDER_05_FIXES = {
    "00_Doubt_01.motion3.json": ("PARAM_ARM_L_ORDER",),
    "00_Happy_01.motion3.json": ("PARAM_ARM_L_ORDER",),
    "00_Puzzle_01.motion3.json": ("PARAM_ARM_R_ORDER", "PARAM_ARM_L_ORDER"),
    "00_Upset_01.motion3.json": ("PARAM_ARM_R_ORDER",),
    "00_Wait_01.motion3.json": ("PARAM_ARM_L_ORDER",),
}

TARGET_RANK = {"Model": 0, "Parameter": 1, "PartOpacity": 2}
MAID_ARTMESH240_OFFSET = 0x14E1C


def resolve_carrier_asset_safe(carrier_dir_real: str, raw_rel_path: str) -> str | None:
    """Resolve carrier asset safely while allowing legitimate '..model3.json' filenames."""
    if not raw_rel_path or "\x00" in raw_rel_path or "%00" in raw_rel_path.lower():
        return None
    dec1 = urllib.parse.unquote(raw_rel_path)
    dec2 = urllib.parse.unquote(dec1)
    for candidate_rel in (raw_rel_path, dec1, dec2):
        if "\x00" in candidate_rel or "\\" in candidate_rel or candidate_rel.startswith("/"):
            return None
        parts = candidate_rel.split("/")
        for seg in parts:
            if seg in ("", ".", "..") or seg.startswith(".") or seg.lower().endswith(".bak"):
                return None
    lower_dec = dec1.lower()
    if not lower_dec.endswith(ALLOWED_MODEL_ASSET_SUFFIXES):
        return None
    full_real = os.path.realpath(os.path.join(carrier_dir_real, dec1))
    prefix = carrier_dir_real if carrier_dir_real.endswith(os.sep) else carrier_dir_real + os.sep
    if not full_real.startswith(prefix) or not os.path.isfile(full_real):
        return None
    return full_real


def normalize_native5_motion_in_memory(doc: dict, filename: str) -> dict:
    """Sort Curves (Model -> Parameter -> PartOpacity) and lift 5 resting-arm orders to 0.5 in memory."""
    curves = list(doc.get("Curves") or [])
    curves.sort(key=lambda c: TARGET_RANK.get(c.get("Target", ""), 99))
    req_arms = ARM_ORDER_05_FIXES.get(filename, ())
    for c in curves:
        if c.get("Target") == "Parameter" and c.get("Id") in req_arms:
            segs = list(c.get("Segments") or [])
            if len(segs) >= 2:
                segs[1] = max(0.5, float(segs[1]))
                i = 2
                while i < len(segs):
                    st = segs[i]
                    if st in (0, 2, 3) and i + 2 < len(segs):
                        segs[i + 2] = max(0.5, float(segs[i + 2]))
                        i += 3
                    elif st == 1 and i + 6 < len(segs):
                        for off in (2, 4, 6):
                            segs[i + off] = max(0.5, float(segs[i + off]))
                        i += 7
                    else:
                        break
                c["Segments"] = segs
    doc["Curves"] = curves
    return doc


def patch_maid_moc3_in_memory(raw_bytes: bytes) -> bytes:
    """Lift Maid ArtMesh240 kf1 drawOrder 710.0 -> 810.0 in memory without touching classified/ on disk."""
    if len(raw_bytes) >= MAID_ARTMESH240_OFFSET + 4:
        cur = struct.unpack_from("<f", raw_bytes, MAID_ARTMESH240_OFFSET)[0]
        if abs(cur - 710.0) < 1e-4:
            buf = bytearray(raw_bytes)
            struct.pack_into("<f", buf, MAID_ARTMESH240_OFFSET, 810.0)
            return bytes(buf)
    return raw_bytes
```

---

## 三、常服 3 槽配饰衍生状态机与 12 组合底层承载/零 GC 遮罩实现（R04, R15 / AC03, AC07）

### 3.1 常服 3 槽并发状态机与魔导帽⊥兽耳互斥过渡规则（R04 / AC03）

切换到 `standard` 主服装时，默认从裸基底 `DEFAULT_STANDARD_SLOTS = { headgear: 'none', cape: 'off', eyepatch: 'off' }` 起步（`R04`）。三个配饰槽位彼此独立并发，但 `headgear` 槽位内的 `wizard_hat` 与 `beast_ears` 严格互斥且**禁止直接连边跳变**：

```mermaid
stateDiagram-v2
    [*] --> StandardBareBase
    state StandardBareBase {
        [*] --> HG_none
        HG_none --> HG_wizard_hat : equip wizard_hat
        HG_wizard_hat --> HG_none : remove wizard_hat
        HG_none --> HG_beast_ears : equip beast_ears
        HG_beast_ears --> HG_none : remove beast_ears
        --
        [*] --> Cape_off
        Cape_off --> Cape_on : equip cape
        Cape_on --> Cape_off : remove cape
        --
        [*] --> Eyepatch_off
        Eyepatch_off --> Eyepatch_on : equip eyepatch
        Eyepatch_on --> Eyepatch_off : remove eyepatch
    }
```

- **UI 交互层防护（默认设计值）**：当 `slots.headgear === 'wizard_hat'` 时，UI 配饰栏将「兽耳」按钮置为锁止态（`aria-disabled="true"`，样式 `.slot-locked`，悬停与点击轻提示「请先摘下魔导帽再佩戴兽耳」）；反之当 `slots.headgear === 'beast_ears'` 时锁止「魔导帽」按钮。
- **程序 / AI 请求两步有序过渡（默认设计值）**：当自动化钩子 `setStandardSlot('headgear', 'beast_ears')` 或大模型 `costume_action` 在佩戴魔导帽时请求切换兽耳（或反向切换）时，纯函数 `planSlotTransition(state, slot, target)` 自动将其拆解为 `reason: 'via_none'` 两步序列 `wizard_hat -> none -> beast_ears`：第 1 步先在当前载体上执行 `PartsHat` 隐藏（或切回 `none` 状态）并留出 `220ms` 摘帽视觉节拍，第 2 步再触发头部局部魔力烟雾（`400ms`）切换至目标头饰载体，严禁单步硬跳。

### 3.2 `01_Standard_Variants` 部件/网格取证解剖（已核实，board `#48` §2）

1. **魔导帽（`PartsHat`，`partIndex = 1`）**：
   - `Megumin_No_Hat_or_Cape` 无 `PartsHat`（共 `17` 个 Part）；`Megumin_Standard` 与 `Megumin_Standard_Eyepatch` 的 `PartsHat` 含 **`7` 个网格**：`ArtMesh86(do=700), ArtMesh52(do=700), ArtMesh89(do=180), ArtMesh20(do=700), ArtMesh87(do=700), ArtMesh88(do=180), ArtMesh73(do=700)`；`Megumin_Standard_BeastEars_Variant` 含空 `PartsHat`（`0` 个网格）。
   - **帽下头发完整性（已核实 `0` 差异）**：`Standard` 与 `Eyepatch` 的 `PartFrontHair`、`PartBackHair`、`PartHead` 与 `No_Hat_or_Cape` 顶点数及世界坐标包围盒 `0` 差异，隐藏 `PartsHat` 后头顶发丝 100% 完整无缺口。
2. **冒险者披风（`PartUpperBody` 内 `10` 个专属网格）**：
   - `Standard`、`Eyepatch`、`BeastEars` 在 `PartUpperBody` 下完全一致地比 `No_Hat_or_Cape` 多出 **`10` 个披风网格**：`ArtMesh28(do=480), ArtMesh33(do=480), ArtMesh55(do=480), ArtMesh56(do=460), ArtMesh64(do=300), ArtMesh65(do=300), ArtMesh66(do=200), ArtMesh67(do=480), ArtMesh68(do=460), ArtMesh134(do=100)`；其余上衣与领口网格 `0` 差异。
3. **封印眼罩（`Megumin_Standard_Eyepatch` `PartEyeL`）与左眼烘焙陷阱（已核实）**：
   - `Eyepatch` 在 `PartEyeL` 新增双层同几何眼罩网格 `ArtMesh145`（`drawableIndex=184, do=700, ro=146, v=20, idx=72`）与 `ArtMesh144`（`drawableIndex=183, do=810, ro=164, v=20, idx=72`），世界包围盒 `[30.68, 189.62, 1306.78, 1484.53]`，UV 包围盒 `[0.52940, 0.57596, 0.47507, 0.52714]`，对应 `Eyepatch/textures/texture_00.png`（`2048×2048`）像素框 `x=1084..1180, y=968..1076`。
   - **关键约束**：`Eyepatch.moc3` 原生将左眼底下的 **`13` 个左眼球/高光/睫毛网格**（`ArtMesh190, 188, 187, 238, 237, 185, 236, 184, 183, 182, 181, 180, 172`）烘焙为 `opacity = 0`！因此**绝不可在 `Eyepatch` 模型上通过隐藏 `ArtMesh144/145` 实现 `eyepatch: 'off'`**（否则左眼窝只剩空白肤色）。
4. **兽耳（`Megumin_Standard_BeastEars_Variant` `PartFrontHair`）与 ArtMesh ID 撞名预警（已核实）**：
   - `BeastEars` 在 `PartFrontHair`（`do=500`）新增 **`6` 个兽耳网格**：画面左（角色右耳）`ArtMesh143, ArtMesh144, ArtMesh145` + 画面右（角色左耳）`ArtMesh146, ArtMesh152, ArtMesh153`，以及 `2` 个手部动作特效网格 `ArtMesh154`（`PartHandR`）、`ArtMesh156`（`PartHandL2`）。注意 `ArtMesh144/145` 在 `BeastEars` 中是**右兽耳网格**而非眼罩！

### 3.3 `12` 组合（`3 × 2 × 2`）承载模型与零 GC 后置遮罩矩阵（已核实可行性 + 默认设计值）

基于 `vendor/cubism4.min.js`（`pixi-live2d-display@0.4.0`）实测机制：`cm.setPartOpacityByIndex(hatPartIdx, 0)` 在 `beforeModelUpdate` 中隐藏整个 `PartsHat`；而在包装后的 `im.update` 内紧接 `cm.update()` 之后、`doDrawModel()` 之前，遍历预绑定的 `Int16Array` drawable 索引对 `cm._model.drawables.opacities`（`Float32Array`）写 `0` 并清除 `cm._model.drawables.dynamicFlags`（`Uint8Array`）bit 0（`dFlags[idx] &= ~1`，即清除 `csmIsVisible` 使 WebGL 渲染器直接跳过 `drawMesh`），实现 **稳态 `0` 堆分配** 的网格级遮罩：

| 组合序号 | `headgear` | `cape` | `eyepatch` | 底层承载模型 (`carrierId`) | `PartsHat` 遮罩 | `10` 披风 Drawable 遮罩 | `13` 左眼 Drawable 遮罩 + 眼罩 `PIXI.SimpleMesh` | 同载体切槽零重载特性 |
|---|---|---|---|---|---|---|---|---|
| 1 | `none` | `off` | `off` | `Megumin_No_Hat_or_Cape` | 无 `PartsHat` | 原生无披风 | 否 | 裸基底直载（最轻量 `166` drawables） |
| 2 | `none` | `on` | `off` | `Megumin_Standard` | `opacity = 0` | 不遮罩（显示） | 否 | 与 #3、#4 共载体 **0 重载瞬切** |
| 3 | `wizard_hat` | `off` | `off` | `Megumin_Standard` | 不遮罩（显示） | 遮罩 `10` 网格 | 否 | 与 #2、#4 共载体 **0 重载瞬切** |
| 4 | `wizard_hat` | `on` | `off` | `Megumin_Standard` | 不遮罩（显示） | 不遮罩（显示） | 否 | 与 #2、#3 共载体 **0 重载瞬切** |
| 5 | `none` | `off` | `on` | `Megumin_Standard_Eyepatch` | `opacity = 0` | 遮罩 `10` 网格 | 否（原生 `ArtMesh144/145`） | 与 #6、#7、#8 共载体 **0 重载瞬切** |
| 6 | `none` | `on` | `on` | `Megumin_Standard_Eyepatch` | `opacity = 0` | 不遮罩（显示） | 否（原生 `ArtMesh144/145`） | 与 #5、#7、#8 共载体 **0 重载瞬切** |
| 7 | `wizard_hat` | `off` | `on` | `Megumin_Standard_Eyepatch` | 不遮罩（显示） | 遮罩 `10` 网格 | 否（原生 `ArtMesh144/145`） | 与 #5、#6、#8 共载体 **0 重载瞬切** |
| 8 | `wizard_hat` | `on` | `on` | `Megumin_Standard_Eyepatch` | 不遮罩（显示） | 不遮罩（显示） | 否（原生 `ArtMesh144/145`） | 与 #5、#6、#7 共载体 **0 重载瞬切** |
| 9 | `beast_ears` | `off` | `off` | `Megumin_Standard_BeastEars_Variant` | 空 Part | 遮罩 `10` 网格 | 否 | 与 #10、#11、#12 共载体 **0 重载瞬切** |
| 10 | `beast_ears` | `on` | `off` | `Megumin_Standard_BeastEars_Variant` | 空 Part | 不遮罩（显示） | 否 | 与 #9、#11、#12 共载体 **0 重载瞬切** |
| 11 | `beast_ears` | `off` | `on` | `Megumin_Standard_BeastEars_Variant` | 空 Part | 遮罩 `10` 网格 | **开启**（遮罩 `13` 左眼网格 + 挂载眼罩 Mesh） | 与 #9、#10、#12 共载体 **0 重载瞬切** |
| 12 | `beast_ears` | `on` | `on` | `Megumin_Standard_BeastEars_Variant` | 空 Part | 不遮罩（显示） | **开启**（遮罩 `13` 左眼网格 + 挂载眼罩 Mesh） | 与 #9、#10、#11 共载体 **0 重载瞬切** |

### 3.4 `beast_ears + eyepatch: 'on'`（组合 #11 / #12）零误差眼罩叠加实现（已核实几何 + 默认设计值）

由于 `Megumin_Standard_BeastEars_Variant` 拥有兽耳与 `00_Excite_02`，而眼罩贴图与 `20` 顶点网格位于 `Megumin_Standard_Eyepatch`：
1. **左眼防穿模遮罩**：当 `headgear === 'beast_ears' && eyepatch === 'on'` 时，后置遮罩数组自动激活 `BeastEars` 中与 `Eyepatch` 同名的 `13` 个 `PartEyeL` 左眼球/高光/上睫毛网格（`ArtMesh190, 188, 187, 238, 237, 185, 236, 184, 183, 182, 181, 180, 172`），防止眨眼或侧视时睫毛穿出眼罩边缘。
2. **零误差 `PIXI.SimpleMesh` 骨骼跟随（已核实，board `#48` §2）**：
   - `t7-forensics` 实测证实 `Eyepatch` 的 `ArtMesh144`（`drawableIndex = 183`，`do = 810` 压在刘海之上）仅对 `11` 个骨骼参数敏感（`PARAM_ANGLE_X/Y/Z`、`PARAM_BODY_ANGLE_X/Y/Z`、`PARAM_BREATH`、`PARAM_STRETCH`、`PARAM_POSITION_X/Y`、`PARAM_ROTATION_Z`），对 `PARAM_EYE_L_OPEN` 眨眼敏感度严格为 **`0.00`**。
   - 首次激活 `beast_ears + eyepatch: 'on'` 时，按需加载并缓存一份**无 WebGL 纹理开销的纯内存伴随 `Live2DCubismCore.Model`（`Eyepatch.moc3`，`577 KB`）** 与一张只读 `PIXI.Texture.from('/models/Megumin_Standard_Eyepatch/textures/texture_00.png')`，构建单个预分配 `PIXI.SimpleMesh(tex, Float32Array(40), Float32Array(40), Uint16Array(72))` 作为 `this.model` 的子节点。
   - 每帧在 `BeastEars` 完成 `cm.update()` 后，仅将 `BeastEars` 当前 `11` 个骨骼参数值通过预绑定 `Int16Array(11)` 索引写入伴随 Core 模型并调用一次 `companionModel.update()`（纯 WASM 顶点解算 `< 0.04ms`、`0` 堆分配），直接把 `companionDrawables.vertexPositions[183]` 的 `20` 个世界顶点按 `lx = wx + 1500, ly = 2250 - wy` 原地覆写进 `SimpleMesh` 顶点 `Float32Array(40)` 并置 ` vertexDirty` 标记，实现全角度转头/歪头 **严格 `0.00` 世界单位几何误差**（若伴随 `.moc3` 尚未就绪则以 `PartHead` 同构脸部网格 `ArtMesh150` 眼周三角 `v34, v35, v58` 重心仿射投影作为瞬时降级兜底，误差 `< 2.5px`）。

### 3.5 纯 ESM 状态机与组合解析函数契约（`js/live2d-stage.js` 导出，裸 `jsc -m` 可测）

```js
export const DEFAULT_STANDARD_SLOTS = Object.freeze({
  headgear: 'none',
  cape: 'off',
  eyepatch: 'off',
});

export const STANDARD_SLOT_EDGES = Object.freeze({
  headgear: Object.freeze({
    none: Object.freeze(['wizard_hat', 'beast_ears']),
    wizard_hat: Object.freeze(['none']),
    beast_ears: Object.freeze(['none']),
  }),
  cape: Object.freeze({
    off: Object.freeze(['on']),
    on: Object.freeze(['off']),
  }),
  eyepatch: Object.freeze({
    off: Object.freeze(['on']),
    on: Object.freeze(['off']),
  }),
});

export const CAPE_10_ARTMESH_IDS = Object.freeze([
  'ArtMesh28', 'ArtMesh33', 'ArtMesh55', 'ArtMesh56', 'ArtMesh64',
  'ArtMesh65', 'ArtMesh66', 'ArtMesh67', 'ArtMesh68', 'ArtMesh134',
]);

export const EYE_L_13_ARTMESH_IDS = Object.freeze([
  'ArtMesh190', 'ArtMesh188', 'ArtMesh187', 'ArtMesh238', 'ArtMesh237',
  'ArtMesh185', 'ArtMesh236', 'ArtMesh184', 'ArtMesh183', 'ArtMesh182',
  'ArtMesh181', 'ArtMesh180', 'ArtMesh172',
]);

export function normalizeStandardSlots(raw = null) {
  const src = raw && typeof raw === 'object' ? raw : DEFAULT_STANDARD_SLOTS;
  const headgear =
    src.headgear === 'wizard_hat' || src.headgear === 'beast_ears' ? src.headgear : 'none';
  const cape = src.cape === 'on' ? 'on' : 'off';
  const eyepatch = src.eyepatch === 'on' ? 'on' : 'off';
  return { headgear, cape, eyepatch };
}

export function planSlotTransition(state, slot, target) {
  const cur = normalizeStandardSlots(state);
  const edges = STANDARD_SLOT_EDGES[slot];
  if (!edges || !(cur[slot] in edges)) {
    return { ok: false, steps: [], nextState: cur, reason: 'unknown_slot' };
  }
  const allowedTargets = slot === 'headgear' ? ['none', 'wizard_hat', 'beast_ears'] : ['off', 'on'];
  if (!allowedTargets.includes(target)) {
    return { ok: false, steps: [], nextState: cur, reason: 'invalid_target' };
  }
  if (cur[slot] === target) {
    return { ok: true, steps: [], nextState: cur, reason: 'noop' };
  }
  if (edges[cur[slot]].includes(target)) {
    const nextState = { ...cur, [slot]: target };
    return {
      ok: true,
      steps: [{ slot, from: cur[slot], to: target }],
      nextState,
      reason: 'direct',
    };
  }
  if (slot === 'headgear' && target !== 'none' && edges.none.includes(target)) {
    const midState = { ...cur, headgear: 'none' };
    const nextState = { ...midState, headgear: target };
    return {
      ok: true,
      steps: [
        { slot: 'headgear', from: cur.headgear, to: 'none' },
        { slot: 'headgear', from: 'none', to: target },
      ],
      nextState,
      reason: 'via_none',
    };
  }
  return { ok: false, steps: [], nextState: cur, reason: 'forbidden' };
}

export function resolveStandardCarrierAndMask(rawSlots) {
  const slots = normalizeStandardSlots(rawSlots);
  if (slots.headgear === 'beast_ears') {
    return {
      carrierId: 'Megumin_Standard_BeastEars_Variant',
      hideHatPart: false,
      hideCapeMeshes: slots.cape === 'off',
      hideLeftEyeMeshes: slots.eyepatch === 'on',
      attachEyepatchMesh: slots.eyepatch === 'on',
      slots,
    };
  }
  if (slots.eyepatch === 'on') {
    return {
      carrierId: 'Megumin_Standard_Eyepatch',
      hideHatPart: slots.headgear === 'none',
      hideCapeMeshes: slots.cape === 'off',
      hideLeftEyeMeshes: false,
      attachEyepatchMesh: false,
      slots,
    };
  }
  if (slots.headgear === 'none' && slots.cape === 'off') {
    return {
      carrierId: 'Megumin_No_Hat_or_Cape',
      hideHatPart: false,
      hideCapeMeshes: false,
      hideLeftEyeMeshes: false,
      attachEyepatchMesh: false,
      slots,
    };
  }
  return {
    carrierId: 'Megumin_Standard',
    hideHatPart: slots.headgear === 'none',
    hideCapeMeshes: slots.cape === 'off',
    hideLeftEyeMeshes: false,
    attachEyepatchMesh: false,
    slots,
  };
}
```

---

## 四、14 模型专属二阶物理链 `PHYSICS_PROFILES` 与零 GC 解算（R05, R15 / AC04, AC07）

### 4.1 14 套底层承载模型实测物理自由度与耦合系数总表（已核实参数极性 + 默认设计值）

基于 `t7-forensics`（board `#48` §3）对 `14` 套 `.moc3` 全参数顶点位移极性与 `.motion3.json` 曲线占用数的逐一核查：
- **通用头发组（`4` DOFs，`mode: 'additive'`）**：全部 `14` 套模型均含 `PARAM_HAIR_FRONT`（`+X`, `maxDisp=48.8`）、`PARAM_HAIR_SIDE`（`+X`, `137.2`；冬装 `27.8`）、`PARAM_FLUFFY`（`+Y` 蓬松弹跳, `39.6..165.0`）；`13` 套含有效 `PARAM_HAIR_BACK_01`（`+X`），唯独 **`Megumin_Evening_Dress_Star_Show` 的 `PARAM_HAIR_BACK_01` 未绑顶点（`maxDisp=0`）**，必须改绑其专属 `PARAM_HAIR_BACK_02`（`motAnim=0 -> mode: 'direct'`, `maxDisp=219.33, wDx=+141.06`）；`Megumin_Winter_Outfit` 则同时拥有动画化的 `PARAM_HAIR_BACK_01`（`79.89`）与未绑动画的 `PARAM_HAIR_BACK_02`（`65.54, mode: 'direct'`）。
- **量程与离散开关两条硬红线（已核实，board `#48` §3）**：
  1. **`Megumin_Legendary_Adventurer` 的 `7` 个饰品/裙摆参数量程为 `[-10, 0, 10]`**（其余全部模型及该模型帽/袍参数均为 `[-1, 0, 1]`）！求解器在归一化坐标 `q ∈ [-1, 1]` 内完成半隐式辛欧拉积分后，写回 `direct` 参数时必须乘以预缓存的半量程 `_bodyHalfSpan[i] = 0.5 * (max - min)`（`[-10, 10]` 时为 `10.0`，`[-1, 1]` 时为 `1.0`），否则这 `7` 个自由度振幅会缩小 `10` 倍近似冻结！
  2. **`Megumin_Winter_Outfit` 严禁驱动 `PARAM_CLOAK_CHANGE_R` / `PARAM_CLOAK_CHANGE_L`（`[0, 1]`）**：它们控制 `22` 个斗篷网格的离散形态切换，不仅不能进入 `PHYSICS_PROFILES`，还须加入 `js/motion-choreography.js` 的 `DISCRETE_SWITCH_PARAM_RE` 以保证姿势过渡中点原子切换。

| 承载模型 ID (`carrierId`) | 总活跃 DOF | 头发组 DOFs (`additive` / 特殊项) | 服装与头饰专属 DOFs（全部 `motAnim=0 -> mode: 'direct'`，标注实测 `maxDisp`、轴极性、固有频率 `freqHz`、阻尼比 `zeta`、父级传导链 `parent` 与槽位门控 `slotGate`） |
|---|---|---|---|
| `Megumin_No_Hat_or_Cape` | `5` | 标准 4 项（`HAIR_FRONT`, `HAIR_SIDE`, `HAIR_BACK_01`, `FLUFFY`） | `PARAM_LOWER_BODY_FLUFFY` (`39.97, +Y, torso, 1.56Hz, ζ=0.45, lift<-HAIR_SIDE`) |
| `Megumin_Standard` | `12` | 标准 4 项 | `PARAM_HAT_FRONT_SHAKE` (`86.14, +X, crown, 1.88Hz, ζ=0.45, gate:'hat'`, 补齐原生 `.physics3` 漏绑) -> `PARAM_HAT_BACK_SHAKE` (`107.69, +X/-Y, crown, 1.24Hz, ζ=0.40, couple:0.38, gate:'hat'`)；`PARAM_COLLAR_SHAKE_01` (`14.45, +X, collar, 2.30Hz, ζ=0.46`) -> `PARAM_COLLAR_SHAKE_02` (`23.24, +X, collar, 1.82Hz, ζ=0.43, couple:0.28`)；`PARAM_MANTLE_SHAKE_01` (`388.51, +X, torso, 1.14Hz, ζ=0.43, gate:'cape'`) -> `PARAM_MANTLE_SHAKE_02` (`189.65, +X, torso, 0.90Hz, ζ=0.38, couple:0.52, gate:'cape'`)；`PARAM_UPPER_BODY_FLUFFY` (`67.07, +Y, torso, 1.62Hz, ζ=0.44, lift<-MANTLE_01, gate:'cape'`)；`PARAM_LOWER_BODY_FLUFFY` (`39.97, +Y, torso, 1.52Hz, ζ=0.45`) |
| `Megumin_Standard_Eyepatch` | `12` | 标准 4 项 | 与 `Megumin_Standard` `8` 项专属 DOF 完全同构（含 `gate:'hat'` 与 `gate:'cape'` 动态掩码） |
| `Megumin_Standard_BeastEars_Variant` | `12` | 标准 4 项 | `PARAM_EAR_01_SHAKE` (`71.19, +X, crown, 2.65Hz, ζ=0.36`, 灵动兽耳根部) -> `PARAM_EAR_02_SHAKE` (`79.30, +X, crown, 2.15Hz, ζ=0.33, couple:0.44`, 耳尖Q弹回摆)；加 `COLLAR_01 -> COLLAR_02`、`MANTLE_01 -> MANTLE_02`（`gate:'cape'`）、`UPPER_BODY_FLUFFY`（`gate:'cape'`）、`LOWER_BODY_FLUFFY` |
| `Megumin_School_Outfit` | `12` | 标准 4 项 | 100% 保持已验收基线 `8` 项：`HAT_FRONT -> HAT_BACK`、`BAST_RIBBON -> TIE`、`CLOAK_01 -> CLOAK_02`、`LOWER_BODY_FLUFFY`（`lift<-CLOAK_01`）、`SKIRT_SHAKE` |
| `Megumin_Winter_Outfit` | `6` | 标准 4 项 + `PARAM_HAIR_BACK_02` (`65.54, +X, head, direct, 1.18Hz, ζ=0.44, parent:HAIR_BACK_01`) | `PARAM_UPPER_BODY_FLUFFY` (`19.99, +Y, collar, 1.95Hz, ζ=0.48`, 羊羔毛领与斗篷毛边呼吸起伏；严禁触碰 `PARAM_CLOAK_CHANGE_R/L`) |
| `Megumin_Swimsuit` | `10` | 标准 4 项 | `PARAM_BUST_RIBBON_SHAKE` (`15.77, +X, collar, 2.45Hz, ζ=0.42`)；`PARAM_BUSTFRILL_SHAKE_01` (`26.45, +X, collar, 2.20Hz, ζ=0.40`) -> `PARAM_BUSTFRILL_SHAKE_02` (`20.06, +X, collar, 1.85Hz, ζ=0.38, couple:0.36`)；`PARAM_FRILL_SHAKE` (`15.82, +X, torso, 1.92Hz, ζ=0.42`, 裙泳裤荷叶边)；`PARAM_UPPER_BODY_FLUFFY` (`27.25, +Y, collar, 1.90Hz, ζ=0.44`)；`PARAM_LOWER_BODY_FLUFFY` (`10.18, +Y, torso, 1.78Hz, ζ=0.45`) |
| `Megumin_Bath` | `4` | 标准 4 项 | 无额外有效服装物理参数（继承的 `COLLAR/MANTLE/HAT` 实测 `maxDisp=0` 不予绑定，湿发柔顺高阻尼微调 `zetaScale*1.08`） |
| `Megumin_Pajamas` | `5` | 标准 4 项 | `PARAM_COLLAR_SHAKE` (`24.58, +X, collar, 1.96Hz, ζ=0.46`, 睡衣宽松领口柔和摆动) |
| `Megumin_Cafe_Worker` | `11` | 标准 4 项 | `PARAM_HEADRIBBON_SHAKE` (`25.67, +Y, crown, 2.48Hz, ζ=0.39, lift<-HAIR_SIDE`, 发带蝴蝶结垂向弹跳)；`PARAM_BUSTRIBBON_SHAKE` (`55.66, +X, collar, 2.24Hz, ζ=0.43`)；`PARAM_APRON_SHAKE` (`157.54, +X, torso, 1.38Hz, ζ=0.44`) -> `PARAM_SKIRT_SHAKE` (`99.04, +X, torso, 1.22Hz, ζ=0.42, couple:0.30`) -> `PARAM_FRILL_SHAKE` (`67.47, +X, torso, 1.56Hz, ζ=0.40, couple:0.28`)；`PARAM_UPPER_BODY_FLUFFY` (`11.96, +Y, collar, 1.84Hz`)；`PARAM_LOWER_BODY_FLUFFY` (`48.50, +Y, torso, 1.50Hz, lift<-APRON_SHAKE`) |
| `Megumin_Evening_Dress_Star_Show` | `10` | `HAIR_FRONT`, `HAIR_SIDE`, `FLUFFY` (`additive`) + `PARAM_HAIR_BACK_02` (`219.33, +X, head, direct, 1.16Hz, ζ=0.41`) | `PARAM_FEATHERACC_SHAKE_01` (`107.65, +X, crown, 2.08Hz, ζ=0.38`) -> `PARAM_FEATHERACC_SHAKE_02` (`39.75, +X, crown, 1.68Hz, ζ=0.35, couple:0.42`, 头饰轻羽滞后颤动)；三层礼服长裙级联波浪：`PARAM_SKIRT_SHAKE_01` (`417.63, +X, torso, 1.12Hz, ζ=0.44`) -> `PARAM_SKIRT_SHAKE_02` (`96.00, +X, torso, 0.96Hz, ζ=0.41, couple:0.40`) -> `PARAM_SKIRT_SHAKE_03` (`239.39, +X, torso, 0.84Hz, ζ=0.38, couple:0.48`)；`PARAM_LOWER_BODY_FLUFFY` (`65.19, +Y, torso, 1.36Hz, lift<-SKIRT_01`) |
| `Megumin_Legendary_Adventurer` | `17` | 标准 4 项 | `[-1, 1]` 量程（`halfSpan=1.0`）：`PARAM_HAT_FRONT_SHAKE` (`139.00, +X, crown, 1.72Hz, ζ=0.44`) -> `PARAM_HAT_BACK_SHAKE` (`129.02, +X/+Y, crown, 1.14Hz, ζ=0.39, couple:0.40`)；`PARAM_ROBE_SHAKE_01` (`343.68, +X, torso, 1.04Hz, ζ=0.43`) -> `PARAM_ROBE_SHAKE_02` (`531.72, +X, torso, 0.82Hz, ζ=0.37, couple:0.55`)；`PARAM_UPPER_BODY_FLUFFY` (`137.08, +Y, torso, 1.48Hz, lift<-ROBE_01`)；`PARAM_LOWER_BODY_FLUFFY` (`132.61, +Y, torso, 1.32Hz, lift<-ROBE_02`)。`[-10, 10]` 量程（**`halfSpan=10.0`**）：`PARAM_RING_SHAKE` (`69.44, +X, collar, 2.55Hz, ζ=0.35`)；`PARAM_NECKRACE_SHAKE_01` (`39.11, +X, collar, 2.18Hz, ζ=0.40`) -> `PARAM_NECKRACE_SHAKE_02` (`23.29, +X, collar, 1.82Hz, ζ=0.38, couple:0.34`)；`PARAM_RIBBON_SHAKE` (`221.22, +X, collar, 1.54Hz, ζ=0.41`)；`PARAM_SKIRT_SHAKE_01` (`99.15, +X, torso, 1.28Hz, ζ=0.44`) -> `PARAM_SKIRT_SHAKE_02` (`34.29, +X, torso, 1.06Hz, ζ=0.41, couple:0.35`) -> `PARAM_FRILL_SHAKE` (`6.26, +X, torso, 1.62Hz, ζ=0.42, couple:0.25`) |
| `Megumin_Maid_Matching_Pose` | `16` | 标准 4 项 | `PARAM_HEADDRESS_SHAKE_01` (`22.62, +X, crown, 2.36Hz, ζ=0.42`) -> `PARAM_HEADDRESS_SHAKE_02` (`91.37, +X, crown, 1.84Hz, ζ=0.38, couple:0.40`, 女仆蕾丝发带垂尾)；`PARAM_COLLAR_SHAKE` (`18.70, +X, collar, 2.28Hz`) -> `PARAM_RIBBON_SHAKE` (`44.32, +X, collar, 1.90Hz, couple:0.26`)；`PARAM_COSTUME_SHAKE` (`41.81, +X, torso, 1.58Hz`)；`PARAM_APRON_SHAKE` (`71.90, +X, torso, 1.42Hz, ζ=0.43`) -> `PARAM_SKIRT_SHAKE` (`104.85, +X, torso, 1.24Hz, couple:0.32`) -> `PARAM_HEM_SHAKE` (`243.45, +X, torso, 0.98Hz, ζ=0.39, couple:0.46`) -> `PARAM_FRILL_SHAKE` (`33.33, +X, torso, 1.48Hz, couple:0.28`)；`PARAM_BAST_SHAKE` (`12.40, +Y, collar, 2.35Hz, ζ=0.46`)；`PARAM_UPPER_BODY_FLUFFY` (`19.66, +Y, collar, 1.76Hz`)；`PARAM_LOWER_BODY_FLUFFY` (`89.10, +Y, torso, 1.38Hz, lift<-HEM_SHAKE`) |
| `Megumin_New_Year_Kimono` | `11` | 标准 4 项 | `PARAM_HAIRACCE_SHAKE_01` (`80.96, +X, crown, 2.12Hz, ζ=0.40`) -> `PARAM_HAIRACCE_SHAKE_02` (`117.27, +X, crown, 1.64Hz, ζ=0.36, couple:0.44`, 新年椿花流苏发饰二段摇曳)；`PARAM_ACCE_SHAKE` (`58.03, +X, collar, 1.94Hz, ζ=0.42`)；`PARAM_WAIST_SHAKE` (`133.48, +X, torso, 1.32Hz, ζ=0.43`, 袴腰带垂结)；`PARAM_SLEEVE_SHAKE` (`171.94, +X, arm, 1.18Hz, ζ=0.41`, 二尺袖宽振袖袂——受 `uArmX` 躯干与双肩臂转角联合激励)；`PARAM_UPPER_BODY_FLUFFY` (`23.56, +Y, torso, 1.68Hz`)；`PARAM_LOWER_BODY_FLUFFY` (`33.59, +Y, torso, 1.44Hz, lift<-SLEEVE_SHAKE`) |

### 4.2 定容 `MAX_BODY_DOFS = 20` TypedArray 零 GC 热路径与槽位掩码（R05, R15 / AC04）

为在支持 `4..17` 个可变 DOF 的同时保持 Task 5 实测 `< 0.15ms/帧`（基准 `0.0016ms/帧`）且稳态 **`0` 逐帧堆分配**：
- 构造期一次性预分配容量 `MAX_BODY_DOFS = 20` 的全部类型化数组：`_q = new Float64Array(20)`、`_v = new Float64Array(20)`、`_bodyIdx = new Int16Array(20)`、`_parentIdx = new Int8Array(20)`、`_liftFromIdx = new Int8Array(20)`、`_bodyModeAdd = new Uint8Array(20)`、`_bodyAxisY = new Uint8Array(20)`、`_bodyActiveMask = new Uint8Array(20)`、`_bodyMin = new Float32Array(20)`、`_bodyMax = new Float32Array(20)`、`_bodyHalfSpan = new Float32Array(20)`、`_lastOut = new Float32Array(20)`，以及第 `7` 个运动学锚点 `armX = new AnchorTracker()`（读取预绑定的 `PARAM_SHOULDER_R/L`、`PARAM_ARM_R/L`、`PARAM_HAND_R/L_ROTATE` 叠加 `uTorsoX` 驱动和服振袖）。
- 模型加载或常服切槽时调用 `physicsEngine.setProfile(carrierId, paramMap, { hideHatPart, hideCapeMeshes })`，仅在切装/切槽事件（非帧循环）重填 `_activeBodyCount` 与 `_bodyActiveMask[i]`：若某自由度带 `slotGate: 'hat'` 且 `hideHatPart === true`（或 `slotGate: 'cape'` 且 `hideCapeMeshes === true`），置 `_bodyActiveMask[i] = 0`、清零 `_q[i] = _v[i] = 0` 并将其参数写回默认值 `0`，热循环直接 `if (activeMask[i] === 0) continue;` 跳过积分与写回：

```js
export const MAX_BODY_DOFS = 20;

export function writeSolvedPhysicsDofs({
  cm,
  vals,
  count,
  activeMask,
  qArr,
  specs,
  bIdx,
  bDescs,
  bMin,
  bMax,
  bHalfSpan,
  bModeAdd,
  lastOut,
  softRailFn,
  readFastFn,
  writeFastFn,
}) {
  for (let i = 0; i < count; i++) {
    if (activeMask[i] === 0) {
      lastOut[i] = 0;
      continue;
    }
    const spec = specs[i];
    const qNorm = softRailFn(qArr[i], spec.maxAmp * 0.86, spec.maxAmp);
    const scaled = qNorm * bHalfSpan[i];
    const idx = bIdx[i];
    const desc = bDescs[i];
    if (bModeAdd[i] === 1) {
      const cur = readFastFn(cm, vals, idx, desc);
      const railLim = bHalfSpan[i] * 0.995;
      const railKnee = bHalfSpan[i] * 0.90;
      lastOut[i] = writeFastFn(
        cm,
        vals,
        idx,
        desc,
        bMin[i],
        bMax[i],
        softRailFn(cur + scaled, railKnee, railLim),
      );
    } else {
      lastOut[i] = writeFastFn(cm, vals, idx, desc, bMin[i], bMax[i], scaled);
    }
  }
}
```

---

## 五、动态动作池（`00_Excite_02` & `102_めぐみん`）与 14 模型 `00_Skill_02` 闭眼保护（R06 / AC05）

### 5.1 14 模型 `00_Skill_02` 与两大限定动作曲线取证（已核实，board `#48` §4）

1. **`00_Skill_02.motion3.json`（`14/14` 全模型一致，已核实）**：全部 `14` 套模型均拥有 `Duration = 3.33s` 的空蓝瘫软虚脱动作，眼部曲线完全同构（`PARAM_EYE_L_OPEN: 1.494 -> 0.562 -> 0.005`、`PARAM_EYE_R_OPEN: 1.494 -> 0.562 -> 0.005`、`PARAM_LIGHT: 0 -> 0 -> 0`、`PARAM_EYE_01 = 1`、`PARAM_EYE_02 = 0`）。既有 `shouldSuppressAutoEyeBlink('00_Skill_02')` 与 `exhausted` 风味红瞳禁令在 `14` 套模型上 100% 原生通用。
2. **`00_Excite_02.motion3.json`（仅 `Megumin_Standard_BeastEars_Variant`，`index = 7`）**：`Duration = 2.33s`、`Fps = 30`、`CurveCount = 106`；表现为双臂高举兽爪扑跃亮相（`PARAM_SHOULDER_R/L -> -27.8`、`PARAM_ARM_R/L -> +49.3`、手型由 `PARAM_HAND_R/L_07` 切为兽爪手型 `PARAM_HAND_R/L_13: 0 -> 1`、`EYE_TWINKLE_01 = 0.438`、`PARAM_MOUTH_FORM_01 = 1.0`）。播放策略与常规非待机 `00_*` 完全一致：`setIsLoop(false)` + `setFadeOutTime(0)` 入场并自然保持末帧姿态。
3. **`102_めぐみん.motion3.json`（仅 `Megumin_Evening_Dress_Star_Show`，`index = 19`）与两项专属定格保护（已核实陷阱 A & B）**：
   - 曲线实测：`Duration = 0.10s`（`30fps` 下仅 `3` 帧快门定格！`CurveCount = 104`），瞬间摆出晚礼服星夜舞台专属 **左眼闭合 Wink + 右眼睁大红瞳星光亮相 Pose**（`PARAM_EYE_L_OPEN: 1.5 -> 0.0`、`PARAM_EYE_R_OPEN: 1.5`、`PARAM_LIGHT: 0 -> 26.457`、`PARAM_CHEEK_01: 1.0`、专属礼服手型 `PARAM_HAND_R/L_12: 0 -> 1`、`ANGLE_Y = -26.59, ANGLE_Z = -19.18, BODY_ANGLE_X = -9.05`）。
   - **保护机制 A（防止 `im.eyeBlink` 破坏单眼 Wink）**：`0.10s` 播完后 `mm.isFinished() === true`，`vendor/cubism4.min.js` 默认会重新接管 `eyeBlink.updateParameters()` 将左眼 `PARAM_EYE_L_OPEN` 强行刷回 `1.0` 睁眼，毁掉标志性 Wink。因此扩展 `shouldSuppressAutoEyeBlink(motionName)`：当 `motionName === '00_Skill_02' || motionName === '102_めぐみん'` 时一律返回 `true`，在 `102_めぐみん` 持续定格期间关闭自动眨眼与过渡软眨眼掩码，完整保留左闭右睁单眼 Wink！
   - **保护机制 B（`0.10s` 快门动作平滑骨骼入场与原生 `PARAM_LIGHT = 26.457` 星光放行）**：在 `playMotion()` 中对 `Duration <= 0.25s` 的快照型姿态动作（`102_めぐみん`）强制启用参数空间平滑插值 `useCustomPoseBlend`（默认 `crossfadeMs = 420ms`，`setIsLoop(false)`、`setFadeOutTime(0)`），使角色在 `420ms` 内丝滑摆入星夜亮相定格而非 `100ms` 瞬移跳帧；同时在 `stepOverlaysAndLightGate()` 与 `_updateAndApplyOverlays()` 中，当激活主动作是 `'102_めぐみん'` 且未处于 `exhausted` 上下文时，放行其动作自带的 `PARAM_LIGHT`（仅受 `PARAM_LIGHT_SAFE_MAX = 30.0` 安全上限钳制，不再被空 `overlaySlots` 清零）。

### 5.2 动态动作池按载体自动伸缩机制（`js/choreography-director.js` + 工作台联动）

- 舞台每次完成模型加载或同载体切槽后，将 `this.modelMeta.motions.map((m) => m.name)` 传入 `dialogueController.director.setAvailableMotions(motionNames)`，并同步重绘 `#actionDrawer` 的 `#motionGrid` 与 `#labModePanel` 的自由动作试演下拉框：
  - 当 `'00_Excite_02'` 在可用集合中（`Megumin_Standard_BeastEars_Variant`）时：导演在 `excited.mid`（权重 `0.34`）、`excited.high`（权重 `0.42`）及 `happy.high`（权重 `0.26`）候选池动态混入 `'00_Excite_02'`，并加入 `CLIMAX_RELEASE_MOTIONS`。
  - 当 `'102_めぐみん'` 在可用集合中（`Megumin_Evening_Dress_Star_Show`）时：导演在 `proud.high`（权重 `0.45`）、`smug` 风味（`emotion` 为 `proud`/`excited` 时权重 `0.36`）与晚礼服登场亮相动作中动态混入 `'102_めぐみん'`。
  - 切回其余 `12` 套承载模型时，`setAvailableMotions()` 立即移除上述动态覆盖项，候选池 100% 精确收敛回标准 `19 × 9`（`R06 / AC05`）。

---

## 六、统一脚底基线取景、`全身 / 半身` 缓动镜头、打断换装与 `switchSeq` 互斥热切（R07, R08, R15 / AC06, AC07）

### 6.1 14 模型几何不变量与恒定头身比取景公式（已核实坐标 + 默认设计值）

`t7-forensics`（board `#48` §5）实测揭示了一个极具价值的跨模型同构不变量：**全部 `14` 套模型的 `PartHead` 世界纵坐标区间完全恒定为 `Y ∈ [1191.56, 1793.70]`（中心 `cy = 1492.63`）**，解剖学腰带基准恒在 `wy_waist = 100.0`，而含帽最高点跨度从无帽 `1843.50`、兽耳 `2045.86`、标准魔导帽 `2197.39` 一直延伸至 `Megumin_Legendary_Adventurer` 高耸大魔导帽尖 `2490.09`（法袍宽度 `X = ±1223.92`），脚底 `min_y_default` 则分布在 `[-1801.68, -1764.92]`（相差 `36.76` 世界单位）。

若沿用旧版按 `im.originalHeight` 或各模型动态 `maxY` 归一化缩放，会导致两个严重视觉缺陷：① 常服摘戴魔导帽/兽耳时角色头身大小突然跳变 `~15%`；② `Legendary_Adventurer` 因高帽被整体缩矮一截。因此采用 **固定人体世界跨度 + 逐模型 `min_y_default` 脚底对齐地板线** 精确公式：

```js
export const FLOOR_TARGET_WORLD_Y = -1798.0;
export const CANVAS_ORIGIN_X = 1500.0;
export const CANVAS_ORIGIN_Y = 2250.0;
export const FULL_BODY_REF_SPAN_Y = 4320.0; // covers wy in [-1800, +2520] (Legendary hat tip 2490 inside margin)
export const FULL_BODY_REF_SPAN_X = 2500.0; // covers wx in [-1250, +1250] (Legendary robe +-1223.9 inside margin)
export const HALF_BODY_WAIST_WORLD_Y = 100.0;
export const HALF_BODY_REF_SPAN_Y = 2390.0; // covers wy in [100, 2490]
export const HALF_BODY_REF_SPAN_X = 2200.0;

export function computeNormalizedCameraTransform({
  mode = 'half',
  viewportW = 900,
  viewportH = 848,
  minYDefault = FLOOR_TARGET_WORLD_Y,
} = {}) {
  const w = Math.max(1, Number(viewportW) || 900);
  const h = Math.max(1, Number(viewportH) || 848);
  const minY = Number.isFinite(Number(minYDefault)) ? Number(minYDefault) : FLOOR_TARGET_WORLD_Y;

  if (mode === 'full') {
    const scale = Math.min((h * 0.92) / FULL_BODY_REF_SPAN_Y, (w * 0.88) / FULL_BODY_REF_SPAN_X);
    const floorScreenY = h * 0.95;
    const x = w * 0.5 - scale * CANVAS_ORIGIN_X;
    // Aligns model's exact foot minYDefault onto floorScreenY (equivalent to dy = -1798.0 - minYDefault)
    const y = floorScreenY - scale * (CANVAS_ORIGIN_Y - minY);
    return { mode: 'full', scale, x, y, floorScreenY };
  }

  if (mode === 'closeup') {
    const scale = Math.min((h * 2.18) / 4500.0, (w * 1.65) / 3000.0);
    const x = w * 0.5 - scale * CANVAS_ORIGIN_X;
    const y = h * 0.44 - scale * 4500.0 * 0.255;
    return { mode: 'closeup', scale, x, y, floorScreenY: null };
  }

  // Default 'half' ('halfbody' alias compatible): locks face/eyes & waist across all 14 outfits
  const scale = Math.min((h * 0.90) / HALF_BODY_REF_SPAN_Y, (w * 0.90) / HALF_BODY_REF_SPAN_X);
  const waistScreenY = h * 0.96;
  const x = w * 0.5 - scale * CANVAS_ORIGIN_X;
  const y = waistScreenY - scale * (CANVAS_ORIGIN_Y - HALF_BODY_WAIST_WORLD_Y);
  return { mode: 'half', scale, x, y, floorScreenY: null };
}

export function easeInOutCubic(u) {
  const t = u < 0 ? 0 : u > 1 ? 1 : u;
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}
```

- **几何与体验验证（已核实算术）**：
  1. `full` 模式下，全部 `14` 套模型的脚尖 `wy = minYDefault` 经 `sy = y + scale * (2250 - minYDefault) === 0.95 * h` **严格踩在同一条像素地板线上（误差 `0.00px`）**；且因 `scale` 不依赖当前是否戴帽，常服切换 `none <-> wizard_hat <-> beast_ears` 时头部与身体比例 **`0.0px` 缩放跳动**；`Legendary_Adventurer` 最高帽尖 `wy = 2490` 落在 `sy = 0.95*h - scale*(2490 - (-1764.92)) ≈ 0.036*h >= 0`，法袍 `2447.8 <= 2500`，全画幅无裁顶无裁边。
  2. `half` 模式下，`14` 套模型的脸部中心 `PartHead.cy = 1492.63` 锁定在同一屏幕像素高度 `sy ≈ 0.435 * h`，高帽尖 `wy = 2490` 落在 `sy ≈ 0.06 * h` 完整入画。
  3. **镜头平滑缓动与持久化（R07 / AC06）**：点击舞台右上 `全身 / 半身` 按钮或调用 `setCameraMode('full' | 'half', { durationMs: 320 })` 时，在预分配标量对象 `_camTween = { active, startMs, durationMs: 320, fromX, fromY, fromScale, toX, toY, toScale }` 上按 `easeInOutCubic` 逐帧插值（`320ms >= 250ms`，`0` 堆分配），并将模式写入 `localStorage.setItem('megumin_camera_mode_v1', mode)`；换装热切新模型挂载瞬间则以 `immediate: true` 直接按新模型 `min_y_default` 一步到位对齐地板线，杜绝新模型先悬空再滑落的视觉穿帮。

### 6.2 手动打断换装 vs AI 当轮非自断协同换装时序对比（R08, R11, R15 / AC07, AC09）

```mermaid
sequenceDiagram
    participant User as "用户 / 工作台 UI"
    participant DC as "DialogueController"
    participant Bus as "MeguminTTSAudioBus + wLipSync (常驻单实例)"
    participant Stage as "MeguminLive2DStage (switchSeq 互斥)"
    participant GW as "server.py + llm_client.py"

    Note over User,GW: "路径 A: 用户在播音或流式生成中途手动点击衣橱换装 (R08 立即打断)"
    User->>DC: "点击衣橱卡片 -> setCostumeUI(outfitId, {source: manual})"
    DC->>DC: "interrupt() -> turnId++, abort fetch reader & WAV prefetch, finalizeStreamContinuation()"
    DC->>Bus: "audioBus.stop({resetEngine: true}) (停当前音源, 保留 AudioContext 与 voiceSourceBus)"
    User->>Stage: "switchCostume(targetMeta, {vfxPreset, playDebut: true})"
    Stage->>Stage: "seq = ++switchSeq; 启动零GC换装特效 (t = 0ms)"
    Stage->>GW: "GET /api/model?costume=... & GET /models/{carrierId}/..."
    GW-->>Stage: "返回元数据与贴图/.moc3 (Native-5 内存已规范化)"
    Stage->>Stage: "等待特效遮罩峰值 (t ~ 350ms): 校验 seq === switchSeq, removeChild + oldModel.destroy({children:true,texture:true,baseTexture:true})"
    Stage->>Stage: "挂载新模型 + 重绑 TypedArray 参数表与 PHYSICS_PROFILES + 对齐脚底镜头 + 播放亮相动作"

    Note over User,GW: "路径 B: AI 对话当轮返回 costume_action 协同换装 (R11 严禁自我打断语音)"
    User->>DC: "发送对话: 换上泳装吧!"
    DC->>GW: "POST /api/chat/stream { message, costume_state: { outfit, slots } }"
    GW-->>DC: "NDJSON segment 0 (0ms 闭合即出, 害羞嘴硬台词)"
    DC->>Bus: "speakStream(clause0a/0b) 立即开播语音并驱动当前模型口型"
    GW-->>DC: "NDJSON done { ok: true, costume_action: { type: change, outfit: swimsuit } }"
    DC->>Stage: "setCostumeUI(swimsuit, {fromAiTurn: true}) (绝不调用 interrupt()!)"
    Stage->>Stage: "特效绽放并在 ~350ms 峰值无缝热切新模型; AudioContext 与 voiceSourceBus 全程不断流"
    Bus-->>Stage: "新模型挂载后下一帧 beforeModelUpdate 自动接续 lipSyncEngine.update() 实时口型!"
```

### 6.3 `switchSeq` 单调互斥锁与 PIXI/WebGL 纹理零泄漏销毁协议（R08, R15 / AC07）

1. **并发竞态消除（`switchSeq`）**：用户快速连点多套服装时，每次请求递增 `const mySeq = ++this._switchSeq`。异步 `fetch` 与 `PIXI.live2d.Live2DModel.from(modelUrl, { autoInteract: false, motionPreload: 'NONE' })` 返回后，第一时间检查 `if (mySeq !== this._switchSeq)`：若已被更新请求抢占，**立即对刚创建但未上台的过期模型实例执行 `staleModel.destroy({ children: true, texture: true, baseTexture: true })`** 并直接返回 `{ ok: false, superseded: true }`，绝不挂载到 `this.app.stage`。
2. **旧模型显存彻底回收（已核实 `vendor/cubism4.min.js:103536` 行为，board `#48` §6）**：`Live2DModel.prototype.destroy(options)` 仅当 `options?.texture === true` 且 `options?.baseTexture === true` 时才销毁 `2048×2048` WebGL 纹理。因此模型替换标准卸载序列固定为：
   - 解绑旧 `im` 上的 `beforeMotionUpdate`、`afterMotionUpdate`、`beforeModelUpdate` 监听器并恢复 `im.updateFocus`；
   - 若旧模型挂载了 `beast_ears + eyepatch` 的 `SimpleMesh` 子节点，先将其从旧模型 `removeChild`（共享的眼罩 `PIXI.Texture` 与伴随 Core 实例缓存在 Stage 级复用，不重复创建）；
   - `this.app.stage.removeChild(oldModel)`；
   - `oldModel.destroy({ children: true, texture: true, baseTexture: true })`；
   - 调用 `PIXI.utils.clearTextureCache()` 中针对该旧载体 URL 前缀的缓存清理（保留共享特效纹理图集与眼罩缓存纹理），确保连续 `>= 15` 次快速跨服装/槽位热切后 WebGL 纹理数恒定、零累积泄漏，且 `this.app`（单 WebGL 上下文）与 `audioBus.audioCtx` / `lipSyncEngine.getVoiceSourceBus()` / `wlipsyncNode` 保持单实例 `0` 重建（`R15 / AC07`）。

---

## 七、多组可选零 GC 换装视觉特效（4+1 预设）与程序化合成魔力音效（R09, R15 / AC08）

### 7.1 预分配 SoA 粒子环形池与多层遮罩架构（稳态 `0` 堆分配）

在 `this.app.stage` 顶层（`zIndex` 高于 `Live2DModel`）常驻一个 `vfxContainer = new PIXI.Container()`（空闲时 `vfxContainer.visible = false`，渲染器 `0` 遍历开销）：
- **共享程序化纹理图集（启动期单次生成）**：在 `1` 张 `256×64` 离屏 `<canvas>` 上一次性绘制 `4` 个 `64×64` 子纹理象限——① 柔光圆雾点（烟雾/光晕）、② 四芒星闪光（星光/魔法阵星屑）、③ 菱形火舌（爆炎火苗）、④ 绯樱花瓣剪影，再加 `1` 张 `256×256` 双圈红魔几何符文阵纹理，全部驻留同一 GPU 小纹理（总显存 `< 320 KB`）。
- **固定容量粒子池（`MAX_VFX_PARTICLES = 96`）**：初始化时一次性创建 `96` 个 `PIXI.Sprite`（加 `2` 个反向旋转魔法阵环 `ringInner`/`ringOuter` 与 `1` 个中心遮蔽柔光幕 `peakVeilSprite`），粒子动力学状态全部存于结构体数组（SoA）：`Float32Array(96)`（`_px, _py, _vx, _vy, _ay, _scale0, _scale1, _rot, _vrot, _life, _maxLife`）、`Uint32Array(96)`（`_tint`）、`Uint8Array(96)`（`_alive`）。每帧 `stepVfx(dt)` 仅做数组下标算术与既有 `Sprite` 属性赋值（`x, y, scale, rotation, alpha, tint, visible`），**运行期 `new` 次数严格为 `0`**。

### 7.2 `4 + 1` 套换装视觉特效预设与全量/局部双档时序表（默认设计值 + 估算遮蔽窗口）

| 预设 ID (`vfxPreset`) | UI 名称 | 视觉风格与着色器/混合模式 | 整套换装总时长 / 峰值换模点 | 常服单槽切换局部模式（`~400ms`） |
|---|---|---|---|---|
| `crimson_magic_circle` | 红魔爆炎魔法阵（默认） | 脚下与胸前双层红金符文阵反向旋转扩张 + 绯红(`#FF3B4E`)/鎏金(`#FFD166`)上升星火，`ADD` 加法混合 + 峰值深红金闪光幕 | `900ms` / **`350ms`**（遮蔽幕 `alpha >= 0.90`） | `400ms` / `150ms`，锚定目标部位（头顶 `wy=1750` / 左眼 `(110,1395)` / 披风肩部 `wy=850`），`32` 颗红金星火局部绽放 |
| `starry_smoke` | 星光魔力烟雾 | 紫罗兰(`#9D7BFF`)/珍珠白(`#F5EEFF`)蓬松烟团向外翻滚包裹全身 + 四芒星闪烁微粒，柔和梦幻遮蔽 | `900ms` / **`350ms`**（烟团中心 `alpha >= 0.92`） | `400ms` / `150ms`，目标部位轻盈紫白星雾噗的一声散开 |
| `flame_burst` | 红魔烈焰迸发 | 高初速螺旋上升深红(`#E62E3A`)/炽橙(`#FF8C38`)火舌柱 + 飞溅火星，`ADD` 高对比燃系转场 | `880ms` / **`340ms`**（烈焰核心柱 `alpha >= 0.90`） | `400ms` / `150ms`，目标部位小型爆炎火环闪现 |
| `petal_swirl` | 绯樱花瓣旋风 | 螺旋上升绯樱粉(`#FF9EB5`)/深绯(`#D9385A`)花瓣流围绕身体回旋 + 暖粉柔光幕，优雅柔和 | `920ms` / **`360ms`**（花瓣漩涡核心 `alpha >= 0.88`） | `400ms` / `150ms`，目标部位一簇绯樱花瓣轻旋掠过 |
| `none` | 无特效（瞬切） | 不激活 `vfxContainer`，模型就绪后单帧直接原子替换 | `0ms` / `0ms` | `0ms` / `0ms` |

- **自适应峰值遮蔽锁（防慢盘闪烁，默认设计值）**：当整套换装需要跨载体加载新 `.moc3`/PNG 时，`t = 0ms` 立即启动特效并在后台并发拉取新模型；到达 `swap_peak_ms`（`~350ms`）时，若新模型已就绪则立即在遮蔽幕峰值完成 `removeChild` -> `addChild` -> 亮相动作并进入后半段散开消退；若冷盘加载尚未返回，遮蔽幕在峰值保持微幅呼吸脉动（最长保护上限 `1200ms`），直至新模型挂载完毕那一帧再开始消散，确保无论快慢均**零白屏、零半截贴图闪烁**。

### 7.3 可选纯 WebAudio 程序化魔力合成音效（R09 / AC08，默认关闭）

- **零音频素材文件**：不新增任何 `.wav`/`.mp3` 静态资产，复用已解锁的 `audioBus.audioCtx`（若尚未解锁或 `sfxEnabled === false` 则静默跳过，绝不抛错、绝不阻塞换装）。
- **独立旁路输出（不污染口型）**：合成节点直连 `audioCtx.destination`，**严禁接入 `lipSyncEngine.getVoiceSourceBus()`**，因此换装提示音绝不会触发惠惠张嘴动口型！
- **四风格音色合成配方（默认设计值，峰值 `-14 dBFS`，时长 `<= 0.42s`）**：
  - `crimson_magic_circle`：三角波 + 正弦泛音五度上行琶音（`D5 -> A5 -> D6 -> F#6`）叠高频带通闪烁包络；
  - `starry_smoke`：柔和低通白噪噗声（`900Hz -> 320Hz` 指数扫频，`0.18s`）配清脆风铃正弦双音（`E6 -> B6`）；
  - `flame_burst`：带通滤波噪声火浪（`240Hz -> 680Hz -> 180Hz`）叠低音脉冲（`110Hz -> 55Hz`）；
  - `petal_swirl`：五声音阶轻巧竖琴泛音滑奏（`F#5 -> A5 -> B5 -> D6 -> F#6`）。
  每个临时 `OscillatorNode`/`AudioBufferSourceNode` 在 `stop(t0 + dur)` 后通过 `onended` 立即 `disconnect()`，零节点残留。

---

## 八、AI 实时着装感知、`IncrementalSegmentStreamParser` 顶层 `costume_action` 流式解析与傲娇/自主换装协议（R10, R11 / AC09, AC10）

### 8.1 `costume_state` 请求契约与 `L0` / `L1` 动态着装上下文注入（R10 / AC09）

1. **向后兼容请求体（`POST /api/chat/stream` 与 `POST /api/chat`）**：
   - 扩展 `server.py:_parse_chat_request_body()` 同时解析 `message` 与可选对象字段 `costume_state`：
     `{"message": "你现在穿的是什么衣服？", "costume_state": {"outfit": "standard", "slots": {"headgear": "wizard_hat", "cape": "on", "eyepatch": "off"} } }`。
   - 当旧客户端或既有 `151` 项单测未传 `costume_state`（或传入非字典类型）时，自动回退为默认校服状态 `{"outfit": "school_outfit", "slots": None}`；若传入未知 `outfit` 或非法槽位值，按白名单静默归一化为安全默认值，绝不因附属状态字段阻断正常对话。
2. **`L0` 尾部动态系统块注入（保护 DeepSeek Prefix Cache，已核实 `llm_client.py:2307`）**：
   - 在 `server.py:_prepare_chat_turn_context()` 中构造 `[当前装扮状态与换装协议]` 文本块，与 `l1_context`、`l2_context` 一起拼入 `dynamic_context`（在默认 `trailing_system` 模式下作为尾部独立系统提示下发，使首条 `persona.txt` 保持字节不变，100% 命中上游 Prefix Cache）：
     - 注入当前服装中文名、外观细节摘要（如泳装赤脚荷叶边、新年宽袖振袖白足袋草履、常服当前三槽具体穿戴「魔导帽:未戴 / 披风:已穿 / 眼罩:未戴」）、合法 `11` 套 `outfit` ID 速查表与常服 `3` 槽合法枚举值；
     - 注入 `StudioHTTPServer` 内存会话台账 `_costume_ledger` 中的 `L1` 最近一次换装记录（如 `最近换装：2轮前应用户要求换为「夏日荷叶边泳装」(comply_shy)`），使惠惠在多轮闲聊中始终记得刚刚换过衣服的原因与心情。
3. **`prompts/persona.txt` 增量规则与禁词安全红线（已核实测试约束，board `#48` §7）**：
   - `test_task2_bilingual_persona.py:27,248-298`、`test_task3_choreography_director.py:835-885` 与 `test_task4:525-565` 强制校验 `persona.txt` 中所有以 `{` 开头且含 `"segments"` 的示例行（`ja` 长度 `30..95`、纯 `cp932`、无 ASCII 英文、**严禁包含 `BAD_JA_WORDS` 中的 `"べ、別に"`**、保留 `eyeGlow:true` 与全部 `10` 个原著锚点词）。
   - 因此 `persona.txt` 保留既有示例 A–F 原文一字不改，仅在【JSON与8情绪/红眼】段末追加紧凑无违规词的 `costume_action` 顶层字段规则（明确提醒日语害羞嘴硬用「ちょ、ちょっと待ってください」「ふ、ふふん、仕方ありませんね」「あまりジロジロ見ないでくださいよ」，**严禁写模板傲娇词「べ、別に」或中文「才不是为了你」**）。

### 8.2 `IncrementalSegmentStreamParser` 顶层 `costume_action` 零延迟流式解析（R11 / AC09）

`t7-forensics`（board `#48` §6）精准定位了现网 `llm_client.py:1214, 1277` 的两处提前终止点：原状态机在 `"segments"` 数组读到 `]` 或满 `max_segments` 时直接置 `self._state = 9` (`DONE`)，导致排在 `"segments"` 之后的顶层 `"costume_action": {...}` 被截断丢弃。Task 7 对状态机做如下精确无损扩展：

1. **前/后位置双向兼容且首段 `TTFA` 零额外延迟**：
   - `"segments"` 内每个 `{...}` 闭合瞬间照常立刻通过 `feed()` 吐出已校验语音段（**`0ms` 额外缓冲等待**）。
   - 当 `"segments"` 在 `st == 6` 读到 `]` 时，状态转回 `st = 1` (`SEEK_KEY`) 继续扫描后续顶层键；当段数达到 `self.max_segments` 时，转入新增状态 `st = 10` (`DRAIN_SEGMENTS_ARRAY`) 跳过数组剩余元素直至闭合 `]`，再转回 `st = 1` (`SEEK_KEY`)！
   - 当 `st == 4` (`SEEK_VALUE`) 且 `self._current_key == "costume_action"` 时：若首字符为 `{`，转入新增状态 `st = 11` (`IN_COSTUME_ACTION_OBJ`)，按字符串/转义/花括号深度完整收集顶层 `{...}` JSON 子串，闭合瞬间调用 `validate_and_normalize_costume_action()` 存入 `self._costume_action` 并回到 `st = 1`；若为 `null` 或非对象类型则走 `SKIP_VALUE` 安全跳过并记入 `self._costume_action_errors`（**绝不影响任何语音段的流式输出或重试判定**）。
2. **`validate_and_normalize_costume_action()` 白名单与两步过渡归一化契约（Python 3.12 / 3.14 标准库实现）**：

```python
from typing import Any, Mapping

VALID_11_OUTFITS = frozenset({
    "standard",
    "school_outfit",
    "winter_outfit",
    "swimsuit",
    "bath",
    "pajamas",
    "cafe_worker",
    "evening_dress",
    "legendary_adventurer",
    "maid",
    "new_year_kimono",
})

VALID_5_VFX_PRESETS = frozenset({
    "crimson_magic_circle",
    "starry_smoke",
    "flame_burst",
    "petal_swirl",
    "none",
})

VALID_TRIGGERS = frozenset({"user_request", "autonomous"})
VALID_COMPLIANCE_MODES = frozenset({
    "comply_shy",
    "comply_tsundere",
    "comply_proud",
    "autonomous_context",
    "refuse_tsundere",
})

DEFAULT_STANDARD_SLOTS_PY = {
    "headgear": "none",
    "cape": "off",
    "eyepatch": "off",
}


def plan_slot_transition_py(
    cur_slots: Mapping[str, str], slot: str, target: str
) -> dict[str, Any]:
    """Mirror frontend planSlotTransition() 1:1 in Python stdlib."""
    cur = {
        "headgear": cur_slots.get("headgear", "none")
        if cur_slots.get("headgear") in ("none", "wizard_hat", "beast_ears")
        else "none",
        "cape": "on" if cur_slots.get("cape") == "on" else "off",
        "eyepatch": "on" if cur_slots.get("eyepatch") == "on" else "off",
    }
    if slot == "headgear":
        if target not in ("none", "wizard_hat", "beast_ears"):
            return {"ok": False, "steps": [], "next_state": cur, "reason": "invalid_target"}
        if cur["headgear"] == target:
            return {"ok": True, "steps": [], "next_state": cur, "reason": "noop"}
        if cur["headgear"] == "none" or target == "none":
            nxt = {**cur, "headgear": target}
            return {
                "ok": True,
                "steps": [{"slot": "headgear", "from": cur["headgear"], "to": target}],
                "next_state": nxt,
                "reason": "direct",
            }
        nxt = {**cur, "headgear": target}
        return {
            "ok": True,
            "steps": [
                {"slot": "headgear", "from": cur["headgear"], "to": "none"},
                {"slot": "headgear", "from": "none", "to": target},
            ],
            "next_state": nxt,
            "reason": "via_none",
        }
    if slot in ("cape", "eyepatch"):
        if target not in ("off", "on"):
            return {"ok": False, "steps": [], "next_state": cur, "reason": "invalid_target"}
        if cur[slot] == target:
            return {"ok": True, "steps": [], "next_state": cur, "reason": "noop"}
        nxt = {**cur, slot: target}
        return {
            "ok": True,
            "steps": [{"slot": slot, "from": cur[slot], "to": target}],
            "next_state": nxt,
            "reason": "direct",
        }
    return {"ok": False, "steps": [], "next_state": cur, "reason": "unknown_slot"}


def validate_and_normalize_costume_action(
    raw_action: Any,
    current_state: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Validate top-level costume_action; return normalized dict or None (silent degradation)."""
    if not isinstance(raw_action, Mapping):
        return None
    act_type = str(raw_action.get("type") or "").strip().lower()
    if act_type not in ("change", "slot_update", "keep"):
        return None

    cur_outfit = "school_outfit"
    cur_slots = dict(DEFAULT_STANDARD_SLOTS_PY)
    if isinstance(current_state, Mapping):
        cand_outfit = str(current_state.get("outfit") or "").strip().lower()
        if cand_outfit in VALID_11_OUTFITS:
            cur_outfit = cand_outfit
        raw_cur_slots = current_state.get("slots")
        if isinstance(raw_cur_slots, Mapping):
            for k, allowed in (
                ("headgear", ("none", "wizard_hat", "beast_ears")),
                ("cape", ("off", "on")),
                ("eyepatch", ("off", "on")),
            ):
                v = str(raw_cur_slots.get(k) or "").strip().lower()
                if v in allowed:
                    cur_slots[k] = v

    compliance = str(raw_action.get("compliance") or "comply_shy").strip().lower()
    if compliance not in VALID_COMPLIANCE_MODES:
        compliance = "comply_shy"

    trigger = str(raw_action.get("trigger") or "user_request").strip().lower()
    if trigger not in VALID_TRIGGERS:
        trigger = "user_request"

    vfx = str(raw_action.get("vfx") or "").strip().lower()
    vfx_out = vfx if vfx in VALID_5_VFX_PRESETS else None

    if act_type == "keep" or compliance == "refuse_tsundere":
        target_hint = str(raw_action.get("outfit") or cur_outfit).strip().lower()
        return {
            "type": "keep",
            "outfit": target_hint if target_hint in VALID_11_OUTFITS else cur_outfit,
            "slots": cur_slots if cur_outfit == "standard" else None,
            "transition_steps": [],
            "trigger": trigger,
            "compliance": "refuse_tsundere" if compliance == "refuse_tsundere" else compliance,
            "vfx": None,
        }

    if act_type == "slot_update":
        outfit = "standard"
        base_slots = cur_slots if cur_outfit == "standard" else dict(DEFAULT_STANDARD_SLOTS_PY)
    else:
        outfit = str(raw_action.get("outfit") or "").strip().lower()
        if outfit not in VALID_11_OUTFITS:
            return None
        base_slots = (
            cur_slots
            if (outfit == "standard" and cur_outfit == "standard")
            else dict(DEFAULT_STANDARD_SLOTS_PY)
        )

    steps: list[dict[str, str]] = []
    final_slots: dict[str, str] | None = None
    if outfit == "standard":
        working = dict(base_slots)
        raw_slots = raw_action.get("slots")
        if isinstance(raw_slots, Mapping):
            for slot_key in ("headgear", "cape", "eyepatch"):
                if slot_key in raw_slots and raw_slots[slot_key] is not None:
                    t_val = str(raw_slots[slot_key]).strip().lower()
                    plan = plan_slot_transition_py(working, slot_key, t_val)
                    if plan["ok"]:
                        steps.extend(plan["steps"])
                        working = dict(plan["next_state"])
        final_slots = working

    return {
        "type": "slot_update" if (cur_outfit == "standard" and outfit == "standard" and act_type == "slot_update") else "change",
        "outfit": outfit,
        "slots": final_slots,
        "transition_steps": steps,
        "trigger": trigger,
        "compliance": compliance,
        "vfx": vfx_out,
    }
```

合法输出示例（遵循 `persona.txt` 严格无 `"べ、別に"` 日语铁律，`ja` 为 `54` 字符纯 `cp932` 口语）：

```json
{
  "segments": [
    {
      "ja": "ちょ、ちょっと待ってください！急に水着に着替えろだなんて、あまりジロジロ見ないでくださいよ……！",
      "zh": "等、等一下啦！突然让人家换上泳装什么的，可不许一直盯着我看哦……！",
      "emotion": "shy",
      "lang": "ja",
      "intensity": "mid",
      "flavor": "flustered"
    }
  ],
  "costume_action": {
    "type": "change",
    "outfit": "swimsuit",
    "slots": null,
    "transition_steps": [],
    "trigger": "user_request",
    "compliance": "comply_shy",
    "vfx": "starry_smoke"
  }
}
```

### 8.3 `90%–100%` 傲娇害羞照换、连续请求 `100%` 强制覆盖与情境自主换装门控（R11 / AC10）

| 行为机制 | 判定与门控逻辑（`server.py` + `llm_client.py` + `prompts/persona.txt` 协同） | 规则 / AC |
|---|---|---|
| 用户明确要求换装（`90%–100%` 傲娇/害羞照换率） | 后端纯标准库意图识别器 `detect_user_costume_request(user_msg)` 识别换装/穿脱配饰关键词（覆盖全部 `11` 套服装别名如「泳装/比基尼」「浴巾/泡澡装」「女仆」「晚礼服」「和服/振袖」「睡衣」「冬装/雪地靴」「咖啡店员」「传说冒险者」「校服」「常服」及「戴魔导帽/摘帽/戴兽耳/披风/眼罩」）。命中时在 `L0` 动态块注入高优先级指令：要求惠惠以红魔少女害羞慌张（`shy`+`flustered`）或嘴硬死撑（`proud`/`shy`+`bluff`）语气回应，并以 `90%–100%` 概率在顶层输出匹配的 `costume_action`（`trigger: "user_request"`，`compliance: "comply_shy" \| "comply_tsundere"`）。即使对泳装/浴巾/女仆害羞抗议，也边脸红叮嘱不许乱看边照换（允许极少数 `<= 10%` 轮次输出 `type: "keep", compliance: "refuse_tsundere"` 体现鲜活嘴硬性格）。 | R11 / AC10 |
| 婉拒后下一轮连续要求 **`100%` 确定性照换保障** | 若 `_costume_ledger.last_refusal_active == True`（上一轮返回了 `compliance == "refuse_tsundere"`，或上一轮命中换装请求但未发生换装）且本轮用户再次提出换装/坚持要求（包括「快换嘛」「拜托你了」「就穿一下看看」等承接指代，继承上一轮 `last_requested_target`）：① `L0` 注入 `【连续换装请求强制妥协】上一轮你已嘴硬推脱过一次，本轮用户再次坚持，必须 100% 害羞妥协照换，严禁连续拒绝！`；② **服务端确定性兜底**：若上游 LLM 回包仍遗漏 `costume_action` 或仍标 `keep`，网关在 `done` 下发前直接按解析出的目标服装/槽位合成合法的 `costume_action`（`compliance: "comply_tsundere"`），从数学上保证连续第二次请求 **`100%` 照换**！ | R11 / AC10 |
| 情境自主换装与冷却门控（`>= 10 min` 且 `>= 3` 轮） | 当用户**未**直接要求换装，但话题强烈契合特定场景（如去海边/沙滩/游泳 → `swimsuit`；泡温泉/刚洗完澡 → `bath`；除夕新年参拜/羽子板 → `new_year_kimono`；深夜困倦道晚安准备睡觉 → `pajamas`；暴风雪严寒出门 → `winter_outfit`；庆典晚宴登台 → `evening_dress`）且目标服装不同于当前穿着时：服务端检查冷却条件 `(now_mono - ledger.last_auto_ts >= 600.0) and (turn_seq - ledger.last_auto_turn >= 3)`。冷却就绪时在 `L0` 开放 `trigger: "autonomous"` 许可；冷却期内在 `L0` 标记「自主换装冷却中，非用户明确要求不得输出 `costume_action`」，且网关后置拦截丢弃一切冷却期内的 `trigger == "autonomous"` 动作，防止频繁乱换衣。 | R11 / AC10 |
| `mock` 模式确定性离线测试触发器 | 在 `llm_client.py` 新增 `generate_mock_costume_turn(user_msg, costume_state, ledger)`（不改变既有 `generate_mock_segments` 全部历史关键词测试输出）：支持确定性触发 `11` 套服装切换、常服 `wizard_hat <-> beast_ears` 两步过渡、`[MOCK_REFUSE_ONCE]` 首轮婉拒 → 次轮 `100%` 强制照换、以及海边/晚安/新年情境自主换装与冷却抑制，供 `test_task7_costume_system.py` 离线全覆盖断言。 | R11, R13 / AC09, AC10, AC12 |

---

## 九、工作台 UI 布局、`window.__MEGUMIN_STUDIO__` 48 钩子契约、既有 151 单测耦合对齐与交叉索引

### 9.1 `1440×900` 零重叠工作台 UI 布局与持久化（R07, R08, R09, R14 / AC06–AC08, AC11, AC13）

基于已核实 `.studio-app` 双栏网格布局（`style.css:40-46`：`grid-template-rows: 52px minmax(0, 1fr); grid-template-columns: minmax(0, 1.58fr) minmax(380px, 460px)`）：
1. **左栏舞台右上控制条（`.hud-top-right`，`index.html:59-72`）**：
   - 视角构图胶囊段（`.stage-seg`）升级为以 **`全身`**（`#btnFrameFull`, `data-camera-mode="full"`）与 **`半身`**（`#btnFrameHalf`, `data-camera-mode="half"`）为核心的一键缓动切换按钮组（保留 `#btnFrameCloseup` 特写看嘴型辅助按钮以 100% 兼容既有 DOM 选择器断言），点击后触发 `320ms` 三次缓动并持久化至 `localStorage['megumin_camera_mode_v1']`。
   - 左上 `#modelBadgeText` 与顶栏 `.brand-sub` 实时同步当前主服装与常服配饰摘要（例如 `惠惠 · 红魔冒险者常服（兽耳 · 眼罩）`），与左下 `#telemetryCard`、底部居中 `#stageSubtitleBar` 及右下操作提示严格分区，`1440×900` 视口下全部可见 HUD 包围盒两两交集面积 **`overlapPx2 === 0`**。
2. **右栏可滚动控制面板（`aside.studio-panel`）新增紧凑折叠卡片 `👗 换装衣橱`（`#wardrobeCard`）**：
   - 置于顶栏三模式 Tab（`💬 AI 对话` / `🎙️ 直接配音` / `🧪 动作预演`）正下方、活动模式卡片正上方，属于文档流内标准 `.card`（支持一键折叠/展开列表，默认紧凑双行胶丸网格，不遮挡左侧 Canvas 1 像素）：
     - **主服装网格（`#costumeGrid`）**：渲染 `11` 套主服装按钮（`data-costume-id="<outfitId>"`），当前激活项高亮深红金描边；
     - **常服 3 槽配饰栏（`#standardSlotBar`）**：仅当 `outfit === 'standard'` 时展开显示——① 头饰三选一分段钮（`无头饰` / `🎩 魔导帽` / `🐾 兽耳`，佩戴魔导帽时兽耳按钮呈 `.slot-locked` 锁止态并附提示，反之亦然）；② `🧣 披风` 开关钮；③ `👁️ 封印眼罩` 开关钮；
     - **特效与音效栏（`#costumeVfxBar`）**：换装特效下拉框 `#costumeVfxSelect`（`5` 预设，默认 `crimson_magic_circle`）、一键试演按钮 `#btnPreviewCostumeVfx`（`✨ 试演特效`）与魔力音效复选框 `#chkCostumeSfx`（`🔔 音效`，**默认不勾选关闭**）。
   - **`localStorage` 持久化键（默认设计值）**：`megumin_costume_state_v1`（存 `{ outfit, slots }`；首次访问未设置时默认加载 `school_outfit`）、`megumin_camera_mode_v1`（默认 `'half'`）、`megumin_costume_vfx_v1`（存 `{ preset: 'crimson_magic_circle', sfxEnabled: false }`）。

### 9.2 `window.__MEGUMIN_STUDIO__` 超集契约钩子 Schema（`40 + 8 = 48` 项，R12 / AC11）

完整保留既有 `40` 个方法名、入参与返回值语义一字不改（`index.html:3890-3959`），在对象尾部超集新增下列 **`8` 个变装、槽位、镜头与特效契约钩子**（总计精确 **`48`** 个方法）：

| 新增序号（总序） | 钩子方法名与签名 | 行为与精确返回结构 Schema | 覆盖规则 / AC |
|---|---|---|---|
| 1 (`#41`) | `getCostumeCatalog()` | 同步返回已加载的目录快照：`{ outfits: Array<OutfitMeta>(11), carriers: Object<carrierId, CarrierMeta>(14), vfxPresets: Array<VfxMeta>(5), defaultOutfit: 'school_outfit', standardDefaultSlots: { headgear: 'none', cape: 'off', eyepatch: 'off' } }` | R03, R12 / AC02, AC11 |
| 2 (`#42`) | `getCostumeState()` | 同步返回当前实时变装与舞台状态：`{ outfit: string, outfitName: string, carrierId: string, modelUrl: string, slots: { headgear: 'none'\|'wizard_hat'\|'beast_ears', cape: 'off'\|'on', eyepatch: 'off'\|'on' }, lockedHeadgearOption: 'wizard_hat'\|'beast_ears'\|null, cameraMode: 'full'\|'half', legacyFraming: string, vfxPreset: string, sfxEnabled: boolean, switching: boolean, switchSeq: number, availableMotions: Array<string>, exclusiveMotions: Array<string>, physicsProfileId: string, activePhysicsDofs: number, lastCostumeAction: object\|null }` | R04–R12 / AC03–AC11 |
| 3 (`#43`) | `async setCostume(outfitId, opts = {})` | 切换至 `11` 套主服装之一（切 `standard` 时默认复位裸基底 `{none, off, off}`，也可由 `opts.slots` 指定初始合法槽位）。当 `!opts.fromAiTurn` 且对话/TTS 正在播音时**必先调用 `dialogueController.interrupt()`**；通过 `switchSeq` 串行化 VFX 峰值换模与亮相动作。未知 `outfitId` 返回 `{ ok: false, reason: 'unknown_outfit' }`；成功返回 `{ ok: true, interrupted: boolean, outfit, carrierId, slots, switchSeq, vfxPreset, availableMotions }` | R04, R08, R11, R12, R15 / AC03, AC07, AC09, AC11 |
| 4 (`#44`) | `async setStandardSlot(slot, target, opts = {})` | 在常服下迁移单个配饰槽位（若当前非 `standard` 则先切入 `standard` 裸基底再应用槽位），内部调用 `planSlotTransition(curSlots, slot, target)`：`wizard_hat <-> beast_ears` 自动执行 `via_none` 两步有序过渡与局部特效；共载体组合零重载瞬切遮罩。返回 `{ ok: boolean, reason: 'direct'\|'via_none'\|'noop'\|'unknown_slot'\|'invalid_target', steps: Array<{slot, from, to}>, carrierReloaded: boolean, carrierId: string, slots: {headgear, cape, eyepatch} }` | R04, R12 / AC03, AC11 |
| 5 (`#45`) | `getCameraMode()` | 同步返回规范化镜头状态：`{ mode: 'full'\|'half', legacyFraming: 'full'\|'halfbody'\|'closeup', scale: number, x: number, y: number, minYDefault: number, floorAlignDy: number, floorScreenY: number\|null, transitioning: boolean }` | R07, R12 / AC06, AC11 |
| 6 (`#46`) | `setCameraMode(mode, opts = {})` | 切换 `'full'` 或 `'half'` 镜头（`opts.immediate === true` 时 `0ms` 直达，默认 `durationMs = 320 >= 250ms` 三次缓动），同步更新 `localStorage` 与按钮高亮，返回 `getCameraMode()` 快照（非法 `mode` 安全忽略并返回当前快照） | R07, R12 / AC06, AC11 |
| 7 (`#47`) | `setCostumeVfxPreset(presetId, opts = {})` | 切换 `5` 套特效预设之一（`crimson_magic_circle` / `starry_smoke` / `flame_burst` / `petal_swirl` / `none`），可选 `opts.sfxEnabled`（布尔值）开关合成魔力音效并写入 `localStorage`，返回 `{ ok: boolean, vfxPreset: string, sfxEnabled: boolean }` | R09, R12 / AC08, AC11 |
| 8 (`#48`) | `async previewCostumeVfx(presetId = null, opts = {})` | 不切换底层模型，直接在当前舞台触发一次完整换装视觉特效（`opts.localizedSlot` 指定时试演 `400ms` 局部槽位特效，否则试演 `~900ms` 全身特效）及可选 WebAudio 合成音效，返回 `{ ok: boolean, presetId: string, mode: 'full'\|'localized', durationMs: number, sfxPlayed: boolean, activeParticlesPeak: number }` | R09, R12 / AC08, AC11 |

```js
// Exact 8 superset hook entries appended to window.__MEGUMIN_STUDIO__ in index.html
export const TASK7_NEW_STUDIO_HOOK_NAMES = Object.freeze([
  'getCostumeCatalog',
  'getCostumeState',
  'setCostume',
  'setStandardSlot',
  'getCameraMode',
  'setCameraMode',
  'setCostumeVfxPreset',
  'previewCostumeVfx',
]);
```

### 9.3 既有 `11` 份单测（`151` 用例）行级耦合审计与最小精确对齐清单（R02, R13 / AC01, AC12）

经 `t7-forensics`（board `#48` §7）全量扫描 `Megumin_Live2D_Studio/tests/` 下全部 `11` 份测试文件：

1. **`9` 份测试文件保持 100% SHA-256 字节级零改动（`UNTOUCHED_9_TEST_SHA256`）**：
   - `test_task1_llm.py`（L782–784 测无参 `GET /api/model == "Megumin_School_Outfit"`，已兼容）
   - `test_task2_bilingual_persona.py`（L248–298 测 `persona.txt` 锚点与 JSON 示例无 `BAD_JA_WORDS`，已兼容）
   - `test_task2_knowledge_rag.py`
   - `test_task2_memory_server.py`
   - `test_task2_rag_eval_matrix.py`（L700–738 测 `SQLiteMemoryStore` 四表脏库恢复，`memory_store.py` 零改动，已兼容）
   - `test_task3_backend_rework.py`（L656–710 测 `emotion_map.json` `19×9` 可达，`emotion_map.json` 零改动，已兼容）
   - `test_task3_choreography_director.py`（L292 测 `8` 个 `js/*.js` 模块，L1202–1304 测 `emotion_map.json`，L3528–3549 仅做 `37` 钩子**子集**检查 `missing_hooks == []`，全部零改动通过！）
   - `test_tts_low_latency.py`（`tts-audio-bus.js` 零改动，已兼容）
   - `test_task6_leg_graft.py`（L63–72, L1151–1152 测 `8` 个 `js/*.js` 模块；L75–138 测 `52` 锚点与 `PROTECTED_6_MODELS` 磁盘只读哈希，Native-5 走内存转换 `0` 落盘，全部零改动通过！）
2. **仅 `2` 份既有测试文件的 `3` 处精确钩子总数断言做最小非削弱对齐（先备份入 `task7_baseline/`）**：
   - `tests/test_task4_exhausted_and_audio_dynamics.py`：
     - **严禁触碰顶层常量 `EXPECTED_40_STUDIO_HOOKS`（L75–116）**（保护 `test_task5:391` 的 AST 顶层一致性断言 `self.assertEqual(c_top, b_top)`）。
     - 仅在 `test_12_ui_controls_exhausted_preset_zero_unsafe_html_and_40_hooks` 方法体内部 **L1746–1747**，将 `len(exposed) == 40` 与 `set(exposed) == set(EXPECTED_40_STUDIO_HOOKS)` 升级为**更严格超集断言**：`self.assertEqual(len(exposed), 48)`、`self.assertTrue(set(EXPECTED_40_STUDIO_HOOKS).issubset(exposed))` 且精确校验新增 `8` 个 Task 7 钩子集合（断言数量只增不减）。
   - `tests/test_task5_streaming_and_zero_desync.py`：
     - **L80–83**：在 `ALIGNED_LEGACY_METHODS["test_task4_exhausted_and_audio_dynamics.py"]` 集合中追加 `"test_12_ui_controls_exhausted_preset_zero_unsafe_html_and_40_hooks"`；
     - **L353**（`test_ac01_stdlib_8_bare_jsc_xss_46_anchors_metadata_and_40_hooks`）：同步将 `sorted(exposed) == sorted(EXPECTED_40_STUDIO_HOOKS)` 升级为 `EXPECTED_40_STUDIO_HOOKS` 完整保留 + 新增 `8` 个 Task 7 钩子精确集合 = `48` 个钩子。

### 9.4 异常恢复与架构取舍（R01–R16 / AC01–AC14）

| 异常 / 边界场景 | 恢复与降级策略 | 规则 / AC |
|---|---|---|
| 请求含未知 `outfit` / `carrier`、路径含 `..` 段、`.bak`、`/.env`、`/data/*` | 网关严格返回 HTTP `404`，不暴露磁盘绝对路径或异常栈 | R02, R03 / AC01, AC02 |
| 用户快速连点多套服装或配饰槽位 | `switchSeq` 递增；旧异步加载完成后检测到 `mySeq !== _switchSeq` 立即 `destroy({children:true,texture:true,baseTexture:true})` 并丢弃，杜绝双模型叠影与显存泄漏 | R08, R15 / AC07 |
| 新模型网络/解码异常失败 | 捕获异常后保持当前舞台旧模型继续正常交互与口型，渐隐关闭特效幕并弹出非阻塞 Toast 提示，不出现空白舞台 | R08 / AC07 |
| 浏览器未产生用户手势导致 `AudioContext` 尚未创建时触发换装音效 | `playCostumeChime` 检测到无 `running` 态 `AudioContext` 时静默跳过音效，视觉特效与换模 100% 正常执行 | R09 / AC08 |
| LLM 输出非法 `costume_action`（未知服装名、损坏字段或非对象） | `validate_and_normalize_costume_action()` 返回 `None`，`done.costume_action` 置 `null`，当轮全部合法语音段 `segments` 正常流式播报与持久化，零中断 | R11 / AC09 |
| LLM 在 `wizard_hat` 状态下直接请求 `beast_ears` | 后端 `plan_slot_transition_py` 与前端 `planSlotTransition` 双重归一化拆解为 `wizard_hat -> none -> beast_ears` 两步有序过渡 | R04, R11 / AC03, AC09 |
| `localStorage` 存有损坏 JSON 或过期未知服装 ID | 启动水合时按白名单校验，非法值自动回退至 `{ outfit: 'school_outfit', cameraMode: 'half', vfxPreset: 'crimson_magic_circle', sfxEnabled: false }` | R07, R08, R09 / AC06–AC08 |

**核心架构取舍**：
1. **保持 `8` 个 `js/*.js` 模块 + `config/emotion_map.json` / `memory_store.py` 零改动**：彻底消除与历史只读门禁 `T6-00`（L351）及 `UNTOUCHED_6_TEST_SHA256`（`test_task3`、`test_task2`）的冲突，把旧测试对齐面压缩到极限的 `2` 个文件 `3` 行钩子总数断言。
2. **Native-5 内存响应规范化而非改盘**：既满足 `R01` 与 `test_task6_leg_graft.py` 对 `classified/` `14` 套模型的只读哈希锁死，又根除 Cubism 4 乱序曲线丢弃与女仆交叉臂穿模。
3. **`beast_ears + eyepatch` 采用伴随 Core 顶点投射 `SimpleMesh` 而非烘焙第 15 套 `.moc3`**：严格遵守 `classified/` 只读红线，同时达成转头/倾斜 `0.00` 几何误差与零逐帧堆分配。

### 9.5 三态事实区分总表（AC00）

| 事实类别 | 条目内容 | 来源与依据 |
|---|---|---|
| 已核实代码/资产事实 | `14` 套模型共享 `3000×4500` 画布、`Origin=(1500,2250)`、`PPU=1`、`PartHead.cy=1492.63`；`Cafe_Worker`/`Evening_Dress`/`Legendary_Adventurer` 文件名含连续双点 `..model3.json`；`12` 套为 `19×9`，`BeastEars` 含 `00_Excite_02`（`2.33s`），`Evening_Dress` 含 `102_めぐみん`（`0.10s` 左眼闭合 Wink + `PARAM_LIGHT=26.457`）；`14/14` 模型 `00_Skill_02` 均为闭眼 `~0.005` 虚脱态 | `t7-forensics` board `#48` §1/§4/§5、`report.json` |
| 已核实代码/资产事实 | `Standard`/`Eyepatch` 的 `PartsHat`（`7` 网格）隐藏后头顶头发 `0` 缺口；披风为 `PartUpperBody` 下 `10` 网格；`Eyepatch` 左眼底下 `13` 网格烘焙为 `opacity=0` 不可反向隐藏，眼罩 `ArtMesh144`（`idx=183, do=810`）对眨眼敏感度 `0.00`；`BeastEars` 中 `ArtMesh144/145` 为兽耳网格 | `t7-forensics` board `#48` §2 |
| 已核实代码/资产事实 | `14` 套模型全部二阶物理参数清单与极性：`Evening_Dress` `PARAM_HAIR_BACK_01` 未绑顶点须改用 `PARAM_HAIR_BACK_02`；`Legendary_Adventurer` `7` 个饰品/裙参数量程为 `[-10, 10]`；`Winter_Outfit` `PARAM_CLOAK_CHANGE_R/L` 为离散显隐开关；Native-5 磁盘只读且原始 `.motion3.json` 含未排序 `Curves` | `t7-forensics` board `#48` §3、`tools/task6/preview_server.py` |
| 已核实代码/资产事实 | `doc/task6/tasks.md` `T6-00` L351 硬编码 `js/*.js == 8`；`IncrementalSegmentStreamParser` L1214/L1277 提前置 `DONE`；`cubism4.min.js:103536` `destroy()` 需传 `{texture:true,baseTexture:true}`；`persona.txt` 严禁 `BAD_JA_WORDS` `'べ、別に'`；`40` 钩子精确相等断言仅位于 `test_task4:1746-1747` 与 `test_task5:353` | `t7-forensics` board `#48` §6/§7、源码与测试复核 |
| 默认设计值 | `js/*.js` 保持 `8` 模块；`task7_baseline/` 精确 `12` 份备份文件 + `memory.sqlite3.pre_task7.bak`（`0o444`）；`11` 套主服装 ID；`GET /api/costumes`、`GET /api/model?costume=&carrier=`、`GET /models/<carrierId>/<rel>`（兼容 `/model/<carrierId>/<rel>`）；`window.__MEGUMIN_STUDIO__` 新增 `8` 钩子（总计 `48` 项） | board `#49`–`#51` 三方锁定契约 |
| 默认设计值 | 常服默认裸基底 `{none, off, off}`、`planSlotTransition` 两步 `via_none` 拆解、`12` 组合承载与遮罩表、`MAX_BODY_DOFS=20` TypedArray 物理系数表、`FULL_BODY_REF_SPAN_Y=4320` / `HALF_BODY_REF_SPAN_Y=2390`、`320ms >= 250ms` 镜头三次缓动、`MAX_VFX_PARTICLES=96` 的 `4+1` 特效预设与默认关闭的 WebAudio 合成音效 | §3、§4、§6、§7 |
| 默认设计值 | `costume_state` 请求字段、`L0` 动态着装块 + `StudioHTTPServer` 内存 `_costume_ledger`、`IncrementalSegmentStreamParser` `st=10/11` 扩展、婉拒后次轮服务端确定性 `100%` 补全兜底、自主换装冷却 `>= 600s` 且 `>= 3` 轮 | §8 |
| 估算值 | 整套换装特效总时长 `~880..920ms`、峰值遮蔽换模点 `~340..360ms`（冷加载最长保幕 `1200ms`）、单槽局部特效 `~400ms` | §7.2（待 `T7-05` / `AC08` WebGL 实测微调） |
| 估算值 | `17` DOF 物理引擎 + 伴随眼罩 Core 解算 + `96` 粒子特效并行的单帧 CPU 耗时 `< 0.15ms`（满足 `120fps` 预算）；连续 `>= 15` 次热切 GPU 纹理零净增 | §4.2、§6.3、§7.1（待 `T7-08` / `AC04, AC07, AC13` 实测） |
| 估算值 | 真实 `deepseek-chat` 在 `>= 20` 条明确换装请求评测集上的害羞/嘴硬照换率落在 `90%–100%` 区间，且首段流式语音 `TTFA` 保持亚秒级零退化 | §8.3（待 `T7-08` / `AC13` 在线 E2E 实测） |

### 9.6 阶段（`T7-00..T7-08`）、规则（`R01..R16`）与验收标准（`AC00..AC14`）交叉索引

| 实施阶段 | 核心交付内容 | 覆盖规则 (`R01..R16`) | 覆盖验收标准 (`AC00..AC14`) |
|---|---|---|---|
| `T7-00` | Task 7 五文件方案、入口/交接归档、14 模型与 151 单测耦合锁定及 `AC00` 确定性门禁实跑 | R01, R16 | AC00 |
| `T7-01` | `task7_baseline/`（`12` 份 `0o444` `.bak` + `manifest.sha256.json`）+ `memory.sqlite3.pre_task7.bak`、`11->14` 服装目录、`GET /api/costumes`、向后兼容 `GET /api/model`、分段防穿越 `/models/<carrierId>/<rel>` 与 Native-5 内存规范化 | R01, R02, R03 | AC01, AC02 |
| `T7-02` | 常服裸基底默认 `{none, off, off}`、`planSlotTransition`（`wizard_hat ⊥ beast_ears` 两步过渡）与 `12` 组合 `Part`/Drawable 零 GC 遮罩 + `beast_ears+eyepatch` `SimpleMesh` 叠加 | R04 | AC03 |
| `T7-03` | `14` 模型 `PHYSICS_PROFILES`（含 `Legendary` `halfSpan=10`、和服袖摆臂耦合、槽位掩码）及动态载体动作池（`00_Excite_02`、`102_めぐみん` Wink/星光保持、`14` 模型 `00_Skill_02` 闭眼保护） | R05, R06 | AC04, AC05 |
| `T7-04` | `-1798.0` 统一脚底基线归一化取景、`全身 / 半身` `>=250ms` 缓动切换、手动换装立即 `DialogueController.interrupt()` 与 `switchSeq` 无泄漏 WebGL 模型热切 | R07, R08, R15 | AC06, AC07 |
| `T7-05` | 零 GC 换装特效粒子池（`crimson_magic_circle`、`starry_smoke`、`flame_burst`、`petal_swirl`、`none`；全身峰值遮蔽 + 单槽局部闪光）与默认关闭的纯 WebAudio 合成魔力音效 | R09 | AC08 |
| `T7-06` | `costume_state` 校验、`L0/L1` 实时着装与婉拒台账注入、`IncrementalSegmentStreamParser` 顶层 `costume_action` 流式解析、`90%–100%` 傲娇照换 + 次轮 `100%` 强制照换 + 情境自主换装冷却门控（当轮语音零自断） | R10, R11 | AC09, AC10 |
| `T7-07` | 工作台「👗 换装衣橱」、常服 3 槽锁止栏、`全身/半身` 按钮、特效选择器/试演按钮（`1440×900` 零重叠）与 `window.__MEGUMIN_STUDIO__` `48` 项超集钩子 | R08, R09, R12 | AC11 |
| `T7-08` | 新增 `tests/test_task7_costume_system.py` + `2` 份旧测试钩子数最小对齐、双 Python（`3.12`/`3.14`）+ `8/8` 裸 `jsc -m` 全量回归、宿主机真实 `deepseek-chat` + MLX `8bit` + Chrome `1440×900` 隔离库 E2E、生产恢复与交接闭环 | R02, R13, R14, R15, R16 | AC12, AC13, AC14 |
