# Task 12：惠惠桌宠看图陪伴短时/长时记忆打通、L4 超级模式与边缘交互缺陷闭环 技术设计

本设计对应 [spec.md](spec.md) 中的 `R01..R12` 与 `AC00..AC11`，并与 [tasks.md](tasks.md)（`T12-00..T12-07`）和 [checklist.md](checklist.md) 严格对齐。文中所有技术结论均显式区分 **`[已核实代码事实]`**、**`[默认设计值]`** 与 **`[估算值]`** 三态标记。

---

## 1. 实证根因复盘与架构总览

### 1.1 看图/看屏主动吐槽“前后失忆 + 每次重问‘啊，在看足球吗？’ + 记忆割裂”三段根因

- **`[已核实代码事实]` 根因一：`HydrogenVisionClient.analyze_images` 逐帧孤立无前序观察脉络**（[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py) 第 `2467-2550`、`8943-8954` 行）：
  - `analyze_images` 仅接收单帧附件与 `user_question = ev_ctx`（例如 `"IINA 高频画面变化（帧差约 28%）"`），完全不知道 `20~35s` 前刚刚识别过“这是一场足球比赛直播”。因此 `gemini-4-hydrogen` 每一帧都从头做宏观场景定性（“画面是一场足球赛绿茵场……”），直接诱导下游台词模型反复发出初见破冰提问。
- **`[已核实代码事实]` 根因二：`AgentBrain.generate_proactive_segments` 调用 `client.chat(..., context_messages=None)` 且零 LTM 召回**（[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py) 第 `8848-9025` 行）：
  - 主动吐槽生成时既未传入 `self._store` 的近期对话上下文，也未传入前几次主动吐槽自己刚刚说过的话，更未调用 `self._consolidator.build_turn_memory_context(...)`。对 LLM 而言，每一次看图吐槽都是“失忆状态下的第一次开口”，必然高频复读“啊，在看足球吗？”。
- **`[已核实代码事实]` 根因三：未点击气泡的主动吐槽 `120s` 后彻底蒸发，既不进常规聊天短时记忆，也不进 LTM 归档**（[realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py) 第 `594-603` 行、[server.py](../../Megumin_Live2D_Studio/server.py) 第 `2935-2960`、`3898-3905`、`3367-3407` 行）：
  - `RealtimeHub._emit_proactive` 仅把吐槽保存在内存字典 `_active_proactive_contexts`（`PROACTIVE_CONTEXT_TTL_S = 120.0`）；
  - `server.py` 仅当用户在 `120s` 内显式点击气泡携带 `proactive_reply_to_id` 回复（`has_stitched == True`）时，才把该条吐槽写入 `SQLiteMemoryStore` 并进入 `consolidator.enqueue_turn_archive`；
  - 用户安静看球/打游戏不逐条点气泡时：① 几分钟后直接打字聊天，`_prepare_chat_turn_context` 对刚才的连续看屏吐槽一无所知；② `memory_ltm.sqlite3` 的 `memory_turn_archive` 永远收不到陪伴记录，L2 睡眠整合无法沉淀“陪用户看球赛”的长时记忆。
- **`[已核实代码事实]` 受锁约束**：[memory_store.py](../../Megumin_Live2D_Studio/memory_store.py) 位于 `122` 处只读 SHA-256 锚点内，其 `MAX_WINDOW_TURNS = 25` 不可改动；若在高频看图（尤其 `L4` 超级模式）下把每句吐槽直接 `store.append_turn(...)`，不到 `10` 分钟就会把用户 `25` 轮真实聊天记录全部挤出 `memory.sqlite3`！因此必须在 `AgentBrain` 层设计**滚动内存短时记忆 + 情节聚类防刷屏归档**双层架构（覆盖 `R01, R03, R04, R05` / `AC01..AC04`）。

### 1.2 `L4` 超级模式（极速连拍看图）全链路阻塞点与行号预算

- **`[已核实代码事实]` [realtime_hub.py](../../Megumin_Live2D_Studio/realtime_hub.py) 行数硬锁**：当前为 `775` 行，门禁要求严格 `< 800` 行（仅余 `24` 行裕度）。因此 `realtime_hub.py` 仅做最小状态集与回调接线（`[估算值]` 净增 `<= 10` 行，总行数 `<= 785` 行），复杂记忆与聚合逻辑全部内聚在 [agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)。
- **`[已核实代码事实]` 阻碍“上一句刚完立即开下一张图”的四道既有节流阀**：
  1. `ScreenWatchMode` 轮询与冷却（[PetContracts.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetContracts.swift) 第 `210-275` 行）：`L3` 轮询 `8s`、冷却 `32s`；
  2. 本地与服务端回合后静默窗：`PetBusyState.isBusy(now:quietSeconds:)`（`PetContracts.swift:1206`）与 `RealtimeHub._proactive_quiet_after_turn_s`（`realtime_hub.py:135, 502`）均强制 `12.0s` 静默期；
  3. 像素帧差门槛（[ScreenPerceptionEngine.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift) 第 `1375-1415` 行）：`L3` 要求 `frameDiff >= 0.14` 才触发 `visual_change`，战术远景或慢镜头会被静默跳过；
  4. 播音未结束重入风险：若在上一句 TTS 仍在播放（`audio_playing == True`）时抢发下一帧 `/api/proactive/trigger`，服务端会因 `check_p2_busy_reason() == "busy"` 直接丢弃或前端 `_playAuxiliarySegments` 自断上一句半截语音。因此 `L4` 必须采用**完结事件驱动单飞续拍（Completion-Driven Single-Flight Chaining）**（覆盖 `R06, R07` / `AC05, AC06`）。

