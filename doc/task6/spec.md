# Task 6：KonoFan 惠惠 8 套缺腿模型原位 `.moc3` 双贴图补腿、异源 c001 清理与 Task 7 变装规格归档 规格

## 目标

用户在本地 `classified/Megumin/` 中查看惠惠 Live2D 模型时，当前有 `8` 套 KonoFan 同源模型的 `PartFoot` 网格只画到世界坐标 `y ≈ -762`（新年和服袴摆止于 `y = -1450.6`），站立时没有小腿和脚。另有一套画风与参数体系都不同的 c001 模型混在模型目录里。完成 Task 6 后，用户应能看到以下可观察的结果：

1. **8 套模型补全腿脚**：沿用已验收的校服版 `Megumin_School_Outfit` 双贴图补腿方案（原位、零偏移修补 `.moc3`，新增一张 `textures/texture_01.png`），把 `01_Standard_Variants/` 四形态、`02_Casual_Seasonal/` 的冬装、泳装、浴巾，以及 `03_Event_Limited/` 的新年和服补成完整全身。默认姿态下脚底统一落在 `minY ∈ [-1813, -1783]`，与校服版的 `-1797.6` 对齐。各套的服装设计按用户确认的方案执行：常服选项 A、冬装 `W2`、泳装/浴巾赤脚、和服白足袋配草履。
2. **模型库收敛为 14 套同源模型**：先备份，再删除异源模型 `04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001`。之后 `classified/Megumin/` 只剩 `14` 个 KonoFan 同源模型。校服基准与 `5` 套原生全身款保持字节级不变。
3. **全动作无破面，并交付可审阅的图集**：`14` 套模型的全部 `00_*` 动作与 `20_Expression_*` 表情经 Cubism Core 多帧解算，`0` NaN、`0` 撕裂、遮挡层级正确。另外交付三组图（补腿前后对比、14 套统一接地总览、8×5 代表动作抽检）和独立端口的只读检视台实拍，交给用户审阅首版腿部效果（Hold-Point）。
4. **Task 7 变装规格完整归档**：把用户已确认的 Task 7 全部规格（11 套主服装衣橱、3 槽配饰状态机、物理 Profile、镜头切换、换装特效、AI 感知与自主换装等）写入方案与交接文档，作为下一任务的唯一输入。
5. **现网零回归**：全程不中断生产 `:8790` 网关与 `:18761` MLX `8bit` Worker，双 Python 全量单测与 `8/8` 裸 `jsc -m` 全绿，正式 `data/memory.sqlite3` 零污染。

## 范围

### 包含项与交付物

- **规划期（本轮，`T6-00` / `AC00`）**：`doc/task6/{spec,design,tasks,checklist,runbook}.md` 五份文档、规划定稿交接 `doc/handoffs/2026-12-12-task6-plan-finalized.md`、`README.md` 当前任务入口、`doc/handoffs/README.md` 追加一行，以及 `doc/project-config.md` 的事实校正（`.git` 已存在；`classified/` 的 Task 6 授权范围；Task 7 路线摘要）。规划期 `Megumin_Live2D_Studio/` 与 `classified/` 零改动。
- **实施期（`T6-01..T6-07`，本轮 `计划，未执行`）**：
  - 基线备份（`T6-01`）：`Megumin_Live2D_Studio/data/backups/task6_baseline/`，共 `38` 份只读 `.bak`（`0o444`）加 `manifest.sha256.json`：
    - `8` 套目标模型的 `.moc3` 与 `.model3.json`，共 `16` 份；
    - c001 目录全部 `19` 个文件；
    - 需要对齐的 `3` 份测试文件。
  - `8` 套目标模型就地更新：`.moc3` 原位修补、`.model3.json` 注册 `textures/texture_01.png`、新增 `textures/texture_01.png`。
  - 删除 `classified/Megumin/04_Other_Source_FullBody/`，包括 c001 的 `19` 个文件和空父目录。
  - 新增工具与测试：
    - 仓库根目录 `tools/task6/`，放在 Studio 外，以避开 Studio 的 AST 标准库扫描。内容包括修补、色差标定、Cubism 校验、离线渲染、贴图后处理和只读预览服务，预览台页面放在 `tools/task6/preview/`，具体文件名以 [design.md](design.md) 为准。
    - 新测试 `Megumin_Live2D_Studio/tests/test_task6_leg_graft.py`，只用标准库，通过 `importlib.util.spec_from_file_location` 加载工具。
  - 审阅交付包：`Megumin_Live2D_Studio/data/task6_review/`。
  - `3` 份旧测试只针对 `.git` 存在性断言做最小、非削弱的对齐（`T6-07`）：
    - `tests/test_task3_choreography_director.py` 的 `test_01`（L215）；
    - `tests/test_task4_exhausted_and_audio_dynamics.py` 的 `test_01`（L217）；
    - `tests/test_task5_streaming_and_zero_desync.py` 的 `test_ac01`（L292），并同步该文件的 `UNTOUCHED_6_TEST_SHA256`（`test_task3` 哈希）与 `ALIGNED_LEGACY_METHODS`（为 `test_task4` 加入 `test_01_stdlib_only_ast_workspace_boundaries_and_39_readonly_anchors`）。
  - 收尾：实施完成后追加 `doc/handoffs/2026-12-*-task6-implemented.md`，并更新 `README.md`。

### 排除项与限制

