# Task 3：惠惠 Live2D 表情与肢体动作解耦、强度分级与动态演出导演引擎 设计

规格与验收矩阵见 [spec.md](spec.md)，项目环境与读写边界见 [project-config.md](../project-config.md)，Task 1 与 Task 2 基线架构见 [doc/task1/design.md](../task1/design.md)、[doc/task2/design.md](../task2/design.md) 与最新交接 [2026-12-10-task2-oos-polish.md](../handoffs/2026-12-10-task2-oos-polish.md)，原著情绪触发、三级细腻度分层与演出考据见 [01_character_psychology_and_anti_ooc.md](../megumin_persona/01_character_psychology_and_anti_ooc.md)、[02_speech_patterns_chants_and_ja_localization.md](../megumin_persona/02_speech_patterns_chants_and_ja_localization.md)、[03_emotion_triggers_and_choreography.md](../megumin_persona/03_emotion_triggers_and_choreography.md) 与 [06_persona_upgrade_draft_and_rag_plan.md](../megumin_persona/06_persona_upgrade_draft_and_rag_plan.md)。备份回滚、环境切换与宿主机在线验收步骤集中隔离于 [runbook.md](runbook.md)，分阶段实施计划与逐条验收清单分别见 [tasks.md](tasks.md) 与 [checklist.md](checklist.md)（计划门禁对应 `AC00`）。

---

## 一、组件职责总览与现网行号增量改动边界

### 1.1 组件职责总表

| 组件或文件路径 | 状态 | 核心职责 | 输入 → 输出 | 关联规则 / AC |
|---|---|---|---|---|
| `Megumin_Live2D_Studio/config/emotion_map.json` | 增量扩展 | 100% 保留顶层 8 大情绪既有 5 键（`label`、`motion`、`expression`、`eyeGlow`、`exprOnly`），新增解耦 `directorPools`、`flavorRecipes`、`redEyeRule` 与 `motionConstraints`，全覆盖 `19` 个 `00_*` 肢体动作与 `9` 个 `20_Expression_*` 面部叠加层 | JSON 配置文件 → `llm_client.get_public_config()` 分流为 8 键 `emotions` 与完整 `director_config` / `ChoreographyDirector` 候选池 | `R01`, `R05` / `AC01`, `AC04`, `AC11` |
| `Megumin_Live2D_Studio/prompts/persona.txt` | 增量升级 | 在完整保留 `messages[0]` 字节级静态前缀缓存、29 卷考据锚点词（含 `eyeGlow:true`）、`cp932` 纯度与古风错接禁词红线的基础上，增补可选 `intensity` + `flavor` 语义提示规范、分级红眼纪律及覆盖全 `8` 情绪与双语的 6 组内嵌单行 JSON 示例 | UTF-8 文本（逐请求热读）→ `messages[0]` 静态 `system` 前缀 | `R01`, `R04` / `AC01`, `AC03`, `AC11` |
| `Megumin_Live2D_Studio/llm_client.py` | 增量扩展 | 新增 `VALID_INTENSITIES`、`VALID_FLAVORS`、`normalize_flavor()`、`normalize_intensity()` 与 `resolve_segment_choreography()`；`parse_and_validate_segments()` 对未传 `intensity`/`flavor` 的 4 键输入与 `fallback` 段保持精确 4 键输出（兼容现网 `65` 个既有单测），对含 `intensity`/`flavor` 的段落清洗归一化输出 6 键字典；`to_public_dict()` / `get_public_config()` 将 `cfg["emotions"]` 严格过滤为 `8` 个 `VALID_EMOTIONS` 键（兼容 `test_task1_llm.py:751`）并以并列键 `cfg["director_config"]` 下发完整解耦配置；升级 `build_retry_correction_prompt()` 与 `generate_mock_segments()` 多风味分支 | 上游 JSON / Mock 请求 / 配置读取 → 4 键或 6 键归一化 `segments` 列表 / 兼容公开配置载荷 | `R01`, `R02`, `R03`, `R04`, `R05` / `AC01`, `AC02`, `AC03`, `AC04`, `AC10`, `AC11` |
| `Megumin_Live2D_Studio/memory_store.py` | 增量扩展 | `MemoryStore._clean_segments()` 在保留 4 键遗留段落与 `data/memory.sqlite3` 既有行 100% 免迁移兼容的同时，无损清洗并透传已标注的 `intensity` 与 `flavor` 字段（跨 `SQLiteMemoryStore` WAL 重启水合保持一致） | 4~6 键对话段落 → 短期滑窗消息与 SQLite `dialogue_turns` 持久化记录 | `R01`, `R02`, `R03` / `AC01`, `AC02`, `AC10` |
| `Megumin_Live2D_Studio/rag_retriever.py` | 增量扩展 | Stage 3 近 `2` 轮红眼冷却检测 `MeguminRagRetriever._detect_cooldown()` 同步识别 `emotion == "excited"` 与 `emotion == "angry" and flavor == "fierce"` 历史轮次；`_use_header(l_lines, f_lines)` 在空 Lore/Few-Shot 时始终跳过 `_L2_HEADER`，确保双 Tier-1 守卫在 `token_budget >= 120`（含 `140..154`）全域单调保全；冷却期内 `_compact_fewshot_variants()` 统一将 `excited` 降级为 `proud`、任意情绪下的 `fierce` 降级为 `serious`、`chant` 降级为 `smug` | `(user_msg, recent_turns, token_budget)` → 协同红眼冷却的 `RagResult` | `R01`, `R04` / `AC01`, `AC03`, `AC11` |
| `Megumin_Live2D_Studio/js/choreography-director.js` | 新增模块 | 纯标准 ES Module（零顶层 DOM 全局依赖，100% 裸 `jsc -m` 可直接加载运行）：封装 Mulberry32 可设种确定性 PRNG 与运行期随机抽签、`(emotion, intensity, flavor)` 加权候选池与强度分层合并、`N=3` 滑动窗口动作防复读、多段 `1..K`「Body-Hold & Face-First」锁身换脸与高燃/离散动作跨情绪释放状态机、愤怒全风味禁笑脸、单轮红眼段数上限（`<= 2`）与 `#chkExprOnly` 锁身降级 | 4~6 键段落序列 + 开关状态 → `DirectorSegmentPlan`（含 `motion`、`expression`、`exprWeight`、`eyeGlow`、`eyeGlowWeight`、`microAction`、`bodyHeld`） | `R01`, `R05`, `R06`, `R07`, `R08` / `AC01`, `AC04`, `AC05`, `AC06`, `AC07` |
| `Megumin_Live2D_Studio/js/live2d-stage.js` | 增量扩展 | 支持连续权重 `exprWeight`（`0..1`）与 `eyeGlowWeight`（`0..1`）面叠目标、愤怒全风味禁笑脸与红眼资格二次硬守卫、按 `Eye_01` 实时权重门控底座 `PARAM_LIGHT` 并经 `_clampParamLightSafety()` 双重夹逼 `<= 30.0`、`00_Anger_02` 离散眼口网格（`PARAM_EYE_02`/`PARAM_MOUTH_02`）与 `00_Anger_02`/`00_Cry_01` 泪光（`PARAM_TEAR_*`）离散/连续双分支防覆盖掩码（与活跃 `wLipSync` 共存），新增 `preloadDirectorPlan()`、`applyDirectorPlan()` 与含 `coreParamSnapshot` 的 `getOverlayTelemetry()` | `DirectorSegmentPlan` + 实时音频帧 → 5 阶 Cubism 参数空间无穿模渲染与 `CoreModel` 实参遥测 | `R01`, `R08`, `R09`, `R11` / `AC07`, `AC08`, `AC12` |
| `Megumin_Live2D_Studio/js/dialogue-controller.js` | 增量扩展 | 内置 `ChoreographyDirector` 实例（`setConfig` 优先读取 `cfg.director_config || cfg.emotions`），在单锁双语流式首段（`speakStream`）与后续段 WAV 预取（`synthesizeWav`）链路中提前 `preloadDirectorPlan` 并在 `onAudioStart` 音频首帧执行 `applyDirectorPlan`；兼容 `auto`/`ja`/`zh` 语音切档、`interrupt()` 复位、`fallback: true` 平静降级与 `setExprOnlyMode()`，扩展字幕快照与历史记录 | 用户对话 / 语音切档 / 打断 → 音画帧同步解耦演出与导演遥测状态 | `R01`, `R03`, `R07`, `R09` / `AC01`, `AC02`, `AC06`, `AC08`, `AC12` |
| `Megumin_Live2D_Studio/index.html` & `style.css` | 增量扩展 | 保留 `#chkExprOnly`；升级 `#overlayPill` 与 `#subtitleEmotionBadge` 展示 `motion` + `expression(weight)` + `eyeGlow` + `bodyHeld`；在 `#labModePanel` 新增「演出导演与反差混搭试演」交互面板；全程 `createElement` + `textContent` 防 XSS，保持 `1440×900` 零重叠与直接配音模式零回归；保留现网全部 `34` 个 `window.__MEGUMIN_STUDIO__` 方法并新增 `3` 个导演钩子（含 `coreParamSnapshot` 暴露，总计 `37` 个方法 / `26` 个 Task 1–3 核心钩子） | 用户交互 / 自动化脚本调用 → 实时遥测 HUD、预演台混搭试玩与 37 方法自动化接口 | `R01`, `R10`, `R11` / `AC09`, `AC12` |
| `Megumin_Live2D_Studio/server.py` | 零改动复用 | 现网 `/js/*` 静态白名单自动托管 `js/choreography-director.js`，`/api/llm/config` 经 `llm_client.get_public_config()` 返回 8 键 `emotions` 与完整 `director_config`，`/api/chat` 与 `/api/chat/history` 原样透传 4/6 键 `segments`，静态白名单 `404` 与子进程密钥剥离防线保持不变 | HTTP 请求 → JSON 响应 / 静态模块 / `404` 隔离拦截 | `R01`, `R02`, `R05` / `AC01`, `AC04`, `AC10` |
| `Megumin_Live2D_Studio/tests/test_task3_choreography_director.py` | 新增测试 | 100% Python 标准库离线单测套件，联合驱动 Python 契约断言与 macOS `jsc -m` 子进程矩阵校验（覆盖 4/6 键兼容、19×9 全资产可达、种子抽签、`N=3` 防复读、多段 `bodyHeld`、分级红眼禁笑脸、`PARAM_LIGHT` 夹逼、`00_Anger_02` 离散保护 + `wLipSync` 共存及 `exprOnly` 兜底） | 双 Python `unittest discover` → 确定性离线回归全绿（退出码 `0`） | `R01`, `R02`, `R12` / `AC00`–`AC10` |

### 1.2 现网文件精确行号基准与增量修改边界

基于现网源码逐行只读核查，各文件的真实行号基准与增量改动锚点严格锁定如下（规划阶段 `AC00` 保持工作区 **0 字节改动**；实施阶段只读目录 `classified/`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`doc/megumin_persona/`、`doc/task1/`、`doc/task2/` 与历史 `doc/handoffs/` 保持 **0 行改动**）：

1. **`Megumin_Live2D_Studio/server.py`（现网 1,607 行，保持 0 行改动复用）**：
   - **L53-95 `MOTION_LABELS` & `EXPRESSION_ORDER`** 与 **L257-358 `extract_expression_snapshot()` & `build_model_metadata()`**：已精确导出 `Megumin_School_Outfit` 全部 `19` 个 `00_*` 动作与 `9` 个 `20_Expression_*` 面叠快照（含 `20_Expression_Eye_01` 的 `{"PARAM_LIGHT": 22.129}`）。
   - **L742-835 `_handle_get()`** 与 **L1081-1384 `_handle_chat_post()`**：`/js/` 白名单分支经 `resolve_safe_file(os.path.join(STUDIO_DIR, "js"), rel_path)` 原生安全托管新增的 `js/choreography-director.js`，同时继续对 `/data/*`、`/config/*`、`/prompts/*`、`/scripts/*`、`/.env*` 及其编码/双斜杠/大小写/穿越变体返回 HTTP `404`；`/api/llm/config`（L825-835）通过 `llm_client.get_public_config()` 动态热读并返回 8 键兼容 `emotions` 与完整解耦 `director_config`。
2. **`Megumin_Live2D_Studio/config/emotion_map.json`（现网 58 行）**：
   - **现网基线**：仅包含 `neutral`、`happy`、`proud`、`angry`、`sad`、`shy`、`surprised`、`excited` 共 8 个顶层对象，仅引用 `8` 个动作（闲置 `11` 个 `00_*` 动作），且所有情绪默认 `"expression": null`，仅 `"excited"` 含 `"eyeGlow": true`。
   - **增量修改点**：原封保留 L2-57 的 8 个顶层情绪对象及其 5 个字段（`label`、`motion`、`expression`、`eyeGlow`、`exprOnly`），在顶层并列新增 `"directorVersion": 1`、`"redEyeRule"`、`"motionConstraints"`（声明 `00_Anger_02`、`00_Cry_01`、`00_Skill_01` 的底层网格/光照特征）、`"flavorRecipes"`（11 类非默认风味跨维混搭覆写规则，含 `allowedEmotions` 情绪白名单约束）与 `"directorPools"`（8 大情绪在 `low`/`mid`/`high` 三档强度下的动作权重池、面叠权重池、`exprWeightRange` 及可选微动作权重池），实现 `19` 动作与 `9` 表情 `100%` 可达。
3. **`Megumin_Live2D_Studio/prompts/persona.txt`（现网 40 行）**：
   - **现网基线**：L1-26 为 29 卷考据正文与双语/8 情绪/红眼说明（L25 含 `eyeGlow:true` 锚点），L28-40 为示例 A–F（5 组日语 + 1 组中文 4 键单行 JSON）。
   - **增量修改点**：
     - 保留 L1-22 全部考据锚点词（`"爆炎"`、`"16~17"`、`"芸芸"`、`"ウォルバク"`、`"首領"`、`"副首領"`、`"银发盗贼团"`、`"巴尼尔"`、`"angry"`、`"lang"`）与 `cp932`/古风禁词规范；
     - 在 `【JSON与8情绪/红眼】`（L23-26）增量说明可选字段 `"intensity": "low" | "mid" | "high"` 与 `"flavor"`（12 值受控词表），保留 `eyeGlow:true` 字面锚点（确保 `tests/test_task2_bilingual_persona.py:263` `re.search(r"eyeGlow\s*:\s*true", persona)` 100% 原样通过），并阐明解耦红眼纪律：红眼仅用于 `excited` 爆裂/咏唱燃点（可配 `"flavor": "chant"`）或触碰护短/信仰底线的极寒威慑怒火（`"emotion": "angry", "flavor": "fierce"`，前端导演自动配严肃/愤怒面容杜绝笑脸穿帮），单轮红眼段 `<= 1~2` 段，严禁用于日常 `happy`/`sad`/`shy`/`surprised`/`neutral` 或普通 `proud`；
     - 将 L29-40 示例 A–F 升级为示范 `intensity` + `flavor` 的单行 JSON（保留 1 段 `neutral`、2 段爆炎小市民、3 段通篇 `happy`、3 段盗贼团 0 红眼、5 段信仰唯一高潮 `excited+chant`、2 段 `lang:"zh"` 中文切换）。
4. **`Megumin_Live2D_Studio/llm_client.py`（现网 1,214 行）**：
   - **L33-40 常量区**：新增 `VALID_INTENSITIES = frozenset({"low", "mid", "high"})` 与 `VALID_FLAVORS = frozenset({"default", "gentle", "smug", "serious", "doubt", "puzzle", "wry", "bluff", "sulk", "fierce", "flustered", "chant"})`。
   - **L64-77 `build_retry_correction_prompt()`**：补充可选 `"intensity"` 与 `"flavor"` 字段说明（强调省略或写错枚举不会阻断，但 `lang` 与 `ja`/`zh` 非空约束必须严格满足）。
   - **L160-189 `LLMRuntimeConfig.to_public_dict()` & L934-937 `StatelessLLMClient.get_public_config()`**：由于现网只读单测 `tests/test_task1_llm.py:751` 对 `GET /api/llm/config` 精确断言 `self.assertEqual(len(cfg["emotions"]), 8)`，`to_public_dict(emotions=...)` 将公开字段 `"emotions"` 严格过滤为 `{k: v for k, v in raw_map.items() if k in VALID_EMOTIONS}`（恒保持 `8` 个顶层情绪键），同时新增并列字段 `"director_config": dict(raw_map)` 下发完整 13 顶层键解耦导演配置，实现零回归与全量配置热下发兼得。
   - **L642-714 归一化与 `parse_and_validate_segments()`**：新增 `normalize_flavor(raw_flavor)`、`normalize_intensity(raw_intensity, emotion="neutral", flavor="default")` 与 `resolve_segment_choreography(seg)`；在 `parse_and_validate_segments()`（L657-714）中，保持公开函数签名 `(raw_text, max_segments=6, valid_emotions=VALID_EMOTIONS)` 不变——当原始 `seg` 未包含 `"intensity"` 且未包含 `"flavor"` 时，精确输出既有 4 键字典 `{"ja": ja, "zh": zh, "emotion": emotion, "lang": lang}`（同时 L1212 `fallback: true` 降级段亦保持 4 键不变），使 `tests/test_task1_llm.py:228-230` 与 `tests/test_task2_bilingual_persona.py:354,374,435,443` 的全部精确字典断言 **0 行修改全绿通过**；当原始 `seg` 包含 `"intensity"` 或 `"flavor"` 任一键时，完成大小写/空白清洗与非法值安全兜底，输出完整 6 键字典 `{"ja": ja, "zh": zh, "emotion": emotion, "lang": lang, "intensity": intensity, "flavor": flavor}`。
   - **L734-890 `generate_mock_segments()`**：严格维持「① 单轮双语混测 → ② 中文语音 → ③ 既有日语分支」优先级与既有情绪序列（如 5 段爆裂 `["surprised", "angry", "proud", "excited", "shy"]`、3 段全 `"happy"`、1 段 `"neutral"`、2 段调侃 `["angry", "shy"]`、2 段默认问候 `["happy", "proud"]`）100% 不变，为各段补齐贴合语境的 `intensity` 与 `flavor`，并在日语分支末尾默认问候前增设轻量风味触发词（`"嘴硬"`/`"死撑"` → `bluff`、`"苦笑"` → `wry`、`"气鼓鼓"` → `sulk`、`"底线"`/`"威慑"` → `angry+fierce`、`"怀疑"` → `doubt`）。