### 1.3 Task 11 Review 五项边缘缺陷精确坐标

- **`[已核实代码事实]` `P1-A`**（`PetPanelController.swift:269-280, 1285-1315`、`style.css`）：`charW >= 364pt` 时 `panelOriginX` 跟随 `stageOrigin.x` 探出屏幕外达 `-117.6pt`，导致居中于 `--pet-char-center-x` 的 `340px` 输入框与 `336px` 气泡/确认卡最多出屏 `52.4~77.6pt`；而 `charW < 364pt` 时又对 `panelOriginX` 硬钳位在屏幕内，造成 `charW = 364pt` 跳变与小尺寸人物肩部距屏边 `35~79pt` 空气垫（覆盖 `R08` / `AC07`）。
- **`[已核实代码事实]` `P1-B`**（`AlphaHitMaskTracker.swift:265-282`、`PetPanelController.swift:614-649`）：缩放/翻转后 `evaluate` 仍读旧 `snap.stageRect`（滞后 `16~250ms`），且拖拽中仅平移 `panel.frame`、松手才重算 `applyCharacterStageFrame` 引发水平跳动（覆盖 `R09` / `AC08`）。
- **`[已核实代码事实]` `P2-A`**（`index.html:8543-8550`）：点击 `#petBubbleCard` 未校验 `petViewState.bubbleIsProactive`，点击 `"⚠️ 需要录屏权限"` 等瞬态报错气泡会误绑 `120s` 内残留的 `activeProactiveId`（覆盖 `R10` / `AC09`）。
- **`[已核实代码事实]` `P2-B`**（`PetPanelController.swift:229-253`）：`charH ∈ [778, 809]pt` 双脚贴底时 `panelMinY < 0` 且面板总高被 `maxScreenH = 949pt` 封顶，帽顶在面板内实际顶部余量仅 `190~208pt < 228pt`，但原判断只看屏幕绝对 `screenHatTopY` 未看封顶后面板余量，导致 `210px` 双卡顶部被裁切约 `20px`（覆盖 `R10` / `AC09`）。
- **`[已核实代码事实]` `P2-C`**（`README.md:15, 53-55`）：中部目录表仍停留在 Task 10 的 `74` 项 Swift 单测与 `228/228`，漏列 `suite_task11_pet_ux.py` 与 `doc/task11/`（覆盖 `R12` / `AC11`）。

### 1.4 端到端数据流与完结驱动架构图

```mermaid
flowchart TD
    subgraph NativePet["macOS 原生桌宠 (Megumin_Desktop_Pet)"]
        Menu["右键菜单 / 状态栏菜单 (L0..L4)"]
        WarnAlert["L4 每次必弹高耗 Token 确认框"]
        Engine["ScreenPerceptionEngine (L1..L3 定时 + L4 完结驱动连拍)"]
        Panel["PetPanelController (连续贴边 + UI 屏幕安全包络 + 防顶裁切)"]
        Hit["AlphaHitMaskTracker (liveStageRectOverride 0ms 同步投影)"]
    end

    subgraph WebPet["Web 桌宠视图 (?mode=pet / index.html)"]
        Bubble["#petBubbleCard (bubbleIsProactive 防串台 + L4 高耗警示)"]
        Cards["340px 输入框 / 336px 气泡与 L2 卡 (--pet-ui-center-x 屏内钳位)"]
        AudioSync["reportAudioPlayingState (4s 心跳 + true->false 落边通知)"]
    end

    subgraph Backend["Studio 后端 (realtime_hub + agent_brain + server)"]
        Hub["RealtimeHub (L4 0s 静默窗豁免 + on_proactive_emitted 回调)"]
        RollMem["ProactiveSessionMemory (K=8, TTL=1800s 滚动短时记忆 + 开场去重)"]
        Vision["HydrogenVisionClient (注入 <=3 条前序画面脉络聚焦增量)"]
        ChatBridge["server._prepare_chat_turn_context (免点气泡共享近期看屏记忆)"]
        Coalescer["ProactiveEpisodeCoalescer (满5条/切场景/L0/180s 聚合防刷屏)"]
        LTM["memory_ltm.sqlite3 (enqueue_turn_archive -> L1 FTS5 + L2 睡眠整合)"]
        STM["memory.sqlite3 (未穿插发言最多 2 轮陪伴摘要, 保护 25 轮对话)"]
    end

    Menu -->|"点击 L4"| WarnAlert
    WarnAlert -->|"确认开启"| Engine
    WarnAlert -->|"确认开启"| Bubble
    Engine -->|"上传帧 + POST /api/proactive/trigger"| Hub
    Hub -->|"生成前拉取滚动记忆"| RollMem
    RollMem -->|"prior_observations"| Vision
    Vision -->|"增量画面观察"| Hub
    Hub -->|"实际播发 proactive_utterance"| RollMem
    RollMem -->|"入队未缝合吐槽"| Coalescer
    Coalescer -->|"全量聚合批次"| LTM
    Coalescer -->|"连续 <=2 轮限额"| STM
    RollMem -->|"1800s 内未缝合摘录"| ChatBridge
    Hub -->|"SSE proactive_utterance"| WebPet
    AudioSync -->|"isSpeaking: true -> false"| Engine
    Panel -->|"同步舞台归一化矩形"| Hit
    Panel -->|"viewportLayoutChanged"| Cards
```