- 本轮不执行任何 `T6-01..T6-07` 业务操作，不创建 `data/backups/task6_baseline/`，不读取 `Megumin_Live2D_Studio/.env`。
- 全周期严禁修改以下路径：
  - 根目录 `*.zip`（含 `Megumin_Live2d.zip`、`c001_f_costume_kouma_minimal.zip`）、`models/`、`viewer/`（含锚点 `viewer/serve.py`）、`Megumin_Live_Playground/`、`Megumin_Dataset_Verified/`、`Megumin_Voice*`；
  - `classified/Konosuba_FD_*`；
  - `classified/Megumin/02_Casual_Seasonal/Megumin_School_Outfit/`，以及 `5` 套原生全身款；
  - `doc/megumin_persona/`、`doc/task1~5/`、历史 `doc/handoffs/2026-12-*.md`。
- 未经用户授权严禁 `git commit` / `git push` / 改写历史。
- 不修改 Studio 的业务源码（`server.py`、`llm_client.py`、`memory_store.py`、`rag_retriever.py`、`index.html`、`style.css`、`js/*.js`、`config/`、`prompts/`）。Task 7 的变装系统本轮只归档规格，不实现。
- 不新增 `pip` 包。`Megumin_Live2D_Studio/**/*.py` 受 `test_task3` / `test_task4` 的 `test_01` 与 `test_task5` 的 `test_ac01` 的 AST 标准库白名单约束，必须只用标准库。根目录 `tools/task6/` 的脚本以标准库为准（PNG 读写用 `zlib` + `struct`），numpy 只作可选加速，不能成为必需依赖，宿主机 `python3` `3.14` 无 numpy 时也须能完整运行。`js/` 目录保持恰好 `8` 个 `.js`，预览台脚本不得放进 `js/`。仓库根目录不得出现 `data/`。

### 需求依据

- 用户确认的 Task 6 决策（coordinator 简报 board `#1`）：
  - 原位双贴图补腿；
  - 常服选项 A（右腿白绷带、左腿深灰紫过膝袜、暖橙棕配明黄翻口的红魔长靴）；
  - 冬装 `W2`（参考图 `/Users/aqua_night/.gemini/antigravity/brain/da7968fd-30e8-461d-a77f-95b98c75d3f8/winter_outfit_boot_options_1797089886604.jpg` 中的 `W2` 列）；
  - 泳装与浴巾赤脚、和服白足袋配草履；
  - 删除 c001；
  - 交付多姿态图集与检视台 Hold-Point；
  - Task 7 全部规格归档。
- coordinator 裁定 board `#8`：认可 `.git` 已存在的事实与 `134/137` 基线；实施期最小对齐 `3` 处 `.git` 断言；`doc/project-config.md` 未被哈希锁定，可以更新。
- forensics 只读取证 board `#11`：参考补丁逆向、8 套模型的网格、偏移与遮挡、接缝色、`46` 锚点核查。关键事实见下文「假设」中的「已核实事实」。
- 项目底座与历史基线：[project-config.md](../project-config.md)、[README.md](../../README.md)、[doc/task5/spec.md](../task5/spec.md)、[2026-12-12-task5-implemented.md](../handoffs/2026-12-12-task5-implemented.md)、[test_task5_streaming_and_zero_desync.py](../../Megumin_Live2D_Studio/tests/test_task5_streaming_and_zero_desync.py)。

## 规则