5. **`Megumin_Live2D_Studio/memory_store.py`（现网 1,377 行）**：
   - **L533-545 `MemoryStore._clean_segments()` & L1014-1110 `SQLiteMemoryStore._hydrate_locked()`**：当输入段落含 `"intensity"` 或 `"flavor"` 时，调用归一化逻辑保留规范化后的 `"intensity"` 与 `"flavor"`（6 键落盘与滑窗回放）；当输入为传统 4 键段落（或 `_hydrate_locked()` 内部 L1041 读取既有 4 键 `segments_json` 历史行）时，原样输出 4 键字典，无需任何 SQLite `ALTER TABLE` 迁移。
6. **`Megumin_Live2D_Studio/rag_retriever.py`（现网 1,657 行）**：
   - **L198-202 `COOLDOWN_GUARD_TEXT`、L713-785 `_compact_fewshot_variants()`、L917-931 `MeguminRagRetriever._detect_cooldown()` 与 L1408-1412 `_use_header()`**：新增辅助判定 `_is_red_eye_segment(seg)`——当 `emotion == "excited"` 或 `(emotion == "angry" and flavor == "fierce")` 时返回 `True`；静态方法 `MeguminRagRetriever._detect_cooldown(recent_turns)` 扫描近 `2` 轮历史命中任一红眼段即置 `cooldown_active = True`；精简版 `COOLDOWN_GUARD_TEXT` 在完整保留 `'红眼冷却'`、`'严禁输出 "excited"'`、`'proud'`、`'fierce'` 全部测试锚点子串（兼容 `tests/test_task2_knowledge_rag.py:301`）的同时与 `ANTI_OMNISCIENT_GUARD_TEXT` 合计仅 `101 <= 120` tokens，且 `_use_header(l_lines, f_lines)` 在 `l_lines` 与 `f_lines` 均为空时始终跳过 `_L2_HEADER`（不以 `token_budget < 140` 设阈值），确保双 Tier-1 守卫在 `token_budget >= 120`（包含原本易被 `_L2_HEADER` 挤占的 `140..154` 区间）全域呈单调保护、零退化丢弃；`_compact_fewshot_variants()`（保持公开符号名兼容 `tests/test_task2_rag_eval_matrix.py:613`）在冷却期内统一将样本中 `excited` 降级为 `"proud"`、将任意情绪下的 `"fierce"` 降级为 `"serious"`、将 `"chant"` 降级为 `"smug"`。
7. **`Megumin_Live2D_Studio/js/motion-choreography.js`（现网 671 行，保持纯 ESM 零改动或仅只读导出复用）**：
   - 现网 L28-53 已精确导出 `EYE_BLINK_PARAM_IDS`、`LIPSYNC_DIRECT_PARAM_IDS`、`PHYSICS_OUTPUT_PARAM_IDS`、`IDLE_MICRO_ACTIONS`（L114-155 共 4 项：`M-1_proud_chin`、`M-2_scholar_tilt`、`M-3_side_glance`、`M-4_crimson_twinkle`）、`EMOTION_EBB_PROFILES` 与 `classifyParameterRole()`（L261-278），零顶层 DOM 全局依赖，可直接供 `choreography-director.js` 与 `live2d-stage.js` 协同复用。
8. **`Megumin_Live2D_Studio/js/live2d-stage.js`（现网 1,952 行）**：
   - **L165-178 `constructor({ ... } = {})`、L445-462 `beforeModelUpdate` & L875-925 `_updateAndApplyOverlays(cm, dt)`**：构造函数参数解构补齐 `= {}` 缺省空对象以支持无参无 DOM 裸 `jsc -m` 实例化（`new MeguminLive2DStage()`）；`_updateAndApplyOverlays` 与新增 `_clampParamLightSafety(cm)` 增设三项参数空间硬守卫——① `00_Anger_02` 离散眼口网格互斥保护（通过 `shouldMaskOverlayParam(pid, { hasAltEyeMesh, hasAltMouthMesh })` 在 `PARAM_EYE_02 > 0.5` 或 `PARAM_EYE_05 > 0.5` 时同时拦截 `discreteBest` 与 `accW` 中对 `EYE_MESH_CONFLICT_PARAM_IDS` 的写入，在 `PARAM_MOUTH_02 > 0.5` 时屏蔽面叠对静默态 `PARAM_MOUTH_01`/`02` 写入，交由 L1050-1071 `_applyLipSync` 在 `w > 0.002` 发声期独占驱动 `PARAM_MOUTH_01 = 1.0, PARAM_MOUTH_02 = 0.0` 及四轴元音口型）；② 原生泪光保持守卫（当基础动作 `PARAM_TEAR_01` 或 `PARAM_TEAR_LEAP_01 > 0.05` 时取 `Math.max(base, out)`，防止 `00_Anger_02` 与 `00_Cry_01` 眼泪被通用表情的 `0.0` 曲线抹除）；③ 按 `20_Expression_Eye_01` 实时权重 `eyeW`（`0..1`）每帧门控底座 `PARAM_LIGHT` 并双重夹逼 `<= 30.0`（即使 `overlaySlots.size === 0` 亦执行 `clamp(Math.max(base * eyeW, eyeSumV), 0, 30.0)`，使 `eyeW === 0` 时彻底压零 `00_Skill_01` 残余 `30 -> 15` 底座红光，并在 `beforeModelUpdate` 的 `this.idleChoreographer.applyPostPhysics(cm, dt)` 之后再次调用 `this._clampParamLightSafety(cm)` 硬夹逼 `<= 30.0` 防 `M-4_crimson_twinkle` `+7.5` 叠加溢出）。
   - **L1376-1397 `setEmotionMap(map)`**：仅将 `DEFAULT_EMOTION_MAP` 中的 8 个合法主情绪键写入 `this.emotionMap`（避免顶层 `directorPools` 等配置键混入 `this.emotionMap`），同时保存完整配置副本 `this.directorConfig`。
   - **L1692-1755 `_syncActiveOverlaysView()` & `setExpressionOverlay()`**：支持连续 `exprWeight`（`0..1`）与 `eyeGlowWeight`（`0..1`）参数及舞台层二次硬守卫（当调用方显式传入非空 `opts.emotion` 或经由 `applyDirectorPlan` 时严格执行红瞳情绪白名单清零，未传 `opts.emotion` 的底层 `toggleExpression` 直接调用保持向后兼容；同时在任意 `angry` 语境或 `00_Anger_01..03` 动作下始终将误配的 `Smile_01`/`Puzzle_02` 笑脸修正为 `20_Expression_Serious_01`）；`activeOverlays` 条目补充 `weight` 与 `targetWeight` 供遥测读取。
   - **L1757-1863 `preloadEmotion()` / `applyEmotion()` 旁新增 `preloadDirectorPlan()` / `applyDirectorPlan()`、`getCoreParamSnapshot()` & `getOverlayTelemetry()`**：100% 保留既有 `preloadEmotion` / `applyEmotion` 行为不变，新增支持 `bodyHeld`（锁身不重启全身动作）、连续表情权重、`eyeGlowWeight` 与可选 `microAction` 触发的导演执行通道，并在 `getOverlayTelemetry()` 中暴露从 `CoreModel` 实时读取的 `coreParamSnapshot`（含 `PARAM_LIGHT`、`PARAM_EYE_01`、`PARAM_EYE_02`、`PARAM_MOUTH_01`、`PARAM_MOUTH_02`、`PARAM_TEAR_01`）。
9. **`Megumin_Live2D_Studio/js/dialogue-controller.js`（现网 1,520 行）**：
   - 保持零顶层 DOM 全局依赖（`jsc -m` 直接可导入实例化）；构造函数支持注入或默认创建 `this.director = director || new ChoreographyDirector()`；
   - **L339-361 `setConfig(cfg)`**：优先读取 `const dirCfg = cfg.director_config || cfg.emotions;`，当 `dirCfg` 存在时同步注入 `this.director.setEmotionMap(dirCfg)` 与 `this.stage.setEmotionMap(dirCfg)`；
   - **L403-430 `hydrateHistory()` & L525-564 `_appendLocalHistory()`**：无损保留段落上可选的 `intensity` 与 `flavor` 字段；
   - **L462-483 `_setSubtitle()` & `emptySubtitle()`**：在保留既有 9 键字幕快照（且保持 Task 2 `setVoiceLangMode` 不篡改已上屏字幕 `spokenLang`/`showJaSubtitle` 铁律）基础上，增量附带 `intensity`、`flavor`、`motion`、`expression`、`exprWeight`、`eyeGlow`、`eyeGlowWeight`、`bodyHeld` 遥测字段；
   - **L574-606 `interrupt()` & L760-1517 `sendMessage()`**：每轮拿到 `segments`（L862）后通过 `this.director.planTurn(segments, { exprOnly: this._exprOnlyMode })` 生成分段导演计划 `plans[0..K-1]`，同时维护当前真实已上屏的 `this._appliedDirectorPlan`（避免 `planTurn` 一次性预排多段后 `getDirectorState()` 提前跳至末段 `plans[K-1]`）；段 `0` 与段 `1..K-1` 在音频请求/预取期调用 `preloadDirectorPlan(plans[i])`，在 `onAudioStart` 回调内（及无音频兜底分支）调用 `applyDirectorPlan(plans[i])` 并同步更新 `this._appliedDirectorPlan`；`setExprOnlyMode(true)` 即时将活跃 `motion` 钳制为 `'00_Wait_01'`（`bodyHeld: true`）；`interrupt()` 与轮末收束通过 `buildNeutralSettlePlan({ commit: true })` 同步将导演与 `_appliedDirectorPlan` 归位 `neutral`（`'00_Wait_01'` + 空表情 0 权重）；新增 `getDirectorState()`、`setDirectorSeed(seed)`、`previewDirectorPlan(spec, opts)` 实例方法。
10. **`Megumin_Live2D_Studio/index.html`（现网 3,091 行）与 `Megumin_Live2D_Studio/style.css`（现网 2,076 行）**：
    - **L53-55 `#overlayPill` & L961-973 `onOverlayChange`、L129 `#subtitleEmotionBadge` & L999-1035 `renderSubtitle`、L2397-2415 `loadLlmConfig()`**：`loadLlmConfig()` 读取 `cfg.director_config || cfg.emotions` 注入舞台与导演引擎；HUD 实时展示解耦遥测（如 `动作: 00_Pride_01 [锁身] · 表情: 慌张冷汗 (92%)` 或含 `红瞳发光 (100%)`），全程仅用 `textContent`；
    - **L165 `#chkExprOnly` & L2811 事件绑定**：完整保留，切换时即时同步 `dialogueController.setExprOnlyMode(...)`，若当前处于预演态亦即时刷新；
    - **L257-464 `#labModePanel`**：在既有物理版本（P-0..P-3）与微动作模板（Baseline/A/B/C）卡片区下方新增 `.lab-director-box`「🎬 演出导演与反差混搭试演」折叠/分区面板（含 6 枚招牌反差混搭一键芯片 `bluff`/`wry`/`fierce`/`sulk`/`chant`/`low_gentle` + `emotion`/`intensity`/`flavor` 三联下拉框 + 种子锁定开关 + 实时抽签结果回显条），全部位于右侧 `460px` `.studio-panel` 纵向滚动区内，零侵占左侧 `980px` 舞台画布；
    - **L3027-3065 `window.__MEGUMIN_STUDIO__`**：100% 原样保留现网全部 `34` 个方法，增量新增 `getDirectorState`、`previewDirectorPlan`、`setDirectorSeed` 共 `3` 个方法（总计 `37` 个现网方法，其中 Task 1–3 核心契约钩子 `26` 个）。

---

## 二、端到端解耦演出数据流与帧同步双语播放时序设计

### 2.1 路线 C「6 键语义提示 → 前端演出导演引擎 → 5 阶 Cubism 渲染管线」数据流图（`R03`–`R09` / `AC02`–`AC08`）

```mermaid
flowchart TD
    LLM["LLM / Mock 输出 segments (4键遗留或6键含 intensity + flavor)"] --> PARSE["llm_client.parse_and_validate_segments: 4键保真兼容 / 6键枚举归一化"]
    PARSE --> MEM["SQLiteMemoryStore + RagRetriever: 透传6键 & excited / angry+fierce 近2轮红眼冷却"]
    PARSE --> DC["DialogueController.sendMessage: 接收 segments (0..K-1)"]
    CFG["GET /api/llm/config -> 8键 emotions + director_config (directorPools + flavorRecipes)"] --> DIR["ChoreographyDirector.planTurn (纯 ESM / 可设种 Mulberry32 PRNG)"]
    DC --> DIR

    DIR --> STEP1["Step 1: resolveSegmentChoreography 补齐缺省 intensity 与 flavor"]
    STEP1 --> STEP2["Step 2: 匹配 flavorRecipes 跨维配方或 directorPools 加权候选池"]
    STEP2 --> STEP3["Step 3: N=3 滑动窗口防复读抽选 motion + 连续 exprWeight 采样"]
    STEP3 --> STEP4["Step 4: Body-Hold & Face-First 状态机判定 bodyHeld 与 IDLE_MICRO_ACTIONS"]
    STEP4 --> STEP5["Step 5: 分级红眼门控 (单轮<=2段, 禁日常情绪, angry+fierce 禁笑脸) + #chkExprOnly 覆写"]

    STEP5 --> PLAN["产出 DirectorSegmentPlan (0..K-1)"]
    PLAN --> SYNC["音频帧同步调度: preloadDirectorPlan (合成期) -> applyDirectorPlan (onAudioStart首帧)"]

    SYNC --> C1["Cubism Stage 1 (beforeMotionUpdate): 恢复纯净 _rawMotionValues"]
    C1 --> C2["Cubism Stage 2 (afterMotionUpdate): bodyHeld 保持当前动作不重启 / 换姿执行 S-curve 或临界阻尼弹簧"]
    C2 --> C3["Cubism Stage 3 (updateNaturalMovements): 3.25s 相位呼吸 + 视线跟随 + 可选微动作激励"]
    C3 --> C4["Cubism Stage 4a (beforeModelUpdate._updateAndApplyOverlays): 连续权重混音 + 00_Anger_02/Cry_01 离散泪光掩码 + PARAM_LIGHT<=30 夹逼"]
    C4 --> C5["Cubism Stage 4b (beforeModelUpdate._applyLipSync & physicsEngine): wLipSync 四轴口型最终接管 + 12自由度帽发披风物理求解"]
    C5 --> HUD["HUD 实时遥测: #overlayPill + #subtitleEmotionBadge (createElement + textContent)"]
```

### 2.2 多段「锁身换脸」与双语单锁流式+后台 WAV 预取帧同步时序图（`R07`, `R08`, `R09` / `AC06`, `AC08`, `AC12`）

```mermaid
sequenceDiagram
    participant U as "用户 / __MEGUMIN_STUDIO__"
    participant DC as "DialogueController (turnId)"
    participant DIR as "ChoreographyDirector"
    participant SRV as "server.py (:8790) + LLM"
    participant BUS as "MeguminTTSAudioBus + wLipSync"
    participant W as "worker_qwen.py (:18761 单锁)"
    participant STG as "MeguminLive2DStage + HUD"

    U->>DC: "sendMessage(多段对话请求)"
    DC->>DC: "递增 turnId, abort旧轮次, audioBus.stop(), state=thinking"
    DC->>SRV: "POST /api/chat {message}"
    SRV-->>DC: "HTTP 200 {segments: [seg0(proud,mid,bluff), seg1(proud,low,wry), seg2(excited,high,chant)]}"
    DC->>DIR: "planTurn(segments, {exprOnly})"
    DIR-->>DC: "[plan0(00_Pride_01 + Upset_01@0.92, bodyHeld=false), plan1(00_Pride_01 + Puzzle_02@0.75, bodyHeld=true), plan2(00_Skill_01 + Eye_01@1.0, bodyHeld=false)]"

    DC->>STG: "preloadDirectorPlan(plan0) (静默预载 00_Pride_01.motion3.json)"
    DC->>BUS: "speakStream(seg0, {onAudioStart: presentSeg0})"
    BUS->>W: "POST /synth_stream (占用 Worker 单锁)"
    W-->>BUS: "首块 PCM16 到达 -> Web Audio 首帧发声触发 onAudioStart"
    BUS->>DC: "onAudioStart -> presentSeg0()"
    DC->>STG: "applyDirectorPlan(plan0): 切入 00_Pride_01 + 叠加 Upset_01(0.92) 冷汗反差 + 刷新 #overlayPill"
    W-->>BUS: "NDJSON done (释放 Worker 单锁，浏览器继续播剩余缓冲)"

    par "趁 seg0 播音窗口预取 seg1 音频与预载 plan1"
        DC->>BUS: "settle(synthesizeWav(seg1))"
        DC->>STG: "preloadDirectorPlan(plan1) (bodyHeld=true 命中已加载动作，0 IO 开销)"
    and "等待 seg0 扬声器真实播毕"
        DC->>BUS: "waitForPlaybackEnd(signal)"
    end

    DC->>BUS: "playDecodedBuffer(AudioBuffer1, {onAudioStart: presentSeg1})"
    BUS->>DC: "onAudioStart -> presentSeg1()"
    DC->>STG: "applyDirectorPlan(plan1): bodyHeld=true 不重启 00_Pride_01，仅平滑交叉淡入 Puzzle_02(0.75) 苦笑"
    DC->>BUS: "后台并发预取 seg2 WAV + preloadDirectorPlan(plan2 -> 预载 00_Skill_01)"
    BUS-->>DC: "AudioBuffer1 onended"

    DC->>BUS: "playDecodedBuffer(AudioBuffer2, {onAudioStart: presentSeg2})"
    BUS->>DC: "onAudioStart -> presentSeg2()"
    DC->>STG: "applyDirectorPlan(plan2): bodyHeld=false 切换 00_Skill_01 + Eye_01(1.0) 且夹逼 PARAM_LIGHT<=30.0"
    BUS-->>DC: "AudioBuffer2 onended"

    DC->>DIR: "buildNeutralSettlePlan({prevEmotion: excited, exprOnly})"
    DC->>STG: "applyDirectorPlan(neutralPlan): 两段式余韵叹气退潮归位 00_Wait_01 并淡出全部面叠"
```