---

## 2. 组件职责与详细接口设计

### 2.1 看图/看屏短时记忆连续性与防复读引擎（`R03, R04` / `AC02, AC03`）

1. **数据结构 `ProactiveMemoryEntry` 与 `ProactiveSessionMemory`（[agent_brain.py](../../Megumin_Live2D_Studio/agent_brain.py)）**：
   - **`[默认设计值]`** 滚动窗口上限 `PROACTIVE_ROLLING_MAX_ITEMS = 8`，短时记忆有效期 `PROACTIVE_SHORT_TERM_TTL_S = 1800.0`（`30` 分钟），传给视觉模型的前序观察条数 `PROACTIVE_VISION_PRIOR_MAX = 3`。
   - 字段定义：`utterance_id: str`、`created_at: float`、`screen_mode: str`、`event_type: str`、`app_name: str`、`bundle_id: str`、`category: str`、`scene_key: str`（`f"{bundle_id or app_name}:{category}".lower()`）、`visual_gist: str`（脱敏单行 `<= 160` 字）、`spoken_zh: str`（脱敏合并台词 `<= 180` 字）、`dominant_emotion: str`、`stitched: bool = False`、`coalesced: bool = False`。
2. **仅在确认播发后入账（防止被 Busy 丢弃的废稿污染记忆）**：
   - `generate_proactive_segments` 在返回 `(segments, meta)` 时，将本轮解析出的 `visual_gist`、`app_name`、`bundle_id`、`category` 附在 `meta["proactive_memory_candidate"]` 中（此时**不**写入滚动缓冲）；
   - `RealtimeHub._emit_proactive` 在二次 `check_p2_busy_reason` 通过、真正生成 `utterance_id` 并广播 `proactive_utterance` 时，调用 `self._on_proactive_emitted(record)` -> `agent_brain.commit_proactive_utterance(...)` 原子写入 `ProactiveSessionMemory` 与 `ProactiveEpisodeCoalescer`。
3. **双层防重复“啊，在看足球吗？”机制**：
   - **第一层（视觉增量提示）**：`HydrogenVisionClient.analyze_images` 新增关键字参数 `prior_observations: Sequence[str] = ()`（`100%` 向后兼容既有调用）。当同一 `scene_key` 在 `900s` 内存在前序 `visual_gist` 时，在视觉 Prompt 末尾追加：
     `近期已观察画面脉络（请勿重复定性已知大背景，重点描述本帧相对前序画面的新进展、新细节、比分/台词/状态变化）：1. ...`（总长封顶 `420` 字）。
   - **第二层（人设续接 Prompt + 确定性开场去重守卫）**：
     - `generate_proactive_segments` 从 `self._store.get_context_messages(max_turns=3)` 读取最近 `<= 6` 条真实对话消息作为 `context_messages`，从 `self._consolidator.build_turn_memory_context(query_text=..., max_chars=600)` 读取本地轻量长时记忆块，并在 `dyn_lines` 注入 `[近期连续看屏陪伴短时记忆]`（含最近 `<= 6` 条时间差、画面摘要与惠惠自己刚说过的 `spoken_zh`）以及硬指令：**若当前仍处同一应用/场景连续陪伴中，严禁再次使用前几句已出现过的破冰确认问句（如“啊，在看XX吗？”“是在玩XX吗？”），必须直接点评最新画面变化或接着刚才的话题往下吐槽**；
     - **确定性后处理守卫 `_dedup_proactive_opening(segments, recent_same_scene_entries)`**：提取首段 `zh` 首句（按 `？?！!。，,` 切分的首个子句，`<= 18` 字），若检测到同 `scene_key` 最近 `3` 条吐槽已出现相同破冰问句模式（正则匹配 `^(?:啊|咦|哦|诶|嗯|喂)[，,、\s]*(?:这是)?(?:在看|在玩|在写|是在).*?[吗呢][？?！!。]?$` 或首句字符 Bigram Jaccard 相似度 `>= 0.72`），且剩余正文非空，则自动剥离重复破冰前缀（若整段完全复读且为双语模式，则将重复前缀同步裁除或回退至聚焦本帧新观察的不重复短评），从代码层面确保连续看球绝不连发“啊，在看足球吗？”。
