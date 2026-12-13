# Task 6：KonoFan 惠惠 8 套缺腿模型原位 `.moc3` 双贴图补腿、异源 c001 清理与 Task 7 变装规格归档 技术设计

规格与验收矩阵见 [spec.md](spec.md)，分阶段计划见 [tasks.md](tasks.md)，逐项验收记录见 [checklist.md](checklist.md)，备份/清理/回滚/检视台启停见 [runbook.md](runbook.md)。工程底座见 [project-config.md](../project-config.md)，Task 5 已验收基线见 [doc/task5/design.md](../task5/design.md)，惠惠解剖比例、不对称腿部装束与 sRGB 色卡见 [character_spec.md](../../Megumin_3D_Reference/character_spec.md)。

本文所有信息分三类标注：

- **已核实代码/资产事实**（简称「已核实」）：来自 `forensics` 只读取证 board `#11`（自写 `.moc3` 解析器 + 裸 `jsc` 运行 Cubism Core `5.1.0` + `sips`/numpy 采样）、`ops-author` board `#7`、`spec-author` board `#13`，以及本作者 `2026-12-12` 只读复核（目录清单、`.model3.json` 的 `Textures` 字段、动作文件清单、`jsc` 能力探测、测试源码）。
- **默认设计值**：本设计选定的常量、路径、阈值与流程。实施期实测不达标时只改实现，不放宽硬门槛（`minY ∈ [-1813, -1783]`、`ΔRGB_mean <= 6.0`、`0` NaN）。
- **估算值**：需要宿主机或实施期实测确认的耗时、数量与主观效果。

当前阶段：`2026-12-13` 全部实施、视觉返工与验收已闭环（`T6-00`–`T6-07` 与 `AC00`–`AC12` `13/13` 全绿：`AC08` `14/14` 全通含和服外推带 `[-1838.43, -1775.15]`，`AC09` 确定性图集双运行字节一致，`AC10` 经用户 Hold-Point 原话签收并完成新年和服 `00_Wait_01` 待机姿态同步 + 真实 Chrome 158 WebGL 1:1 复审通过，`AC11` 双 Python `151/151` 与 `8/8` 裸 `jsc -m` 全绿，`AC12` Task 7 规格归档完成）。

---

## 一、组件职责、文件归属与总体管线

### 1.1 总体管线（默认设计值）

```mermaid
flowchart TD
    S0["T6-00 五文件方案 + AC00 门禁 (只读)"] --> S1["T6-01 task6_baseline 备份: 38 份 .bak 0o444 + manifest.sha256.json"]
    S1 --> S1b["T6-01 删除 04_Other_Source_FullBody/Megumin_Kouma_FullBody_c001 (收敛为 14 套)"]
    S1b --> T0["Nano Banana 腿脚概念草图 (冻结为输入, 记录 SHA-256)"]
    T0 --> T1["tools/task6/texture_synth.py: 投影到 UV 槽位 / 调色板量化 / 线宽归一 / 接缝羽化 / Alpha 清理"]
    T1 --> T2["tools/task6/seam_calibrate.py: 衔接带 ΔRGB_mean 不超过 6.0"]
    T2 --> P1["tools/task6/moc3_graft.py: 原位零偏移修补 textureNo / xys / uvs / indices / drawOrder"]
    P1 --> P2["model3.json 追加 textures/texture_01.png"]
    P2 --> V1["tools/task6/cubism_validate.py + cubism_headless.mjs: Moc.fromArrayBuffer / Model.fromMoc + 14 套全动作逐帧解算"]
    V1 --> V2["tools/task6/render_sheets.py: before_after_8 / overview_14 / motion_8x5 / report.json"]
    V2 --> V3["tools/task6/preview_server.py 127.0.0.1:8796 只读检视台 + Chrome 1440x900 实拍"]
    V3 --> R1["T6-07 双 Python 全量单测 + 8/8 jsc -m + :8790 / :18761 PID 不变 + SQLite 零污染"]
    R1 --> H["用户视觉审阅 Hold-Point (AC10 反馈原文入 checklist)"]
    H -->|"返工"| T1
    H -->|"通过"| HO["Task 6 实施交接 + README 更新"]
```

### 1.2 组件与阶段映射（默认设计值；路径经 board `#12` 锁定）

| 组件 / 文件 | 职责 | 运行时 | 阶段 / 规则 / AC |
|---|---|---|---|
| `doc/task6/*.md`、规划交接 | 五文件方案、Task 7 路线图锁定、`AC00` 门禁 | 只读 | `T6-00` / R01, R12, R14 / AC00 |
| `Megumin_Live2D_Studio/data/backups/task6_baseline/` | `38` 份 `.bak`（8×`.moc3`+`.model3.json`、c001 `19` 个文件、`3` 份 `.git` 断言测试）+ `manifest.sha256.json`，受 `server.py` `404` 保护 | 双 Python 标准库 | `T6-01` / R01, R02, R03 / AC01, AC02 |
| `tools/task6/moc3_graft.py` | `.moc3` v2 解析、偏移自校验、零偏移写入、越界 diff 断言 | 标准库（`struct`） | `T6-02..T6-05` / R04 / AC03 |
| `tools/task6/texture_synth.py` | 草图投影、调色板量化、线宽归一、接缝羽化、Alpha 清理，输出 `2048×2048` RGBA PNG | 标准库（`zlib`+`struct`），有 numpy 时自动加速 | `T6-02..T6-05` / R05..R09 / AC03..AC07 |
| `tools/task6/seam_calibrate.py` | 世界 y 衔接带采样、`ΔRGB_mean`、逐通道增益/偏置校正 | 同上 | `T6-02` / R09 / AC03 |
| `tools/task6/cubism_headless.mjs` | 裸 `jsc` 载入 `Megumin_Live2D_Studio/vendor/live2dcubismcore.min.js`，自行求值 `.motion3.json` 曲线，输出逐帧顶点 / `renderOrder` / opacity，并做软件光栅化 | `jsc` | `T6-02`, `T6-06` / R04, R10, R11 / AC03, AC08, AC09 |
| `tools/task6/cubism_validate.py` | 驱动 `cubism_headless.mjs`，执行 NaN、翻转、拉伸、遮挡、接地断言 | 标准库 + `subprocess` | `T6-06` / R10 / AC08 |
| `tools/task6/render_sheets.py` | 三张确定性图集 + `report.json`（PNG 编码由 Python 完成） | 标准库 | `T6-06` / R11 / AC09 |
| `tools/task6/preview_server.py` + `tools/task6/preview/{index.html,workbench.mjs}` | `127.0.0.1:8796` 只读静态检视台（不进 Studio `js/`） | 标准库 `http.server` | `T6-06` / R11 / AC10 |
| `Megumin_Live2D_Studio/tests/test_task6_leg_graft.py` | `test_acNN_*`，只用标准库，经 `importlib.util.spec_from_file_location` 按路径加载 `tools/task6/*.py` | 双 Python | `T6-02..T6-07` / R13 / AC03..AC11 |
| `test_task3` / `test_task4` / `test_task5` 三份旧测试 | 只对齐 `.git` 存在性断言 + `test_task5` 两处模块常量 | 双 Python | `T6-07` / R02, R13 / AC01, AC11 |
| `Megumin_Live2D_Studio/data/task6_review/` | `before_after_8.png`、`overview_14.png`、`motion_8x5.png`、`chrome_1440x900.png`、`report.json`、`drafts/`（Nano Banana 冻结草图） | — | `T6-06`, `T6-07` / R11 / AC09, AC10 |

### 1.3 锁定命令行接口（默认设计值；`tasks.md` / `checklist.md` / `runbook.md` 逐字引用，board `#17`）

工作目录一律为 `/Users/aqua_night/codex_project/Megumin_Live2D`。下表的 `python` 指 `Megumin_Live_Playground/.venv_qwen/bin/python` 或宿主机 `python3`，两者都必须能跑，numpy 只作可选加速。

| 命令 | 行为 | 成功标志 |
|---|---|---|
| `python tools/task6/moc3_graft.py --model <模型目录> --plan <school_transplant 或 grid> --dry-run` | 只解析，打印偏移并与 §3.1 固件比对，打印计划写入的字节区间；不写盘 | 退出码 `0`，末行 `TASK6_GRAFT_DRYRUN_OK model=<id>` |
| `python tools/task6/moc3_graft.py --model <模型目录> --plan <school_transplant 或 grid> --apply` | 要求 `task6_baseline` 中已有该模型的备份；临时文件 → Core 自检 → `os.replace`；同时更新 `.model3.json` | 退出码 `0`，末行 `TASK6_GRAFT_OK model=<id> changed_bytes=<n>` |
| `python tools/task6/texture_synth.py --model <模型目录> --draft <冻结草图 PNG> --out <模型目录>/textures/texture_01.png` | §3.3 的确定性合成；相同输入输出相同 SHA-256 | 退出码 `0`，末行 `TASK6_TEXTURE_SYNTH_OK sha256=<hex>` |
| `python tools/task6/seam_calibrate.py --models all` | 逐模型打印 `ΔRGB_mean` | 全部 `<= 6.0` 时退出码 `0` |
| `python tools/task6/cubism_validate.py --models all --fps 10 --report /tmp/megumin_task6_validate.json` | §4.2 全部断言（`0` NaN、`0` 翻转、`0` 撕裂、`renderOrder` 正确、接地） | 退出码 `0`，打印 `TASK6_CUBISM_VALIDATE_OK models=14 ...` |
| `python tools/task6/render_sheets.py --out Megumin_Live2D_Studio/data/task6_review` | §4.4 三张图集 + `report.json`，结果确定 | 退出码 `0`，打印 `TASK6_RENDER_SHEETS_OK` |
| `python tools/task6/preview_server.py --host 127.0.0.1 --port 8796` | 前台运行的只读检视台；`/.env`、`/data/*`、路径穿越返回 `404` | 监听 `127.0.0.1:8796` |

`<模型目录>` 是相对 `classified/Megumin/` 的路径，例如 `01_Standard_Variants/Megumin_Standard`。`--plan school_transplant` 只能用于常服 `4` 套（§3.4），其余模型用 `grid`。