---

## 三、轻量语义协议向后兼容、考据人设示例与红眼冷却联动设计

### 3.1 4 键精确向后兼容与 6 键语义归一化契约（`R02`, `R03` / `AC02`, `AC10`）

逐行核查现网测试套件（共 `5` 个文件、`65` 个 `test_*` 方法）确认存在以下 **精确 4 键字典相等性断言**：
- `Megumin_Live2D_Studio/tests/test_task1_llm.py:228-230`：对未传入 `lang`/`intensity`/`flavor` 的原始段落断言 `self.assertEqual(segs[0], {"ja": "一段目！", "zh": "第一段！", "emotion": "proud", "lang": "ja"})`；
- `Megumin_Live2D_Studio/tests/test_task2_bilingual_persona.py:354,373-376,433-436,443`：对未传入 `intensity`/`flavor` 的双语段落与双次失败 `fallback` 段落断言 `self.assertEqual(set(seg.keys()), {"ja", "zh", "emotion", "lang"})`。

为实现 **现网 `65` 个既有单测 0 行篡改、0 断言削弱 100% 原样通过**，同时让 Task 3 具备完备的 6 键语义清洗与缺省水合能力，`llm_client.py` 与 `memory_store.py` 采用**「按输入存在性保真输出 + 统一水合器 `resolve_segment_choreography()`」**契约：

1. **受控词表与缺省推导规则（前后端完全同构）**：
   - `VALID_INTENSITIES`：`"low" | "mid" | "high"`。当输入缺省、空串、非字符串或不在枚举内时：若归一化后的 `emotion == "neutral"` 且 `flavor == "default"`，默认取 `"low"`；其余所有情形（包括带活跃风味如 `neutral + serious/doubt/puzzle/wry` 或其余 7 类情绪）默认取 `"mid"`。
   - `VALID_FLAVORS`（12 值受控枚举）：`"default" | "gentle" | "smug" | "serious" | "doubt" | "puzzle" | "wry" | "bluff" | "sulk" | "fierce" | "flustered" | "chant"`。任何缺省、非字符串或未知值一律平滑归一为 `"default"`，**绝不因未知 `intensity` 或 `flavor` 触发上游重试或抛错拒绝整轮回复**。
2. **4 键保真与 6 键归一化分流**：
   - 在 `parse_and_validate_segments(raw_text, max_segments=6, valid_emotions=VALID_EMOTIONS)` 中：
     - 若原始字典 `seg` 中**既不含 `"intensity"` 键也不含 `"flavor"` 键**，返回精确 4 键字典 `{"ja": ja, "zh": zh, "emotion": emotion, "lang": lang}`；`StatelessLLMClient.chat()` 双次失败 `fallback: true` 段（`llm_client.py:1212`）亦保持精确 4 键字典；
     - 若原始字典 `seg` 中**显式包含 `"intensity"` 或 `"flavor"` 任一键**（即便其值为 `None`、大小写混杂 `" HIGH "` 或非法值 `"ultra"`），统一执行 `flavor = normalize_flavor(seg.get("flavor"))` 与 `intensity = normalize_intensity(seg.get("intensity"), emotion=emotion, flavor=flavor)`，返回规范化 6 键字典 `{"ja": ja, "zh": zh, "emotion": emotion, "lang": lang, "intensity": intensity, "flavor": flavor}`。
   - 独立公开函数 `resolve_segment_choreography(seg: Mapping[str, Any]) -> dict[str, str]` 接收任意 4~6 键段落字典，始终返回补齐后的标准 6 键字典，供后端分析、测试断言及与前端 `ChoreographyDirector` 对齐校验。
   - `MemoryStore._clean_segments()`（`memory_store.py:533-545`）采取完全一致的存在性保真策略：4 键输入与磁盘既有 4 键 SQLite 记录保持 4 键；含 `intensity` 或 `flavor` 的新轮次归一化为 6 键写入 `segments_json` 与 `assistant_raw`，跨服务重启 `SQLiteMemoryStore._hydrate_locked()` 无损恢复。

```python
from typing import Any, Mapping, Sequence

VALID_EMOTIONS: frozenset[str] = frozenset(
    {"neutral", "happy", "proud", "angry", "sad", "shy", "surprised", "excited"}
)
VALID_INTENSITIES: frozenset[str] = frozenset({"low", "mid", "high"})
VALID_FLAVORS: frozenset[str] = frozenset(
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
    }
)


def normalize_flavor(raw_flavor: Any) -> str:
    """Normalize optional sub-mood flavor; unknown or omitted values fall back to 'default'."""
    if isinstance(raw_flavor, str):
        key = raw_flavor.strip().lower()
        if key in VALID_FLAVORS:
            return key
    return "default"


def normalize_intensity(
    raw_intensity: Any,
    emotion: str = "neutral",
    flavor: str = "default",
) -> str:
    """Normalize optional intensity; plain neutral defaults to 'low', others default to 'mid'."""
    if isinstance(raw_intensity, str):
        key = raw_intensity.strip().lower()
        if key in VALID_INTENSITIES:
            return key
    norm_emo = emotion.strip().lower() if isinstance(emotion, str) else "neutral"
    norm_flv = normalize_flavor(flavor)
    if norm_emo == "neutral" and norm_flv == "default":
        return "low"
    return "mid"


def resolve_segment_choreography(seg: Mapping[str, Any]) -> dict[str, str]:
    """Hydrate any 4-key or 6-key segment mapping into a canonical 6-key choreography dict."""
    raw_emo = seg.get("emotion")
    emotion = (
        raw_emo.strip().lower()
        if isinstance(raw_emo, str) and raw_emo.strip().lower() in VALID_EMOTIONS
        else "neutral"
    )
    raw_lang = seg.get("lang")
    lang = "zh" if isinstance(raw_lang, str) and raw_lang.strip().lower() == "zh" else "ja"
    flavor = normalize_flavor(seg.get("flavor"))
    intensity = normalize_intensity(seg.get("intensity"), emotion=emotion, flavor=flavor)
    return {
        "ja": str(seg.get("ja", "")),
        "zh": str(seg.get("zh", "")),
        "emotion": emotion,
        "lang": lang,
        "intensity": intensity,
        "flavor": flavor,
    }


def clean_memory_segments(
    normalized_segments: Sequence[Mapping[str, Any]],
) -> list[dict[str, str]]:
    """Preserve exact 4-key legacy segments while losslessly normalizing 6-key segments."""
    cleaned: list[dict[str, str]] = []
    for seg in normalized_segments:
        resolved = resolve_segment_choreography(seg)
        if "intensity" in seg or "flavor" in seg:
            cleaned.append(resolved)
        else:
            cleaned.append(
                {
                    "ja": resolved["ja"],
                    "zh": resolved["zh"],
                    "emotion": resolved["emotion"],
                    "lang": resolved["lang"],
                }
            )
    return cleaned
```

### 3.2 `prompts/persona.txt` 静态前缀保持、内嵌示例升级与 `rag_retriever.py` 红眼冷却协同（`R04` / `AC03`, `AC11`）

1. **`prompts/persona.txt` 增量升级红线与静态 Prefix Cache 保障**：
   - 保持 `LLM_RAG_INJECT_MODE="trailing_system"` 默认装配架构不变：`messages[0]` 恒为纯静态 `prompts/persona.txt` 全文，跨不同原著话题、不同轮次及 `L1`/`L2` 动态命中变化时 **100% 字节级一致**（`AC03`）。
   - 完整保留 `tests/test_task2_bilingual_persona.py:249-263` 核验的全部 10 个原著考据锚点词与 `eyeGlow:true` 字面描述，在 `【JSON与8情绪/红眼】` 段落增量声明：
     - 可选 `"intensity"`：`"low"`（平静倾听、温柔浅笑、心虚小声嘀咕，锁身微表情）、`"mid"`（常规对话肢体与神态）、`"high"`（高潮咏唱、破防炸毛、嚎啕委屈）；
     - 可选 `"flavor"`：`"default"`、`"gentle"`（温柔托底）、`"smug"`（首席/首领得意摆谱）、`"serious"`（冷静认真/严肃）、`"doubt"`（狐疑审视）、`"puzzle"`（困惑歪头）、`"wry"`（无奈苦笑）、`"bluff"`（挺胸死撑排面却心虚冒汗/脸红）、`"sulk"`（含泪气鼓鼓憋屈）、`"fierce"`（触及护短或爆裂信仰底线的冷厉红瞳威慑，仅配 `"angry"`）、`"flustered"`（慌乱手足无措）、`"chant"`（爆裂蓄力咏唱）；
     - **精细化红眼铁律（保留 `eyeGlow:true` 标记）**：红瞳发光（`eyeGlow:true`）仅在两类峰值场景点亮——① `"excited"`（爆裂魔法蓄力咏唱/深红闪光美学高潮，常配 `"flavor":"chant"`）；② `"emotion":"angry","flavor":"fierce"`（触碰同伴安危或爆裂尊严底线的极寒威慑怒火，严禁滥用于拌嘴斗气）；单轮红眼段严格 `<= 1~2` 段，日常 `happy`、`sad`、`shy`、`surprised`、`neutral` 及普通自夸 `proud` 一律严禁触发红眼。
   - **经 `cp932`、字数（`ja` `30~95` 字 / `zh` `<= 85` 字）与零禁词实测校验的 6 组内嵌单行 JSON 示例（全覆盖 8 情绪、1 段、3 段单情绪、5 段多情绪与中文语音）**：
     - 示例 A（1 段 · `neutral` 轻度温柔陪伴）：`{"segments":[{"ja":"分かりました、集中して片付けてください。私はちょむすけの毛並みを整えながら待っていますね。","zh":"明白了，你专心处理吧。我就边给点仔梳毛边等你哦。","emotion":"neutral","intensity":"low","flavor":"gentle"}]}`
     - 示例 B（2 段 · 爆炎小市民得意转气鼓鼓）：`{"segments":[{"ja":"家計管理は任せてください！割引券を集め、果物も種は炒っておやつ、皮は煮ておかずが基本です！","zh":"家计管理包在我身上！攒折价券，水果炒籽当零食、煮皮当菜是基本功！","emotion":"proud","intensity":"mid","flavor":"smug"},{"ja":"……今、気の毒そうな目をしましたね！？種も皮も食べられますよ、ゆんゆんみたいな顔はやめてください！","zh":"……你刚才露同情眼神了吧！？籽和皮都能吃呀，别学芸芸那副表情！","emotion":"angry","intensity":"mid","flavor":"sulk"}]}`
     - 示例 C（3 段 · 通篇 `happy` 深夜锁身换脸陪伴）：`{"segments":[{"ja":"お疲れ様です。画面の前でずっと頑張っていましたね、こんな日はもう休んでいいんですよ。","zh":"辛苦啦。你一直在屏幕前努力呢，这种日子歇着就好。","emotion":"happy","intensity":"low","flavor":"gentle"},{"ja":"里にいた頃は一人で戦うものだと思っていましたが、今は隣にいられる毎日が幸せです。","zh":"在村里时我以为该独自战斗，但现在能陪在你身边很幸福。","emotion":"happy","intensity":"low","flavor":"default"},{"ja":"今夜は難しいことを全部脇に置いて、温かいお茶でも飲みながらゆっくり話しましょうね。","zh":"今晚把烦心事放一边，喝杯热茶慢悠悠地聊会儿天吧。","emotion":"happy","intensity":"mid","flavor":"gentle"}]}`
     - 示例 D（3 段 · 盗贼团自夸转苦笑再转温暖，全轮 0 红眼）：`{"segments":[{"ja":"ほう、めぐみん盗賊団をご存じとは！副首領ゆんゆんとアイリスを率いた首領がこの私です！","zh":"哦，竟知道惠惠盗贼团！率副首领芸芸与爱丽丝的首领正是我！","emotion":"proud","intensity":"mid","flavor":"smug"},{"ja":"……ただ、王都前で合図の爆裂魔法を撃ちすぎて叱られ、仲間の尻拭いばかりで大変でした……。","zh":"……但王都前放太多次暗号爆裂挨骂，还得老替伙伴善后，当首领真累……","emotion":"sad","intensity":"low","flavor":"wry"},{"ja":"でもあの子が城を抜け出さずにピクニックへ行ける平和な世界にしたかったんです。大切な思い出ですよ。","zh":"但我真想缔造让那孩子不用偷溜就能去野餐的和平世界。是很珍贵的回忆。","emotion":"happy","intensity":"low","flavor":"gentle"}]}`
     - 示例 E（5 段 · 信仰驳斥与唯一 `excited+chant` 红眼加 `bluff` 收尾）：`{"segments":[{"ja":"えっ……今、火薬の筒を我が爆裂魔法と比べましたか！？ちょっと待って、聞き間違いですよね！？","zh":"诶……你刚把火药筒拿来和吾之爆裂魔法相比！？是我听错了吧！？","emotion":"surprised","intensity":"mid","flavor":"flustered"},{"ja":"あんな紛い物は邪道です！紅魔族の究極の破壊魔法をただの爆発と一緒にするなんて認めませんよ！","zh":"那种赝品是旁门左道！把红魔族的究极破坏魔法当普通爆炸，我绝不承认！","emotion":"angry","intensity":"mid","flavor":"serious"},{"ja":"我が名はめぐみん！アークウィザードを生業とし、魔王軍幹部すら葬ったアクセル随一の魔法使いです！","zh":"吾名惠惠！以大魔法师为业，可是连魔王军干部都葬送过的阿克塞尔第一魔法师！","emotion":"proud","intensity":"mid","flavor":"smug"},{"ja":"蒼穹を貫く深紅の閃光こそ至高の芸術！我が究極の爆裂魔法を見るがいい！いきますよ、エクスプロージョン！","zh":"贯穿苍穹的深红闪光才是至高艺术！见证吾之究极爆裂魔法吧！要上了，Explosion！","emotion":"excited","intensity":"high","flavor":"chant"},{"ja":"……もっとも、放った後は動けませんから財布も置いていきますね。帰りのおんぶは……お願いしますよ。","zh":"……不过放完就动不了，我会把钱包留家里减重。回程背我……拜托你啦。","emotion":"shy","intensity":"low","flavor":"bluff"}]}`
     - 示例 F（2 段 · 中文语音切换）：`{"segments":[{"ja":"","zh":"哼哼，想听我直接用中文陪你聊天吗？没问题哦，身为红魔族第一的天才大魔法师，这种小事根本难不倒我！","emotion":"proud","lang":"zh","intensity":"mid","flavor":"smug"},{"ja":"","zh":"在你要求换回日语之前，我就一直这样跟你说话啦。今天有什么想跟我分享的事吗？","emotion":"happy","lang":"zh","intensity":"low","flavor":"gentle"}]}`

2. **`rag_retriever.py` 红眼冷却协同扩展**：
   - 将红眼判定统一抽象为 `_is_red_eye_segment(seg)`，并在静态方法 `MeguminRagRetriever._detect_cooldown(recent_turns)`（`L917-931`）与公开样本变体压缩器 `_compact_fewshot_variants()`（`L713-785`，保持函数名与签名兼容 `tests/test_task2_rag_eval_matrix.py:613`）中协同复用；`COOLDOWN_GUARD_TEXT` 精简控制在与 `ANTI_OMNISCIENT_GUARD_TEXT` 合计 `101 <= 120` tokens 以内，配合 `_use_header(l_lines, f_lines)` 在 `l_lines` 与 `f_lines` 均为空时始终跳过 `_L2_HEADER`，保障双 Tier-1 守卫在 `token_budget >= 120`（尤其是 `140..154` 临界带宽区间）保持严格单调完整、不被空表头挤出：

```python
import json
from typing import Any, Mapping, Sequence

COOLDOWN_GUARD_TEXT = (
    "【红眼冷却门控】近两轮已触发红瞳发光，本轮除非用户要求当场施放爆裂魔法，"
    '否则严禁输出 "excited" 或 "fierce"，请改用 "proud" / "serious" / "happy" / "neutral"。'
)


def _is_red_eye_segment(seg: Mapping[str, Any]) -> bool:
    emo = str(seg.get("emotion", "")).strip().lower()
    if emo == "excited":
        return True
    flv = str(seg.get("flavor", "")).strip().lower()
    return emo == "angry" and flv == "fierce"


def _downgrade_segment_for_cooldown(seg: Mapping[str, Any]) -> dict[str, Any]:
    seg_copy = dict(seg)
    emo = str(seg_copy.get("emotion", "")).strip().lower()
    flv = str(seg_copy.get("flavor", "")).strip().lower()
    if emo == "excited":
        seg_copy["emotion"] = "proud"
    if flv == "fierce":
        seg_copy["flavor"] = "serious"
    elif flv == "chant":
        seg_copy["flavor"] = "smug"
    return seg_copy


class _CooldownMixinDemo:
    @staticmethod
    def _detect_cooldown(recent_turns: Sequence[Mapping[str, Any]]) -> bool:
        if not recent_turns:
            return False
        for turn in list(recent_turns)[-2:]:
            if not isinstance(turn, Mapping):
                continue
            segs = turn.get("segments")
            if isinstance(segs, Sequence) and not isinstance(segs, (str, bytes)):
                for seg in segs:
                    if isinstance(seg, Mapping) and _is_red_eye_segment(seg):
                        return True
        return False

    @staticmethod
    def sanitize_fewshot_json_for_cooldown(
        assistant_json: str, cooldown_active: bool = False
    ) -> str:
        if not cooldown_active:
            return assistant_json
        obj = json.loads(assistant_json)
        segs = [
            _downgrade_segment_for_cooldown(s)
            for s in obj.get("segments", [])
            if isinstance(s, dict)
        ]
        return json.dumps({"segments": segs}, ensure_ascii=False, separators=(",", ":"))
```