4. **免点气泡常规聊天短时记忆自动桥接（[server.py](../../Megumin_Live2D_Studio/server.py)）**：
   - 当用户通过点击气泡显式携带 `proactive_reply_to_id` 时，`server.py` 保持既有精确缝合逻辑并调用 `agent_brain.mark_proactive_stitched(proactive_reply_to_id)`；
   - 在 `_prepare_chat_turn_context` 中（无论是否传 `proactive_reply_to_id`），调用 `agent_brain.build_recent_proactive_chat_context(now=..., exclude_id=proactive_reply_to_id, max_items=5, max_age_s=1800.0)`：若存在近期未缝合的看屏观察/吐槽，自动向 `dynamic_context` 追加 `[近期看屏主动陪伴记录（用户可能直接接着画面或你刚才的吐槽聊天）]`；
   - 在 `POST /api/memory/clear` 处理链中同步调用 `agent_brain.clear_proactive_memory()`，确保清空记忆后零残留。

### 2.2 看屏陪伴防刷屏聚合与长时记忆整合（`R05` / `AC04`）

- **`[默认设计值]` 聚合冲刷四条件**（满足任一即冲刷当前 `(scene_key)` 批次）：
  1. 批次内未归档吐槽条数达到 `COALESCE_BATCH_SIZE = 5`；
  2. 新吐槽的 `scene_key` 与当前挂起批次不同（例如从 `IINA:video` 切换到 `Xcode:coding`），先冲刷旧场景批次再开启新批次；
  3. 看屏模式通过 `/api/sync/state` 切回 `"L0"`；
  4. 距离当前挂起批次最后一条吐槽已静默 `>= COALESCE_IDLE_FLUSH_S = 180.0` 秒（在下次聊天、看屏采样、同步状态更新或 `close()` 时惰性冲刷，另提供 `flush_pending_proactive_episodes(force=True)` 供测试与优雅退出确定性调用）。
- **双库落盘与 `25` 轮窗口防刷屏算法**（零改动受锁 [memory_store.py](../../Megumin_Live2D_Studio/memory_store.py)）：

```python
def build_coalesced_episode_pair(entries: list[dict[str, object]]) -> tuple[str, str, str]:
    first = entries[0]
    last = entries[-1]
    cat = str(last.get("category") or "general")
    app = str(last.get("app_name") or last.get("bundle_id") or "桌面")
    modes = "/".join(dict.fromkeys(str(e.get("screen_mode") or "L2") for e in entries))
    gists: list[str] = []
    for item in entries:
        g = str(item.get("visual_gist") or "").strip()
        if g and g not in gists:
            gists.append(g[:90])
    progression = " -> ".join(gists[-4:]) if gists else "持续陪伴观看屏幕动态"
    remarks: list[str] = []
    for item in (first, last) if len(entries) > 1 else (last,):
        zh = str(item.get("spoken_zh") or "").strip()
        if zh and zh not in remarks:
            remarks.append(zh[:120])
    user_summary = f"[桌面陪伴记忆:{cat}/{app}] 连续陪伴观看画面（共 {len(entries)} 次观察，模式 {modes}）：{progression}"
    assistant_summary = " / ".join(remarks) or "哼哼，本大魔法师一直在旁边陪你看着呢！"
    emotion = str(last.get("dominant_emotion") or "neutral")
    return user_summary[:600], assistant_summary[:320], emotion
```

  - **长时记忆库（`memory_ltm.sqlite3`）100% 归档**：每次聚合批次冲刷时，捕获当前 `clear_epoch` 与 `ltm_epoch`，在后台守护线程（复用或对齐 `server.py` 提取槽与 epoch 校验）调用 `consolidator.enqueue_turn_archive(source_turn_index=..., model_profile=..., user_text=user_summary, assistant_zh=assistant_summary, dominant_emotion=emotion, expected_ltm_epoch=ltm_epoch, auto_schedule=False)`，随后调用 `consolidator.maybe_trigger_after_turn(user_text=user_summary, assistant_zh=assistant_summary, store=store)`，使看屏陪伴经历自然进入 L1 FTS5 归档检索与 L2 `gemini-4-hydrogen` 睡眠整合（提炼进 `memory_episodic` 与 `memory_core_profile`）。
  - **短时持久库（`memory.sqlite3`）2 轮连续配额上限**：调用 `store.append_turn(...)` 前检查 `store.get_history()[-2:]`——若最近连续 `2` 轮的用户侧文本均以 `"[桌面陪伴记忆:"` 开头（说明期间用户尚未发言互动），则本次仅归档至 `memory_ltm.sqlite3` 并保留在内存 `ProactiveSessionMemory` 中，不再向 `memory.sqlite3` 追加第 `3` 轮连续摘要；一旦用户发送任意真实聊天消息，连续计数自然清零。由此确保即便 `L4` 连续看球 `2` 小时（产生上百句吐槽），用户原本的 `23+` 轮真实聊天历史在 `memory.sqlite3` 中依然毫发无损！