**为什么工具放在仓库根 `tools/task6/`（已核实约束）**：`test_task3:239-260`、`test_task4:246`、`test_task5:299-311` 会对 `Megumin_Live2D_Studio/**/*.py` 做标准库 AST 白名单扫描，`local_allow` 不含新工具名，连工具之间的相互导入也会失败；宿主机 `python3` `3.14.6` 无 numpy / PIL（本作者实测 `ModuleNotFoundError`）；`test_task3:216` 禁止仓库根出现 `data/`；`test_task5:313-314` 要求 `js/` 恰好 `8` 个 `.js`。因此工具放在 Studio 之外，全部以标准库为主路径（PNG 用 `zlib`+`struct`），检测到 `.venv_qwen` 的 numpy `2.5.5` 时仅作加速，结果必须逐字节一致（R01）。

**生产隔离（已核实）**：`:8790` 只加载 `Megumin_School_Outfit`（`test_task5` L327-330 断言 `build_model_metadata()` 为 `19` 动作 / `9` 表情），而 School_Outfit 在 Task 6 中字节不变，所以修补另外 `8` 套模型不会影响线上运行（R13）。

---

## 二、`.moc3` v2 原位零偏移修补协议（R04, R09 / AC03）

### 2.1 参考补丁逆向（已核实，board `#11` §A）

School_Outfit 当前 `.moc3` 与 `Megumin_Live2d.zip` 原件都是 `586112 B`，版本字节 `[4] = 2`（Cubism 3.3 格式，Core 返回 mocVersion `2`），小端。Header、SOT（`102` 项，从 `0x40` 开始）、CountInfo（`23` 个 `uint32`）完全一致。全部差异 `2164 B`，只落在下面 `5` 个 section：

| SOT# | Section | 起始偏移 | 改动内容 |
|---|---|---|---|
| 41 | `artMeshes.textureNos`（int32） | `0x00bc80` | `ArtMesh27` @`0x00bc80`、`ArtMesh63` @`0x00bc84`：`0 -> 1` |
| 69 | `artMeshKeyforms.drawOrders`（f32） | `0x013180` | 只改 kf140 @`0x0133b0`（`ArtMesh262`，PartUpperBody）`370 -> 250`，退到手臂（`350`）和手（`370`）之后；腿自身 kf0/kf1 保持 `430` |
| 71 | `keyformPositions.xys`（f32） | `0x014980` | `27` 在 `0x03efc0..0x03f177`，`63` 在 `0x03f180..0x03f337` |
| 78 | `uvs`（f32，上原点；Core 输出 `1 − v`） | `0x079dc0` | `27` @`0x079dc0`，`63` @`0x079f78` |
| 79 | `positionIndices`（int16） | `0x083f80` | `27` @`0x083f80`，`63` @`0x084166` |

- 容量不变：`v = 55`、`idx = 243`（`81` 个三角形），每个网格 `1` 个 keyform，父变形器 `B_CORE_03` / `B_CORE_04`（rotation）。
- 拓扑：`0..28` 共 `29` 个活跃顶点组成轮廓条带，`34` 个实三角形，其余用 `47` 个 `(0,0,0)` 退化三角形补满；`29..54` 共 `26` 个多余顶点停放在裙下同一点（`27`：局部 `(156.1, 49.5)`、uv `(0.0618, 0.0393)`；`63`：局部 `(-156.9, 49.8)`、uv `(0.3445, 0.0393)`）。
- 局部 y `49.5 -> -1966.7`，对应世界 y `62.4 -> -1797.6`。`texture_01.png` 为 `2048²` RGBA，UV 像素框 `27 [96,77,356,1289]`、`63 [475,77,735,1289]`。
- 对齐细节（已核实，由偏移推得）：`xys` 每个网格的起点按 `64 B` 对齐（`55×8 = 440 B` 之后有 `8 B` 填充，`ArtMesh210` 每个 keyform 步长 `0xc0 = 192 B` 而有效数据只有 `19×8 = 152 B`）。填充字节不属于可写范围。

### 2.2 零偏移不变量（默认设计值，AC03 判据）

1. 文件字节长度与 `task6_baseline` 备份相同；Header（`0x00..0x3f`）、SOT（`0x40` 起 `102×4 B`）、CountInfo（`23×4 B`）逐字节一致。
2. 差异字节只允许落在 §3.1 偏移表列出的「可写区间」内：目标网格的 `textureNo`（`4 B`）、自身 keyform `drawOrder`（`4 B × keyform 数`）、`xys`（`8·v B × keyform 数`，不含对齐填充）、`uvs`（`8·v B`）、`positionIndices`（`2·idx B`），以及 §2.5 / §3.1 显式白名单条目：
   - `Megumin_Bath` 非 `PartFoot` 上游手臂层级修复：`ArtMesh18`（`PartArmL` `kf1 @ 0x10c00` `709.0 -> 809.0`，`4 B`，沿用 School `ArtMesh262` 先例）；
   - `Megumin_New_Year_Kimono` 正式版全宽袖振袖（Wide Furisode）重制白名单：`9` 个 `tex_no=1` 贴图网格（`208/209/210/53/54/34/21/18/86`）、`14` 个旧窄袖圆锥线稿/阴影条带中性化至 `tex_no=1` 透明角 `UV=(2.5/2048, 2.5/2048)`（`278..282/27/28/261..265/15/19`，仅 `off_tex + off_uv` 可写）、`14` 个 `tex_no=0` 局部顶点重塑网格（`17/73` 肘端内收、`283/266` 梅樱花与 `272..276/256..260` 外振袖袂，仅 `off_xy` 可写）及 `6` 个 `Parameters.defaultValues`（`sot[53]`，`24 B`：`PARAM_HAND_R/L_ROTATE 0->7`、`PARAM_HAND_R/L_01 1->0`、`PARAM_HAND_R/L_06 0->1`，使 `DEFAULT` 姿态呈自然垂手）。
   - 配套动作适配（与 `.moc3` 正交，不触碰不可变 `task6_baseline/` `38` 项）：经 `2026-12-13` 全量 14 模型取证，`cubism4.min.js` `CubismMotion.doUpdateParameters` 要求 `.motion3.json` `Curves` 严格按 `Model -> Parameter -> PartOpacity` 排序；8 套目标模型的 `161` 份乱序动作（含 `40` 份 `00_Doubt_01`/`00_Happy_01`/`00_Puzzle_01`/`00_Upset_01`/`00_Wait_01` 垂手 `PARAM_ARM_*_ORDER 0 -> 0.5`，以及和服 `00_*` 振袖手型与腕角适配——`00_Wait_01` 依用户要求与其余 `13` 套服装 `1:1` 同步标志性右手叉腰待机姿态，仅左垂手采用 `HAND_L_06` + `ROTATE +4°` 避免指尖外翻；其余 `5` 组前叉腰动作消除僵硬 `HAND_09` 爪与垂手 `HAND_01` 外翻）先以 `0o444` 独立备份至 `Megumin_Live2D_Studio/data/backups/task6_motion_baseline/`（`manifest.sha256.json`），再由 `tools/task6/motion_adapt.py --apply-targets8` 原位适配；`5` 套受 R03 保护的原生全身款磁盘字节零改动，由 `tools/task6/preview_server.py` 在内存中动态规范化响应（含 `Megumin_Maid_Matching_Pose` `ArtMesh240` `0x14e1c` `710.0 -> 810.0` 内存修补）。
3. 顶点数、索引数、keyform 数、父变形器索引、蒙版索引、混合模式标志全部不改。
4. 写入流程：读入 `bytearray` → 用解析器重新算出全部偏移，并与 §3.1 取证表逐项比对（不一致即中止，不写盘）→ 写入同目录临时文件 → 用 Core 自检加载 → `os.replace` 原子替换。

偏移解析：解析器从 SOT 读出 `artMeshes.textureNos`、keyform 起始索引与数量、`vertexCounts`、`uvSourcesBeginIndices`、`positionIndexSourcesBeginIndices` / `positionIndexSourcesCounts`、`keyformPositionSourcesBeginIndex` 等数组，算出每个目标网格的五类偏移；§3.1 取证表作为测试固件，`test_ac03_*` 断言两者完全一致。

### 2.3 世界坐标 → 父变形器局部坐标的反算（已核实拟合 + 默认设计值）

- 画布 `3000×4500`，原点 `(1500, 2250)`，PPU `1`，y 向上（已核实）。
- rotation 父变形器（`7` 套模型），默认姿态最小二乘仿射拟合（已核实）：左网格 `X = -0.92x - 217.44`，右网格 `X = -0.92x + 216.76`，两者 `Y = 0.92y + 11.70`；残差 Swimsuit 约 `0.6`，其余为 `0`。
  - 反算：`y = (Y - 11.70) / 0.92`。`Y = -1798 -> y = -1967.1`；`Y ∈ [-1813, -1783] -> y ∈ [-1983.4, -1950.8]`。
  - x 系数为负，即局部 x 相对世界 X 是镜像的。所以 UV 一律由**默认姿态世界坐标**推出（§2.4），保证贴图按看到的方向绘制，避免左右镜像。
- warp 父变形器（和服，已核实）：`208: X = -542.43·lx + 65.63, Y = 2400.46·ly - 1559.68`；`209: X = +542.43·lx - 65.63`，Y 与 `208` 相同；`210`（Warp36，`9` 个 keyform）：`X ≈ -1128.99·lx + 608.47, Y ≈ 2474.11·ly - 1571.94`（残差 `0.29`）。要到 `Y = -1798`，`208/209` 需要 `ly ≈ -0.099`，`210` 需要 `-0.091`，都在 `[0, 1]` 之外，靠 warp 外推（动作稳定性见 §4.3）。
- 实施期不写死上述系数：`moc3_graft.py` 用 Core 探针标定。把 `>= 3` 个不共线的探针点写进停放顶点，读回 `drawables.vertexPositions` 后最小二乘求解，与上述取证值的偏差应 `< 0.5 px`，否则中止。

### 2.4 结构化网格、UV 参数化与定容索引（默认设计值）