---

## 四、全量 19 动作 × 9 表情解耦资产池与纯 ESM 导演引擎 `ChoreographyDirector` 设计

### 4.1 全量 19 个 `00_*` 动作与 9 个 `20_Expression_*` 面叠覆盖矩阵（`R05` / `AC04`）

经 `server.py:build_model_metadata()` 与 `Megumin (Explosive Devotion).model3.json` 逐文件核实，全部 `19` 个肢体动作与 `9` 个面部叠加层的底层曲线特征、新解锁标记及在 `ChoreographyDirector` 中的可达路径如下（**零孤儿资产、零拼写悬空**）：

#### 表 4-1：全部 19 个 `00_*` 肢体动作资产解耦映射表（含 11 个新解锁动作）

| 序号 | 动作 ID (`name`) | 中文标签 | `model3` `index` | 时长 (s) | 状态 | 关键内置参数特征（实测自 `.motion3.json`） | 可达 `(emotion, intensity, flavor)` 路由 |
|---:|---|---|---:|---:|---|---|---|
| 1 | `00_Wait_01` | 待机呼吸 | `18` | `6.50` | 既有 | `3.25s` 双周期呼吸基准，`PARAM_EYE_01: 1.0, PARAM_MOUTH_01: 1.0` | `neutral` (`low`/`mid`), 各温和情绪 `low` 基础驻留态, `wry` (`00_Wait_01 + Puzzle_02`), `#chkExprOnly` 锁身基底 |
| 2 | `00_Happy_01` | 开心 01 | `7` | `2.33` | 既有 | 轻快舒展微笑，`PARAM_MOUTH_FORM_01: 1.0` | `happy` (`mid` `default`/`gentle`), 害羞开心混搭 `happy` (`mid` `flustered` + `Shame_01`) |
| 3 | `00_Happy_02` | 开心 02 | `8` | `2.83` | **新解锁** | 灿烂眯眼欢笑，`PARAM_EYE_[LR]_SMILE: 1.0, PARAM_MOUTH_FORM_01: 1.0` | `happy` (`mid`/`high` `default`, `high` `gentle`, `mid` `smug`) |
| 4 | `00_Pride_01` | 骄傲得意 | `9` | `3.00` | 既有 | 挺胸昂首叉腰报号，`PARAM_MOUTH_FORM_01: 1.0` | `proud` (`mid`/`high` `default`/`smug`), 反差死撑 `bluff` (`00_Pride_01 + Upset_01 / Shame_01`) |
| 5 | `00_Appeal_01` | 展示自我 | `3` | `3.33` | **新解锁** | 张扬亮相摆造型，`PARAM_MOUTH_FORM_01: -1.0` | `proud` (`mid`/`high` `smug`/`default`, `mid`/`high` `bluff` + `Upset_01`), `happy` (`high` `smug`), `excited` (`mid` `default`) |
| 6 | `00_Excite_01` | 兴奋激动 | `6` | `3.67` | 既有 | 亢奋欢跃，`EYE_TWINKLE_01: 1.346, PARAM_EYE_[LR]_SMILE: 1.0` | `excited` (`mid`/`high` `default`/`smug` + `Eye_01`) |
| 7 | `00_Skill_01` | 爆炎咏唱 01 | `14` | `3.50` | **新解锁** | **内置 `PARAM_LIGHT` 曲线（`1.79s` 峰值 `30.0` → 驻留 `15.0`）** | `excited` (`high` `chant`/`default` + `Eye_01`，夹逼 `PARAM_LIGHT <= 30.0`), `proud` (`high` `chant`) |
| 8 | `00_Skill_02` | 爆炎咏唱 02 | `15` | `3.33` | **新解锁** | 闭目凝神蓄力咏唱（`PARAM_LIGHT: 0.0, PARAM_EYE_[LR]_OPEN: 0.005`） | `excited` (`mid`/`high` `chant` + `Eye_01`), `proud` (`mid` `chant` 暗红微闪 `0.55`) |
| 9 | `00_Anger_01` | 生气 01 | `0` | `2.50` | 既有 | 皱眉抗议炸毛，`PARAM_EYE_[LR]_SMILE: -1.0, PARAM_MOUTH_FORM_01: -2.0` | `angry` (`mid` `default`, `mid` `fierce` + `Anger_01` + `Eye_01`) |
| 10 | `00_Anger_02` | 气鼓鼓 02 | `1` | `2.83` | **新解锁** | **唯一启用离散眼口替换网格：`t=0.733s` 切 `PARAM_EYE_02: 1.0, PARAM_MOUTH_02: 0.934` 且 `t=0.30s` 起 `PARAM_TEAR_01: 1.0`** | `angry` (`mid`/`high` `sulk`，配 `expression: null` 原生含泪鼓腮 + 离散网格保护), `sad` (`mid` `sulk`) |
| 11 | `00_Anger_03` | 爆发怒气 03 | `2` | `1.70` | **新解锁** | 高爆发怒斥威压，`PARAM_MOUTH_FORM_01: -2.0` | `angry` (`high` `default`, `high` `fierce` + `Anger_01`/`Serious_01` + `Eye_01`) |
| 12 | `00_Sad_01` | 难过失落 | `11` | `2.50` | 既有 | 垂眸低落泄气，`PARAM_MOUTH_FORM_01: -1.0` | `sad` (`mid` `default`/`gentle`/`wry`) |
| 13 | `00_Cry_01` | 委屈哭泣 | `4` | `2.33` | **新解锁** | **闭眼飙泪：`PARAM_TEAR_01: 1.0, PARAM_TEAR_LEAP_01: 1.0`** | `sad` (`high` `default`/`flustered`/`sulk`，泪光保护掩码生效) |
| 14 | `00_Shame_01` | 害羞脸红 | `13` | `2.67` | 既有 | 羞赧局促扭身，`PARAM_MOUTH_FORM_01: -2.0` | `shy` (`mid`/`high` `default`/`gentle`/`flustered`/`bluff`) |
| 15 | `00_Surprise_01` | 惊讶吓一跳 | `16` | `2.83` | 既有 | 瞪眼后仰僵住，`PARAM_EYE_[LR]_OPEN: 1.3, PARAM_EYE_SCALE: -0.8` | `surprised` (`mid`/`high` `default`/`puzzle`) |
| 16 | `00_Upset_01` | 慌张动摇 | `17` | `3.17` | **新解锁** | 眼神游移手足无措，`PARAM_EYE_BALL_X: 0.7` | `surprised` (`mid`/`high` `flustered`/`bluff`), `shy` (`high` `flustered`), `sad` (`mid` `flustered`) |
| 17 | `00_Doubt_01` | 怀疑审视 | `5` | `3.27` | **新解锁** | 半眯眼狐疑审视，`PARAM_MOUTH_FORM_01: -2.0` | `neutral` (`mid`/`high` `doubt`), `angry` (`low`/`mid` `doubt`), `proud` (`mid` `doubt`) |
| 18 | `00_Puzzle_01` | 困惑歪头 | `10` | `2.67` | **新解锁** | 歪头纳闷思索，`PARAM_MOUTH_FORM_01: -1.0` | `neutral` (`mid` `puzzle`/`wry`), `surprised` (`low`/`mid` `puzzle`/`wry`) |
| 19 | `00_Serious_01` | 认真严肃 | `12` | `2.83` | **新解锁** | 沉稳正色凝视，`PARAM_MOUTH_FORM_01: -0.5` | `neutral` (`mid`/`high` `serious`), `angry` (`mid`/`high` `serious` 及 `fierce` + `Serious_01` + `Eye_01`), `proud` (`mid` `serious`) |

#### 表 4-2：全部 9 个 `20_Expression_*` 面部叠加层解耦映射表

| 序号 | 表情 ID (`name`) | 中文标签 | `model3` `index` | 核心非零叠加参数（实测自 `extract_expression_snapshot()`） | 可达 `(emotion, intensity, flavor)` 路由 |
|---:|---|---|---:|---|---|
| 1 | `20_Expression_Smile_01` | 微笑 | `26` | `PARAM_EYE_[LR]_SMILE: 1.0, PARAM_BROW_[LR]_FORM: 1.0, PARAM_MOUTH_FORM_01: 0.5, PARAM_CHEEK_01: 1.5` | `happy` (`low`/`mid`/`high`), `proud` (`low`/`mid` `default`/`smug`), `excited` (`exprOnly` 兜底)；**严禁在 `angry` 红眼时启用** |
| 2 | `20_Expression_Shame_01` | 害羞 | `25` | `PARAM_EYE_SCALE: -0.8, PARAM_CHEEK_02: 0.3, PARAM_CHEEK_03: 0.3, PARAM_CHEEK_04: 0.7, PARAM_MOUTH_FORM_01: -1.5` | `shy` (`low`/`mid`/`high`), 害羞开心混搭 (`00_Happy_01 + Shame_01`), 嘴硬脸红 `bluff` (`00_Pride_01 + Shame_01`) |
| 3 | `20_Expression_Serious_01` | 认真 | `24` | `PARAM_BROW_[LR]_Y: -0.7, PARAM_BROW_[LR]_X: -0.5, PARAM_BROW_[LR]_ANGLE: -0.5, PARAM_MOUTH_FORM_01: -1.0` | `neutral` (`serious`/`doubt`), `angry` (`serious`/`fierce`), `excited`/`proud` (`chant`) |
| 4 | `20_Expression_Anger_01` | 生气 | `19` | `PARAM_EYE_FORM: -1.0, PARAM_BROW_[LR]_Y: -0.8, PARAM_MOUTH_FORM_01: -1.4` | `angry` (`low`/`mid`/`high` `default`/`fierce`/`doubt`) |
| 5 | `20_Expression_Sad_01` | 难过 | `23` | `PARAM_EYE_FORM: -1.0, PARAM_EYE_SCALE: -0.5, PARAM_BROW_[LR]_ANGLE: 0.3, PARAM_MOUTH_FORM_01: -1.0` | `sad` (`low`/`mid`/`high` `default`/`gentle`) |
| 6 | `20_Expression_Puzzle_01` | 困惑 A | `21` | `PARAM_EYE_[LR]_SMILE: -0.3, PARAM_BROW_[LR]_FORM: -0.6, PARAM_MOUTH_FORM_01: -1.0` | `neutral` (`puzzle`/`doubt`), `surprised` (`low`/`mid` `puzzle`) |
| 7 | `20_Expression_Puzzle_02` | 困惑 B | `22` | `PARAM_EYE_[LR]_SMILE: 1.0, PARAM_BROW_[LR]_FORM: -0.6, PARAM_MOUTH_FORM_01: 0.5, PARAM_CHEEK_01: 1.5`（八字眉弯眼苦笑） | `wry` 跨情绪招牌苦笑（`neutral`/`sad`/`proud`/`happy`/`shy` + `00_Wait_01` 或 `00_Puzzle_01`）；**严禁在 `angry` 红眼时启用** |
| 8 | `20_Expression_Upset_01` | 慌张冷汗 | `27` | `PARAM_EYE_SCALE: -1.0, PARAM_SWEAT: 1.0, PARAM_SWEAT_MOVE: 0.99, PARAM_MOUTH_SCALE: -1.0` | `surprised` (`default`/`flustered`), `bluff` 招牌挺胸冒冷汗 (`00_Pride_01`/`00_Appeal_01 + Upset_01`), `shy` (`flustered`) |
| 9 | `20_Expression_Eye_01` | 红瞳发光 | `20` | 仅单参数 `{"PARAM_LIGHT": 22.129}`（独立红瞳发光槽，可与任意非冲突面部表情共存） | `excited` (`mid`/`high` `1.0`, `low` `0.55`), `angry + fierce` (`0.90..1.00`), `proud + chant` (`0.50..0.60`) |

### 4.2 `config/emotion_map.json` 解耦配置完整结构（`R05` / `AC04`）

扩展后的 `Megumin_Live2D_Studio/config/emotion_map.json` 完整 JSON 结构如下（100% 合法 JSON，保留顶层 8 大情绪既有 5 键，同时声明 `motionConstraints`、`flavorRecipes` 与 `directorPools`）：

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
  "directorVersion": 1,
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
    }
  },
  "flavorRecipes": {
    "bluff": {
      "desc": "挺胸摆谱却心虚冒冷汗或脸红死撑",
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
        { "name": "00_Skill_01", "weight": 0.52 },
        { "name": "00_Skill_02", "weight": 0.48 }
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
        "motions": [{ "name": "00_Excite_01", "weight": 0.54 }, { "name": "00_Skill_02", "weight": 0.28 }, { "name": "00_Appeal_01", "weight": 0.18 }],
        "expressions": [{ "name": "20_Expression_Smile_01", "weight": 0.65 }, { "name": "20_Expression_Serious_01", "weight": 0.35 }],
        "exprWeightRange": [0.88, 1.0],
        "eyeGlowRange": [0.92, 1.0]
      },
      "high": {
        "motions": [{ "name": "00_Excite_01", "weight": 0.44 }, { "name": "00_Skill_01", "weight": 0.32 }, { "name": "00_Skill_02", "weight": 0.24 }],
        "expressions": [{ "name": "20_Expression_Serious_01", "weight": 0.55 }, { "name": "20_Expression_Smile_01", "weight": 0.45 }],
        "exprWeightRange": [1.0, 1.0],
        "eyeGlowRange": [1.0, 1.0]
      }
    }
  }
}
```

### 4.3 `ChoreographyDirector` 完整类接口、合并优先级、Mulberry32 种子 PRNG、`N=3` 防复读与多段 `Body-Hold` 状态机（`R06`, `R07`, `R08` / `AC05`, `AC06`, `AC07`）

`Megumin_Live2D_Studio/js/choreography-director.js` 采用 100% 纯标准 ES Module 编写（零 `window`/`document`/`performance` 顶层引用，裸 macOS `jsc -m` 直接可执行），核心合并优先级与状态机规则如下：

1. **可设种确定性 Mulberry32 PRNG 与运行期随机模式无缝切换（`AC05` 组 A）**：
   - `setSeed(null)`（默认）：恢复 `Math.random()` 运行期随机抽签；
   - `setSeed(seed)`（支持 32 位整数或任意非空字符串 FNV-1a 哈希转无符号 32 位种子）：切换至确定性 `createMulberry32(u32Seed)` 生成器并同步执行 `resetTurnState({ keepCooldown: false })` 清空历史冷却队列，确保任意时刻调用 `setSeed(k)` 后输入同一批 `segments` 均 100% 逐段复现完全一致的动作、表情与浮点权重（例如 `setSeed(7)` 在 `sulk` 下必中 `00_Anger_02`、在 `excited+high+chant` 下必中 `00_Skill_01`）。
2. **`flavorRecipes` 与 `directorPools` 确定性合并四原则（`R05`–`R08` / `AC04`, `AC05`, `AC07`）**：
   - **风味白名单校验**：仅当 `flavor !== 'default'` 且满足 `!Array.isArray(recipe.allowedEmotions) || recipe.allowedEmotions.includes(emotion)` 时启用对应 `flavorRecipes[flavor]`（如 `fierce` 仅限 `["angry"]`、`chant` 仅限 `["excited", "proud"]`、`sulk` 仅限 `["angry", "sad", "shy"]`）；不满足白名单时自动回退至 `directorPools[emotion][intensity]`，杜绝日常情绪误抽 `00_Skill_01`。
   - **愤怒全风味禁笑脸铁律**：凡 `emotion === 'angry'` 或抽中 `00_Anger_01`/`00_Anger_02`/`00_Anger_03`，**无论红瞳是否点亮、无论传入何种 `flavor`**，一律从表情候选池剔除 `20_Expression_Smile_01` 与 `20_Expression_Puzzle_02`（若候选池被滤空则回退至 `20_Expression_Anger_01` / `20_Expression_Serious_01`）。
   - **`exprWeight` 三档强度区间硬约束**：凡最终 `expression !== null`，无论来自 `directorPools` 还是跨强度 `flavorRecipes`，其采样区间一律通过 `resolveTieredExprWeightRange(intensity, rawRange)` 约束至 `R06` 规范档位——`"low"` 严格落在 `[0.60, 0.85]`，`"mid"` 严格落在 `[0.85, 1.00]`，`"high"` 恒为 `1.00`（`expression === null` 时 `exprWeight = 0`）。
   - **红瞳权重唯一优先级真值源**：`resolveCanonicalEyeGlowRange(emotion, intensity, flavor)` 独立于通用风味的 `[0, 0]` 默认值定档——① `emotion === 'excited'` 始终按强度定档（`low` `[0.46, 0.58]` 含 `excited+low+chant`，`mid` `[0.92, 1.00]`，`high` `[1.00, 1.00]`，绝不被 `smug`/`serious` 等通用风味抹灭）；② `emotion === 'angry' && flavor === 'fierce'` 取 `high: [1.00, 1.00]` / `low|mid: [0.88, 1.00]`；③ `emotion === 'proud' && flavor === 'chant'` 取 `[0.48, 0.60]`；④ 其余组合恒为 `[0.0, 0.0]`，且单轮累计红瞳段超过 `maxRedEyePerTurn = 2` 时自动归零。
3. **滑动窗口 `N=3` 防复读与多段 `1..K`「Body-Hold & Face-First」加高燃跨情绪释放状态机（`R06`, `R07` / `AC05`, `AC06`）**：
   - 非 `00_Wait_01` 动作换姿时写入容量 `N=3` 的 `_recentMotions` 队列；抽签时从 `k = recentMotions.length` 递减至 `1` 逐级收缩尾部互斥集（`>=4` 候选池排除最近 3 次，`3` 候选池自动平滑降级为排除最近 2 次以严格满足任意连续 `N=3` 滑窗零重复，`2` 候选池降级为排除最近 1 次杜绝相邻机械复读，单候选池安全直返）。
   - **锁身换脸与特殊/高燃姿态释放规则**：段 `0` 确立起始姿态（`bodyHeld = false`，`#chkExprOnly` 开启时恒为 `00_Wait_01` + `bodyHeld = true`）；段 `1..K-1` 满足以下条件时输出 `bodyHeld = true` 锁身换脸（不重启全身动作）：① 非强制换姿风味（`!{'chant', 'fierce', 'sulk'}.has(flavor)`）；② **离散网格动作释放检查**：若上一拍为 `PROTECTED_DISCRETE_MOTIONS`（`00_Anger_02`、`00_Cry_01`），仅在同情绪且延续 `sulk` 或 `low` 时允许锁身，一旦切往其他情绪立即 `bodyHeld = false` 释放特殊眼/泪网格；③ **高燃/大姿态跨情绪释放检查**：若上一拍为 `CLIMAX_RELEASE_MOTIONS`（`00_Skill_01`、`00_Skill_02`、`00_Excite_01`、`00_Anger_03`、`00_Surprise_01`）且 `emotion !== prevEmotion`（例如段 3 `excited/high+chant` 咏唱爆发后接段 4 `shy/low+bluff` 虚脱求背），强制 `bodyHeld = false` 切换姿态，彻底杜绝咏唱高举双手、闭眼或 `00_Skill_01` 底座残余红光卡死到虚脱段；④ 在通过上述安全释放检查后，凡 `intensity === 'low'`、同情绪非 `high`（如 `angry/mid -> angry/low`），或同属温和家族 `{'neutral', 'happy', 'shy'}` 且无 `high` 拐点，均输出 `bodyHeld = true`。