### 2.3 `L4` 超级模式（完结驱动极速连拍 + 每次开启高耗 Token 提示）（`R06, R07` / `AC05, AC06`）

#### 2.3.1 状态时序与完结驱动链（Completion-Driven Single-Flight Loop）

```mermaid
sequenceDiagram
    participant User as 用户 (右键/状态栏菜单)
    participant App as PetAppDelegate + StatusBar
    participant Engine as ScreenPerceptionEngine (Actor)
    participant Hub as Studio :8790/:8791 (RealtimeHub + Brain)
    participant Web as WKWebView (?mode=pet)

    User->>App: 点击「L4 · 超级模式（极速连拍看图）」
    App->>User: 弹出原生确认框（提示无冷却极速连拍、Token 消耗极快）
    alt 用户点击「取消」
        User-->>App: Cancel
        App-->>App: 保持原看屏档位 (L0..L3) 不变
    else 用户点击「开启超级模式」
        User-->>App: Confirm
        App->>Web: applyScreenMode(L4) -> 弹出⚡高耗 Token 警示气泡 + 状态栏品紫圆点
        App->>Engine: setScreenMode(.L4) -> 立即触发首帧采样 (0ms 冷却)
        loop L4 极速连拍循环 (单飞互斥: P0/打字/L2/播音中自动挂起)
            Engine->>Hub: 上传脱敏截帧 + POST /api/proactive/trigger (screen_mode=L4)
            Hub-->>Web: SSE proactive_utterance
            Hub-->>Engine: HTTP 200 (emitted=true, should_speak)
            alt 静音气泡模式 (should_speak=false 或专注静音)
                Engine->>Engine: 0.35s 微让步后立即连拍下一帧
            else 有声语音播报模式 (should_speak=true)
                Web->>Engine: activityStateChanged(audioPlaying=true)
                Note over Web,Engine: 播放当前吐槽 TTS 语音（绝不自断）
                Web->>Engine: activityStateChanged(audioPlaying=false)
                Engine->>Engine: 捕获 true->false 落边，0.15s 内立即连拍下一帧！
            end
        end
    end
```

- **`[默认设计值]` `L4` 关键时间参数**：
  - `ScreenWatchMode.L4.pollIntervalSeconds = 1.5`（看门狗兜底心跳，主驱动为完结事件立即唤醒）；
  - `ScreenWatchMode.L4.defaultCooldownSeconds = 0.0`（`cooldownRangeSeconds = 0...0`）；
  - `L4` 本地与服务端 `quietSeconds = 0.0`（豁免 `12.0s` 回合后静默期，但 `isStreamingTurn`、`isSpeaking`、`hasPendingL2Confirm`、`isUserTyping` 仍严格阻塞）；
  - `L4` 帧差门槛：`bypassFrameDiffGate = true`（`frameDiff >= 0.0` 均附带脱敏画面帧触发 `ProactiveEventType.visualChange`，确保球赛远景、PPT 阅读或代码审阅持续连拍不卡壳）；
  - 完结续拍微间隔：静音气泡模式 `superModeSilentChainDelaySeconds = 0.35`，有声播毕落边 `superModePostSpeechChainDelaySeconds = 0.15`，有声预期起播等待上限 `superModeSpeechStartGraceSeconds = 1.5`（若 `1.5s` 内 WebView 未进入 `isSpeaking == true`，说明当前静音/TTS 未播放，立即自动续拍不卡死），异常或 `emitted == false` 退避 `superModeErrorBackoffSeconds = 3.0`。