- R01 [用户确认·规划与实施边界]：本轮只交付 Task 6 五文件方案与交接索引。`T6-00` / `AC00` 通过；`T6-01..T6-07` 与 `AC01..AC12` 保持 `计划，未执行`。实施期允许就地更新 `classified/Megumin/` 下 `8` 套目标模型，并清理 `04_Other_Source_FullBody`。严禁触碰以下路径：根目录 `*.zip`、`models/`、`Megumin_Live_Playground/`、`Megumin_Dataset_Verified/`、`Megumin_Voice*`、`classified/Konosuba_FD_*`、`Megumin_Live2D_Studio/.env`、`doc/megumin_persona/`、`doc/task1~5/` 和历史 `doc/handoffs/2026-12-*.md`。未经授权严禁 `git commit` / `git push` / 改写历史。脚本须兼容 `.venv_qwen`（`3.12`）与宿主机 `python3`（`3.14`），零新增 `pip` 包：`Megumin_Live2D_Studio/**/*.py` 只用标准库，根目录 `tools/task6/` 以标准库为准、numpy 仅作可选加速，`js/` 保持恰好 `8` 个模块。
- R02 [用户确认·实施前基线备份与回滚保护]：`T6-01` 修改或删除 `classified/Megumin/` 的任何文件之前，先把以下文件完整备份到 `Megumin_Live2D_Studio/data/backups/task6_baseline/`：`8` 套待修补模型的原始 `.moc3` 与 `.model3.json`，以及将被剔除的 `04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001/` 全部 `19` 个文件。备份含只读 `.bak`（`0o444`）与 `manifest.sha256.json`，受 `server.py` `404` 保护。forensics 已核实：`46` 处测试锚点在 `classified/` 下只锁定 School_Outfit 的 `4` 个文件，`8` 套目标模型与 c001 都不在锚点内，因此不需要做模型路径锚点的对齐。唯一需要对齐的是用户 `git init`（`eea6243`）后既有的 `3` 处 `.git` 不存在断言：`test_task3:215`、`test_task4:217`、`test_task5:292`。这 `3` 份测试文件纳入同一备份，只做最小、非削弱对齐（断言条数与用例数不减；同步 `test_task5` 的 `UNTOUCHED_6_TEST_SHA256` 与 `ALIGNED_LEGACY_METHODS`）。其余 `7` 份测试文件 SHA-256 零改动。
- R03 [用户确认·异源c001模型清理]：完成 `R02` 备份后，删除画风与参数体系不一致的第 `15` 个模型 `classified/Megumin/04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001`，连同空父目录一起删除。删除后活跃的 `classified/Megumin/` 精确收敛为 `14` 个 KonoFan 同源模型。现役基准 `Megumin_School_Outfit` 和 `5` 套原生全身款（`Megumin_Pajamas`、`Megumin_Cafe_Worker`、`Megumin_Evening_Dress_Star_Show`、`Megumin_Legendary_Adventurer`、`Megumin_Maid_Matching_Pose`）的所有文件保持 SHA-256 零改动。
- R04 [实盘取证·原位moc3双贴图嫁接规范]：`8` 套目标模型统一采用 Cubism `.moc3` v2 原位、零偏移修补。文件字节长度、Header、Section 偏移表（SOT，`102` 项）、CountInfo（`23` 个 `uint32`），以及 Part / Deformer / ArtMesh / Parameter / 顶点 / 索引数组的总容量全部 100% 不变。只允许修改 `PartFoot` 目标 `ArtMesh` 的以下字段：`textureNo`（`0 -> 1`）、局部变形器空间顶点 `(x, y)`（和服 `ArtMesh210` 的 `9` 个 keyform 全部改写）、纹理 `(u, v)`、同容量的三角形 `indices`（多余容量用退化三角形补满，多余顶点停放到被遮挡的位置），以及 [design.md](design.md) 逐项列出的必要遮挡 `drawOrder`。`.model3.json` 只在 `FileReferences.Textures` 中追加 `"textures/texture_01.png"`。修补后须通过 `Live2DCubismCore` `Moc.fromArrayBuffer` 与 `Model.fromMoc` 校验。
- R05 [用户确认·标准常服四形态选项A同源补腿]：`01_Standard_Variants/` 四形态（`Megumin_Standard`、`Megumin_No_Hat_or_Cape`、`Megumin_Standard_Eyepatch`、`Megumin_Standard_BeastEars_Variant`）共用同款 `2048×2048` `textures/texture_01.png`，内容如下：
  - 角色右腿（画面 −X，`ArtMesh27`）缠白色多层绷带，与 `#F7F4F6` 衔接；
  - 角色左腿（画面 +X，`ArtMesh63`）穿深灰紫过膝袜，与 `#5D4D5C` 衔接，绝对领域肤色与 `texture_00.png` 的 `#DA9B92` 系无缝衔接；
  - 脚穿原著常服配色的红魔冒险者长筒皮靴：暖橙棕靴筒配明黄翻口包边；
  - 默认姿态下脚底接地 `minY ∈ [-1813, -1783]`，对齐校服的 `-1797.6 ± 15px`。
- R06 [用户确认·冬装W2白毛绒雪地靴补腿]：`02_Casual_Seasonal/Megumin_Winter_Outfit`（`ArtMesh27` 与 `ArtMesh57`）严格按用户选定的 `W2` 方案（参考图 `/Users/aqua_night/.gemini/antigravity/brain/da7968fd-30e8-461d-a77f-95b98c75d3f8/winter_outfit_boot_options_1797089886604.jpg` 中的 `W2` 列）补腿：
  - 从 `texture_00.png` 的黑色紧身短裤（`#25232F`）向下衔接素足裸腿（肤色 `#FCEEE2` 系），延伸到小腿中段；
  - 配深巧克力棕（`#5A332B` 系）冬日皮靴、蓬松米白羊羔毛翻口和外侧金色小皮扣；
  - 默认姿态下脚底 `minY ∈ [-1813, -1783]`，白斗篷等上层网格（`ArtMesh143`、`ArtMesh88`、手臂 `ArtMesh18/25`）的遮挡层级正确。
- R07 [用户确认·泳装与浴巾赤脚补腿]：`02_Casual_Seasonal/Megumin_Swimsuit`（`ArtMesh27` 与 `ArtMesh33`）和 `02_Casual_Seasonal/Megumin_Bath`（`ArtMesh27` 与 `ArtMesh63`）补全完整的赛璐璐素足裸腿和自然站立的赤脚。膝、踝、脚趾有立体阴影，描边粗细与原画一致，肤色与 `#FDEEE2` 系衔接。大腿接缝零断层。默认姿态下脚底 `minY ∈ [-1813, -1783]`。
- R08 [用户确认·新年和服白足袋+草履木屐补脚]：forensics 已核实，`03_Event_Limited/Megumin_New_Year_Kimono` 的 `PartFoot` 网格 `ArtMesh208/209/210` 本身就是藏青行灯袴的三片，模型里没有任何足袋或草履几何。因此 `texture_01.png` 采用复合贴图：
  - 上段保留原有深蓝行灯袴纹样、褶皱与白色樱花纹（`#2E3060` / `#3F4680` / `#24283F` / `#1A1B2E`）；
  - 在袴摆（`y ≈ -1451`）以下补齐白色分趾足袋和红/绯鼻绪草履木屐；
  - 在 `20/20/19` 顶点、`66` 索引的原容量内延伸网格。
  
  默认姿态下脚底延伸对齐到 `minY ∈ [-1813, -1783]`，袴摆自然覆盖足袋上沿。