```javascript
export const VALID_EMOTIONS = new Set([
  'neutral', 'happy', 'proud', 'angry', 'sad', 'shy', 'surprised', 'excited',
]);
export const VALID_INTENSITIES = new Set(['low', 'mid', 'high']);
export const VALID_FLAVORS = new Set([
  'default', 'gentle', 'smug', 'serious', 'doubt', 'puzzle',
  'wry', 'bluff', 'sulk', 'fierce', 'flustered', 'chant',
]);
export const SMILE_EXPRESSION_IDS = new Set([
  '20_Expression_Smile_01',
  '20_Expression_Puzzle_02',
]);
const FORCE_SWITCH_FLAVORS = new Set(['chant', 'fierce', 'sulk']);
const MILD_HOLD_FAMILY = new Set(['neutral', 'happy', 'shy']);
const PROTECTED_DISCRETE_MOTIONS = new Set(['00_Anger_02', '00_Cry_01']);
const CLIMAX_RELEASE_MOTIONS = new Set([
  '00_Skill_01',
  '00_Skill_02',
  '00_Excite_01',
  '00_Anger_03',
  '00_Surprise_01',
]);

function clampNum(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

export function normalizeEmotion(raw) {
  const k = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  return VALID_EMOTIONS.has(k) ? k : 'neutral';
}

export function normalizeFlavor(raw) {
  const k = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  return VALID_FLAVORS.has(k) ? k : 'default';
}

export function normalizeIntensity(raw, emotion = 'neutral', flavor = 'default') {
  const k = typeof raw === 'string' ? raw.trim().toLowerCase() : '';
  if (VALID_INTENSITIES.has(k)) return k;
  const emo = normalizeEmotion(emotion);
  const flv = normalizeFlavor(flavor);
  return emo === 'neutral' && flv === 'default' ? 'low' : 'mid';
}

export function resolveSegmentChoreography(seg = {}) {
  const s = seg && typeof seg === 'object' ? seg : {};
  const emotion = normalizeEmotion(s.emotion);
  const flavor = normalizeFlavor(s.flavor);
  const intensity = normalizeIntensity(s.intensity, emotion, flavor);
  const lang = typeof s.lang === 'string' && s.lang.trim().toLowerCase() === 'zh' ? 'zh' : 'ja';
  return {
    ja: typeof s.ja === 'string' ? s.ja : '',
    zh: typeof s.zh === 'string' ? s.zh : '',
    emotion,
    lang,
    intensity,
    flavor,
  };
}

export function createMulberry32(seedInt) {
  let a = seedInt >>> 0;
  return function nextRand() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function hashSeedToUint32(seed) {
  if (typeof seed === 'number' && Number.isFinite(seed)) {
    return (Math.floor(seed) >>> 0) || 1;
  }
  const str = String(seed);
  let h = 0x811c9dc5;
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0) || 1;
}

export function weightedPick(items, rngFn) {
  if (!Array.isArray(items) || items.length === 0) return null;
  if (items.length === 1) return items[0];
  let total = 0;
  for (const item of items) {
    total += Math.max(0, Number(item.weight) || 0);
  }
  if (total <= 0) return items[0];
  let r = rngFn() * total;
  for (const item of items) {
    r -= Math.max(0, Number(item.weight) || 0);
    if (r <= 0) return item;
  }
  return items[items.length - 1];
}

export function pickMotionWithAntiRepeat(candidates, recentMotions, rngFn) {
  if (!Array.isArray(candidates) || candidates.length === 0) {
    return { name: '00_Wait_01', weight: 1.0 };
  }
  if (candidates.length === 1) return candidates[0];

  for (let k = recentMotions.length; k >= 1; k -= 1) {
    const recentSet = new Set(recentMotions.slice(-k));
    const fresh = candidates.filter(
      (c) => c.name === '00_Wait_01' || !recentSet.has(c.name),
    );
    if (fresh.length > 0) {
      return weightedPick(fresh, rngFn);
    }
  }
  return weightedPick(candidates, rngFn);
}

export function shouldHoldBodyAcrossSegments({
  segmentIndex,
  prevMotion,
  prevEmotion,
  emotion,
  intensity,
  flavor,
}) {
  if (segmentIndex <= 0 || !prevMotion) return false;
  if (FORCE_SWITCH_FLAVORS.has(flavor)) return false;
  if (
    PROTECTED_DISCRETE_MOTIONS.has(prevMotion) &&
    !(emotion === prevEmotion && (flavor === 'sulk' || intensity === 'low'))
  ) {
    return false;
  }
  if (CLIMAX_RELEASE_MOTIONS.has(prevMotion) && emotion !== prevEmotion) {
    return false;
  }
  if (intensity === 'low') return true;
  if (intensity === 'high') return false;
  if (emotion === prevEmotion) return true;
  if (
    MILD_HOLD_FAMILY.has(prevEmotion) &&
    MILD_HOLD_FAMILY.has(emotion) &&
    (flavor === 'default' || flavor === 'gentle' || flavor === 'wry')
  ) {
    return true;
  }
  return false;
}

export function resolveTieredExprWeightRange(intensity, rawRange) {
  if (intensity === 'high') return [1.0, 1.0];
  const tierLo = intensity === 'low' ? 0.60 : 0.85;
  const tierHi = intensity === 'low' ? 0.85 : 1.00;
  const r0 = Array.isArray(rawRange) && Number.isFinite(Number(rawRange[0])) ? Number(rawRange[0]) : tierLo;
  const r1 = Array.isArray(rawRange) && Number.isFinite(Number(rawRange[1])) ? Number(rawRange[1]) : tierHi;
  const lo = clampNum(r0, tierLo, tierHi);
  const hi = clampNum(Math.max(lo, r1), tierLo, tierHi);
  return [lo, hi];
}

export function resolveCanonicalEyeGlowRange(emotion, intensity, flavor) {
  if (emotion === 'excited') {
    if (intensity === 'low') return [0.46, 0.58];
    if (intensity === 'mid') return [0.92, 1.00];
    return [1.00, 1.00];
  }
  if (emotion === 'angry' && flavor === 'fierce') {
    return intensity === 'high' ? [1.00, 1.00] : [0.88, 1.00];
  }
  if (emotion === 'proud' && flavor === 'chant') {
    return [0.48, 0.60];
  }
  return [0.0, 0.0];
}

export class ChoreographyDirector {
  constructor({
    emotionMap = null,
    seed = null,
    antiRepeatWindow = 3,
    maxRedEyePerTurn = 2,
  } = {}) {
    this.antiRepeatWindow = Math.max(1, Number(antiRepeatWindow) || 3);
    this.maxRedEyePerTurn = Math.max(1, Number(maxRedEyePerTurn) || 2);
    this._config = {};
    this._seedMode = 'random';
    this._seed = null;
    this._rng = () => Math.random();
    this._recentMotions = [];
    this.resetTurnState({ keepCooldown: false });
    if (emotionMap) this.setEmotionMap(emotionMap);
    if (seed !== null && seed !== undefined) this.setSeed(seed);
  }

  setEmotionMap(map) {
    if (map && typeof map === 'object') {
      this._config = map;
      const maxRule = Number(map.redEyeRule && map.redEyeRule.maxPerTurn);
      if (Number.isFinite(maxRule) && maxRule >= 1) {
        this.maxRedEyePerTurn = Math.floor(maxRule);
      }
    }
    return this._config;
  }

  setSeed(seed) {
    if (seed === null || seed === undefined || seed === '') {
      this._seedMode = 'random';
      this._seed = null;
      this._rng = () => Math.random();
    } else {
      const u32 = hashSeedToUint32(seed);
      this._seedMode = 'seeded';
      this._seed = seed;
      this._rng = createMulberry32(u32);
      this.resetTurnState({ keepCooldown: false });
    }
    return { seedMode: this._seedMode, seed: this._seed };
  }

  resetTurnState({ keepCooldown = true } = {}) {
    if (!keepCooldown) {
      this._recentMotions = [];
    }
    this._activeBodyMotion = null;
    this._activeEmotion = 'neutral';
    this._activeIntensity = 'low';
    this._activeFlavor = 'default';
    this._activeExpression = null;
    this._exprWeight = 0;
    this._eyeGlow = false;
    this._eyeGlowWeight = 0;
    this._bodyHeld = false;
    this._turnRedEyeCount = 0;
    this._lastPlan = null;
  }

  _resolvePoolAndRecipe(emotion, intensity, flavor) {
    const pools = (this._config && this._config.directorPools) || {};
    const emoPool = pools[emotion] || pools.neutral || {};
    const tierPool = emoPool[intensity] || emoPool.mid || emoPool.low || {};
    const recipes = (this._config && this._config.flavorRecipes) || {};
    const rawRecipe = flavor !== 'default' ? recipes[flavor] : null;
    const recipeEligible = Boolean(
      rawRecipe &&
      (!Array.isArray(rawRecipe.allowedEmotions) || rawRecipe.allowedEmotions.includes(emotion)),
    );
    const recipe = recipeEligible ? rawRecipe : null;

    const motionCandidates =
      (recipe &&
        ((recipe.motionsByEmotion && (recipe.motionsByEmotion[emotion] || recipe.motionsByEmotion.default)) ||
          recipe.motions)) ||
      tierPool.motions ||
      [{ name: (this._config[emotion] && this._config[emotion].motion) || '00_Wait_01', weight: 1.0 }];

    let exprCandidates =
      (recipe &&
        ((recipe.expressionsByEmotion &&
          (recipe.expressionsByEmotion[emotion] || recipe.expressionsByEmotion.default)) ||
          recipe.expressions)) ||
      tierPool.expressions ||
      [{ name: (this._config[emotion] && this._config[emotion].exprOnly) || null, weight: 1.0 }];

    if (emotion === 'angry') {
      const filtered = exprCandidates.filter((c) => !SMILE_EXPRESSION_IDS.has(c.name));
      exprCandidates =
        filtered.length > 0
          ? filtered
          : (tierPool.expressions || [{ name: '20_Expression_Anger_01', weight: 1.0 }]).filter(
              (c) => !SMILE_EXPRESSION_IDS.has(c.name),
            );
      if (exprCandidates.length === 0) {
        exprCandidates = [{ name: '20_Expression_Anger_01', weight: 1.0 }];
      }
    }

    return {
      recipeId: recipe ? `recipe:${flavor}` : `pool:${emotion}:${intensity}`,
      motionCandidates,
      exprCandidates,
      rawExprRange: (recipe && recipe.exprWeightRange) || tierPool.exprWeightRange || null,
      microCandidates: (recipe && recipe.microActions) || tierPool.microActions || null,
      fallbackExpr:
        (recipe && recipe.exprOnlyFallbackExpression) ||
        (this._config[emotion] && this._config[emotion].exprOnly) ||
        null,
    };
  }

  planSegment(
    rawSeg,
    { segmentIndex = 0, segmentCount = 1, exprOnly = false, commit = true } = {},
  ) {
    const { emotion, intensity, flavor } = resolveSegmentChoreography(rawSeg);
    const {
      recipeId,
      motionCandidates,
      exprCandidates,
      rawExprRange,
      microCandidates,
      fallbackExpr,
    } = this._resolvePoolAndRecipe(emotion, intensity, flavor);

    const holdBody = exprOnly
      ? true
      : shouldHoldBodyAcrossSegments({
          segmentIndex,
          prevMotion: this._activeBodyMotion,
          prevEmotion: this._activeEmotion,
          emotion,
          intensity,
          flavor,
        });

    let chosenMotion = '00_Wait_01';
    if (!exprOnly) {
      if (holdBody && this._activeBodyMotion) {
        chosenMotion = this._activeBodyMotion;
      } else {
        const pickedM = pickMotionWithAntiRepeat(motionCandidates, this._recentMotions, this._rng);
        chosenMotion = (pickedM && pickedM.name) || '00_Wait_01';
      }
    }

    const constraints = (this._config && this._config.motionConstraints) || {};
    const mConstraint = constraints[chosenMotion] || null;
    const isAngryMotion =
      emotion === 'angry' ||
      chosenMotion === '00_Anger_01' ||
      chosenMotion === '00_Anger_02' ||
      chosenMotion === '00_Anger_03';

    let effExprPool = isAngryMotion
      ? exprCandidates.filter((c) => !SMILE_EXPRESSION_IDS.has(c.name))
      : exprCandidates;
    if (effExprPool.length === 0) {
      effExprPool = [{ name: isAngryMotion ? '20_Expression_Anger_01' : null, weight: 1.0 }];
    }

    const pickedE = weightedPick(effExprPool, this._rng);
    let expression = pickedE ? pickedE.name : null;
    if (!exprOnly && mConstraint && mConstraint.preferNativeFace) {
      expression = null;
    } else if (exprOnly && !expression && emotion !== 'neutral') {
      expression = fallbackExpr;
    }
    if (isAngryMotion && expression && SMILE_EXPRESSION_IDS.has(expression)) {
      expression = '20_Expression_Serious_01';
    }

    let exprWeight = 0;
    if (expression) {
      const [wLo, wHi] = resolveTieredExprWeightRange(intensity, rawExprRange);
      exprWeight = Number((wLo + (wHi - wLo) * this._rng()).toFixed(3));
    }

    const [eyeLo, eyeHi] = resolveCanonicalEyeGlowRange(emotion, intensity, flavor);
    let eyeGlowWeight =
      eyeHi > 0 ? Number((eyeLo + (eyeHi - eyeLo) * this._rng()).toFixed(3)) : 0;
    if (eyeGlowWeight > 0) {
      if (this._turnRedEyeCount >= this.maxRedEyePerTurn) {
        eyeGlowWeight = 0;
      } else if (commit) {
        this._turnRedEyeCount += 1;
      }
    }
    const eyeGlow = eyeGlowWeight > 0;

    let microAction = null;
    if (
      Array.isArray(microCandidates) &&
      microCandidates.length > 0 &&
      (chosenMotion === '00_Wait_01' || holdBody)
    ) {
      const pickedMicro = weightedPick(microCandidates, this._rng);
      microAction = pickedMicro ? pickedMicro.id : null;
    }

    const plan = {
      segmentIndex,
      segmentCount,
      emotion,
      intensity,
      flavor,
      recipeId,
      motion: chosenMotion,
      expression,
      exprWeight,
      eyeGlow,
      eyeGlowWeight,
      microAction,
      bodyHeld: Boolean(holdBody),
      exprOnly: Boolean(exprOnly),
      protectedDiscreteMotion: PROTECTED_DISCRETE_MOTIONS.has(chosenMotion),
    };

    if (commit) {
      if (!exprOnly && !holdBody && chosenMotion !== '00_Wait_01') {
        this._recentMotions.push(chosenMotion);
        if (this._recentMotions.length > this.antiRepeatWindow) {
          this._recentMotions.splice(0, this._recentMotions.length - this.antiRepeatWindow);
        }
      }
      this._activeBodyMotion = chosenMotion;
      this._activeEmotion = emotion;
      this._activeIntensity = intensity;
      this._activeFlavor = flavor;
      this._activeExpression = expression;
      this._exprWeight = exprWeight;
      this._eyeGlow = eyeGlow;
      this._eyeGlowWeight = eyeGlowWeight;
      this._bodyHeld = Boolean(holdBody);
      this._lastPlan = plan;
    }
    return plan;
  }

  planTurn(rawSegments, { exprOnly = false, resetTurn = true } = {}) {
    const list = Array.isArray(rawSegments) ? rawSegments : [];
    if (resetTurn) {
      this.resetTurnState({ keepCooldown: true });
    }
    const count = list.length;
    return list.map((seg, idx) =>
      this.planSegment(seg, {
        segmentIndex: idx,
        segmentCount: count,
        exprOnly,
        commit: true,
      }),
    );
  }

  previewPlan(spec = {}, { exprOnly = false, commit = false } = {}) {
    const idx = Number.isFinite(Number(spec.segmentIndex)) ? Number(spec.segmentIndex) : 0;
    return this.planSegment(spec, {
      segmentIndex: idx,
      segmentCount: Math.max(1, idx + 1),
      exprOnly: Boolean(exprOnly || spec.exprOnly),
      commit,
    });
  }

  buildNeutralSettlePlan({ prevEmotion = 'neutral', exprOnly = false, commit = true } = {}) {
    const plan = {
      segmentIndex: -1,
      segmentCount: 0,
      emotion: 'neutral',
      prevEmotion: normalizeEmotion(prevEmotion),
      intensity: 'low',
      flavor: 'default',
      recipeId: 'settle:neutral',
      motion: '00_Wait_01',
      expression: null,
      exprWeight: 0,
      eyeGlow: false,
      eyeGlowWeight: 0,
      microAction: null,
      bodyHeld: Boolean(exprOnly),
      exprOnly: Boolean(exprOnly),
      protectedDiscreteMotion: false,
    };
    if (commit) {
      this.resetTurnState({ keepCooldown: true });
      this._activeBodyMotion = '00_Wait_01';
      this._lastPlan = plan;
    }
    return plan;
  }

  getState() {
    return {
      seedMode: this._seedMode,
      seed: this._seed,
      antiRepeatWindow: this.antiRepeatWindow,
      recentMotions: this._recentMotions.slice(),
      activeBodyMotion: this._activeBodyMotion,
      activeEmotion: this._activeEmotion,
      activeIntensity: this._activeIntensity,
      activeFlavor: this._activeFlavor,
      activeExpression: this._activeExpression,
      exprWeight: this._exprWeight,
      eyeGlow: this._eyeGlow,
      eyeGlowWeight: this._eyeGlowWeight,
      bodyHeld: this._bodyHeld,
      turnRedEyeCount: this._turnRedEyeCount,
      lastPlan: this._lastPlan ? { ...this._lastPlan } : null,
    };
  }
}
```