- **每次点选 `L4` 高耗 Token 提示双通道设计**：
  1. **原生菜单每次必弹确认框（`PetAppDelegate.confirmSuperModeActivation`）**：在 `PetAppDelegate` 提供可注入闭包 `public var superModeConfirmationHandler: @MainActor () -> Bool`（默认弹出 `NSAlert` `.warning`，标题 `"开启 L4 超级看图模式？"`，正文明确说明“上一张图吐槽刚结束即刻连拍下一张、无冷却等待、Token 消耗极快”，按钮 `"开启超级模式"` / `"取消"`，**绝不提供“不再提示”复选框**；单测可注入闭包精确断言调用次数及取消/确认分支）。每次从右键菜单或状态栏菜单点击 `.setScreenMode(.L4)` 均执行该确认（即便此前开过 `L4` 切回 `L2` 再点 `L4`，或重复点选 `L4`，每次均提示）。
  2. **桌宠视图醒目警示气泡 + 状态栏品紫圆点**：
     - `StatusBarController.dotColor(for: .L4)` 返回亮品紫色 `NSColor(srgbRed: 0.68, green: 0.20, blue: 0.96, alpha: 1.0)`；
     - [index.html](../../Megumin_Live2D_Studio/index.html) 在 `applyMenuAction`（`setScreenMode` -> `'L4'`）或 `syncState` 从非 `L4` 切入 `'L4'` 时，调用 `notifyPetTransientNotice('上一句吐槽结束后将立即连拍解析下一张画面，Token 消耗极快；不用时请右键切回 L2 或 L0。', '⚡ L4 超级模式已开启（高耗 Token）', 5200)`（在非 `pet-mode` 完整 Studio 视图下则走 `showToast`）。

### 2.4 Task 11 Review 五项缺陷修复设计（`R08, R09, R10, R12` / `AC07, AC08, AC09, AC11`）

#### 2.4.1 `P1-A` + `P2-B`：统一屏幕安全包络、全尺寸连续贴边与 `maxScreenH` 防顶裁切（[PetPanelController.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/PetPanelController.swift)）

1. **消除 `364pt` 贴边跳变 + 屏幕左右极限 UI 卡片零出屏（`P1-A`）**：
   - `PetPanelGeometry.clampStageRect` 对任意 `charW ∈ [160, 720]` 始终基于 `characterBounds` 连续钳位人物舞台 `stageRect`（保留至少 `55%` 可见人物宽度在 `screenFrame` 内，允许人物透明左右留白自然探出屏外，使 `160pt` 小人物与 `420pt`/`720pt` 大人物的可见双肩都能 `0pt` 贴到屏幕左右边缘）。
   - `computeViewportLayout` 不再在 `charW < 364` 时把整个 `364pt` 面板硬推回屏内从而顶走人物舞台，也不再在 `charW >= 364` 时任由 UI 卡片随负 `panelOriginX` 滑出屏外，而是采用**人物舞台 ∪ 屏幕内 UI 安全包络并集公式**：

```swift
import CoreGraphics

struct ScreenSafeEnvelopeMath {
    static func computeHorizontalEnvelope(
        stageMinX: CGFloat,
        charW: CGFloat,
        charBoundsMinX: CGFloat,
        charBoundsMaxX: CGFloat,
        screenMinX: CGFloat,
        screenMaxX: CGFloat,
        minUIWidth: CGFloat = 364.0
    ) -> (panelMinX: CGFloat, panelW: CGFloat, stageLeft: CGFloat, uiCenterX: CGFloat) {
        let screenW = max(screenMaxX - screenMinX, minUIWidth)
        let uiSpan = min(minUIWidth, screenW)
        let visibleCharCenterScreenX = stageMinX + charW * ((charBoundsMinX + charBoundsMaxX) * 0.5)
        let uiMinScreenX = min(
            max(visibleCharCenterScreenX - uiSpan * 0.5, screenMinX),
            screenMaxX - uiSpan
        )
        let uiMaxScreenX = uiMinScreenX + uiSpan

        let panelMinX = min(stageMinX, uiMinScreenX)
        let panelMaxX = max(stageMinX + charW, uiMaxScreenX)
        let panelW = panelMaxX - panelMinX
        let stageLeft = stageMinX - panelMinX

        let visibleLeftInPanel = max(0.0, screenMinX - panelMinX)
        let visibleRightInPanel = min(panelW, screenMaxX - panelMinX)
        let halfCardWithMargin = min(178.0, (visibleRightInPanel - visibleLeftInPanel) * 0.5)
        let rawCharCenterInPanel = stageLeft + charW * 0.5
        let uiCenterX = min(
            max(rawCharCenterInPanel, visibleLeftInPanel + halfCardWithMargin),
            visibleRightInPanel - halfCardWithMargin
        )
        return (panelMinX, panelW, stageLeft, uiCenterX)
    }
}
```

   - **几何验证结论**：
     - 当人物位于屏幕中央且 `charW = 160` 时：`panelW = 364`、`stageLeft = 102`、`uiCenterX = 182`，与 Task 11 既有中心态 **逐像素 `100%` 一致**（`suite_task11_pet_ux.py` 全部既有断言零影响）；
     - 当 `charW = 160` 或 `420` 拖到屏幕最左极限或最右极限时：人物可见肩线直抵屏幕边缘（`363 -> 364 -> 365pt` 完全 $C^0$ 连续无跳变），同时 `--pet-char-center-x`（驱动 `.pet-bottom-stack` 与 `.pet-top-stack[data-bubble-placement="above"]`）自动停在屏幕可见区 `[screen.minX + 178, screen.maxX - 178]` 内，`340px` 输入框（半宽 `170px`）与 `336px` 气泡/确认卡（半宽 `168px`）始终留有 `>= 8pt` 屏幕安全边距，**`0pt` 出屏裁切**！