腿网格只有 `1` 个 keyform，本身不做内部形变，只随父变形器刚性运动，因此用规则网格即可：按行在剪影上取样，左/中/右三列（和服用两列）。行数同时受顶点容量和索引容量限制，多出来的索引用退化三角形补满，多出来的顶点停放在被遮挡的位置。

```python
import struct


def plan_grid(v_cap, idx_cap, cols=3):
    """在 (v_cap, idx_cap) 固定容量内规划 cols 列 x rows 行的规则网格。"""
    if v_cap < 2 * cols:
        cols = 2
    tris_per_gap = 2 * (cols - 1)
    rows = min(v_cap // cols, idx_cap // (3 * tris_per_gap) + 1)
    if rows < 2:
        raise ValueError("capacity too small for a strip")
    return cols, rows, cols * rows, 3 * tris_per_gap * (rows - 1)


def build_indices(cols, rows, idx_cap, pad_vertex):
    """生成实三角形，再用 (pad, pad, pad) 退化三角形补满 idx_cap。"""
    out = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            a = r * cols + c
            b = a + 1
            d = a + cols
            e = d + 1
            out.extend((a, d, b, b, d, e))
    if idx_cap % 3 or len(out) > idx_cap:
        raise ValueError("index capacity mismatch")
    out.extend([pad_vertex] * (idx_cap - len(out)))
    return out


def _det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def _solve3(m, v):
    d = _det3(m)
    if abs(d) < 1e-12:
        raise ValueError("degenerate probe set")
    res = []
    for k in range(3):
        mk = [row[:] for row in m]
        for i in range(3):
            mk[i][k] = v[i]
        res.append(_det3(mk) / d)
    return res


def fit_affine(local_pts, world_pts):
    """最小二乘拟合 X = a*x + b*y + c, Y = d*x + e*y + f，返回 [[a, b, c], [d, e, f]]。"""
    rows = [(x, y, 1.0) for x, y in local_pts]
    ata = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    coef = []
    for axis in range(2):
        atb = [sum(r[i] * w[axis] for r, w in zip(rows, world_pts)) for i in range(3)]
        coef.append(_solve3(ata, atb))
    return coef


def invert_affine(coef, wx, wy):
    (a, b, c), (d, e, f) = coef
    det = a * e - b * d
    return (e * (wx - c) - b * (wy - f)) / det, (-d * (wx - c) + a * (wy - f)) / det


def world_to_uv(wx, wy, bbox, slot, tex=2048):
    """默认姿态世界坐标 -> 贴图 UV（上原点，与 .moc3 uvs 存储约定一致）。"""
    x0, y0, x1, y1 = bbox
    sx, sy, sw, sh = slot
    u = (sx + (wx - x0) / (x1 - x0) * sw) / tex
    v = (sy + (y1 - wy) / (y1 - y0) * sh) / tex
    return u, v


def assert_zero_shift(before, after, writable):
    """writable: [(start, end)) 可写区间；其余字节必须逐字节一致。"""
    if len(before) != len(after):
        raise AssertionError("file length changed")
    cursor = 0
    for start, end in sorted(writable):
        if before[cursor:start] != after[cursor:start]:
            raise AssertionError("byte drift before 0x%x" % start)
        cursor = end
    if before[cursor:] != after[cursor:]:
        raise AssertionError("byte drift in tail")


def pack_f32(buf, offset, values):
    struct.pack_into("<%df" % len(values), buf, offset, *values)


def pack_i16(buf, offset, values):
    struct.pack_into("<%dh" % len(values), buf, offset, *values)
```

逐容量规划结果（由上述公式算出；`cols = 3`，和服 `cols = 2`）：

| 网格容量 `v / idx` | 使用模型 | 网格 `cols × rows` | 使用顶点 | 实三角形索引 | 退化补齐索引 | 停放顶点 |
|---|---|---|---|---|---|---|
| `55 / 243` | 常服 4 形态（实际直接移植 School 拓扑，见 §3.4） | `3 × 18` | `54` | `204` | `39` | `1` |
| `55 / 237` | Swimsuit `ArtMesh27/33` | `3 × 18` | `54` | `204` | `33` | `1` |
| `47 / 198` | Winter `ArtMesh27/57` | `3 × 15` | `45` | `168` | `30` | `2` |
| `48 / 204` | Bath `ArtMesh27/63` | `3 × 16` | `48` | `180` | `24` | `0`（用顶点 `0` 补齐） |
| `20 / 66` | Kimono `ArtMesh208/209` | `2 × 10` | `20` | `54` | `12` | `0`（用顶点 `0` 补齐） |
| `19 / 66` | Kimono `ArtMesh210` | `2 × 9` | `18` | `48` | `18` | `1` |

- **行位置**：行在默认姿态世界 y 上分布，节点在剪影宽度变化处（膝、靴口、踝、脚背、鞋底）加密；每行左右列取 `texture_01` 槽位中该行 `alpha > 0` 的最左/最右纹素再外扩 `2 px`，中列取两者中点。所以要**先定稿贴图，再生成几何**。
- **UV**：`world_to_uv()` 按默认姿态世界包围盒线性映射到槽位，纹素密度沿用原图实测的约 `0.651 texel / world px`（已核实：School `texture_01` `1212 / 1860`，常服 `texture_00` 大腿 `631 / 969`）。
- **停放顶点**：放在裙摆/腰带覆盖区内（默认取原网格最上沿中点），UV 指向该槽位里一个 `alpha = 0` 的纹素。
- **和服多 keyform 迁移**：新网格顶点先在默认 keyform 的原网格内求重心坐标 `λ`，第 `k` 个 keyform 的位置为 `Σ λ_i · P_k[i]`；袴摆以下的外推点沿用最近底边三角形的仿射延伸（允许负权重）。`ArtMesh210` 的 `9` 个 keyform 全部按此改写（R04 / AC07）。

### 2.5 `drawOrder` 策略（默认设计值）

- **改动清单（AC03 越界 diff 判据）**：目标 `PartFoot` 网格自身的 keyform `drawOrder` 槽位可写但默认数值保持不变（常服、冬装、泳装、浴巾为 `430`，和服为 `460`）。非 `PartFoot` 网格的 `drawOrder` 白名单仅包含 `1` 条已核实上游缺陷修复：`Megumin_Bath` `ArtMesh18`（`PartArmL`，`ai=50`，`kfb=95`，`kf1 @ 0x10c00`）`709.0 -> 809.0`（`4 B` 零偏移，修复 `00_Sad_01`/`00_Appeal_01` 双臂交叉时右前臂 `ArtMesh17` `709`/右手 `710` 反向切穿左前臂的穿模，对齐 School `809`/Swimsuit `800`）。其余 `7` 套目标模型的非 `PartFoot` `drawOrder` 改动条目为空。对于受 R03 磁盘只读保护的 `Megumin_Maid_Matching_Pose`，其上游 `ArtMesh240`（`ai=185`，`kf1 @ 0x14e1c`，`710.0 -> 810.0`）仅在 `tools/task6/preview_server.py` 响应中做 `4 B` 内存修补，不写盘。
- **动作适配与备用值说明**：`2026-12-13` 核实垂手穿模主因是 13 套非 School 模型 `.motion3.json` 的 `Curves` 未按 Cubism 4 顺序排序且 `5` 组垂手动作 `PARAM_ARM_*_ORDER` 为 `0` 而非 School 的 `0.5`。在 `task6_motion_baseline/` 备份并执行 `tools/task6/motion_adapt.py` 适配后，常服/浴巾/泳装/冬装/和服垂手 `DO >= 461..621 > 430`，故 `PartFoot` 无需启用 `430 -> 360` 备用值（仅保留作为应急回退说明：若未来仍有常服垂手穿模，才启用 `430 -> 360` 并同步调整 §3.2 断言）。

### 2.6 `.model3.json` 注册（已核实现状 + 默认设计值）

`8` 套模型目前的 `FileReferences.Textures` 都是 `["textures/texture_00.png"]`（本作者只读复核）。修补只把它改成 `["textures/texture_00.png", "textures/texture_01.png"]`，其余键值和 JSON 键顺序不变（与 School 参考一致：只多一行）。写回用 `json.dumps(obj, ensure_ascii=False, indent=2)`，并保留原文件的换行风格。

---

## 三、8 套缺腿/缺脚模型取证、色卡与逐模型修补蓝图（R05..R09 / AC04..AC07）

### 3.1 取证总表（已核实，board `#11` §C/§D）

偏移顺序：`textureNo / kf drawOrder / xys / uvs / indices`。