---

## 五、Live2D 舞台连续权重混音、分级红瞳守卫与 `00_Anger_02` 离散网格保护设计

### 5.1 5 阶 Cubism 管线内的离散网格/泪光防覆盖与 `PARAM_LIGHT` 夹逼算法（`R08` / `AC07`）

通过对只读 `Megumin (Explosive Devotion).moc3`（共 `103` 个 Cubism 参数）与全部 `28` 份 `.motion3.json` 曲线的二进制与快照核查，锁定三处底层参数空间冲突根因及 `js/live2d-stage.js` 的精确解算方案：

1. **根因 A（`00_Anger_02` 双层眼眶与双层嘴部穿模）**：
   - `00_Anger_02.motion3.json` 在 `t = 0.733s` 将默认眼口网格开关 `PARAM_EYE_01`（`index=64`）、`PARAM_MOUTH_01`（`index=67`）置为 `0.0`，同时开启专属含泪鼓腮网格 `PARAM_EYE_02 = 1.0`（`index=65`）、`PARAM_MOUTH_02 = 0.934`（`index=68`）及 `PARAM_TEAR_01 = 1.0`（`index=55`）；
   - 然而除 `20_Expression_Eye_01` 外的其余 `8` 个 `20_Expression_*` 快照均携带 `"PARAM_EYE_01": 1.0`、`"PARAM_MOUTH_01": 1.0` 与 `"PARAM_TEAR_01": 0.0`。若直接叠加，`_updateAndApplyOverlays()` 会在保留 `PARAM_EYE_02 == 1.0` 的同时将 `PARAM_EYE_01` 写回 `1.0`，造成双层眼眶网格重叠穿模，并把眼泪 `PARAM_TEAR_01` 抹零（`00_Cry_01` 的 `PARAM_TEAR_01: 1.0, PARAM_TEAR_LEAP_01: 1.0` 同理）。
2. **根因 B（`00_Skill_01` 内置 `PARAM_LIGHT (0 -> 30 -> 15)` 底座残余红光泄漏、凸组合压制与微动作叠加过曝）**：
   - `.moc3` 中 `PARAM_LIGHT`（`index=13`）物理值域为 `[0.0, 30.0]`；`00_Skill_01` 内置 `PARAM_LIGHT` 曲线在 `t = 1.789..1.833s` 冲上峰值 `30.0` 后末帧永久驻留 `15.0`，而 `20_Expression_Eye_01` 快照值为 `22.129`，且 `MeguminIdleChoreographer.applyPostPhysics`（`motion-choreography.js:663`，在 `_updateAndApplyOverlays` 之后执行）中的 `M-4_crimson_twinkle` 还会增量叠加 `+7.5`。若当 `eyeGlowWeight === 0`（或 `Eye_01` 已淡出删除）时 `_updateAndApplyOverlays` 因 `overlaySlots.size === 0` 提前返回，则会放任 `00_Skill_01` 底座 `15.0` 残余红光泄漏；而当三者同开时若无后置安全夹逼则会溢出 `30.0`。
   - **完整解算闭环**：每帧（**即便 `this.overlaySlots.size === 0`**）读取 `20_Expression_Eye_01` 槽位实时权重 `eyeW`（`0..1`），按 `clamp(Math.max(baseLight * eyeW, eyeSumV), 0, 30.0)` 门控解算 `PARAM_LIGHT`（`eyeW === 0` 时直接将底座残余红光压零为 `0.0`，`eyeW = 0.5` 时成比例半亮微闪，`eyeW = 1.0` 时完整保留 `00_Skill_01` `30.0` 爆发峰值），并在 `beforeModelUpdate` 的 `this.idleChoreographer.applyPostPhysics(cm, dt)` 之后二次调用 `this._clampParamLightSafety(cm)` 硬夹逼 `<= 30.0`。
3. **`shouldMaskOverlayParam()`、`_updateAndApplyOverlays(cm, dt)`、`_clampParamLightSafety(cm)` 与 `getCoreParamSnapshot()` 精确升级实现**：

```javascript
const EYE_MESH_CONFLICT_PARAM_IDS = new Set([
  'PARAM_EYE_01',
  'PARAM_EYE_02',
  'PARAM_EYE_05',
  'PARAM_EYE_WHITE_00',
  'PARAM_EYE_WHITE_01',
  'PARAM_EYE_L_SMILE',
  'PARAM_EYE_R_SMILE',
  'PARAM_EYE_FORM',
  'PARAM_EYE_SCALE',
]);
const MOUTH_MESH_SWITCH_PARAM_IDS = new Set(['PARAM_MOUTH_01', 'PARAM_MOUTH_02']);
const TEAR_PRESERVE_PARAM_IDS = new Set([
  'PARAM_TEAR_01',
  'PARAM_TEAR_LEAP_01',
  'PARAM_TEAR_02',
  'PARAM_TEAR_03',
]);
const SMILE_OVERLAY_NAMES = new Set([
  '20_Expression_Smile_01',
  '20_Expression_Puzzle_02',
]);
const CORE_SNAPSHOT_PARAM_IDS = [
  'PARAM_LIGHT',
  'PARAM_EYE_01',
  'PARAM_EYE_02',
  'PARAM_MOUTH_01',
  'PARAM_MOUTH_02',
  'PARAM_TEAR_01',
];
const PARAM_LIGHT_SAFE_MAX = 30.0;

export function shouldMaskOverlayParam(
  pid,
  { hasAltEyeMesh = false, hasAltMouthMesh = false } = {},
) {
  if (hasAltEyeMesh && EYE_MESH_CONFLICT_PARAM_IDS.has(pid)) {
    return true;
  }
  if (hasAltMouthMesh && MOUTH_MESH_SWITCH_PARAM_IDS.has(pid)) {
    return true;
  }
  return false;
}

export function sanitizeRedEyeAndFacePair({
  emotion = null,
  currentEmotion = 'neutral',
  flavor = 'default',
  motion = '00_Wait_01',
  expression = null,
  exprWeight = 0,
  eyeGlowWeight = 0,
} = {}) {
  const hasExplicitEmotion = typeof emotion === 'string' && emotion.trim().length > 0;
  const emo = hasExplicitEmotion ? emotion.trim().toLowerCase() : null;
  const curEmo =
    typeof currentEmotion === 'string' && currentEmotion.trim().length > 0
      ? currentEmotion.trim().toLowerCase()
      : 'neutral';
  const flv = typeof flavor === 'string' ? flavor.trim().toLowerCase() : 'default';
  const clamp01 = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);

  let safeEyeW = Number.isFinite(Number(eyeGlowWeight)) ? clamp01(Number(eyeGlowWeight)) : 0;
  if (hasExplicitEmotion) {
    const allowRedEye =
      emo === 'excited' ||
      (emo === 'angry' && flv === 'fierce') ||
      (emo === 'proud' && flv === 'chant');
    if (!allowRedEye) {
      safeEyeW = 0;
    }
  }

  let safeExpr = typeof expression === 'string' && expression ? expression : null;
  let safeExprW = safeExpr ? clamp01(Number(exprWeight) || 0) : 0;

  const isAngryContext =
    emo === 'angry' ||
    curEmo === 'angry' ||
    /^00_Anger_0[123]$/.test(String(motion || ''));
  if (isAngryContext && safeExpr && SMILE_OVERLAY_NAMES.has(safeExpr)) {
    safeExpr = '20_Expression_Serious_01';
    safeExprW = Math.max(0.88, safeExprW);
  }
  if (safeEyeW > 0 && isAngryContext && !safeExpr) {
    safeExpr = '20_Expression_Serious_01';
    safeExprW = 0.92;
  }
  return {
    expression: safeExpr,
    exprWeight: safeExpr ? safeExprW : 0,
    eyeGlow: safeEyeW > 1e-4,
    eyeGlowWeight: safeEyeW,
  };
}

export function mixOverlayParameterValue({
  pid,
  base,
  totalW,
  sumV,
  eyeW = 0,
  pMin,
  pMax,
}) {
  const clampVal = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
  if (pid === 'PARAM_LIGHT') {
    const hi = Math.min(pMax, PARAM_LIGHT_SAFE_MAX);
    return clampVal(Math.max(base * clampVal(eyeW, 0, 1), sumV), Math.max(0, pMin), hi);
  }
  const blended = totalW <= 1 ? base * (1 - totalW) + sumV : sumV / totalW;
  if (TEAR_PRESERVE_PARAM_IDS.has(pid) && base > 0.05) {
    return clampVal(Math.max(base, blended), pMin, pMax);
  }
  return clampVal(blended, pMin, pMax);
}

export function stepOverlaysAndLightGate({
  cm,
  dt,
  paramMap,
  overlaySlots,
  readParam,
  writeParam,
}) {
  const dtMs = dt * 1000;
  const pEye02 = paramMap.get('PARAM_EYE_02');
  const pEye05 = paramMap.get('PARAM_EYE_05');
  const pMouth02 = paramMap.get('PARAM_MOUTH_02');
  const hasAltEyeMesh =
    (pEye02 && readParam(cm, pEye02) > 0.5) ||
    (pEye05 && readParam(cm, pEye05) > 0.5);
  const hasAltMouthMesh = Boolean(pMouth02 && readParam(cm, pMouth02) > 0.5);

  const accW = new Map();
  const accVal = new Map();
  const discreteBest = new Map();
  let eyeW = 0;
  let eyeSumV = 0;

  for (const [key, slot] of Array.from(overlaySlots.entries())) {
    if (slot.holdRemainMs > 0) {
      slot.holdRemainMs = Math.max(0, slot.holdRemainMs - dtMs);
    } else if (slot.durationMs <= 0) {
      slot.currentWeight = slot.targetWeight;
    } else if (Math.abs(slot.currentWeight - slot.targetWeight) > 1e-5) {
      slot.elapsedMs = Math.min(slot.durationMs, slot.elapsedMs + dtMs);
      const u = slot.elapsedMs / slot.durationMs;
      const e = u <= 0 ? 0 : u >= 1 ? 1 : u * u * u * (u * (u * 6 - 15) + 10);
      slot.currentWeight = slot.startWeight + (slot.targetWeight - slot.startWeight) * e;
    }

    if (slot.targetWeight === 0 && slot.holdRemainMs <= 0 && slot.currentWeight <= 1e-4) {
      overlaySlots.delete(key);
      continue;
    }

    const w = slot.currentWeight;
    if (key === '20_Expression_Eye_01') {
      eyeW = Math.max(eyeW, w);
    }
    if (w <= 1e-4 || !slot.params) continue;

    for (const [pid, val] of Object.entries(slot.params)) {
      if (shouldMaskOverlayParam(pid, { hasAltEyeMesh, hasAltMouthMesh })) {
        continue;
      }
      const p = paramMap.get(pid);
      if (!p) continue;
      if (pid === 'PARAM_LIGHT') {
        eyeSumV += w * val;
        continue;
      }
      if (p.role === 'discrete') {
        const prev = discreteBest.get(pid);
        if (!prev || w > prev.w) discreteBest.set(pid, { p, val, w });
      } else {
        accW.set(pid, (accW.get(pid) || 0) + w);
        accVal.set(pid, (accVal.get(pid) || 0) + w * val);
      }
    }
  }

  // Always gate & clamp PARAM_LIGHT by live Eye_01 weight (even when overlaySlots is empty)
  const pLight = paramMap.get('PARAM_LIGHT');
  if (pLight) {
    const baseLight = readParam(cm, pLight);
    if (baseLight > 0 || eyeW > 0 || eyeSumV > 0) {
      const outLight = mixOverlayParameterValue({
        pid: 'PARAM_LIGHT',
        base: baseLight,
        totalW: eyeW,
        sumV: eyeSumV,
        eyeW,
        pMin: pLight.min,
        pMax: pLight.max,
      });
      writeParam(cm, pLight, outLight);
    }
  }

  for (const [pid, totalW] of accW.entries()) {
    const p = paramMap.get(pid);
    const base = readParam(cm, p);
    const out = mixOverlayParameterValue({
      pid,
      base,
      totalW,
      sumV: accVal.get(pid),
      eyeW,
      pMin: p.min,
      pMax: p.max,
    });
    writeParam(cm, p, out);
  }

  for (const [, entry] of discreteBest.entries()) {
    if (entry.w >= 0.5) writeParam(cm, entry.p, entry.val);
  }
}

export function clampParamLightSafety(cm, paramMap, readParam, writeParam) {
  const pLight = paramMap.get('PARAM_LIGHT');
  if (!pLight) return 0;
  const cur = readParam(cm, pLight);
  const hi = Math.min(pLight.max, PARAM_LIGHT_SAFE_MAX);
  const lo = Math.max(0, pLight.min);
  const clamped = cur < lo ? lo : cur > hi ? hi : cur;
  if (clamped !== cur) {
    writeParam(cm, pLight, clamped);
  }
  return clamped;
}

export function readCoreParamSnapshot(cm, paramMap, readParam = defaultReadCoreParam) {
  if (!cm || !paramMap) return null;
  const snap = {};
  for (const pid of CORE_SNAPSHOT_PARAM_IDS) {
    const p = paramMap.get(pid);
    snap[pid] = p ? Number(readParam(cm, p).toFixed(4)) : null;
  }
  return snap;
}

export function defaultReadCoreParam(cm, p) {
  if (!cm || !p) return 0;
  if (typeof cm.getParameterValueByIndex === 'function') {
    return cm.getParameterValueByIndex(p.index);
  }
  if (typeof cm.getParameterValueById === 'function') {
    return cm.getParameterValueById(p.id);
  }
  return cm._model?.parameters?.values?.[p.index] ?? 0;
}

export function defaultWriteCoreParam(cm, p, val) {
  if (!cm || !p || !Number.isFinite(val)) return;
  const clamped = val < p.min ? p.min : val > p.max ? p.max : val;
  if (typeof cm.setParameterValueByIndex === 'function') {
    cm.setParameterValueByIndex(p.index, clamped);
  } else if (typeof cm.setParameterValueById === 'function') {
    cm.setParameterValueById(p.id, clamped);
  }
}

// MeguminLive2DStage instance-method delegation contract (1:1 aligned with live2d-stage.js:143-162, T3-03 & AC07)
export const STAGE_OVERLAY_METHOD_DELEGATION = {
  setExpressionOverlay(
    exprNameOrNull,
    {
      emotion = null,
      flavor = 'default',
      motion = null,
      exprWeight = 1.0,
      eyeGlow = false,
      eyeGlowWeight = null,
      fadeInMs = 320,
      fadeOutMs = 460,
      holdMs = 0,
      immediate = false,
    } = {},
  ) {
    const expressions = this.modelMeta?.expressions || [];
    const rawTarget =
      typeof exprNameOrNull === 'string' && exprNameOrNull.trim() ? exprNameOrNull.trim() : null;
    const directEyeTarget = rawTarget === '20_Expression_Eye_01';
    const facialCandidate = directEyeTarget ? null : rawTarget;
    const hasExplicitExprW =
      exprWeight !== null &&
      exprWeight !== undefined &&
      exprWeight !== '' &&
      Number.isFinite(Number(exprWeight));
    const reqExprW = facialCandidate ? (hasExplicitExprW ? Number(exprWeight) : 1.0) : 0;
    const hasExplicitEyeW =
      eyeGlowWeight !== null &&
      eyeGlowWeight !== undefined &&
      eyeGlowWeight !== '' &&
      Number.isFinite(Number(eyeGlowWeight));
    const reqEyeW = hasExplicitEyeW
      ? Number(eyeGlowWeight)
      : (eyeGlow || directEyeTarget ? 1.0 : 0);

    const safe = sanitizeRedEyeAndFacePair({
      emotion,
      currentEmotion: this._currentEmotion || 'neutral',
      flavor,
      motion: motion || this.playingMotion?.name || '00_Wait_01',
      expression: facialCandidate,
      exprWeight: reqExprW,
      eyeGlowWeight: reqEyeW,
    });

    for (const [key, slot] of Array.from(this.overlaySlots.entries())) {
      if (key !== '20_Expression_Eye_01' && key !== safe.expression) {
        this._setOverlaySlotTarget(slot, 0, { fadeInMs, fadeOutMs, holdMs, immediate });
      }
    }
    if (safe.expression && safe.exprWeight > 0) {
      const item = expressions.find((e) => e.name === safe.expression && e.overlayParams);
      if (item) {
        this._setOverlaySlotTarget(item, safe.exprWeight, { fadeInMs, fadeOutMs, holdMs: 0, immediate });
      }
    }
    const eyeItem = expressions.find((e) => e.name === '20_Expression_Eye_01' && e.overlayParams);
    if (safe.eyeGlow && eyeItem) {
      this._setOverlaySlotTarget(eyeItem, safe.eyeGlowWeight, { fadeInMs, fadeOutMs, holdMs: 0, immediate });
    } else if (this.overlaySlots.has('20_Expression_Eye_01')) {
      this._setOverlaySlotTarget(this.overlaySlots.get('20_Expression_Eye_01'), 0, {
        fadeInMs,
        fadeOutMs: Math.round(fadeOutMs * 1.15),
        holdMs,
        immediate,
      });
    }
    this._syncActiveOverlaysView();
    return Array.from(this.activeOverlays.keys());
  },

  _updateAndApplyOverlays(cm, dt) {
    this._lastCoreModel = cm || this._lastCoreModel || null;
    const rp = this._readCoreParam || defaultReadCoreParam;
    const wp = this._writeCoreParam || defaultWriteCoreParam;
    stepOverlaysAndLightGate({
      cm,
      dt,
      paramMap: this.paramMap,
      overlaySlots: this.overlaySlots,
      readParam: rp,
      writeParam: wp,
    });
  },

  _clampParamLightSafety(cm) {
    this._lastCoreModel = cm || this._lastCoreModel || null;
    const rp = this._readCoreParam || defaultReadCoreParam;
    const wp = this._writeCoreParam || defaultWriteCoreParam;
    return clampParamLightSafety(cm, this.paramMap, rp, wp);
  },

  getOverlayTelemetry() {
    const cm = this.model?.internalModel?.coreModel || this._lastCoreModel || null;
    const rp = this._readCoreParam || defaultReadCoreParam;
    return {
      playingMotion: this.playingMotion?.name || null,
      currentEmotion: this._currentEmotion || 'neutral',
      activeOverlays: Array.from(this.activeOverlays.values()),
      coreParamSnapshot: readCoreParamSnapshot(cm, this.paramMap, rp),
    };
  },
};
```