2. **修复 `charH ∈ [778, 809]pt` 高度封顶双卡裁切（`P2-B`）**：
   - 在判定 `.aboveHat` 是否够放双卡（`requiredAboveHatHeadroom = 228pt`）时，除了检查 `screenHatTopY + 228 <= screenFrame.maxY`，同时预计算 `.aboveHat` 模式下面板封顶高度 `cappedAbovePanelH = min(max(desiredAboveTopY - panelMinY, minimumContainerSize.height), maxScreenH)` 及面板内帽顶到面板顶边的真实余量 `actualPanelHeadroom = cappedAbovePanelH - (stageBottom + hatTopOffset)`；
   - 一旦 `actualPanelHeadroom < requiredAboveHatHeadroom`（覆盖 `charH ∈ [778, 809]pt` 且 `panelMinY < 0` 的全部边界点），立即走 `.sideLeft` / `.sideRight` 侧置分支扩宽 `+336pt`，由前端 `computePetBubblePlacement` 自动落入侧边肩膀旁，双卡顶部 `0px` 裁切。

#### 2.4.2 `P1-B`：`AlphaHitMaskTracker` 实时 `liveStageRectOverride` 与拖拽全程平滑布局

- 在 [AlphaHitMaskTracker.swift](../../Megumin_Desktop_Pet/Sources/MeguminDesktopPet/AlphaHitMaskTracker.swift) 新增 `public var liveStageRectOverride: NormalizedStageRect?`；`PetPanelController.applyCharacterStageFrame` 在更新 `panel.setFrame(...)` 后当场用 `currentLayout.stageFrameInPanel` 与 `panelFrame.size` 计算精确归一化矩形写入 `tracker.liveStageRectOverride`（并在收到 `handleAlphaMaskUpdate` 且尺寸吻合时保持同步）；`evaluate(pointInView:viewBounds:isResizeModeActive:)` 优先采用 `liveStageRectOverride ?? snap.stageRect` 做子舞台投影，彻底消除 `16~250ms` 异步窗口期穿透错位。
- 在 `PetPanelController.updateCharacterMove`（`.leftMouseDragged`）中直接调用 `applyCharacterStageFrame(NSRect(origin: nextStageOrigin, size: characterStageFrame.size), persist: false, forceNotify: false)`（仅当 `stageLeft`/`stageBottom`/`charCenterX`/`bubblePlacement` 变化 `>= 0.5pt` 时向 WebView 发送 `viewportLayoutChanged`，避免无谓桥接消息，松手 `endCharacterMove` 时仅执行 `savePersistedStageFrame()`），从而让拖拽过程与松手态几何 `100%` 同源，`.leftMouseUp` 零跳动。

#### 2.4.3 `P2-A`：非主动瞬态气泡点击防串台（[index.html](../../Megumin_Live2D_Studio/index.html)）

```js
$('petBubbleCard').addEventListener('click', () => {
  const proId = petViewState.bubbleIsProactive ? getActiveProactiveId() : null;
  if (dialogueController && typeof dialogueController.setPendingProactiveReplyToId === 'function') {
    dialogueController.setPendingProactiveReplyToId(proId || null);
    renderProactiveReplyBanner();
  }
  setPetMiniInputVisibleUI(true, { reason: 'bubble_click' });
});
```

### 2.5 阶段、规则与 AC 拓扑映射矩阵