| 模型目录 | `.moc3` 文件 | 字节 | PartFoot 网格（ai）`v/idx` | DO → RO | 偏移 |
|---|---|---|---|---|---|
| `01_Standard_Variants/Megumin_Standard` | `Megumin (Standard).moc3` | `571392` | `ArtMesh27`(33)、`ArtMesh63`(34) `55/243` | `430 -> 46/47` | `27`: `0xb5c4/0x129b4/0x40180/0x786e0/0x8263e`；`63`: `0xb5c8/0x129b8/0x40340/0x78898/0x82824` |
| `01_Standard_Variants/Megumin_No_Hat_or_Cape` | `Megumin (Unknown).moc3` | `495680` | `27`(29)、`63`(30) `55/243` | `430 -> 40/41` | `0xa4b4/0x11324/0x37780/0x684f0/0x70f64`；`0xa4b8/0x11328/0x37940/0x686a8/0x7114a` |
| `01_Standard_Variants/Megumin_Standard_Eyepatch` | `Megumin (Unknown).moc3` | `577408` | `27`(33)、`63`(34) `55/243` | `430 -> 46/47` | `0xb804/0x12cb4/0x414c0/0x79be0/0x83c7e`；`0xb808/0x12cb8/0x41680/0x79d98/0x83e64` |
| `01_Standard_Variants/Megumin_Standard_BeastEars_Variant` | `Megumin (Unknown).moc3` | `581696` | `27`(32)、`63`(33) `55/243` | `430 -> 46/47` | `0xbec0/0x13590/0x46b40/0x7b488/0x84fb0`；`0xbec4/0x13594/0x46d00/0x7b640/0x85196` |
| `02_Casual_Seasonal/Megumin_Winter_Outfit` | `Megumin (Winter Layers).moc3` | `719680` | `27`(0)、`ArtMesh57`(1) `47/198` | `430 -> 39/40` | `0xec40/0x18080/0x58f80/0x98000/0xa2f80`；`0xec44/0x18084/0x59100/0x98178/0xa310c` |
| `02_Casual_Seasonal/Megumin_Swimsuit` | `Megumin (Beachgoer).moc3` | `496320` | `27`(150)、`ArtMesh33`(151) `55/237` | `430 -> 31/32` | `0xae98/0x12458/0x61000/0x6de60/0x761b2`；`0xae9c/0x1245c/0x611c0/0x6e018/0x7638c` |
| `02_Casual_Seasonal/Megumin_Bath` | `Megumin (Squeaky Clean).moc3` | `451584` | `27`(17)、`63`(18) `48/204`；白名单 `ArtMesh18`(50) `kf1 DO` | `430 -> 31/32`；`ArtMesh18 kf1: 709 -> 809` | `0xa004/0x10aec/0x35380/0x5eba0/0x6685a`；`0xa008/0x10af0/0x35500/0x5ed20/0x669f2`；`ArtMesh18 kf1 DO`: `0x10c00`（`4 B`） |
| `03_Event_Limited/Megumin_New_Year_Kimono` | `New Year's card game] Megumi.moc3` | `801216` | `ArtMesh208`(134)、`209`(135) `20/66`；`210`(136) `19/66`；全宽袖振袖 `tex_no=1` 上臂 `53`(28)/`54`(184) `21/69`、前臂外袖 `34`(206)/`21`(183) `57/234`(`kfc=5`)、深绯袖口裏 `18`(162)/`86`(197) `55/237`(`kfc=4`)；另有 `14` 个旧窄袖线稿条带中性化（仅 `off_tex+off_uv`）、`14` 个局部 XY 重塑网格（含 `17/73` 肘端内收，仅 `off_xy`）与 `6` 个 `sot[53]` 默认手型参数（`24 B`） | `460 -> 79/78/77`；`53/54`: `350`；`34/21/18/86`: `370` | `208`: `0xd058/0x15f28/0x78400/0xaeae8/0xbb5f8`；`209`: `0xd05c/0x15f2c/0x784c0/0xaeb88/0xbb67c`；`210`: `0xd060/0x15f30..0x15f50`（`9` kf）`/0x78580..0x78b80`（步长 `0xc0`）`/0xaec28/0xbb700`；`53`: `0xceb0/0x15798/0x57b00/0xaa288/0xb74b8`；`54`: `0xd120/0x16168/0x83800/0xb19c8/0xbe148`；`34`: `0xd178/0x163f8..0x16408/0x98380..0x98b80/0xb4280/0xc080c`；`21`: `0xd11c/0x16154..0x16164/0x82e00..0x83600/0xb1800/0xbdf74`；`18`: `0xd0c8/0x16008..0x16014/0x7c080..0x7c5c0/0xb0060/0xbc9d8`；`86`: `0xd154/0x162dc..0x162e8/0x922c0..0x92800/0xb35a0/0xbfcb4`；`17/73` `off_xy`: `0x7bf40/0x92180`；`sot[53]` 参数默认：`0x10834/0x10844/0x108d8/0x108ec/0x10908/0x1091c`（完整 `137` 区间表锁定于 `moc3_graft.py` 与 `test_task6_leg_graft.py`） |

| 模型 | 原世界 bbox（顶 → 底） | `texture_00` 接缝采样色（sRGB） | 原 UV 像素框 |
|---|---|---|---|
| 常服 4 套 | `207 -> -762` | −X 腿绷带 `#F7F4F6`（阴影 `#B1A5B7`，底切口 `73%`）；+X 腿过膝袜 `#5D4D5C`（阴影 `#433445`，底切口 `78%`）；大腿肤 `#DA9B92`，亮部 `#EAB19F` / `#FCEDE1` | `27 [1186,655,1412,1286]`、`63 [1417,489,1644,1120]`（BeastEars 为 `1413..1640`） |
| Winter | `122 -> -762` | 短裤 `#25232F`，肤 `#FCEEE2`，阴影 `#ECB5A3`；小腿末端为圆头 | 两腿共用 `[6,1556,185,2035]` |
| Swimsuit | `54 -> -762` | 肤 `#FDEEE2` / `#FDEFE3`，阴影 `#EAB09E`，底部 `#FDEBDF` | 两腿共用 `[1240,1018,1472,1549]` |
| Bath | `60 -> -762` | 肤 `#FDEEE2`，大腿顶部带 `#EAAF9D` | `27 [1144,978,1371,1513]`、`63 [915,992,1143,1527]` |
| Kimono | 袴最低 `-1450.6`（`ArtMesh209`） | 袴上部 `#2E3060`，褶面亮部 `#3F4680`，下部 `#24283F`，最暗下摆/后片 `#1A1B2E`，另有白色樱花纹 | `208 [7,995,205,1919]`、`209 [343,602,556,1550]`、`210 [564,620,755,1542]` |

其他已核实事实：`8` 套模型都能被 Core 加载，当前 `textureNo` 都是 `0`；除和服外 PartFoot 都只有 `1` 个 keyform、父变形器 `B_CORE_03/04`；常服 `4` 套的局部顶点完全相同，也与 School 的 zip 原件一致。

### 3.2 遮挡关系表（已核实；AC08 逐帧断言的对象）

同一 DO 时按 `renderOrder` 先后绘制。

| 模型 | 应画在腿**之上**（覆盖腿） | 应画在腿**之下** |
|---|---|---|
| Standard / Eyepatch / BeastEars | `ArtMesh59`（裙摆，DO `430`，RO `49`，minY `-15`） | 披风 `ArtMesh66`（DO `200`，minY `-798`）、`ArtMesh64/65`（DO `300`，minY `-934`）；手臂 `ArtMesh15/11`（DO `381`）、`ArtMesh19/17`（DO `369`） |
| No_Hat_or_Cape | `ArtMesh59`（RO `43`） | 手臂 |
| Winter | `ArtMesh143`（DO `430`，RO `43`）、`ArtMesh88`（白斗篷，DO `700`，RO `143`，minY `45`）、手臂 `ArtMesh18/25`（DO `700`） | — |
| Swimsuit | `ArtMesh57`（RO `33`）、`ArtMesh56`（RO `39`），都是 DO `430` | — |
| Bath | `ArtMesh82`（浴巾下摆，DO `430`，RO `34`，minY `-114`） | — |
| Kimono | `9` 个 DO `460` 的腰带区网格（`ArtMesh199`、`200`、`203..207`、`211`、`221`，minY `>= 239`） | 共 `43` 个，含袖子 PartDrawingOrderL/R（DO `360`，minY `-605`） |

AC08 断言：每一帧上，表中「之上」网格的 `renderOrder` 都大于 PartFoot 网格，「之下」网格都小于 PartFoot 网格（只比较两者包围盒有重叠的帧；若常服系因 `AC09`/`AC10` 视觉审阅启用了 §2.5 的 `430 -> 360` 备用值，则常服 `4` 套的手臂网格移入「之上」列断言）。

### 3.3 `texture_01.png` 合成管线与色卡（默认设计值，R09）

1. **概念草图（AI 步骤）**：Nano Banana 按用户确认方案生成正视腿脚草图；`sips -s format png` 统一转成 PNG 后存入 `data/task6_review/drafts/`，记录 SHA-256 并冻结。草图只作为输入，后续步骤全部确定性执行。
2. **投影**：按 §2.4 的世界包围盒和槽位，把草图配准到槽位坐标（锚点：大腿切口、膝、靴口、踝、鞋底这几条地标线，比例沿用 [character_spec.md](../../Megumin_3D_Reference/character_spec.md) §5 的 `0.625 / 0.486 / 0.357 / 0.135 / 0.000 m` 相对高度；世界 y 换算系数在 `T6-02` 用 School 已验收的腿实测标定）。
3. **原像素保真区**：原网格可见区（大腿，或和服袴片）不重画，用原网格三角形逐纹素重心插值，从 `texture_00` 双线性重采样到 `texture_01`。
4. **调色板量化**：每种材质限定 `3` 阶赛璐璐色（亮 / 基 / 影）加 `1` 种线稿色；线稿色和线宽在实施期从 `texture_00` 同区域实测，再按实测线宽归一化。
5. **接缝羽化**：保真区下沿向下 `24 texel` 做线性混合，再由 `seam_calibrate.py` 在衔接带内做逐通道增益/偏置校正（`|gain − 1| <= 0.08`，`|bias| <= 8`），直到 `ΔRGB_mean <= 6.0`。
6. **Alpha 清理**：`alpha >= 250 -> 255`，`alpha <= 5 -> 0`，保留 `1..2 px` 抗锯齿边。空白区定义为全部补丁网格 UV 三角形外扩 `8 px` 出血带以外的区域，空白区 `RGBA = (0,0,0,0)`。输出 `2048×2048`、bit depth `8`、color type `6`，IDAT 用 `zlib` level `9`、filter `0`，保证同输入同 SHA-256。

**`ΔRGB_mean` 定义（AC03..AC07 共用）**：在默认姿态下分别渲染修补前、修补后的模型。衔接带取「补丁网格与原网格重叠的同一世界 y 区间」中最靠下的 `120 px`：腿是 `y ∈ [-762, -642]`，和服是袴区 `y ∈ [-1451, -1331]`。只取两张渲染图中 `alpha > 200` 的公共像素，各自求 RGB 均值，`ΔRGB_mean = (|ΔR̄| + |ΔḠ| + |ΔB̄|) / 3`，要求 `<= 6.0`。逐像素 MAE 只写进 `report.json` 供人工参考。

**调色板采样阈值（默认设计值，AC04..AC07）**：在默认姿态渲染图上，按材质区域（由槽位地标线划分）取中位色，与下表「基」色的 `ΔRGB_mean <= 10.0`。不对称检查：膝到靴口之间，−X 腿平均亮度 `> 200`（白绷带），+X 腿平均亮度 `< 110`（深色过膝袜）。