- R09 [工程质量·2048贴图规格与接缝色差门禁]：`8` 套模型的 `textures/texture_01.png` 须满足：
  - 均为 `2048×2048` 8-bit RGBA PNG（IHDR `bit depth = 8`、`color type = 6`）；
  - 空白区（全部补丁网格 UV 三角形覆盖区与出血带以外）Alpha 严格为 `0`；
  - 大腿或袴摆衔接采样带与 `texture_00.png` 对应部位的均值色差 `ΔRGB_mean <= 6.0`（`0..255`）。
- R10 [工程质量·全动作变形与遮挡无破面]：全部 `14` 套 KonoFan 模型，在各自全量 `00_*.motion3.json` 与 `20_Expression_*.motion3.json` 的多帧采样下，Cubism Core 顶点解算出现 `0` 个 NaN / Infinity，`PartFoot` 无异常翻转或撕裂，衣摆、披风、斗篷、手臂的遮挡 `renderOrder` 正确。和服 warp 外推（局部 `ly ≈ -0.09..-0.10`）的动作稳定性必须在此项实测。
- R11 [用户确认·多姿态全身对比图集与独立检视台Hold-Point]：构建独立的只读预览工具和确定性离线渲染脚本，不抢占 `:8790` / `:18761`。产出三组图：`8` 套补腿前后对比图、`14` 套统一接地全身总览图、`8×5` 代表动作抽检图。再通过宿主机独立端口的 Chrome `1440×900` 零报错加载实拍。这些合起来作为交给用户审阅首版腿部效果的验收交付包；在用户审阅反馈记录之前，Task 6 不宣告完成。
- R12 [用户确认·Task 7变装系统规格完整归档]：在 `doc/task6/design.md`、`doc/project-config.md`（已核实未被哈希锁定，可以更新）和交接文档中，完整锁定用户已确认的 Task 7 全部规格：
  - `11` 套主服装衣橱；
  - 常服默认从「无帽 + 无披风 + 无眼罩」起步的 `3` 槽状态机，魔导帽⊥兽耳，禁止二者直接跳变；
  - 专属二阶物理链 Profile；
  - 开放 `00_Excite_02` 与 `102_めぐみん`；
  - 全身/半身镜头切换按钮；
  - 换装时打断当前语音；
  - 提供多组不同风格的换装特效供挑选；
  - AI 实时感知服装与配饰状态，被要求换装时 `90%~100%` 傲娇害羞地照换，并能根据情境自主换装。
- R13 [现网服务与既有单测零回归]：全程不中断 `:8790` 生产网关与 `:18761` MLX `8bit` Worker（实施前后 PID 一致）。双 Python（`.venv_qwen` `3.12` 与 `python3` `3.14`）运行 `Megumin_Live2D_Studio/tests` 全量单测须 `>= 137` 个全绿，`8/8` 裸 `jsc -m` 全绿。规划前的真实基线如实记录为 `134/137`：唯一的 `3` 个失败就是 `R02` 所列的 `.git` 断言，按 `R02` 对齐后恢复到 `137/137`，再加上 Task 6 新增用例。正式 `data/memory.sqlite3` 零污染。
- R14 [方案门禁与交接文档规范]：`doc/task6/{spec,design,tasks,checklist,runbook}.md` 须通过 `T6-00` / `AC00` 确定性门禁。规划定稿与实施完成时，分别按规范更新 `README.md` 入口，并追加式新增 `doc/handoffs/2026-12-*.md`，绝不覆盖历史交接。`doc/handoffs/README.md` 的 `14` 条历史行逐行保留，只追加。

## AC测试