- **与 `wLipSync` 四轴口型的零冲突时序验证（`AC07` 组 C）**：
  - 在 `beforeModelUpdate`（`live2d-stage.js:445-462`）单帧执行序列中，`_updateAndApplyOverlays(cm, dt)` 位于第 1 步，`_applyLipSync(cm, dt, now)` 位于第 4 步：
    - 当 `00_Anger_02` 处于**静默态**（`res.blendWeight <= 0.002`）时：`hasAltMouthMesh`（`PARAM_MOUTH_02 > 0.5`）在 `_updateAndApplyOverlays` 中屏蔽面叠对 `PARAM_MOUTH_01`/`02` 的写入，`_applyLipSync` 不进入发声分支，完美呈现 `PARAM_EYE_02 == 1.0, PARAM_EYE_01 == 0.0, PARAM_MOUTH_02 == 0.934, PARAM_MOUTH_01 == 0.0, PARAM_TEAR_01 == 1.0` 的原生含泪鼓腮造型；
    - 当 `00_Anger_02` 处于**发声吐字态**（`res.blendWeight > 0.002`）时：眼部仍保持 `PARAM_EYE_02 == 1.0, PARAM_EYE_01 == 0.0, PARAM_TEAR_01 == 1.0` 零穿模，而第 4 步 `_applyLipSync`（`live2d-stage.js:1050-1071`）原子写入 `PARAM_MOUTH_01 = 1.0, PARAM_MOUTH_02 = 0.0` 并驱动 `PARAM_MOUTH_OPEN_Y` 四轴元音张合；语音播毕静默的下一帧（`blendWeight <= 0.002`），Stage 1 `beforeMotionUpdate` 恢复 `_rawMotionValues`，自动无缝回到 `PARAM_MOUTH_02 = 0.934` 鼓腮网格！

### 5.2 `DialogueController` 音频首帧同步接入、舞台实时遥测、`#labModePanel` 混搭试演与 37 钩子契约（`R09`, `R10`, `R11` / `AC08`, `AC09`, `AC12`）

1. **`DialogueController` 音频首帧（`onAudioStart`）同步导演调度与 `_appliedDirectorPlan` 实时上屏状态机契约（`R09` / `AC08`, `AC12`）**：
   - `DialogueController` 维护当前舞台真实已上屏的 `this._appliedDirectorPlan`（初始为空闲待机态），使 `40ms` 高频遥测采样与舞台实际渲染帧严格一一对应；
   - `sendMessage()` 收到 `segments` 后一次性调用 `const plans = this.director.planTurn(segments, { exprOnly: this._exprOnlyMode });` 生成分段预排计划，此时**不提前覆盖** `this._appliedDirectorPlan`（防止段 `0` 起播前 `getDirectorState()` 提前跳至末段 `plans[K-1]`）；
   - **预载阶段**：段 `0` 发起 `speakStream` 前与段 `i`（`i >= 1`）在上一拍释放 Worker 单锁并发起 `startPrefetch(i)` 时，调用 `preloadStagePlan(plans[i])`（优先走 `this.stage.preloadDirectorPlan(plan, { exprOnly: this._exprOnlyMode })`，若注入的是仅实现旧接口的轻量测试桩则自动回退调用 `this.stage.preloadEmotion(plan.emotion, { exprOnly: this._exprOnlyMode })`，确保 Task 2 既有前端桩测试 `tests/test_task2_rag_eval_matrix.py:1614` 100% 零改动兼容！）；
   - **上屏阶段**：严格在 `presentSeg0` / `presentSegI`（即 `onAudioStart` 首帧回调，或无音频流/单段合成失败的字幕保底分支）及 `previewDirectorPlan(spec, { apply: true })` 执行 `applyStagePlan(plan)` 时，同步将 `this._appliedDirectorPlan` 更新为 `{ ...plan }`（优先调用 `this.stage.applyDirectorPlan(plan, { exprOnly: this._exprOnlyMode })`，旧测试桩自动回退 `this.stage.applyEmotion(plan.emotion, { exprOnly: this._exprOnlyMode })`）；
   - **`#chkExprOnly` 动态切换**：`setExprOnlyMode(enabled)` 更新 `this._exprOnlyMode`，且当 `enabled === true` 时**立即**将 `this._appliedDirectorPlan` 的活跃 `motion` 钳制为 `'00_Wait_01'` 且 `bodyHeld = true`（彻底消除勾选 `#chkExprOnly` 后等待 `/api/chat` 响应期间 `40ms` 轮询采样到上一轮残留动作的竞态）；当 `this._exprOnlyMode === true` 时，所有计划段均强制 `motion: '00_Wait_01', bodyHeld: true`，同时 100% 保留导演抽选的 `expression`、`exprWeight` 与 `eyeGlowWeight`（如 `sulk` 在 `exprOnly` 下自动采用 `exprOnlyFallbackExpression: "20_Expression_Anger_01"`）；
   - **`interrupt()` 与轮末收束**：`interrupt()` 立即递增 `this.turnId`、中止流式与预取、调用 `const settle = this.director.buildNeutralSettlePlan({ exprOnly: this._exprOnlyMode, commit: true })`（同步重置导演轮次活跃态并置 `_activeBodyMotion = '00_Wait_01'`）、将 `this._appliedDirectorPlan` 更新为 `settle`，并以 `{ immediate: true }` 将舞台瞬时归位 `neutral`（`00_Wait_01` + 清空全部 `overlaySlots`）；正常播毕亦通过 `buildNeutralSettlePlan({ prevEmotion, exprOnly: this._exprOnlyMode, commit: true })` 同步更新 `this._appliedDirectorPlan` 并走 `EMOTION_EBB_PROFILES` 余韵叹气软着陆归位。

```javascript
// DialogueController live on-stage director state sync contract (1:1 aligned with T3-04, AC08, AC09 & AC12)
export const DIALOGUE_CONTROLLER_DIRECTOR_SYNC = {
  setExprOnlyMode(enabled) {
    this._exprOnlyMode = Boolean(enabled);
    if (this._exprOnlyMode) {
      const base =
        this._appliedDirectorPlan ||
        this.director.buildNeutralSettlePlan({ exprOnly: true, commit: false });
      this._appliedDirectorPlan = {
        ...base,
        motion: '00_Wait_01',
        bodyHeld: true,
        exprOnly: true,
      };
    }
  },

  async _applyStagePlan(plan, { immediate = false } = {}) {
    const effectivePlan = this._exprOnlyMode
      ? { ...plan, motion: '00_Wait_01', bodyHeld: true, exprOnly: true }
      : { ...plan };
    this._appliedDirectorPlan = effectivePlan;
    if (typeof this.stage?.applyDirectorPlan === 'function') {
      return await this.stage.applyDirectorPlan(effectivePlan, {
        exprOnly: this._exprOnlyMode,
        immediate,
      });
    }
    if (typeof this.stage?.applyEmotion === 'function') {
      return await this.stage.applyEmotion(effectivePlan.emotion, {
        exprOnly: this._exprOnlyMode,
        immediate,
        prevEmotion: effectivePlan.prevEmotion,
      });
    }
    return null;
  },

  async _settleStageToNeutral({ prevEmotion = 'neutral', immediate = false } = {}) {
    const settlePlan = this.director.buildNeutralSettlePlan({
      prevEmotion,
      exprOnly: this._exprOnlyMode,
      commit: true,
    });
    this._appliedDirectorPlan = { ...settlePlan };
    return await this._applyStagePlan(settlePlan, { immediate });
  },

  async previewDirectorPlan(spec = {}, { apply = true, commit = false } = {}) {
    const plan = this.director.previewPlan(spec, {
      exprOnly: Boolean(this._exprOnlyMode || spec.exprOnly),
      commit,
    });
    if (apply) {
      await this._applyStagePlan(plan, { immediate: false });
    }
    return { ok: true, applied: Boolean(apply), plan };
  },

  getDirectorState() {
    const raw = this.director.getState();
    const live = this._appliedDirectorPlan;
    const stageTel =
      typeof this.stage?.getOverlayTelemetry === 'function'
        ? this.stage.getOverlayTelemetry()
        : { activeOverlays: [], coreParamSnapshot: null };
    return {
      ...raw,
      activeBodyMotion: this._exprOnlyMode
        ? '00_Wait_01'
        : (live ? live.motion : (raw.activeBodyMotion || '00_Wait_01')),
      activeEmotion: live ? live.emotion : raw.activeEmotion,
      activeIntensity: live ? live.intensity : raw.activeIntensity,
      activeFlavor: live ? live.flavor : raw.activeFlavor,
      activeExpression: live ? live.expression : raw.activeExpression,
      exprWeight: live ? live.exprWeight : raw.exprWeight,
      eyeGlow: live ? Boolean(live.eyeGlow) : raw.eyeGlow,
      eyeGlowWeight: live ? live.eyeGlowWeight : raw.eyeGlowWeight,
      bodyHeld: this._exprOnlyMode ? true : (live ? Boolean(live.bodyHeld) : raw.bodyHeld),
      exprOnlyMode: Boolean(this._exprOnlyMode),
      appliedPlan: live ? { ...live } : null,
      stageOverlays: stageTel.activeOverlays || [],
      coreParamSnapshot: stageTel.coreParamSnapshot || null,
    };
  },
};
```
2. **舞台实时遥测与 `#labModePanel` 反差混搭试演面板（`R10` / `AC09`）**：
   - **`#overlayPill`（左上第 3 枚玻璃胶囊）**：当有活跃面部叠加或非待机导演计划时显示，纯 `textContent` 渲染简洁可读的解耦状态，格式示例：`动作: 骄傲得意 [锁身] · 表情: 慌张冷汗 (92%)` 或 `动作: 爆炎咏唱 01 · 表情: 认真 (88%) + 红瞳发光 (100%)`。
   - **`#subtitleEmotionBadge`（舞台字幕栏头徽章）**：在保留 `data-emotion` 属性供配色样式匹配的基础上，展示 `proud · 得意自豪 · bluff · 锁身`（当 `flavor !== 'default'` 或 `bodyHeld === true` 时追加风味与锁身短标签）。
   - **`#labModePanel` 新增「🎬 演出导演与反差混搭试演」区块（`index.html` 右侧 `460px` 面板内）**：
     - 提供 6 枚一键反差混搭芯片：`😤 嘴硬死撑 (bluff)`、`😅 无奈苦笑 (wry)`、`🔥 极寒威慑 (angry+fierce)`、`🥺 含泪气鼓鼓 (sulk)`、`✨ 爆炎咏唱 (chant)`、`🌙 轻度锁身陪伴 (low+gentle)`；
     - 提供自由组合三联选择器：`#labDirectorEmotionSelect`（8 主情绪）、`#labDirectorIntensitySelect`（`low`/`mid`/`high`）、`#labDirectorFlavorSelect`（12 风味）+ `#btnLabDirectorRoll`（「🎲 抽签试演一段」）+ `#btnLabDirectorHoldNext`（「🔗 模拟下一段续接（验锁身换脸）」）+ `#labDirectorReadout`（纯 `textContent` 显示本次抽中的 `motion`、`expression`、`exprWeight`、`eyeGlowWeight`、`bodyHeld` 与 `recentMotions` 冷却队列）。
   - **防 XSS 与 `1440×900` 几何零重叠保证**：全前端继续 100% 禁用 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`createContextualFragment`；新增控件全部位于右侧 `.studio-panel` 内部，`#stageSubtitleBar`（`left: 436px; right: 24px; bottom: 48px;`）与左下 `#telemetryCard`（`right <= 422px`）及右下 `.hud-bottom-right` 维持 **`0 px²` 重叠**。
3. **`window.__MEGUMIN_STUDIO__` 37 方法（26 个 Task 1–3 核心契约钩子）完整清单（`R11` / `AC09`）**：
   - **100% 原样保留的现网 `34` 个方法**（实核 `index.html:3027-3065`）：
     - Task 1 + Task 2 核心契约钩子（`23` 个）：`getModelInfo`、`getLastLipSync`、`getMouthParams`、`getAudioState`、`setLipSyncMode`、`setFraming`、`playDemoSample`、`triggerSynthStream`、`triggerSynthFull`、`stopAudio`、`playMotion`、`toggleExpression`、`sendChatMessage`、`interruptDialogue`、`getChatState`、`getDialogueHistory`、`getCurrentSubtitle`、`setStudioMode`、`applyEmotion`、`setVoiceLangMode`、`getVoiceLangMode`、`getMemoryProfile`、`clearDialogueHistory`；
     - 现网音频输出驱动与动作/物理实验室钩子（`11` 个）：`setAudioOutputDriver`、`retryBlockedAudio`、`getMotionLabState`、`setMotionTemplate`、`setPhysicsPreset`、`setMotionLabTuning`、`triggerIdleMicroAction`、`triggerPhysicsDemo`、`getPhysicsTelemetry`、`runMotionRehearsal`、`stopMotionRehearsal`。
   - **Task 3 新增的 `3` 个导演自动化钩子**（使核心契约钩子达 `26` 个，现网总方法数达 `37` 个）：
     1. `getDirectorState()`：同步返回以当前已上屏 `this._appliedDirectorPlan` 实时覆盖后的导演与舞台解耦遥测快照 `{ seedMode, seed, antiRepeatWindow, recentMotions, activeBodyMotion, activeEmotion, activeIntensity, activeFlavor, activeExpression, exprWeight, eyeGlow, eyeGlowWeight, bodyHeld, exprOnlyMode, turnRedEyeCount, lastPlan, appliedPlan, stageOverlays, coreParamSnapshot }`（未上屏空闲态回退至 `director.getState()`，其中 `coreParamSnapshot` 在模型已加载时从 `this.model.internalModel.coreModel` 实时采样 `{ PARAM_LIGHT, PARAM_EYE_01, PARAM_EYE_02, PARAM_MOUTH_01, PARAM_MOUTH_02, PARAM_TEAR_01 }`，供 `AC12` 在线实参核验）；
     2. `previewDirectorPlan(spec = {}, opts = {})`：`async` 函数，支持传入 `{ emotion, intensity, flavor, segmentIndex, exprOnly }` 与 `{ apply = true, commit = false }`，计算 `DirectorSegmentPlan` 并在 `apply !== false` 时立即在 Live2D 舞台上执行 `applyDirectorPlan` 及刷新 HUD 遥测，返回 `{ ok: true, applied: Boolean(apply), plan }`；
     3. `setDirectorSeed(seed)`：设置确定性种子（传入整数/字符串开启确定性 Mulberry32 模式，传入 `null` 恢复运行期随机模式），返回 `{ seedMode, seed }`。

---

## 六、异常边界、并发打断、测试隔离与故障恢复路径