| 套系 | 材质 | 亮 / 基 / 影（sRGB） | 类别 |
|---|---|---|---|
| 常服（R05，选项 A） | 白绷带（角色右腿，画面 −X，`ArtMesh27`） | `#FFFFFF` / `#F7F4F6` / `#B1A5B7` | 基、影为已核实；亮为默认 |
| 常服 | 深灰紫过膝袜（角色左腿，画面 +X，`ArtMesh63`） | `#6E5D6D` / `#5D4D5C` / `#433445` | 基、影为已核实；亮为默认 |
| 常服 | 绝对领域肤色 | `#FCEDE1` / `#EAB19F` / `#DA9B92` | 已核实 |
| 常服 | 暖橙棕靴筒 | `#D08A4E` / `#B4703A` / `#7F4A26` | 默认（用户确认方向，Hold-Point 定稿） |
| 常服 | 明黄翻口包边 | `#F6D978` / `#EBC34F` / `#B8912F` | 默认 |
| 常服 | 鞋底 | — / `#3E2A1E` / `#2A1C14` | 默认（参考 School 鞋底 `#382A22`） |
| 冬装（R06，`W2`） | 黑色紧身短裤 | — / `#25232F` / `#17161E` | 基为已核实 |
| 冬装 | 素足裸腿 | `#FFF6EE` / `#FCEEE2` / `#ECB5A3` | 基、影为已核实 |
| 冬装 | 深巧克力棕冬靴 | `#7A4A3D` / `#5A332B` / `#3D221D` | 基为用户指定系；亮、影为默认 |
| 冬装 | 米白羊羔毛翻口 | `#FBF6EC` / `#F3ECDF` / `#D8CCB9` | 默认 |
| 冬装 | 外侧金色小皮扣 | `#F2CC6A` / `#D9A93F` / `#9C7426` | 默认 |
| 泳装 / 浴巾（R07） | 素足与赤脚 | `#FDEFE3` / `#FDEEE2` / `#EAB09E` | 已核实（浴巾大腿顶部带 `#EAAF9D`） |
| 泳装 / 浴巾 | 趾甲 | — / `#F7D3CB` / `#E3AFA5` | 默认 |
| 和服（R08） | 藏青行灯袴（原像素保真） | `#3F4680` / `#2E3060` / `#24283F`，最暗 `#1A1B2E` | 已核实 |
| 和服 | 白色分趾足袋 | `#FFFFFF` / `#F7F6F3` / `#CFCDD8` | 默认 |
| 和服 | 草履台 | `#E8CFA4` / `#D9B98C` / `#8E6A44` | 默认 |
| 和服 | 红/绯鼻绪 | `#E04A5C` / `#C0283F` / `#8E1C2E` | 默认 |

### 3.4 常服 4 形态（R05 / AC04，用户确认选项 A）

- **几何直接移植（默认设计值）**：已核实常服 `4` 套的 `ArtMesh27/63` 局部顶点、父变形器（`B_CORE_03/04`）、仿射系数与 School 的 zip 原件完全一致，容量同为 `55/243`。所以把 School 已验收补丁的 `xys` / `uvs` / `positionIndices` 三段（`29` 活跃顶点轮廓 + `34` 实三角形 + `47` 退化三角形 + `26` 停放顶点）逐值移植到 `4` 套，`textureNo 0 -> 1`，`drawOrder` 保持 `430`。这样默认姿态脚底天然为 School 的 `-1797.6`，四套补丁的顶点、UV、索引逐值相同（AC04）。只有当选项 A 的靴型剪影超出 School 轮廓时，才改用 §2.4 的 `3 × 18` 网格重新生成（四套仍然共用）。
- **贴图**：`4` 套共用同一份 `texture_01.png`（SHA-256 相同），沿用 School 槽位 `27 [96,77,356,1289]`、`63 [475,77,735,1289]`。大腿保真区从 `Megumin_Standard` 的 `texture_00` 重采样；另外 `3` 套各自核算 `ΔRGB_mean`（BeastEars UV 框比其他套偏 `4 px`，但重采样基于世界坐标，不受影响）。
- **装束**：角色右腿（画面 −X）白色多层绷带，从大腿缠到靴口；角色左腿（画面 +X）深灰紫过膝袜；绷带/袜上沿以上露出绝对领域肤色；红魔冒险者长筒皮靴为暖橙棕靴筒配明黄翻口包边，翻口有前部 V 形缺口（[character_spec.md](../../Megumin_3D_Reference/character_spec.md) §4/§5）。严禁镜像。

### 3.5 冬装（R06 / AC05，用户选定 `W2`）

- **方案来源**：用户确认的概念参考图 `/Users/aqua_night/.gemini/antigravity/brain/da7968fd-30e8-461d-a77f-95b98c75d3f8/winter_outfit_boot_options_1797089886604.jpg` 的 `W2` 列（本 worker 沙盒无权读取该路径，按简报和 spec 的文字描述执行，实施期由主会话把参考图交给 `texture_synth` 草图步骤）。
- **自上而下**：黑色紧身短裤（`#25232F`，保真区）→ 素足裸腿到小腿中段 → `#5A332B` 深巧克力棕冬靴 + 蓬松米白羊羔毛翻口 + 外侧金色小皮扣 → 深色鞋底。
- **几何**：`ArtMesh27/57` 原来两腿共用一个 UV 框，补丁后改为各自独立槽位（以便左右分别画外侧皮扣），各用 `3 × 15` 网格（`45` 顶点、`168` 实索引、`2` 个停放顶点）。原小腿末端是圆头，补丁后保真区截到圆头开始之前，往下由新绘内容接续。
- **遮挡**：`ArtMesh143`、白斗篷 `ArtMesh88`、手臂 `ArtMesh18/25` 都必须画在腿之上（§3.2），`drawOrder` 不改。

### 3.6 泳装与浴巾（R07 / AC06，赤脚）

- 补全完整的赛璐璐素足裸腿和自然站立的赤脚：膝盖、踝骨、足弓、脚趾有立体阴影，左右脚对称镜像，脚尖略微外八，描边粗细与原画实测线宽一致。
- 每套模型各自从 `texture_00` 重采样大腿保真区；肤色以 `#FDEEE2` 为基。衔接带内逐行检查腿横截面没有 `alpha` 缺口（「透明缝隙像素行 `0`」）。
- 几何：Swimsuit `3 × 18`（`55/237`，原来两腿共用 UV，补丁后拆成独立槽位）；Bath `3 × 16`（`48/204`，顶点用满，退化三角形用顶点 `0` 补齐）。Swimsuit 仿射残差约 `0.6`（已核实），Core 探针标定时容差放宽到 `< 1.0 px`。
- 遮挡：Swimsuit 的 `ArtMesh57/56`、Bath 的浴巾下摆 `ArtMesh82` 画在腿之上。

### 3.7 新年和服袴装（R08 / AC07，白足袋 + 草履）

- **已核实**：`ArtMesh208/209/210` 本身就是藏青行灯袴的三片（`208` 左前片在画面 −X，`209` 右前片在画面 +X，`210` 为中/后片），全身最低点 `-1450.6`，模型中没有足袋或草履几何。所以 `texture_01.png` 必须是**复合贴图**：袴片原像素加上 `y < -1451` 以下新绘的足袋和草履，并且只能在原容量内延伸。
- **分工（默认设计值）**：
  - `208`（`2 × 10`）：袴左前片原像素（向右无缝延伸中央箱褶重叠带至 `wx ≈ +18..+23.5` 并补全原切边处的白色樱花瓣）+ 角色右脚（画面 −X）的白色分趾足袋 + 绯鼻绪草履，默认脚底落于 `y ≈ -1787.2`（全动作外推区间严格位于 `[-1840.0, -1755.0]` 内）；
  - `209`（`2 × 10`）：袴右前片原像素（向左无缝延伸藏青内褶至 `wx ≈ -58.0` 以彻底消除侧摆中缝）+ 角色左脚（画面 +X）的足袋 + 草履；
  - `210`（`2 × 9`，`9` 个 keyform 全部改写）：中/后片原像素 + 贴合前摆下沿的藏青后摆内衬（至 `y ≈ -1412`）；
  - `53` / `54`（`PartArmR` / `PartArmL`，`21/69`，保留全部 `12` 个肩部 Glue 顶点）与前臂外袖 `34` / `21`（`57/234`，`kfc=5`）、深绯袖口裏（`sodeguchi-ura`）`18` / `86`（`55/237`，`kfc=4`）共同在 `texture_01.png` 独立槽位（`53 [1024,64,360,860]`、`54 [1448,64,360,860]`、`34 [128,1344,384,512]`、`21 [576,1344,384,512]`、`18 [1024,1344,320,288]`、`86 [1408,1344,320,288]`）合成真实日式二尺袖全宽振袖结构：上臂与外振袖袂 `272..276`/`256..260`、梅樱花 `283`/`266` 切线平滑连续（消除袖山肘部 V 型凹陷与阶梯折角），移除 `14` 条旧窄袖横向切断线与阴影条带（`278..282/27/28/261..265/15/19` 中性化），保留宽大深绯袖口空腔并将前袖口下沿柔化遮覆黑手套腕缘；同时通过 `sot[53]` `6` 个默认参数与 `motion_adapt.py` 全量振袖手型适配消除 `HAND_09` 叉腰爪与垂手 `HAND_01` 外翻，使 `DEFAULT` 与全部动作呈现自然垂手（`HAND_R/L_06`）与顺滑袖型。
- **像素保真**：袴区用原三角形重心插值从 `texture_00` 重采样，纹素密度与原 UV 框一致（`208` 框高 `924 px`，实施期按实际世界高度算出密度）。袴区与原袴 UV 区 `ΔRGB_mean <= 6.0`，褶皱与白色樱花纹逐像素保留。
- **袴摆覆盖足袋上沿**：同一网格内由贴图直接表现，足袋上沿只画在袴摆线以下。AC07 断言 `y > -1451` 区间内没有足袋像素露出在袴外。
- **蒙版**：实施期检查 `artMeshes` 蒙版引用里有没有以 `208/209/210` 为蒙版的网格。若有，因为 Cubism 蒙版按蒙版网格的贴图 alpha 生效，而袴区 alpha 原样保真，所以蒙版结果不变；`AC09` 的前后对比图会复核。