| AC | Rule | Input | Expected result |
|---|---|---|---|
| AC00 | 计划文件规范 | 只读运行 `tasks.md` 的 `T6-00` 与 `checklist.md` 的 `AC00` 门禁脚本，扫描对象：`doc/task6/` 五份文档、规划交接、`README.md`、`doc/project-config.md`、`doc/handoffs/README.md`、`46` 处 Task 5 只读锚点，以及 `classified/Megumin/` 15 个模型目录的规划期哈希快照 | `spec.md` 恰含按序 `目标`、`范围`、`规则`、`AC测试`、`假设` 五个 H2。`R01..R14` 均带 `[依据]`，且每条至少被 `AC01..AC12` 中的一项覆盖。`checklist.md` 与本表 `AC00..AC12` 1:1 同序且 `Rule` 列一致。`tasks.md` 中 `T6-00` 为 `[x]`、`T6-01..T6-07` 为 `[ ]` `计划，未执行`，并覆盖全部 R/AC。`design.md` 引用全部 R/AC/T，并区分 `已核实事实`、`默认设计值`、`估算值`。代码块与链接卫生：全部 `bash` 块首行为 `cd /Users/aqua_night/codex_project/Megumin_Live2D`，通过 `zsh -o BANG_HIST -o NOMATCH -n`，回环 `curl` 带 `--noproxy 127.0.0.1`；`python` 块在双 Python 下 `compile` 通过（`SyntaxWarning` 视为错误）；`js` 块通过 `jsc` 语法检查，`json` 块可 `json.loads`，`mermaid` 块合规；相对链接全部有效，零占位符，零密钥。只读与生命周期检查：`46` 处锚点零改动；`doc/handoffs/README.md` `14` 条历史行逐行一致；规划期 `Megumin_Live2D_Studio/` 与 `classified/` 零改动，`data/backups/task6_baseline/` 尚不存在；Task 6 未产生任何 `git commit` / `git push`；业务项零提前勾选。门禁退出码 `0`。 |
| AC01 | R01, R02 | 实施期 `T6-01` 备份完成后、首次改动之前：读取 `task6_baseline/manifest.sha256.json`，逐项比对 `.bak` 与原文件。进程内假套接字请求 `GET /data/backups/task6_baseline/manifest.sha256.json` 及其编码变体。全程比对 R01 禁区路径的 SHA-256 / 文件清单。双 Python 对 `Megumin_Live2D_Studio/**/*.py` 做 `py_compile` 与标准库 AST 扫描。`T6-07` 后对 `3` 份对齐测试与 `task6_baseline` 做 AST 方法级 diff | 清单恰好 `38` 项（`16` 份模型文件 + c001 `19` 个文件 + `3` 份测试），每份 `.bak` 为 `0o444`、字节数与 SHA-256 与原件一致，清单不含 `.env`。备份 URL 及其变体全部返回 HTTP `404`。R01 禁区（根 `*.zip`、`models/`、`viewer/`、`Megumin_Live_Playground/`、`Megumin_Dataset_Verified/`、`Megumin_Voice*`、`classified/Konosuba_FD_*`、`doc/megumin_persona/`、`doc/task1~5/`、历史交接、`46` 处锚点）零改动，`.env` 未读取。Studio 内全部 `.py` 零第三方导入；`tools/task6/*.py` 在无 numpy 的宿主机 `python3` `3.14` 下也能编译和运行；`js/` 恰好 `8` 个；根目录无 `data/`。`3` 份对齐测试的 diff 只落在 `.git` 断言所在方法（`test_task3` 的 `test_01`、`test_task4` 的 `test_01`、`test_task5` 的 `test_ac01`）和 `test_task5` 模块级的 `UNTOUCHED_6_TEST_SHA256` / `ALIGNED_LEGACY_METHODS`，断言数与用例数不减。其余 `7` 份测试文件 SHA-256 零改动。 |
| AC02 | R03 | `T6-01` 删除完成后：遍历 `classified/Megumin/*/*/*.model3.json`；比对 School_Outfit 与 `5` 套原生全身款全部文件的 SHA-256 与 `T6-01` 快照；从 `task6_baseline` 校验 c001 的 `19` 份备份 | `classified/Megumin/04_Other_Source_FullBody/` 不存在。恰好 `14` 个 `.model3.json`（`01_Standard_Variants` `4` 个、`02_Casual_Seasonal` `5` 个、`03_Event_Limited` `5` 个），全部为 KonoFan 同源模型。School_Outfit（含 `4` 处锚点）与 `5` 套原生全身款全部文件 SHA-256 零改动。c001 的 `19` 份备份 SHA-256 与清单一致，可原样恢复。 |
| AC03 | R04, R09 | 对 `8` 套已修补的 `.moc3` 与 `task6_baseline` 备份做逐字节 diff 并解析结构；用裸 `jsc` 加载 `vendor/live2dcubismcore.min.js` 执行 `Moc.fromArrayBuffer` / `Model.fromMoc`；解析 `.model3.json`；用纯标准库 PNG 解码器读取 `8` 份 `texture_01.png`，并按世界 y 衔接带对 `texture_00` / `texture_01` 采样 | 每套 `.moc3` 字节长度与备份相同，Header、SOT（`102` 项）、CountInfo（`23` 项）逐字节一致。差异字节全部落在目标 `PartFoot` ArtMesh 的 `textureNos` / `drawOrders` / `xys` / `uvs` / `positionIndices` 区段内，以及 [design.md](design.md) 列出的遮挡 `drawOrder` 条目内，越界差异 `0` 字节。目标网格 `textureNo == 1`，Core 加载成功且 drawable、顶点、索引计数与备份一致。`.model3.json` 的 `FileReferences.Textures == ["textures/texture_00.png", "textures/texture_01.png"]`，其余键值不变。每份 `texture_01.png` 为 `2048×2048`、`bit depth 8`、`color type 6`，空白区 Alpha `== 0` 的像素占比为 `100%`。各模型衔接带 `ΔRGB_mean <= 6.0`。 |
| AC04 | R05 | 对四套常服：比对 `4` 份 `texture_01.png` 与修补后局部顶点；用 `cubism_headless` 默认姿态解算 `ArtMesh27` / `ArtMesh63` 世界坐标；按 [design.md](design.md) 锁定的调色板对绷带、过膝袜、绝对领域、靴筒、翻口区域采样；结合 `AC09` 对比图人工复核 | `4` 份 `texture_01.png` 的 SHA-256 相同，四套补丁顶点、UV 与索引逐值相同。两腿默认姿态 `minY ∈ [-1813, -1783]`。画面 −X 腿为白色多层绷带（衔接 `#F7F4F6`），画面 +X 腿为深灰紫过膝袜（衔接 `#5D4D5C`），绝对领域肤色无缝。长靴为暖橙棕靴筒配明黄翻口包边，与调色板的采样色差在 [design.md](design.md) 阈值内。人工复核结论记录在 `checklist.md`。 |
| AC05 | R06 | 对冬装：默认姿态解算 `ArtMesh27` / `ArtMesh57` 与上层网格；对照 `W2` 参考图做调色板采样；逐帧检查 `ArtMesh143` / `ArtMesh88` / 手臂 `ArtMesh18/25` 相对补丁网格的 `renderOrder` | 默认姿态 `minY ∈ [-1813, -1783]`。自上而下依次为：黑短裤（`#25232F` 衔接）、素足裸腿至小腿中段（`#FCEEE2` 系）、深巧克力棕（`#5A332B` 系）皮靴配米白羊羔毛翻口，外侧有金色小皮扣，与 `W2` 一致。白斗篷与手臂网格始终绘制在腿之上，遮挡层级与原模型一致。 |
| AC06 | R07 | 对泳装（`ArtMesh27` / `ArtMesh33`）与浴巾（`ArtMesh27` / `ArtMesh63`，浴巾下摆为 `ArtMesh82`）：默认姿态解算并离线渲染大腿衔接带；对照调色板采样 | 两套模型四条腿默认姿态 `minY ∈ [-1813, -1783]`。素足裸腿与赤脚肤色衔接 `#FDEEE2` 系，衔接带内透明缝隙像素行为 `0`（零断层）。膝、踝、脚趾有阴影，描边粗细与原画一致。人工复核结论记录在 `checklist.md`。 |
| AC07 | R08 | 对和服：比对 `ArtMesh208/209/210` 修补前后容量（`20/20/19` 顶点、`66` 索引）与 `ArtMesh210` 全部 `9` 个 keyform 的 `xys`；对 `texture_01.png` 袴区与 `texture_00.png` 原袴 UV 区（`208 [7,995,205,1919]`、`209 [343,602,556,1550]`、`210 [564,620,755,1542]`）做采样比对；默认姿态解算并渲染 | 三片容量不变，`ArtMesh210` 的 `9` 个 keyform 全部改写且仍能被 Core 加载。袴区保留原纹样、褶皱与樱花纹（与 `texture_00` 原袴区 `ΔRGB_mean <= 6.0`）。袴摆（`y ≈ -1451`）以下为白色分趾足袋与红/绯鼻绪草履。默认姿态 `minY ∈ [-1813, -1783]`。袴摆覆盖足袋上沿，`y > -1451` 区间内无足袋像素露出在袴外。 |
| AC08 | R10 | 用 `cubism_headless`（裸 `jsc` + Cubism Core）对 `14` 套模型逐一播放全部 `00_*.motion3.json` 与 `20_Expression_*.motion3.json`，按 `>= 10 fps` 等间隔采样（含首末帧），导出顶点、`renderOrder` 与 opacity 数据 | 全部帧顶点 `0` 个 NaN / Infinity。`PartFoot` 三角形有向面积符号与默认姿态一致（`0` 翻转），边长拉伸不超过 [design.md](design.md) 阈值（`0` 撕裂）。[design.md](design.md) 遮挡表中的衣摆、披风、斗篷、手臂与 `PartFoot` 的相对 `renderOrder` 在全部帧上保持一致。和服 warp 外推的脚底 `minY` 在全部动作帧上保持在 [design.md](design.md) 允许的带内。`6` 套未修补模型同样通过（回归）。 |
| AC09 | R11 | 运行确定性离线渲染脚本两次，生成 `data/task6_review/` 下的 `before_after_8.png`、`overview_14.png`、`motion_8x5.png` 与 `report.json`；运行前后记录 `:8790` / `:18761` 的 PID | 三张图与 `report.json` 均已生成，两次运行 SHA-256 完全一致（确定性）。`before_after_8.png` 含 `8` 组补腿前后对照。`8` 套补腿模型与 `Megumin_School_Outfit` 的原始默认姿态 `min_y_default ∈ [-1813, -1783]`，`5` 套受 `R03` SHA-256 锁定的原生全身款在 `report.json` 中如实记录原始 `min_y_default`（不对其原始模型坐标做 `[-1813, -1783]` 断言）；`overview_14.png` 渲染排版时对 `14` 套模型统一按 `dy = -1798 - min_y_default` 做画布纵向平移以视觉对齐同一 `y = -1798` 接地线。`motion_8x5.png` 含 `8` 套模型 × `5` 个代表动作（动作清单见 [design.md](design.md)）。渲染全程未占用 `:8790` / `:18761`，两者 PID 不变。 |
| AC10 | R11 | 宿主机在独立端口启动只读预览服务（端口见 [design.md](design.md)，非 `:8790` / `:18761`）；用 Chrome `1440×900` 依次加载 `14` 套模型并截图 `chrome_1440x900.png`；请求 `/.env`、`/data/*` 及路径穿越变体；把审阅交付包交给用户 | `14` 套模型全部加载并渲染。控制台错误、网络失败、非预期 `4xx/5xx` 均为 `0`。敏感路径与路径穿越全部返回 `404`，预览服务对仓库零写入。截图归档到 `data/task6_review/`。用户审阅首版腿部效果的反馈（通过或返工点）原文记录在 `checklist.md`，记录之前本项不勾选。 |
| AC11 | R01, R13 | 实施前后：只读请求 `curl --noproxy 127.0.0.1` `:8790/api/status` 并记录两端口 PID；记录正式 `data/memory.sqlite3` 的 `integrity_check` 与逐表逻辑哈希；用 `.venv_qwen` 与 `python3` 分别运行 `unittest discover -s Megumin_Live2D_Studio/tests -p "test_*.py" -v`；跑 `8/8` 裸 `jsc -m`；检查 `git log` 与 R01 禁区 | `:8790` 与 `:18761` PID 前后不变，服务在线。双运行时全量通过，用例数 `>= 137`（`137` 个既有用例加 Task 6 新增用例），`0` 失败、`0` 跳过，退出码 `0`。`8/8` 模块 `jsc -m` 退出码 `0`。正式库 `integrity_check == ok` 且逻辑哈希不变。Task 6 期间无新增 commit / push。R01 禁区零改动。 |
| AC12 | R12, R14 | 扫描 `doc/task6/design.md`、`doc/project-config.md` 与规划交接（及实施交接）中的 Task 7 规格条目；校验 `README.md` 入口、`doc/handoffs/README.md` 与历史交接文件；收尾时复跑 `T6-00` / `AC00` 门禁 | 三处都完整包含 Task 7 全部 `8` 类规格：`11` 套主服装衣橱；常服「无帽 + 无披风 + 无眼罩」起步的 `3` 槽状态机，且魔导帽⊥兽耳、禁止直接跳变；专属二阶物理链 Profile；开放 `00_Excite_02` 与 `102_めぐみん`；全身/半身镜头切换按钮；换装打断当前语音；多组风格换装特效可选；AI 实时感知服装与配饰状态，`90%~100%` 傲娇害羞照换，情境自主换装。`README.md` 指向 Task 6 五文件与最新交接。`doc/handoffs/README.md` 原有 `14` 行逐行一致，只追加新行。历史 `doc/handoffs/2026-12-*.md` 零改动，新交接为新增文件。门禁复跑退出码 `0`。 |