| 阶段 | 核心组件与职责 | 覆盖规则 | 对应验收项 |
| --- | --- | --- | --- |
| `T12-00` | `doc/task12/{spec,design,tasks,checklist}.md` 四文件完整性、`122` 只读锚点、`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` 工具链与工作区零扰动门禁 | `R01, R12` | `AC00` |
| `T12-01` | `task12_baseline/` `0o444` `.bak` 只读备份、`manifest.sha256.json`、在线生产 `:8790`/`:18761` 与正式三库基线锁 | `R01, R02` | `AC01` |
| `T12-02` | `ProactiveSessionMemory`、`prior_observations` 视觉增量脉络、防复读开场守卫、常规聊天免点气泡记忆桥接与 `ProactiveEpisodeCoalescer` 防刷屏归档 `memory_ltm.sqlite3` | `R03, R04, R05` | `AC02, AC03, AC04` |
| `T12-03` | `ScreenWatchMode.L4`、`ScreenPerceptionEngine` 完结驱动极速连拍（`0s` 冷却/`0s` 静默窗/`0` 帧差门槛/单飞防抢断/`3.0s` 错误退避）与每次点选 `L4` 高耗 Token 确认框 + 警示气泡 | `R06, R07` | `AC05, AC06` |
| `T12-04` | `ScreenSafeEnvelopeMath` 全尺寸连续贴边与 UI 卡片屏内防裁切（`P1-A`）、`liveStageRectOverride` 实时掩码投影与拖拽平滑布局（`P1-B`）、`bubbleIsProactive` 防串台（`P2-A`）与 `maxScreenH` 双卡防顶裁切（`P2-B`） | `R08, R09, R10` | `AC07, AC08, AC09` |
| `T12-05` | 新增 `suite_task12_vision_memory_and_ux.py` 与 Swift XCTest 扩展套件，全量自动化覆盖看屏记忆、`L4` 状态机与五项边缘修复 | `R01, R03, R04, R05, R06, R07, R08, R09, R10, R11` | `AC01, AC02, AC03, AC04, AC05, AC06, AC07, AC08, AC09` |
| `T12-06` | 重打包 `MeguminDesktopPet.app`，在独立端口 `:8791` + `/tmp` 隔离三库 + `MEGUMIN_USER_DEFAULTS_SUITE` 下完成真机 E2E 与 `SIGTERM` 优雅退出验证 | `R02, R11` | `AC10` |
| `T12-07` | 双 Python + Swift XCTest + `8` 裸 `jsc -m` 全量回归、八道计划门禁复验、[README.md](../../README.md) 中部目录表同步（`P2-C`）与 `doc/handoffs/` 第 `24` 行归档 | `R11, R12` | `AC11` |

---

## 3. 异常恢复、性能预算与四级回滚预案

### 3.1 异常恢复与防回退边界

- **上游视觉/LLM 网络波动（`L4` 防风暴）**：当 `HydrogenVisionClient` 返回 `VISION_NET_ERROR`、`VISION_HTTP_*` 或 `RealtimeHub` 返回 `accepted: false` / `emitted: false` 时，`ScreenPerceptionEngine` 在 `.L4` 下强制等待 **`[默认设计值]`** `3.0s` 退避后再允许下一次采样，绝不产生毫秒级死循环请求风暴。
- **`realtime_hub.py` 行数硬预算**：当前 **`[已核实代码事实]`** `775` 行；本次仅更新 `VALID_SCREEN_MODES`、`check_p2_busy_reason(..., screen_mode=...)`、`pol_key` `("L3", "L4")` 与 `_on_proactive_emitted` 钩子，**`[估算值]`** 修改后约 `781~786` 行，留有 `>= 14` 行安全余量（门禁断言 `< 800` 行）。
- **前端契约零漂移**：不新增任何 `#pet*` / `#btnPet*` 静态 DOM ID（保持精确 `23` 个），不修改 `window.__MEGUMIN_STUDIO__` 的 `48` 可枚举键与 `23` 非枚举钩子，不触碰全部 `8` 份 `js/*.js` 模块与 `14` 份 `tests/test_*.py`。

### 3.2 四级应急回滚预案（基于 `task12_baseline/` `0o444` `.bak`）

1. **L1 单文件原子回滚**：从 `Megumin_Live2D_Studio/data/backups/task12_baseline/manifest.sha256.json` 校验对应 `.bak` SHA-256 后单文件拷回；
2. **L2 `L4` 超级模式运行态紧急降级**：右键菜单或状态栏菜单一键切回 `L2` / `L0`（或 `curl --noproxy 127.0.0.1 -X POST http://127.0.0.1:8791/api/sync/state -H 'Content-Type: application/json' -d '{"screen_mode":"L0"}'`），`ScreenPerceptionEngine` 立即取消连拍任务；
3. **L3 原生 App 产物回滚**：还原 `Megumin_Desktop_Pet/` 备份文件并重新执行 `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer bash Megumin_Desktop_Pet/scripts/build_app.sh` 恢复 Task 11 `.app`；
4. **L4 全量回滚至 Task 11 基线**：按 `task12_baseline/manifest.sha256.json` 批量恢复全部被改文件，删除 `suite_task12_vision_memory_and_ux.py` 与 `doc/task12/`，复跑 `T11-00` 门禁确认 `100%` 回到 Task 11 收口态（全程严禁使用 `git reset --hard` 或 `git checkout -- .`，以保护未提交的 Task 9–11 工作树）。