---

## 四、无头全动作校验、离线图集与独立只读检视台（R10, R11 / AC08..AC10）

### 4.1 数据流（默认设计值）

```mermaid
sequenceDiagram
    participant PY as "cubism_validate.py / render_sheets.py"
    participant JS as "jsc cubism_headless.mjs"
    participant CORE as "live2dcubismcore.min.js (Cubism Core 5.1.0)"
    participant FS as "classified/Megumin (只读) + task6_baseline (只读)"
    PY->>FS: "读取 .moc3 / .motion3.json / physics3.json / texture PNG"
    PY->>PY: "标准库 PNG 解码 -> /tmp RGBA 原始数据"
    PY->>JS: "subprocess: jsc -m cubism_headless.mjs -- job.json"
    JS->>CORE: "Moc.fromArrayBuffer + Model.fromMoc"
    loop "每个动作, 至少 10 fps 等间隔采样 (含首末帧)"
        JS->>JS: "求值曲线: linear / bezier / stepped / inverse stepped"
        JS->>CORE: "写 parameters.values / parts.opacities, model.update()"
        CORE-->>JS: "vertexPositions / renderOrders / opacities / dynamicFlags"
        JS->>JS: "NaN / 翻转 / 拉伸 / 遮挡统计, 可选软件光栅化"
    end
    JS-->>PY: "stdout JSON 统计 + writeFile 原始 RGBA 帧"
    PY->>PY: "断言 + 编码 PNG + 写 report.json"
```

- **已核实能力**：`forensics` 已用裸 `jsc` 跑通 Cubism Core `5.1.0` 的 `Moc.fromArrayBuffer` / `Model.fromMoc`；本作者实测 `jsc` 支持 `readFile(path, "binary")`（返回 `Uint8Array`），且 `btoa`、`writeFile` 都是 `function`。`writeFile` 写二进制的语义在 `T6-02` 首先实测；如果不支持，就退回 stdout base64 分块输出。
- **动作集（已核实清单）**：每套模型 `31` 个 `.motion3.json`（`19` 个 `00_*` + `9` 个 `20_Expression_*` + `3` 个 `bound*`）；BeastEars 多一个 `00_Excite_02`，Evening Dress 多一个 `102_めぐみん`（各 `32` 个）。R10 要求的范围是全部 `00_*` 与 `20_Expression_*`；`bound*` 和 `102_めぐみん` 作为附加样本一起跑（默认设计值）。
- **物理覆盖**：Core 不执行 `physics3.json`。所以每个采样帧再额外评估两种变体：把全部物理输出参数分别设到最小值和最大值，得到包络（默认设计值）。真实物理效果由检视台（pixi-live2d-display）目测复核。
- **淡入淡出**：忽略 `FadeInTime/FadeOutTime`，按满权重施加动作，属于最坏情况（默认设计值）。

### 4.2 AC08 断言阈值（默认设计值）

| 检查项 | 判据 |
|---|---|
| 数值 | 全部 drawable 顶点在所有采样帧上 `0` 个 NaN / Infinity |
| 翻转 | PartFoot 实三角形（默认姿态面积 `>= 0.5 px²`）的有向面积符号与默认姿态一致，翻转数 `0` |
| 拉伸 / 撕裂 | PartFoot 实边长与默认姿态的比值：rotation 父变形器 `∈ [0.80, 1.25]`；和服 warp 父变形器 `∈ [0.70, 1.45]` |
| 遮挡 | §3.2 遮挡表的相对 `renderOrder` 在全部帧上成立 |
| 接地（默认姿态） | `8` 套修补模型 + `Megumin_School_Outfit`（共 `9` 套）断言原始 `minY ∈ [-1813, -1783]`；`5` 套受 R03 SHA-256 锁定的原生全身款只如实输出 `min_y_default`，不强制该区间断言 |
| 和服外推带 | 全部动作帧（含物理包络变体）的脚底 `minY ∈ [-1840, -1755]`，且相邻采样帧之间的跳变 `<= 40 px` |
| 回归 | `6` 套未修补模型（School + `5` 套原生全身款）同样通过数值、翻转与遮挡检查 |

### 4.3 和服 warp 外推风险与决策门（估算值 + 默认设计值）

`ly ≈ -0.09..-0.10` 的外推在默认姿态下已被拟合验证（已核实），但动作中 warp 网格点的运动会被外推放大，袴片摆动时脚可能跟着「滑动」（估算值）。决策门：如果 §4.2 的和服外推带或拉伸阈值没有通过，**不得**擅自改父变形器索引（`parentDeformerIndices` 不在 R04 允许的字段内），而是带着 `report.json` 的数据回到用户 Hold-Point，二选一：(a) 修订 R04，允许把 `208/209` 改挂到不随袴摆动的祖先变形器（int32 原位修改，仍然零偏移）；(b) 接受实测的外推带并记录在案。

### 4.4 确定性离线图集（R11 / AC09，默认设计值）

| 输出 | 内容 | 版式 |
|---|---|---|
| `before_after_8.png` | 8 套模型默认姿态，修补前（`task6_baseline` 的 `.bak`）与修补后左右并排 | `4 × 2` 组，每格 `360×540` |
| `overview_14.png` | 14 套 KonoFan 模型默认姿态，统一缩放，合成画布时按每套模型施加视图空间纵向平移 `dy = -1798.0 - min_y_default` 使脚底统一对齐到画布接地线 `y = -1798.0`（不修改任何模型二进制），同时标出原始 `min_y_default`、`dy` 与 `[-1813, -1783]` 参考带 | `7 × 2`，每格 `300×450` |
| `motion_8x5.png` | 8 套修补模型 × `5` 个代表动作：`00_Wait_01`、`00_Happy_02`、`00_Skill_01`、`00_Skill_02`、`00_Shame_01`，取 `t = 0.5 × Duration` 那一帧 | `8` 行 × `5` 列，每格 `240×360` |
| `report.json` | 14 套模型的原始 `min_y_default`、视图接地平移量 `floor_align_dy`、`ΔRGB_mean`、调色板采样、AC08 统计、文件 SHA-256 | JSON |

- **6 套未修补模型的原始接地基线（已核实，`verifier` board `#22` 裸 `jsc` + Core `5.1.0` 可见 drawable 实测）**：`Megumin_School_Outfit` `-1797.6`、`Megumin_Pajamas` `-1793.5`、`Megumin_Maid_Matching_Pose` `-1786.2`、`Megumin_Cafe_Worker` `-1773.1`、`Megumin_Evening_Dress_Star_Show` `-1779.3`、`Megumin_Legendary_Adventurer` `-1764.9`。后 `3` 套原生全身款略高于 `-1783` 且受 R03 SHA-256 锁定不可改动，因此 `AC09` 只对 `8` 套修补模型 + `Megumin_School_Outfit` 断言原始 `min_y_default ∈ [-1813, -1783]`；`5` 套原生全身款只如实记录 `min_y_default` 并通过视图平移 `dy = -1798.0 - min_y_default` 在总览图（及 Task 7 全身镜头取景）中对齐同一接地线。
- 光栅化在 `cubism_headless.mjs` 里完成（JIT 足够快，不依赖 numpy）：按 `renderOrder` 绘制，双线性纹理采样，Normal / Additive / Multiplicative 三种混合，蒙版按 alpha 近似处理。浮点结果先量化到 `uint8` 再交给 Python 编码 PNG，两次运行 SHA-256 一致（AC09）。离线图只用于审阅和对比，视觉上的最终标准是检视台。
- 运行前后用 `lsof -nP -iTCP:8790 -sTCP:LISTEN` 与 `:18761` 记录 PID，两者应不变（AC09/AC11）。

`report.json` 结构示例（默认设计值）：

```json
{
  "task": "task6",
  "generated_by": "tools/task6/render_sheets.py",
  "floor_band": [-1813, -1783],
  "floor_target_y": -1798.0,
  "models": [
    {
      "id": "Megumin_Standard",
      "patched": true,
      "assert_floor_band": true,
      "min_y_default": -1797.6,
      "floor_align_dy": -0.4,
      "delta_rgb_mean": 0.0,
      "palette_checks": {"bandage": true, "stocking": true, "boot_shaft": true, "boot_cuff": true},
      "ac08": {"frames": 0, "nan": 0, "flipped": 0, "stretch_violations": 0, "order_violations": 0}
    }
  ],
  "ports_untouched": {"8790": true, "18761": true}
}
```

（示例中的数值只表示格式，实际数值由 `T6-06` 实测产生。）

### 4.5 独立只读检视台（R11 / AC10，默认设计值）

- **端口**：`127.0.0.1:8796`，只绑定回环地址。启动前若该端口已被占用就直接退出，并在代码里硬性拒绝 `8790`、`18761`；不读写 Studio 运行数据，不与 `:8790` / `:18761` 交互。启停步骤见 [runbook.md](runbook.md)。
- **路由白名单**：只允许 `GET` / `HEAD`。
  - `/` → `tools/task6/preview/index.html`；`/preview/*` → `tools/task6/preview/` 下的 `.html` / `.mjs` / `.css`；
  - `/vendor/{live2dcubismcore.min.js,pixi.min.js,cubism4.min.js}` → Studio `vendor/` 只读文件；
  - `/api/models` → 14 套模型清单 JSON（由目录扫描得到）；
  - `/models/<模型目录名>/...` → `classified/Megumin/<分类>/<模型目录名>/` 下后缀为 `.moc3`、`.model3.json`、`.physics3.json`、`.motion3.json`、`.png` 的文件；
  - `/baseline/<模型目录名>/model.model3.json` → 现场生成的 JSON，指向 `/baseline/<模型目录名>/moc`（只读返回 `task6_baseline` 中的 `.moc3.bak`）和原 `texture_00`，用于前后切换；
  - `/review/*.png` → `data/task6_review/` 下的 PNG。
  - 其余一律 `404`：dotfile、`.env`、`.bak` 直链、`%2e%2e` / `..` 路径穿越、`/data/*`。