## 假设

| 类别 | 内容 | 依据或验证方法 | 影响 |
|---|---|---|---|
| 已核实事实 | 参考补丁：School_Outfit 当前 `.moc3` 与 `Megumin_Live2d.zip` 原件同为 `586112 B`（moc v2，SOT `102` 项，CountInfo `23` 项）。全部改动只有 `2164 B`，落在 `5` 个 section：SOT#41 `textureNos`、#69 `drawOrders`（`ArtMesh262` `370 -> 250`）、#71 `xys`、#78 `uvs`、#79 `positionIndices`。腿网格 `ArtMesh27/63` 为 `55` 顶点 / `243` 索引，活跃 `29` 顶点、`34` 个实三角形，其余容量为退化三角形与停放顶点。局部 y `49.5 -> -1966.7`，对应世界 y `62.4 -> -1797.6`。`.model3.json` 只多一行 `"textures/texture_01.png"` | forensics board `#11` §A（自写解析器 + 裸 `jsc` Cubism Core `5.1.0`） | 作为 `R04` 的修补模板与 `AC03` 的越界 diff 判据 |
| 已核实事实 | 8 套目标模型（文件名 / 字节 / PartFoot 网格 / 顶点/索引）：<br>· `Megumin (Standard).moc3` `571392`、`Megumin_No_Hat_or_Cape/Megumin (Unknown).moc3` `495680`、`Megumin_Standard_Eyepatch/Megumin (Unknown).moc3` `577408`、`Megumin_Standard_BeastEars_Variant/Megumin (Unknown).moc3` `581696`：均为 `ArtMesh27/63`，`55/243`<br>· `Megumin (Winter Layers).moc3` `719680`：`ArtMesh27/57`，`47/198`<br>· `Megumin (Beachgoer).moc3` `496320`：`ArtMesh27/33`，`55/237`<br>· `Megumin (Squeaky Clean).moc3` `451584`：`ArtMesh27/63`，`48/204`<br>· `New Year's card game] Megumi.moc3` `801216`：`ArtMesh208/209/210`，`20/20/19` 顶点、各 `66` 索引，`210` 有 `9` 个 keyform<br>全部能被 Core 加载，当前 `textureNo` 都为 `0`，只注册了 `texture_00`。画布 `3000×4500`、PPU `1`、y 向上。除和服外，父变形器均为 `B_CORE_03/04` rotation，默认姿态拟合为 `Y = 0.92y + 11.70`，因此 `Y ∈ [-1813, -1783]` 对应局部 `y ∈ [-1983.4, -1950.8]` | forensics board `#11` §B/§C；字节数另经本作者 `os.path.getsize` 复核 | 决定各模型可用容量与目标局部坐标；逐模型偏移表由 [design.md](design.md) 收录 |
| 已核实事实 | 接缝参考色（`texture_00`，sRGB）：<br>· 常服：绷带 `#F7F4F6`、过膝袜 `#5D4D5C`、大腿肤 `#DA9B92`<br>· 冬装：短裤 `#25232F`、肤 `#FCEEE2`<br>· 泳装：肤 `#FDEEE2`<br>· 浴巾：肤 `#FDEEE2`，顶部带 `#EAAF9D`<br>· 和服袴：`#2E3060` / `#3F4680` / `#24283F` / `#1A1B2E`<br>参考补丁 `texture_01`：肤 `#EAAF9D`、袜 `#594A58`、鞋 `#715640` / `#7C5D44`、鞋底 `#382A22` | forensics board `#11` §A/§D（按网格三角形光栅化，取 alpha `> 200` 的纹素，按世界 y 分带） | 作为 `R09` 色差门禁与 `AC04..AC07` 调色板采样的基准 |
| 已核实事实 | 和服 `ArtMesh208/209/210` 就是藏青行灯袴三片，全身最低点 `-1450.6`（`ArtMesh209`），模型中没有足袋或草履几何。父变形器为 warp，达到 `Y = -1798` 需要外推到局部 `ly ≈ -0.099`（`208/209`）和 `-0.091`（`210`），超出 `[0, 1]` | forensics board `#11` §B/§C | `R08` 采用复合贴图；外推的动作稳定性尚未验证，交由 `AC08` 实测 |
| 已核实事实 | 6 套零改动同源模型的原始默认姿态可见网格最低点 `min_y_default`：`School_Outfit -1797.6`、`Pajamas -1793.5`、`Maid_Matching_Pose -1786.2`、`Evening_Dress_Star_Show -1779.3`、`Cafe_Worker -1773.1`、`Legendary_Adventurer -1764.9`（后 `3` 套原生模型在 `[-1813, -1783]` 之外且受 `R03` SHA-256 锁定） | verifier board `#22`（裸 `jsc` + Cubism Core `5.1.0` 默认姿态可见 drawable 实测） | `AC09` 仅对 `8` 套补腿模型 + `School_Outfit` 断言 `min_y_default ∈ [-1813, -1783]`，`overview_14.png` 按 `dy = -1798 - min_y_default` 排版对齐 |
| 已核实事实 | 测试与锚点基线：<br>· `46` 处锚点（`READONLY_39_ANCHORS` + `TASK5_NEW_READONLY_ANCHORS`）当前 `0` 不匹配，`classified/` 内只锁 School_Outfit `4` 个文件；`README.md`、`doc/project-config.md` 未被哈希锁定；`doc/handoffs/README.md` 当前 `14` 行，T5-00 逐行锁前 `13` 行<br>· 仓库已于用户操作下 `git init`（HEAD `eea6243`，`.gitignore` 精确包含 `.env`、`classified/`、`Megumin_Live2D_Studio/data/backups/`、`Megumin_Live2D_Studio/data/*.sqlite3`），因此当前全量单测为 `134/137`，失败的正是 `test_task3:215`、`test_task4:217`、`test_task5:292` 三处 `.git` 断言，`doc/task5/tasks.md` 的 `T5-00` 也因同一断言退出码为 `1`<br>· `test_task5:351 test_ac12` 按 `ALIGNED_LEGACY_METHODS` 把 `test_task4` 的可变方法限定为 `test_11` | forensics board `#11` §E、ops-author board `#7`、coordinator board `#8`；本作者只读复核 `git log`、`.gitignore`、测试源码 L66-81 / L289-396 | 决定 `R02` / `R13` 的对齐范围；规划期门禁不再断言 `.git` 不存在 |
| 用户已确认 | 常服选项 A、冬装 `W2`、泳装/浴巾赤脚、和服白足袋配草履、删除 c001、`8` 套模型就地更新（这是对 [project-config.md](../project-config.md) 中 `classified/` 只读约束的 Task 6 限定授权）、多姿态图集与检视台 Hold-Point、Task 7 全部规格 | coordinator 简报 board `#1` | 锁定 `R03`、`R05..R08`、`R11`、`R12` |
| 工程默认 | 以下均为默认设计值，由 [design.md](design.md) 定稿：<br>· 空白区判定：补丁网格 UV 三角形外扩 `8px` 出血带以外<br>· 接缝采样带：补丁网格与原网格重叠的同一世界 y 区间<br>· 调色板采样阈值与 `PartFoot` 边长拉伸阈值<br>· 动作采样率 `>= 10 fps`<br>· `8×5` 代表动作清单<br>· 预览端口（现提议 `:8796`）<br>· 工具路径为仓库根目录 `tools/task6/` | ops-author board `#9`、design-author board `#10` / `#12`；由 `AC03`、`AC04..AC10` 实测校准 | 实测不达标时只调整实现并复验受影响的 AC，不降低 `minY` 区间、`ΔRGB_mean <= 6.0` 与 `0` NaN 等硬门槛 |
| 估算值 | 贴图绘制（AI 草图加确定性的调色板量化、接缝羽化与 Alpha 清理）是否首版就能让用户满意属于主观评价；`R11` 的 Hold-Point 预期可能需要 `1..2` 轮返工 | `AC10` 用户审阅反馈 | 返工只重绘 `texture_01.png` 与必要的 UV/顶点，并复验 `AC03..AC10` |
| 运行边界 | `classified/` 被 `.gitignore` 忽略，模型改动不受 Git 追踪，回滚只依赖 `task6_baseline/`（c001 另可从只读根 `c001_f_costume_kouma_minimal.zip` 取回）。锚点文件 `viewer/serve.py` L20 的 `04_Other_Source_FullBody` 标签在删除后会悬空，但按 R01 不修改。沙盒内无 Metal GPU 与 Chrome，`AC10` / `AC11` 的在线部分只能在宿主机执行 | 本作者只读复核根目录与 `viewer/serve.py`；[project-config.md](../project-config.md) | `T6-01` 必须在任何删改之前完成备份；离线证据与宿主机证据分层记录 |