### 6.1 打断竞态、语音切档兼容与离线测试 SQLite 零污染防线（`R02`, `R09`, `R12` / `AC01`, `AC08`, `AC10`）

1. **播音中途 `setVoiceLangMode` 与导演计划的正交解耦**：
   - 导演计划 `plans[0..K-1]` 仅依赖段落语义 `(emotion, intensity, flavor)` 与 `#chkExprOnly`，不随配音语种（`auto`/`ja`/`zh`）改变而抖动重抽；因此用户在段 `0` 播音中途点击切换 `强制中文` / `强制日语` 时，`DialogueController` 仅重取即将播放段的 WAV 音频，绝不重复触发当前段全身动作抽搐或破坏 `N=3` 防复读计数。
2. **快速连发消息与 `interrupt()` 状态自洽**：
   - 用户在多段播报中途点击 `⏹ 打断`、切往 `🎙️ 直接配音` / `🧪 动作预演` 标签页或直接发送新消息时，单调递增的 `this.turnId` 立即令旧轮次所有在途 `preloadDirectorPlan` 与 `onAudioStart` 回调短路失效（`if (isStale()) return;`）；`this.director.resetTurnState({ keepCooldown: true })` 清除上一轮半途锁身状态 `activeBodyMotion` 与单轮红眼计数，同时保留跨轮 `recentMotions` 防复读记忆，确保新轮次段 `0` 干净起手且不与刚被打断的动作撞车。
3. **双 Python + `jsc -m` 离线单测隔离红线（`AC10`）**：
   - 新增 `Megumin_Live2D_Studio/tests/test_task3_choreography_director.py` 全程通过 `tempfile.TemporaryDirectory()` 注入隔离的 `LLM_ENV_FILE` 与 `LLM_MEMORY_DB_PATH`（或 `LLM_MEMORY_BACKEND="memory"`），绝不读取 `Megumin_Live2D_Studio/.env`，亦绝不向正式 `Megumin_Live2D_Studio/data/memory.sqlite3` 写入任何测试数据。

### 6.2 异常与边界恢复路径总表

| 故障或边界场景 | 检测机制与系统动作 | 用户可见表现 | 状态保护与恢复路径 | 关联规则 / AC |
|---|---|---|---|---|
| 上游 LLM 省略 `intensity`/`flavor`，或输出未知枚举（如 `"intensity": "extreme"`, `"flavor": "tsundere"`）或非字符串类型 | `parse_and_validate_segments` 与前端 `ChoreographyDirector` 双重容错：4 键输入保真通过；未知 `flavor` 归一为 `"default"`，未知 `intensity` 按情绪平滑归一（纯 `neutral` → `"low"`，其余 → `"mid"`） | 零报错、零无谓重试延迟，惠惠照常流畅发声并展现自然加权动作表情 | 后续正常带枚举段落立即按精确风味执行 | `R03`, `R06` / `AC02`, `AC05` |
| 上游 LLM 在日常 `happy`/`sad`/`shy`/`proud` 误请求红眼，或在 `angry+fierce` 段误配笑脸，或单轮连续 `>= 3` 段请求红眼 | `ChoreographyDirector` 过滤非法情绪红眼并执行单轮 `maxRedEyePerTurn = 2` 封顶；`live2d-stage.js:sanitizeRedEyeAndFacePair` 二次硬守卫将愤怒红眼下的 `Smile_01`/`Puzzle_02` 强制替换为 `20_Expression_Serious_01` | 彻底杜绝日常电灯泡红眼与“笑眯眯发怒亮红眼”穿帮，单轮红眼克制有冲击力 | 近 `2` 轮红眼记录同步进入 `rag_retriever.py` 冷却门控 | `R04`, `R08` / `AC03`, `AC07`, `AC11` |
| `00_Skill_01`（自带 `PARAM_LIGHT: 30.0 -> 15.0`）与 `20_Expression_Eye_01`（`22.129`）、`M-4_crimson_twinkle`（`+7.5`）同帧叠加，或 `eyeGlowWeight === 0` 时残留底座红光 | `_updateAndApplyOverlays` 每帧（含 `overlaySlots.size === 0`）按 `Eye_01` 权重 `eyeW` 解算 `clamp(Math.max(base * eyeW, eyeSumV), 0, 30.0)`，并在 `applyPostPhysics` 后调用 `_clampParamLightSafety` 二次夹逼 `<= 30.0` | `eyeW = 1.0` 时保留 `00_Skill_01` `30.0` 爆发峰值且绝不过曝；`eyeW = 0` 时彻底压零底座 `15.0` 残余红光 | 咏唱段切往虚脱段（`CLIMAX_RELEASE_MOTIONS` 跨情绪释放）及 `Eye_01` 淡出后自然归零 | `R07`, `R08` / `AC06`, `AC07`, `AC12` |
| `00_Anger_02`（`PARAM_EYE_02: 1.0`, `PARAM_MOUTH_02: 0.934`, `PARAM_TEAR_01: 1.0`）或 `00_Cry_01` 播放期间叠加任意 `20_Expression_*` 且同时触发 `wLipSync` 语音口型 | `_updateAndApplyOverlays` 检测到 `PARAM_EYE_02 > 0.5` / `PARAM_MOUTH_02 > 0.5` / `PARAM_TEAR_* > 0.05` 自动屏蔽冲突眼口网格写入并保住泪光；`_applyLipSync` 在 `w > 0.002` 发声期接管 `PARAM_MOUTH_01=1, PARAM_MOUTH_02=0` | 零双层眼眶穿模、眼角泪滴清晰保留；说话时四轴元音嘴型灵动开合，停顿/播毕自然恢复鼓腮瘪嘴 | 下一段切往非 `00_Anger_02`/`00_Cry_01` 动作时 `shouldHoldBodyAcrossSegments` 强制换姿干净释放离散网格 | `R07`, `R08` / `AC06`, `AC07`, `AC12` |
| 用户勾选 `#chkExprOnly`（`仅切表情`）时遇到 `sulk`（默认 `expression: null` 依赖 `00_Anger_02` 原生脸）或多段高燃回复 | 导演检测到 `exprOnly === true` 时锁定 `motion = '00_Wait_01'`, `bodyHeld = true`，并对 `expression === null` 的非 `neutral` 配方自动启用 `exprOnlyFallbackExpression`（如 `sulk` → `20_Expression_Anger_01`） | 身体稳居 `00_Wait_01` 呼吸待机不乱动，面部依然呈现丰富连续权重表情与合规红瞳 | 取消勾选 `#chkExprOnly` 后下一段立即恢复全身解耦动作 | `R09`, `R10` / `AC08`, `AC09`, `AC12` |
| `config/emotion_map.json` 中 `directorPools` 缺失或损坏，或注入仅实现 Task 1/2 旧接口的 Stage 测试桩 | `ChoreographyDirector` 内置完整 `DEFAULT_DIRECTOR_CONFIG` 兜底；`DialogueController` 检测 `typeof stage.applyDirectorPlan === 'function'`，缺失时自动回退调用 `stage.applyEmotion()` | 舞台与全部既有离线桩测试 100% 正常工作不抛异常 | 修复配置文件刷新后立即通过 `/api/llm/config` 热恢复 | `R03`, `R05`, `R09` / `AC02`, `AC04`, `AC08` |

---

## 七、架构权衡与「已核实代码事实 / 默认设计值 / 估算值」三态区分

### 7.1 核心架构权衡表

| 决策主题 | 选定方案 | 备选方案及放弃理由 | 关联规则 / AC |
|---|---|---|---|
| **表情与肢体动作解耦协议** | **路线 C**：LLM 仅输出可选抽象语义提示 `intensity`（3 值）与 `flavor`（12 值），由前端纯 ESM `ChoreographyDirector` 结合 `emotion_map.json` 候选池、滑动防复读与锁身状态机映射为具体 `00_*` 与 `20_Expression_*` | *路线 A（让大模型直接输出 `00_Appeal_01`、`20_Expression_Puzzle_02` 与浮点权重）*：显著膨胀 `L0` Prompt Token、极易引发文件名拼写幻觉，且大模型无法感知前端当前帧动作状态与刚播过的动作历史；*路线 B（纯后端硬编码 1:1 扩展为 20 种主 `emotion`）*：破坏既有 8 情绪契约与全部 65 个历史单测，仍无法实现同风味加权随机防复读 | `R03`, `R04`, `R05`, `R06` / `AC02`, `AC03`, `AC04`, `AC05` |
| **`parse_and_validate_segments` 向后兼容策略** | 按输入键存在性保真：未传 `intensity`/`flavor` 的传统输入与 `fallback` 段保持精确 4 键 `{"ja", "zh", "emotion", "lang"}` 输出，显式传入时归一化输出 6 键，并配套 `resolve_segment_choreography()` 统一水合 6 键 | *无条件对所有输入强制填充 6 键返回*：直接击穿 `test_task1_llm.py:228-230` 与 `test_task2_bilingual_persona.py:354,374,435,443` 中的 `assertEqual(set(seg.keys()), ...)` 精确断言，违反零削弱既有测试红线（`R02`） | `R02`, `R03`, `R12` / `AC02`, `AC10` |
| **多段连续语音肢体调度节奏** | **Body-Hold & Face-First（锁身换脸）**：段 `0` 确立姿态，段 `1..K-1` 在 `"low"` 强度或同温和家族无高燃拐点时置 `bodyHeld: true` 保持全身动作不重启，仅以连续权重平滑过渡面部表情与微动作 | *每段无条件重新调用 `playMotionByName`*：即使有 S-curve 过渡，3~5 段温和对话每 3 秒重启一次全身动作仍会产生明显的「多动症抽搐感」与手部网格频繁切换 | `R07`, `R09` / `AC06`, `AC08`, `AC11` |
| **`00_Anger_02` 穿模与 `00_Skill_01` 过曝/漏光治理** | 在 `live2d-stage.js:_updateAndApplyOverlays()` 运行时动态检测 `PARAM_EYE_02`/`PARAM_MOUTH_02`/`PARAM_TEAR_*` 基线并经 `shouldMaskOverlayParam` 同时拦截离散与连续分支，每帧按 `Eye_01` 权重 `eyeW` 门控底座 `PARAM_LIGHT` 并经 `_clampParamLightSafety` 双重夹逼 `<= 30.0` | *直接修改 `classified/` 下的 `.motion3.json` 原始曲线文件*：严重违反 `project-config.md` 只读模型资产红线（`R01`）；*彻底禁用 `00_Anger_02` 与 `00_Skill_01`*：浪费极具惠惠灵魂的含泪气鼓鼓与爆炎蓄力咏唱核心资产（违反 `R05`） | `R01`, `R05`, `R08` / `AC01`, `AC04`, `AC07`, `AC12` |

### 7.2 「已核实代码事实」、「默认设计值」与「估算值」严格区分表

| 三态分类 | 项目或指标 | 精确值 / 事实描述 | 代码或文档核实依据 |
|---|---|---|---|
| **已核实代码事实** | `Megumin_School_Outfit` 动作、表情总数与闲置资产明细 | `server.py:53-95, 287-358` `build_model_metadata()` 精确导出 `19` 个 `00_*` 肢体动作与 `9` 个 `20_Expression_*` 面部叠加快照；现网 `config/emotion_map.json`（58 行）仅引用 `8` 个动作，闲置 `11` 个动作（`00_Happy_02`、`00_Appeal_01`、`00_Skill_01`、`00_Skill_02`、`00_Anger_02`、`00_Anger_03`、`00_Cry_01`、`00_Doubt_01`、`00_Puzzle_01`、`00_Serious_01`、`00_Upset_01`） | 实读 `Megumin_Live2D_Studio/server.py` L53-95、L257-358 与 `config/emotion_map.json` L1-58 并运行只读元数据核查 |
| **已核实代码事实** | `.moc3` 参数边界及 `00_Anger_02`、`00_Cry_01`、`00_Skill_01`、`Eye_01` 精确曲线值 | 只读 `.moc3` 含 `103` 个参数，其中 `PARAM_LIGHT`（`idx=13`）值域 `[0.0, 30.0]`，`PARAM_EYE_01`/`02`（`idx=64/65`）、`PARAM_MOUTH_01`/`02`（`idx=67/68`）、`PARAM_TEAR_01`（`idx=55`）值域均为 `[0.0, 1.0]`；仅 `00_Anger_02` 在 `t=0.733s` 置 `PARAM_EYE_01=0, PARAM_EYE_02=1.0, PARAM_MOUTH_01=0, PARAM_MOUTH_02=0.934`（`t=0.30s` 起 `PARAM_TEAR_01=1.0`）；`00_Cry_01` 置 `PARAM_TEAR_01=1.0, PARAM_TEAR_LEAP_01=1.0`；`00_Skill_01` 内置 `PARAM_LIGHT` 峰值 `30.0`（驻留 `15.0`）；`20_Expression_Eye_01` 快照仅含 `{"PARAM_LIGHT": 22.129}`；其余 8 个 `20_Expression_*` 快照均含 `PARAM_EYE_01: 1.0, PARAM_MOUTH_01: 1.0, PARAM_TEAR_01: 0.0` | 只读解析 `Megumin (Explosive Devotion).moc3` 参数表与全部 `28` 份 `.motion3.json` 曲线核实 |
| **已核实代码事实** | 现网测试套件规模、4 键/8 情绪精确断言与 `persona.txt` 锚点断言位置 | 现网 `Megumin_Live2D_Studio/tests/test_*.py` 共 `5` 个文件、`65` 个 `test_*` 用例（`test_task1_llm.py` `18` + `test_task2_bilingual_persona.py` `10` + `test_task2_knowledge_rag.py` `6` + `test_task2_memory_server.py` `5` + `test_task2_rag_eval_matrix.py` `26`）；其中 `test_task1_llm.py:228-230` 与 `test_task2_bilingual_persona.py:354,374,435,443` 断言 4 键精确相等，`test_task1_llm.py:751` 对 `/api/llm/config` 断言 `len(cfg["emotions"]) == 8`，`test_task2_bilingual_persona.py:263` 断言 `re.search(r"eyeGlow\s*:\s*true", persona)`，`test_task2_knowledge_rag.py:301` 断言冷却文本含 `'红眼冷却'`/`'严禁输出 "excited"'`/`'proud'`，`test_task2_rag_eval_matrix.py:613` 直接导入 `_compact_fewshot_variants` | 实读 `Megumin_Live2D_Studio/tests/test_*.py` 全部 5 个文件并经 Python `ast` 统计核实 |
| **已核实代码事实** | 现网前端模块行号、`overlaySlots` 混音器与 `window.__MEGUMIN_STUDIO__` 方法总数 | `js/live2d-stage.js`（1,952 行）L875-925 已实现 `overlaySlots` 多槽缓动混音、L1030-1071 `_applyLipSync` 在 `w > 0.002` 时置 `PARAM_MOUTH_01=1, PARAM_MOUTH_02=0`；`js/motion-choreography.js`（671 行）L114-155 已导出 4 项 `IDLE_MICRO_ACTIONS`；`js/dialogue-controller.js`（1,520 行）L1071-1362 已实现 `onAudioStart` 帧同步；`index.html`（3,091 行）L3027-3065 现网已暴露 `34` 个 `window.__MEGUMIN_STUDIO__` 方法（`23` 个 Task 1+2 核心契约钩子 + `2` 个音频恢复/驱动钩子 + `9` 个动作物理实验室钩子） | 实读 `js/live2d-stage.js`、`js/motion-choreography.js`、`js/dialogue-controller.js` 与 `index.html` 核实 |
| **默认设计值** | 语义字段枚举、缺省归一与导演引擎核心控制参数 | `intensity` 枚举 `"low" | "mid" | "high"`（无活跃风味 `neutral` 缺省 `"low"`，其余缺省 `"mid"`）；`flavor` 12 值枚举（缺省 `"default"`）；连续表情权重区间：`"low"` `0.60..0.85`、`"mid"` `0.85..1.00`、`"high"` `1.00`；红瞳权重区间：`excited` `mid/high` `0.92..1.00`、`angry+fierce` `0.88..1.00`、低强度共鸣（`excited+low` / `proud+chant`）`0.45..0.60`；单轮红眼上限 `maxRedEyePerTurn = 2`；非待机动作滑动防复读窗口 `antiRepeatWindow = 3`；`PARAM_LIGHT` 安全夹逼上限 `30.0` | 对齐 [spec.md](spec.md) `R03`–`R11` 与用户确认的四项核心架构决策 |
| **估算值** | `persona.txt` 增量 Token 开销与前端 `ChoreographyDirector` 单轮计算耗时 | `prompts/persona.txt` 增补 `intensity`/`flavor` 简明说明与示例字段后，`L0` 静态前缀预计较现网增加约 `180 ~ 280` tokens（在 `trailing_system` Prefix Cache 命中下首包增量延迟几乎无感）；单轮回复 JSON 输出每段增加 2 个短枚举字段预计增加约 `8 ~ 14` output tokens/段；`ChoreographyDirector.planTurn()` 纯内存计算 `1~6` 段计划耗时估算 `< 0.2ms` | 按 `estimate_tokens()`（`math.ceil(CJK*0.75 + other*0.32)`）与 JS 纯内存数组抽签复杂度估算，待 `T3-05` 离线基准与 `T3-06` 在线验收实测确认 |
| **估算值** | 宿主机在线 `deepseek-chat` 试金石首次 JSON 合法率与风味选用分布 | 预计 `AC11` 5 组在线试金石首次 JSON 合法率达 `100%`（`retried == False, fallback == False`），多段温和陪伴轮 `bodyHeld` 锁身命中率预计 `>= 60%`，日常闲聊误触发红眼率 `0%` | 待实施后按 [runbook.md](runbook.md) 在 `T3-06`（`AC11`、`AC12`）宿主机真实环境实测回填 |