- **工作台功能**：14 套模型下拉切换；Before/After 切换；`5` 个代表动作快捷键 + 全部动作下拉；接地线与 `[-1813, -1783]` 参考带叠加；网格线框开关；物理开/关；前端 canvas 截图下载（服务端零写入）。`workbench.mjs` 不放进 Studio `js/`，因此 `js/` 仍然恰好 `8` 个文件。
- **实拍**：宿主机 Chrome 窗口 `1440×900`，依次加载 14 套模型，控制台错误、网络失败、非预期 `4xx/5xx` 均为 `0`；截图归档为 `data/task6_review/chrome_1440x900.png`。

---

## 五、异常处理、回滚与既有测试锚点兼容（R02, R03, R13 / AC01, AC02, AC11）

### 5.1 异常与回滚（默认设计值）

| 场景 | 处理 | 规则 / AC |
|---|---|---|
| 解析器算出的偏移与 §3.1 取证表不一致 | 中止，不写盘，报告差异 | R04 / AC03 |
| `assert_zero_shift` 失败或 Core 自检加载失败 | 丢弃临时文件，原文件保持不变 | R04 / AC03 |
| 已写入的模型事后被发现有问题 | 按 [runbook.md](runbook.md) §3 从 `task6_baseline` 恢复单个模型（`.moc3` + `.model3.json`），新增的 `texture_01.png` 不删除，而是归档到 `Megumin_Live2D_Studio/data/backups/task6_rollback/<模型>/texture_01.<时间戳>.png`（只归档不删除原则），恢复后比对 SHA-256 | R02 / AC01 |
| 需要整体回滚 | 恢复 `16` 份模型文件 + c001 `19` 个文件，逐项 SHA-256 复核；`3` 份测试文件只有在 runbook 中设置 `RESTORE_TESTS = True` 时才恢复（默认 `False`，因为 `.git` 断言对齐与模型修补相互独立）；c001 也能从只读根目录 `c001_f_costume_kouma_minimal.zip` 取回 | R02, R03 / AC01, AC02 |
| `ΔRGB_mean > 6.0` | 只重跑 `seam_calibrate.py` 和羽化步骤，不放宽阈值 | R09 / AC03 |
| 调色板采样超出阈值 | 回到 `texture_synth.py` 重新量化或重绘槽位 | R05..R08 / AC04..AC07 |
| 常服系 `AC09`/`AC10` 视觉审阅发现大腿遮挡垂手，或 `AC08` 遮挡断言失败 | 常服垂手遮挡启用 §2.5 备用值 `430 -> 360`（手臂同步移入 §3.2「之上」列）并复跑 `AC03`/`AC08`；其他模型遮挡异常需修订 §2.5/§3.2 后复跑 `AC03`/`AC08` | R04, R10, R11 / AC03, AC08, AC09, AC10 |
| 和服外推不稳定 | 走 §4.3 决策门，交给用户裁定 | R08, R10 / AC07, AC08 |
| `viewer/serve.py` L20 的 `04_Other_Source_FullBody` 标签悬空 | 已核实该文件是只读锚点；历史预览台的标签悬空不影响任何运行路径，按 R01 不修改 | R01, R03 / AC02 |
| `classified/` 被 `.gitignore` 忽略 | 已核实；模型改动不受 Git 追踪，回滚只依赖 `task6_baseline` | R02 / AC01 |
| `:8790` / `:18761` 意外中断 | Task 6 不重启、不重载这两个服务；如有中断，按 [doc/task5/runbook.md](../task5/runbook.md) 恢复，并在 `checklist.md` 如实记录 | R13 / AC11 |

### 5.2 既有测试锚点兼容（已核实 + 默认设计值）

- **`46` 处只读锚点**（已核实）：`READONLY_39_ANCHORS`（`test_task4` L118-158）+ `TASK5_NEW_READONLY_ANCHORS`（`test_task5` L55-63，`7` 个），断言位于 `test_task5` L321-325；当前 `0` 处不匹配。`classified/` 下只锁 School_Outfit 的 `4` 个文件（`.moc3`、`.model3.json`、`00_Skill_01`、`00_Skill_02`）。`8` 套目标模型和 c001 都不在锚点内，`README.md`、`doc/project-config.md` 也没有被哈希锁定。所以模型修补不需要对齐任何锚点。
- **规划前基线（已核实）**：用户已 `git init`（HEAD `eea6243`），所以全量单测是 `134/137`，失败的只有 `test_task3:215`、`test_task4:217`、`test_task5:292` 三处 `.git` 不存在断言；`doc/task5/tasks.md` 的 `T5-00` 也因同一断言退出码为 `1`。这不是 Task 6 造成的。
- **`T6-07` 对齐方案（board `#8` 裁定 + board `#13`）**：
  1. 先在 `T6-01` 把这 `3` 份测试文件备份进 `task6_baseline`。
  2. 三处断言改为保留原意图、不削弱的等价约束：允许用户在仓库根初始化 `.git`；同时断言 Studio 内没有嵌套 `.git`，且 `.gitignore` 仍精确包含 `.env`、`classified/`、`Megumin_Live2D_Studio/data/backups/` 和 `Megumin_Live2D_Studio/data/*.sqlite3`（继续保护密钥、资产和记忆库）。断言条数与用例数不减。
  3. `test_task5` 同步两处模块常量：`UNTOUCHED_6_TEST_SHA256` 换成 `test_task3` 的新哈希；`ALIGNED_LEGACY_METHODS["test_task4_exhausted_and_audio_dynamics.py"]` 追加 `test_01_stdlib_only_ast_workspace_boundaries_and_39_readonly_anchors`，否则 `test_ac12`（L351）会失败。
  4. 其余 `7` 份测试 SHA-256 零改动；`build_model_metadata` 的 School `19/9` 断言不受影响。
  5. 双 Python 全量 `>= 137` 全绿（含 `test_task6_leg_graft.py`），`8/8` 裸 `jsc -m` 全绿，正式 `data/memory.sqlite3` 的 `integrity_check` 与逐表逻辑哈希不变。
- **`T6-00` 门禁**：不再断言 `.git` 不存在，改为断言 `eea6243` 仍在 HEAD 历史中、Task 6 没有产生 commit/push（ops-author 实现，见 [tasks.md](tasks.md)）。

---

## 六、Task 7 已确认架构路线图锁定（R12 / AC12）

本章是 Task 7 的唯一规格输入。Task 6 只归档规格，不实现。下列每条都是用户已确认的需求；表中的具体参数为默认设计值，待 Task 7 规划时细化。

### 6.1 衣橱：14 个 KonoFan 模型 → 11 套主服装（用户确认）

| 衣橱编号 | 主服装 | 承载模型 |
|---|---|---|
| 1 | 常服（统一入口，3 槽配饰） | `Megumin_Standard`、`Megumin_No_Hat_or_Cape`、`Megumin_Standard_Eyepatch`、`Megumin_Standard_BeastEars_Variant` |
| 2 | 红魔校服 | `Megumin_School_Outfit` |
| 3 | 冬装 | `Megumin_Winter_Outfit` |
| 4 | 泳装 | `Megumin_Swimsuit` |
| 5 | 浴巾 | `Megumin_Bath` |
| 6 | 睡衣 | `Megumin_Pajamas` |
| 7 | 咖啡店员 | `Megumin_Cafe_Worker` |
| 8 | 晚礼服 | `Megumin_Evening_Dress_Star_Show` |
| 9 | 传说冒险者 | `Megumin_Legendary_Adventurer` |
| 10 | 女仆 | `Megumin_Maid_Matching_Pose` |
| 11 | 新年和服袴装 | `Megumin_New_Year_Kimono` |

`4` 个常服模型合并为 `1` 套，所以 `14 − 4 + 1 = 11`。

### 6.2 常服 3 槽配饰状态机（用户确认）

默认从裸基底开始：`无帽 + 无披风 + 无眼罩`。三个槽位：`Headgear`（`none` ↔ `wizard_hat`、`none` ↔ `beast_ears`；魔导帽与兽耳互斥，禁止 `wizard_hat` 与 `beast_ears` 之间直接跳变，必须先经过 `none`）、`Cape`（`off` ↔ `on`）、`Eyepatch`（`off` ↔ `on`）。三个槽位彼此独立并发。

```mermaid
stateDiagram-v2
    [*] --> StandardOutfit
    state StandardOutfit {
        [*] --> HG_none
        HG_none --> HG_wizard_hat : equip wizard_hat
        HG_wizard_hat --> HG_none : remove wizard_hat
        HG_none --> HG_beast_ears : equip beast_ears
        HG_beast_ears --> HG_none : remove beast_ears
        --
        [*] --> Cape_off
        Cape_off --> Cape_on : wear cape
        Cape_on --> Cape_off : remove cape
        --
        [*] --> Eyepatch_off
        Eyepatch_off --> Eyepatch_on : wear eyepatch
        Eyepatch_on --> Eyepatch_off : remove eyepatch
    }
```

槽位迁移的纯函数契约（默认设计值；Task 7 实现时作为零依赖 ESM，可用裸 `jsc -m` 测试）：

```js
export const DEFAULT_STANDARD_SLOTS = Object.freeze({ headgear: 'none', cape: 'off', eyepatch: 'off' });

const EDGES = Object.freeze({
  headgear: Object.freeze({ none: ['wizard_hat', 'beast_ears'], wizard_hat: ['none'], beast_ears: ['none'] }),
  cape: Object.freeze({ off: ['on'], on: ['off'] }),
  eyepatch: Object.freeze({ off: ['on'], on: ['off'] }),
});

export function planSlotTransition(state, slot, target) {
  const edges = EDGES[slot];
  if (!edges || !(state[slot] in edges)) return { ok: false, steps: [], reason: 'unknown_slot' };
  if (state[slot] === target) return { ok: true, steps: [], reason: 'noop' };
  if (edges[state[slot]].includes(target)) return { ok: true, steps: [{ slot, from: state[slot], to: target }], reason: 'direct' };
  if (slot === 'headgear' && target !== 'none' && edges.none.includes(target)) {
    return { ok: true, steps: [{ slot, from: state[slot], to: 'none' }, { slot, from: 'none', to: target }], reason: 'via_none' };
  }
  return { ok: false, steps: [], reason: 'forbidden' };
}
```

- 用户要求「把魔导帽换成兽耳」时，执行 `wizard_hat -> none -> beast_ears` 两步（中间帧可以播放摘帽动作），而不是直接跳变。
- **承载映射（待 Task 7 取证，估算值）**：要实现任意槽位组合，需要按部件（Part）清单选一个包含所需部件超集的承载模型，再用 Part opacity 隐藏不需要的部件（例如兽耳只存在于 BeastEars 模型）。具体部件 ID 和组合可行性必须在 Task 7 规划时只读取证；组合不可行时，规划中要如实列出，不能虚构。

### 6.3 其余已确认规格（用户确认；参数为默认设计值）

| 规格 | 设计要点 |
|---|---|
| 每套服装专属二阶物理链 Profile | 扩展 `js/physics-engine.js`：`PHYSICS_PROFILES[outfitId]` 声明该服装存在的 DOF（帽、披风、裙、斗篷、袖、袴、发等）与 `zeta/freq/inertia/chain` 系数；切换模型时用 Task 5 的 `bindParamMap()` 重新绑定 `Int16Array` 参数索引，用 `Uint8Array` 掩码屏蔽缺失 DOF，稳态零逐帧堆分配（沿用 Task 5 实测 `0.0016ms/帧` 的 TypedArray 零 GC 架构） |
| 开放 `00_Excite_02` 与 `102_めぐみん` | 已核实这两个文件只分别存在于 BeastEars 与 Evening Dress 模型。Task 7 把动作池改为按模型生成：导演引擎（`choreography-director.js`）与 `🧪 动作预演` 试演台在对应服装下解锁这两个动作；School 的 `19` 动作 / `9` 表情元数据契约保持不变 |
| 全身 / 半身镜头切换按钮 | 舞台增加 `全身 / 半身` 切换按钮；全身模式直接复用 Task 6 `report.json` 的逐模型 `min_y_default` 与视图纵向平移 `dy = -1798.0 - min_y_default` 做统一脚底基线取景，半身模式取头顶到腰带；切换用 `>= 250ms` 的缓动 |
| 换装时立即打断当前语音 | 换装请求先调用 Task 5 的 `DialogueController.interrupt()`（取消流读取、中止预取、`finalizeStreamContinuation`、停止音频总线、递增 `turnId`），再执行换装 |
| 多组可选换装特效 | 预设：`crimson_magic_circle`（红魔魔法阵 + 红金粒子）、`starry_smoke`（星光烟雾）、`flame_burst`（爆焰）、`petal_swirl`（花瓣旋风）、`none`。粒子对象池零 GC；总时长约 `900ms`，在 `350ms` 特效峰值时换模型以遮住加载闪烁（估算值）；可选 WebAudio 合成提示音（不引入音频素材，默认关闭），用户在工作台自由挑选 |
| AI 实时感知服装与配饰状态 | 每轮把 `[当前装扮] outfit=… headgear=… cape=… eyepatch=…` 注入 `L0` 动态上下文（Task 5 `chat_stream(dynamic_context=…)`），并在 `L1` 记录最近一次换装事件 |
| 结构化 `costume_action` 输出 | 在回复 JSON 顶层与 `segments` 平级新增可选字段 `costume_action`（不改变 Task 5 的段校验器）；流式时随 `done` 事件下发 |
| `90%–100%` 傲娇害羞照换 + 情境自主换装 | 用户明确要求换装时，提示词约束模型以傲娇、害羞的语气照换，照换率目标 `90%–100%`（Task 7 用 `>= 20` 条请求评测集验证）；偶尔嘴硬拒绝后，下一次再要求必须照换。自主换装由语境触发（如海边 → 泳装、新年 → 和服、睡前 → 睡衣），冷却 `>= 10 min`，且每 `3` 轮最多 `1` 次（默认设计值） |

`costume_action` 结构示例（默认设计值）：

```json
{
  "segments": [
    {"ja": "べ、別に着替えたかったわけじゃないですからね！", "zh": "我、我才不是想换衣服呢！", "emotion": "shy", "lang": "ja", "intensity": "mid", "flavor": "flustered"}
  ],
  "costume_action": {
    "type": "change",
    "outfit": "standard",
    "slots": {"headgear": "wizard_hat", "cape": "on", "eyepatch": "off"},
    "trigger": "user_request",
    "compliance": "comply_shy",
    "vfx": "crimson_magic_circle"
  }
}
```

### 6.4 配置记录

已核实 `doc/project-config.md` 没有被任何测试或门禁哈希锁定，所以由 ops-author 直接更新其中过时的「未初始化 Git」描述、`classified/` 的 Task 6 限定授权范围和 Task 7 路线摘要（board `#8`）。本章与 `doc/handoffs/2026-12-12-task6-plan-finalized.md` 同步记录同一份 Task 7 规格（AC12 按 `8` 类关键词校验）。

---

## 七、三态事实区分总表（AC00）

| 类别 | 内容 | 依据 |
|---|---|---|
| 已核实代码/资产事实 | `.moc3` v2 结构（SOT `102` 项、CountInfo `23` 项）、School 参考补丁 `2164 B` / `5` 个 section、`xys` 按 `64 B` 对齐 | board `#11` §A |
| 已核实代码/资产事实 | 8 套模型的文件名、字节、PartFoot 网格 ID、`v/idx`、DO/RO、全部偏移、父变形器与仿射/warp 拟合系数、遮挡关系 | board `#11` §B/§C |
| 已核实代码/资产事实 | `texture_00` 接缝采样色与原 UV 像素框；和服 `208/209/210` 就是袴片且没有足部几何 | board `#11` §C/§D |
| 已核实代码/资产事实 | `46` 处锚点只锁 School 的 `4` 个 `classified/` 文件；`README.md`、`doc/project-config.md` 未锁定；`134/137` 基线与三处 `.git` 断言；`ALIGNED_LEGACY_METHODS` / `UNTOUCHED_6` 联动 | board `#7`、`#8`、`#11` §E、`#13` |
| 已核实代码/资产事实 | Studio `.py` AST 标准库扫描、`js/` 恰好 `8` 个、根目录禁止 `data/`；宿主机 `python3` `3.14.6` 无 numpy/PIL；`jsc` 有 `readFile(…, "binary")` / `btoa` / `writeFile` | 测试源码 + 本作者实测 |
| 已核实代码/资产事实 | `8` 套模型 `Textures` 只有 `texture_00`；每套 `31` 个动作文件，BeastEars 有 `00_Excite_02`、Evening Dress 有 `102_めぐみん`；c001 共 `19` 个文件 | 本作者只读复核 |
| 已核实代码/资产事实 | `6` 套未修补模型默认姿态可见 drawable `minY`：School `-1797.6`、Pajamas `-1793.5`、Maid `-1786.2`、Cafe_Worker `-1773.1`、Evening_Dress `-1779.3`、Legendary_Adventurer `-1764.9`（后 `3` 套在 `[-1813, -1783]` 之外且受 R03 锁定） | `verifier` board `#22`（裸 `jsc` + Core `5.1.0`） |
| 默认设计值 | 工具路径 `tools/task6/`、检视台端口 `8796`、审阅包路径与文件名、`3 × N` / `2 × N` 网格规划、UV 世界坐标映射、`drawOrder` 不改与视觉审阅触发的常服备用值 `430 -> 360`、总览图与 Task 7 镜头纵向平移 `dy = -1798.0 - min_y_default` | §1.2、§2.4、§2.5、§4.4、§4.5、§6.3 |
| 默认设计值 | 选项 A / `W2` / 赤脚 / 足袋草履的未核实色值、调色板阈值 `ΔRGB_mean <= 10.0`、亮度不对称阈值 `200 / 110`、`8 px` 出血带、`24 texel` 羽化、校正幅度上限 | §3.3 |
| 默认设计值 | AC08 阈值（拉伸 `[0.80, 1.25]` / `[0.70, 1.45]`、和服外推带 `[-1840, -1755]`、跳变 `<= 40 px`）、`>= 10 fps` 采样、物理包络、`8×5` 动作清单与 `t = 0.5 × Duration` | §4.1、§4.2、§4.4 |
| 默认设计值 | Task 7 特效预设名、时序、冷却与频率、`costume_action` 字段结构 | §6.3 |
| 估算值 | 全量压测耗时（约 `14 × 31` 个动作 × 平均 `50..70` 帧 × `3` 种物理变体，裸 `jsc` 预计 `5..15 min`）；单张图集渲染 `< 2 min` | 实施期实测 |
| 估算值 | 和服外推在动作下的脚部滑动幅度；`210` 后摆延伸约 `50 px`；特效峰值 `350ms` | §3.7、§4.3、§6.3 |
| 估算值 | 首版贴图能否一次让用户满意（预计 `1..2` 轮返工）；Task 7 承载模型的部件组合可行性 | `AC10` 反馈；Task 7 取证 |

---

## 八、阶段、规则与 AC 交叉索引

| 阶段 | 内容 | 规则 | AC |
|---|---|---|---|
| `T6-00` | 五文件方案、Task 7 路线图锁定、`AC00` 门禁 | R01, R12, R14 | AC00 |
| `T6-01` | `task6_baseline` `38` 项备份、c001 删除 | R01, R02, R03 | AC01, AC02 |
| `T6-02` | 零偏移修补器、接缝色差标定器、无头 Cubism Core 校验器 | R04, R09 | AC03 |
| `T6-03` | 常服 4 形态选项 A 补腿 | R05 | AC04 |
| `T6-04` | 冬装 `W2` 补腿与遮挡核验 | R06 | AC05 |
| `T6-05` | 泳装/浴巾赤脚、和服足袋草履 | R07, R08 | AC06, AC07 |
| `T6-06` | 14 套全动作压测、三张图集、`:8796` 检视台实拍 | R10, R11 | AC08, AC09, AC10 |
| `T6-07` | 双 Python 全量回归、三处 `.git` 断言对齐、现网零干扰、用户 Hold-Point 与交接 | R12, R13, R14 | AC11, AC12 |
