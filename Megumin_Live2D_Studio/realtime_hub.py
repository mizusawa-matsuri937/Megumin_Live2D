"""Bounded SSE bus, audio_owner lease arbiter, P0..P3 scheduler, 120s proactive stitcher,
and 1s timer daemon (Task 9 / 9.5 / 10). Delegates redaction, SQLite timer/L2 state,
and LLM utterances to `agent_brain` via `importlib.import_module` (AST stdlib whitelist).
"""
from __future__ import annotations

import collections, contextlib, copy, dataclasses, importlib, json, math, os
import pathlib, queue, re, secrets, threading, time
from typing import Any, Callable, Mapping, Sequence
import llm_client

MAX_SSE_SUBSCRIBERS, SSE_QUEUE_MAXSIZE, SSE_HEARTBEAT_INTERVAL_S, SSE_REPLAY_BUFFER_SIZE = 8, 64, 8.0, 128
AUDIO_LEASE_TTL_S, AUDIO_LEASE_DISCONNECT_GRACE_S = 45.0, 5.0
PROACTIVE_QUIET_AFTER_TURN_S, PROACTIVE_CONTEXT_TTL_S, MAX_PROACTIVE_CONTEXT_ITEMS = 12.0, 120.0, 24
TIMER_TICK_INTERVAL_S, TIMER_ANNOUNCE_LLM_TIMEOUT_S = 1.0, 4.0
DEFERRED_TIMER_MAX_ITEMS, DEFERRED_TIMER_TTL_S, DEFERRED_TIMER_REPLAY_IDLE_S = 3, 90.0, 2.5
CLIENT_TYPING_WINDOW_S, CLIENT_AUDIO_PLAYING_WINDOW_S = 6.0, 6.0

FROZEN_18_SSE_EVENT_TYPES: tuple[str, ...] = (
    "snapshot", "costume_changed", "settings_changed", "audio_lease_changed",
    "turn_started", "turn_transition", "turn_tool_status", "turn_segment",
    "turn_done", "turn_interrupted", "l2_confirm_required", "l2_confirm_resolved",
    "timer_updated", "timer_fired", "proactive_utterance",
    "screen_capture_requested", "eventkit_action_requested", "memory_updated",
)
VALID_SSE_EVENT_TYPES = frozenset(FROZEN_18_SSE_EVENT_TYPES)
FROZEN_5_PROACTIVE_EVENT_TYPES = ("scene_switch", "long_focus_or_stuck", "late_night", "welcome_back", "visual_change")
VALID_PROACTIVE_EVENT_TYPES = frozenset(FROZEN_5_PROACTIVE_EVENT_TYPES)
VALID_SCREEN_MODES = frozenset({"L0", "L1", "L2", "L3", "L4"})
VALID_PET_FOCUS_MODES = frozenset({"normal", "silent_bubble"})
VALID_VOICE_LANG_MODES = frozenset({"auto", "ja", "zh"})
VALID_FULLSCREEN_VOICE_POLICIES = frozenset({"silent_bubble", "allow_voice"})
VALID_LEASE_ACTIONS = frozenset({"acquire", "renew", "release"})
VALID_CLIENT_KINDS = frozenset({"pet", "studio"})
VALID_INTERRUPT_REASONS = frozenset({"manual_stop", "user_stop", "manual_costume", "focus_mode"})
DEFAULT_FULLSCREEN_VOICE_POLICY = {"video": "silent_bubble", "game_l2": "silent_bubble", "game_l3": "allow_voice"}

_CONFIG_SPECS: tuple[tuple[str, str, str, float, float, float], ...] = (
    ("timer_tick_interval_s", "_timer_tick_interval_s", "float", TIMER_TICK_INTERVAL_S, 0.05, 10.0),
    ("sse_max_subscribers", "_sse_max_subscribers", "int", MAX_SSE_SUBSCRIBERS, 1, 64),
    ("sse_queue_maxsize", "_sse_queue_maxsize", "int", SSE_QUEUE_MAXSIZE, 4, 1024),
    ("sse_heartbeat_interval_s", "_sse_heartbeat_interval_s", "float", SSE_HEARTBEAT_INTERVAL_S, 0.1, 12.0),
    ("audio_lease_ttl_s", "_audio_lease_ttl_s", "float", AUDIO_LEASE_TTL_S, 1.0, 600.0),
    ("audio_lease_disconnect_grace_s", "_audio_lease_disconnect_grace_s", "float", AUDIO_LEASE_DISCONNECT_GRACE_S, 0.05, 120.0),
    ("proactive_quiet_after_turn_s", "_proactive_quiet_after_turn_s", "float", PROACTIVE_QUIET_AFTER_TURN_S, 0.0, 300.0),
    ("proactive_context_ttl_s", "_proactive_context_ttl_s", "float", PROACTIVE_CONTEXT_TTL_S, 1.0, 3600.0),
)
_AB_MOD: Any = None
def _ab() -> Any:
    global _AB_MOD
    if _AB_MOD is None:
        with contextlib.suppress(Exception): _AB_MOD = importlib.import_module("agent_brain")
    return _AB_MOD
def _call(obj: Any, attr: str, *args: Any, default: Any = None, **kw: Any) -> Any:
    fn = getattr(obj, attr, None) if obj is not None else None
    if not callable(fn): return default
    try: return fn(*args, **kw)
    except Exception: return default
def _err(msg: str, code: str = "INVALID_REQUEST", status: int = 400) -> tuple[int, dict[str, Any]]:
    return status, {"ok": False, "error_code": code, "error": msg}
def _put_drop_oldest(q: queue.Queue[Any], item: Any, *, preserve_none: bool = False) -> None:
    while q.full():
        try:
            if q.get_nowait() is None and preserve_none:
                with contextlib.suppress(queue.Full): q.put_nowait(None)
                return
        except queue.Empty: break
    with contextlib.suppress(queue.Full): q.put_nowait(item)

# -- Delegation to `agent_brain` --------------------------------------------
def redact_hub_text(text: str, extra_secret: str = "") -> str:
    if not (s := text if isinstance(text, str) else str(text or "")): return ""
    res = _call(_ab(), "sanitize_agent_text", s, extra_secrets=((extra_secret,) if extra_secret else ()), strip_injection=False)
    return res if isinstance(res, str) else llm_client.redact_secrets(s, extra_secret=extra_secret)
def scrub_hub_payload(value: Any, *, extra_secret: str = "", _depth: int = 0) -> Any:
    fn = getattr(_ab(), "sanitize_agent_payload", None)
    return fn(value, extra_secret=extra_secret, omit_raw_image_keys=True, max_depth=max(1, 12 - _depth)) if callable(fn) else (redact_hub_text(value, extra_secret=extra_secret) if isinstance(value, str) else value)
def build_local_megumin_timer_segments(title: str, *, kind: str = "reminder", pomodoro_phase: str = "none", prefer_zh: bool = False) -> list[dict[str, str]]:
    res = _call(_ab(), "build_local_timer_reminder_segments", title=title, kind=kind, pomodoro_phase=pomodoro_phase, prefer_zh=prefer_zh)
    if isinstance(res, list) and res: return list(res)
    clean = redact_hub_text((title or "约定事项").strip())[:48] or "约定事项"
    return [{"ja": "" if prefer_zh else "時間ですよ！", "zh": f"时间到啦！「{clean}」到点了！", "emotion": "proud", "lang": "zh" if prefer_zh else "ja", "intensity": "mid", "flavor": "smug"}]
def event_ctx_or_default(event_type: str, event_context: str) -> str:
    return event_context or str(_call(_ab(), "event_ctx_or_default", event_type, event_context, default="桌面日常陪伴"))
def _default_proactive_fallback_segments(event_type: str, *, event_context: str = "", prefer_zh: bool = False) -> list[dict[str, str]]:
    res = _call(_ab(), "build_default_proactive_fallback_segments", event_type, event_context=event_context, prefer_zh=prefer_zh)
    return list(res) if (isinstance(res, list) and res) else [{"ja": "" if prefer_zh else "ふふん！", "zh": "哼哼，本大魔法师在旁边陪着你哦！", "emotion": "proud", "lang": "zh" if prefer_zh else "ja", "intensity": "mid", "flavor": "smug"}]

# -- Normalization & Single-Encode Zero-Copy SSE Frame ----------------------
def normalize_client_id(raw_client_id: Any, client_kind: str = "studio") -> str:
    return re.sub(r"[^A-Za-z0-9._:-]", "", str(raw_client_id or "").strip())[:64] or ("pet-main" if client_kind == "pet" else f"studio-{secrets.token_hex(4)}")
def infer_client_kind(raw_client_kind: Any, client_id: str = "") -> str:
    k = str(raw_client_kind or "").strip().lower()
    return k if k in VALID_CLIENT_KINDS else ("pet" if (client_id == "pet-main" or client_id.startswith("pet-")) else "studio")
def normalize_sync_costume_state(raw_state: Any, fallback_vfx: str = "crimson_magic_circle") -> dict[str, Any]:
    base = llm_client.normalize_costume_state_py(raw_state)
    outfit, slots = base["outfit"], dict(llm_client.DEFAULT_STANDARD_SLOTS_PY)
    if isinstance(base.get("slots"), Mapping):
        slots.update({sk: str(base["slots"][sk]) for sk in ("headgear", "cape", "eyepatch") if base["slots"].get(sk) is not None})
    elif outfit == "standard" and isinstance(raw_state, Mapping) and isinstance(rs := raw_state.get("slots"), Mapping):
        for sk, ok in (("headgear", ("none", "wizard_hat", "beast_ears")), ("cape", ("off", "on")), ("eyepatch", ("off", "on"))):
            if (val := str(rs.get(sk, "")).strip().lower()) in ok: slots[sk] = val
    vfx = fallback_vfx if fallback_vfx in llm_client.VALID_5_VFX_PRESETS else "crimson_magic_circle"
    if isinstance(raw_state, Mapping) and (c := str(raw_state.get("vfx_preset") or raw_state.get("vfx") or "").strip().lower()) in llm_client.VALID_5_VFX_PRESETS: vfx = c
    return {"outfit": outfit, "slots": slots, "vfx_preset": vfx}
def _encode_sse_bytes(frame: Mapping[str, Any]) -> bytes:
    seq, ev_type = int(frame.get("seq", 0)), str(frame.get("type") or "snapshot")
    if ev_type not in VALID_SSE_EVENT_TYPES: raise ValueError(f"Unsupported SSE event type: {ev_type!r}")
    payload_dict = dict(frame["payload"]) if isinstance(frame.get("payload"), Mapping) else {}
    wire_obj: dict[str, Any] = {**payload_dict, "seq": seq, "type": ev_type, "ts": frame.get("ts"), "origin_client_id": frame.get("origin_client_id", "server"), "payload": payload_dict}
    if frame.get("resync_required") or payload_dict.get("resync_required"): wire_obj["resync_required"] = payload_dict["resync_required"] = True
    return f"id: {seq}\nevent: {ev_type}\ndata: {json.dumps(wire_obj, ensure_ascii=False, separators=(',', ':'))}\n\n".encode("utf-8")
class _PreencodedSSEFrame(dict):
    __slots__ = ("wire_bytes",)
    def __init__(self, data: Mapping[str, Any], wire_bytes: bytes | None = None) -> None:
        super().__init__(data)
        self.wire_bytes: bytes | None = wire_bytes
def _clone_resync(frame: Mapping[str, Any]) -> _PreencodedSSEFrame:
    cloned = {**frame, "resync_required": True}
    if isinstance(frame.get("payload"), Mapping): cloned["payload"] = {**frame["payload"], "resync_required": True}
    return _PreencodedSSEFrame(cloned, _encode_sse_bytes(cloned))

class SSESubscriber:
    """Per-client bounded SSE queue (maxsize=64) with zero-copy non-blocking fanout."""
    def __init__(self, *, sub_id: str, client_id: str, client_kind: str, maxsize: int = SSE_QUEUE_MAXSIZE,
                 connected_at: float, is_alive_fn: Callable[[], bool] | None = None) -> None:
        self.sub_id, self.client_id, self.client_kind, self.maxsize = sub_id, client_id, client_kind, max(1, int(maxsize))
        self.queue: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=self.maxsize)
        self.connected_at = self.last_seen_at = float(connected_at)
        self.resync_required, self.dropped_count, self.closed, self.evicted_reason = False, 0, False, ""
        self._is_alive_fn, self._push_lock = is_alive_fn, threading.Lock()

    def is_transport_alive(self) -> bool:
        if self.closed: return False
        if self._is_alive_fn is None: return True
        try: return bool(self._is_alive_fn())
        except Exception: return False

    def enqueue_nonblocking(self, base_frame: Mapping[str, Any]) -> bool:
        with self._push_lock:
            if self.closed: return False
            overflowed = False
            while self.queue.full():
                try:
                    if self.queue.get_nowait() is None:
                        with contextlib.suppress(queue.Full): self.queue.put_nowait(None)
                        return False
                    overflowed, self.dropped_count = True, self.dropped_count + 1
                except queue.Empty: break
            if overflowed:
                self.resync_required = True
                item: _PreencodedSSEFrame = _clone_resync(base_frame)
                with self.queue.mutex:
                    if self.queue.queue and isinstance(self.queue.queue[0], Mapping):
                        self.queue.queue[0] = _clone_resync(self.queue.queue[0])
            else:
                item = base_frame if isinstance(base_frame, _PreencodedSSEFrame) else _PreencodedSSEFrame(base_frame, _encode_sse_bytes(base_frame))
            try:
                self.queue.put_nowait(item)
                return True
            except queue.Full:
                self.resync_required = True
                return False

    def close(self, reason: str = "closed") -> None:
        with self._push_lock:
            if not self.closed:
                self.closed, self.evicted_reason = True, reason
                _put_drop_oldest(self.queue, None)

@dataclasses.dataclass
class SharedSyncState:
    costume_state: dict[str, Any] = dataclasses.field(default_factory=lambda: normalize_sync_costume_state(None))
    model_profile: str = llm_client.DEFAULT_MODEL_PROFILE
    voice_lang_mode: str = "auto"
    screen_mode: str = "L2"
    global_muted: bool = False
    pet_focus_mode: str = "normal"
    fullscreen_voice_policy: dict[str, str] = dataclasses.field(default_factory=lambda: dict(DEFAULT_FULLSCREEN_VOICE_POLICY))

@dataclasses.dataclass
class ActiveTurnHandle:
    turn_id: str
    client_id: str
    started_at: float
    abort_event: threading.Event = dataclasses.field(default_factory=threading.Event)
    interrupt_reason: str = ""

# -- Main RealtimeHub -------------------------------------------------------

class RealtimeHub:
    """Thread-safe multi-client SSE hub, audio_owner lease arbiter, P0..P3 scheduler, and 1s timer daemon."""

    def __init__(
        self, *, agent_brain: Any = None, llm_client_inst: Any = None, memory_store_inst: Any = None,
        memory_consolidator: Any = None, chat_lock: Any = None, get_chat_epoch_fn: Callable[[], int] | None = None,
        config_path: str | None = None, agent_db_path: str | os.PathLike[str] | None = None,
        memory_db_path: str | os.PathLike[str] | None = None, memory_backend: str = "sqlite",
        start_timer_daemon: bool = True, time_fn: Callable[[], float] | None = None,
        on_proactive_emitted: Callable[[dict[str, Any]], Any] | None = None, on_screen_mode_changed: Callable[[str, str], Any] | None = None, **overrides: Any,
    ) -> None:
        self._lock, self._time_fn = threading.RLock(), (time_fn if callable(time_fn) else time.time)
        self._shutdown_event, self._timer_wakeup_event = threading.Event(), threading.Event()
        self._agent_brain, self._llm_client, self._memory_store, self._memory_consolidator = agent_brain, llm_client_inst, memory_store_inst, memory_consolidator
        self._on_proactive_emitted, self._on_screen_mode_changed = on_proactive_emitted, on_screen_mode_changed
        self._chat_lock, self._get_chat_epoch_fn, self._fallback_chat_epoch = chat_lock, get_chat_epoch_fn, 0
        self._config_path = config_path or getattr(llm_client_inst, "config_path", llm_client.DEFAULT_LLM_CONFIG_PATH)
        self._memory_backend = str(memory_backend or "sqlite").strip().lower()
        self._agent_db_path = pathlib.Path(agent_db_path) if agent_db_path is not None else None
        self._explicit_overrides: dict[str, Any] = {k: overrides.get(k) for k, *_ in _CONFIG_SPECS}
        self._explicit_overrides.update(deferred_timer_idle_s=overrides.get("deferred_timer_idle_s"), timer_llm_timeout_s=overrides.get("timer_llm_timeout_s"))
        for key, attr, kind, default, _, _ in _CONFIG_SPECS:
            v = self._explicit_overrides[key]
            setattr(self, attr, int(v if v is not None else default) if kind == "int" else float(v if v is not None else default))
        self._deferred_timer_idle_s = float(overrides["deferred_timer_idle_s"]) if overrides.get("deferred_timer_idle_s") is not None else DEFERRED_TIMER_REPLAY_IDLE_S
        self._timer_llm_timeout_s = float(overrides["timer_llm_timeout_s"]) if overrides.get("timer_llm_timeout_s") is not None else TIMER_ANNOUNCE_LLM_TIMEOUT_S
        self._reload_config_params()
        self.state, self._event_seq = SharedSyncState(), 0
        self._subscribers: collections.OrderedDict[str, SSESubscriber] = collections.OrderedDict()
        self._replay_ring: collections.deque[_PreencodedSSEFrame] = collections.deque(maxlen=SSE_REPLAY_BUFFER_SIZE)
        self._owner_client_id, self._owner_kind, self._lease_epoch, self._lease_expires_at, self._owner_disconnected_at = "", "", 0, 0.0, None
        self._active_turns: dict[str, ActiveTurnHandle] = {}
        self._active_p1_count, self._last_p0_turn_end_ts = 0, 0.0
        self._typing_until_by_client: dict[str, float] = {}
        self._audio_playing_until_by_client: dict[str, float] = {}
        self._client_last_activity_ts: dict[str, float] = {}
        self._active_proactive_contexts: collections.OrderedDict[str, dict[str, Any]] = collections.OrderedDict()
        self._deferred_timer_announcements: collections.deque[dict[str, Any]] = collections.deque(maxlen=DEFERRED_TIMER_MAX_ITEMS)
        self._announce_queue: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=16)
        self._announce_thread = threading.Thread(target=self._announce_worker_loop, name="megumin-timer-announcer", daemon=True) if start_timer_daemon else None
        self._timer_thread = threading.Thread(target=self._timer_loop, name="megumin-realtime-timer-loop", daemon=True) if start_timer_daemon else None
        for th in (self._announce_thread, self._timer_thread):
            if th is not None: th.start()
    def bind_dependencies(self, **deps: Any) -> None:
        with self._lock:
            for k, a in (("agent_brain", "_agent_brain"), ("llm_client_inst", "_llm_client"), ("memory_store_inst", "_memory_store"), ("memory_consolidator", "_memory_consolidator"), ("chat_lock", "_chat_lock"), ("get_chat_epoch_fn", "_get_chat_epoch_fn"), ("on_proactive_emitted", "_on_proactive_emitted"), ("on_screen_mode_changed", "_on_screen_mode_changed")):
                if deps.get(k) is not None: setattr(self, a, deps[k])
            if deps.get("llm_client_inst") is not None and getattr(deps["llm_client_inst"], "config_path", None): self._config_path = deps["llm_client_inst"].config_path
            if deps.get("agent_db_path") is not None: self._agent_db_path = pathlib.Path(deps["agent_db_path"])
    def _now(self) -> float: return float(self._time_fn())
    def _extra_secret(self) -> str: return str(getattr(_call(self._llm_client, "get_runtime_config"), "api_key", "") or "")
    def _reload_config_params(self) -> dict[str, Any]:
        raw_ab: dict[str, Any] = {}
        if self._config_path and os.path.isfile(self._config_path):
            try:
                loaded, _ = llm_client.STAT_MTIME_CACHE.get_or_load(self._config_path, llm_client._load_json_dict_uncached, namespace="hub_llm_config")
                if isinstance(loaded, Mapping) and isinstance(loaded.get("agent_brain"), Mapping): raw_ab = dict(loaded["agent_brain"])
            except OSError: llm_client.STAT_MTIME_CACHE.invalidate(self._config_path)
        for key, attr, kind, default, lo, hi in _CONFIG_SPECS:
            if self._explicit_overrides[key] is None and key in raw_ab:
                setattr(self, attr, max(int(lo), min(int(hi), llm_client._coerce_int(raw_ab.get(key), int(default), int(lo)))) if kind == "int" else max(lo, min(hi, llm_client._coerce_float(raw_ab.get(key), default, lo))))
        return raw_ab
    @property
    def shutdown_event(self) -> threading.Event: return self._shutdown_event
    @property
    def owner_client_id(self) -> str:
        with self._lock: return self._owner_client_id if (self._owner_client_id and self._now() < self._lease_expires_at) else ""
    @property
    def current_lease_epoch(self) -> int:
        with self._lock: return self._lease_epoch
    @property
    def subscriber_count(self) -> int:
        with self._lock: return len(self._subscribers)
    def has_online_pet_client(self) -> bool:
        with self._lock:
            found = False
            for cid, sub in list(self._subscribers.items()):
                if not sub.is_transport_alive(): self._remove_subscriber_locked(cid, expected_sub=sub, reason="transport_closed")
                elif sub.client_kind == "pet" or cid == "pet-main" or cid.startswith("pet-"): found = True
            return found
    def get_online_clients(self) -> list[dict[str, Any]]:
        with self._lock:
            return [{"client_id": c, "client_kind": s.client_kind, "connected_at": s.connected_at, "last_seen_at": s.last_seen_at} for c, s in self._subscribers.items() if not s.closed]

    # -- Bounded SSE Bus ----------------------------------------------------
    def _remove_subscriber_locked(self, client_id: str, *, expected_sub: SSESubscriber | None = None, reason: str = "disconnected") -> None:
        cur = self._subscribers.get(client_id)
        if cur is None or (expected_sub is not None and cur is not expected_sub): return
        self._subscribers.pop(client_id, None)
        cur.close(reason=reason)
        if self._owner_client_id == client_id and self._owner_disconnected_at is None: self._owner_disconnected_at = self._now()
    def _set_lease_owner_locked(self, cid: str, kind: str, now: float, *, bump_epoch: bool = True) -> None:
        self._owner_client_id, self._owner_kind = cid, kind
        if bump_epoch: self._lease_epoch += 1
        self._lease_expires_at, self._owner_disconnected_at = ((now + self._audio_lease_ttl_s) if cid else 0.0), None
    def subscribe(self, client_id: Any, client_kind: Any = None, *, last_event_id: Any = None, is_alive_fn: Callable[[], bool] | None = None) -> tuple[bool, SSESubscriber | dict[str, Any], list[dict[str, Any]]]:
        self._reload_config_params()
        cid = normalize_client_id(client_id, infer_client_kind(client_kind, str(client_id or "")))
        kind, now = infer_client_kind(client_kind, cid), self._now()
        with self._lock:
            if self._shutdown_event.is_set(): return False, _err("SSE hub is shutting down", "SERVER_SHUTTING_DOWN")[1], []
            if (old := self._subscribers.pop(cid, None)) is not None: old.close(reason="reconnected_evicted")
            for ecid, esub in list(self._subscribers.items()):
                if not esub.is_transport_alive(): self._remove_subscriber_locked(ecid, expected_sub=esub, reason="dead_transport")
            if len(self._subscribers) >= self._sse_max_subscribers: return False, _err(f"SSE subscriber limit ({self._sse_max_subscribers}) reached", "MAX_SSE_SUBSCRIBERS")[1], []
            sub = SSESubscriber(sub_id=f"sub_{secrets.token_hex(6)}", client_id=cid, client_kind=kind, maxsize=self._sse_queue_maxsize, connected_at=now, is_alive_fn=is_alive_fn)
            self._subscribers[cid], self._client_last_activity_ts[cid] = sub, now
            if self._owner_client_id == cid: self._owner_disconnected_at = None
            if (cid != "pet-main-native" and (not self._owner_client_id or self._owner_client_id == "pet-main-native" or now >= self._lease_expires_at)) or (cid == "pet-main-native" and not self._owner_client_id and self._lease_epoch == 0 and len(self._subscribers) == 1): self._set_lease_owner_locked(cid, kind, now, bump_epoch=True)
            replay_gap, replayed = False, []
            if last_event_id is not None and str(last_event_id).strip():
                with contextlib.suppress(TypeError, ValueError):
                    if (last_seq := int(str(last_event_id).strip())) >= 0:
                        replay_gap = bool(self._replay_ring and last_seq < int(self._replay_ring[0]["seq"]) - 1)
                        replayed = [ev for ev in self._replay_ring if int(ev["seq"]) > last_seq]
            snap_payload = self._build_sync_state_locked(now)
            if replay_gap: snap_payload["resync_required"] = True
            snap_data: dict[str, Any] = {"seq": self._event_seq, "type": "snapshot", "ts": round(now, 3), "origin_client_id": "server", "payload": snap_payload}
            if replay_gap: snap_data["resync_required"] = True
            return True, sub, [_PreencodedSSEFrame(snap_data, _encode_sse_bytes(snap_data)), *replayed]
    def unsubscribe(self, subscriber_or_client_id: SSESubscriber | str) -> None:
        with self._lock:
            if isinstance(subscriber_or_client_id, SSESubscriber): self._remove_subscriber_locked(subscriber_or_client_id.client_id, expected_sub=subscriber_or_client_id, reason="unsubscribed")
            else: self._remove_subscriber_locked(str(subscriber_or_client_id), reason="unsubscribed")
    @staticmethod
    def format_sse_frame(frame: Mapping[str, Any] | bytes) -> bytes:
        if isinstance(frame, (bytes, bytearray)): return bytes(frame)
        return frame.wire_bytes if (isinstance(frame, _PreencodedSSEFrame) and frame.wire_bytes is not None) else _encode_sse_bytes(frame)
    @staticmethod
    def format_sse_ping(ts: float | None = None) -> bytes: return f": ping {(time.time() if ts is None else float(ts)):.3f}\n\n".encode("utf-8")
    def publish(self, event_type: str, payload: Mapping[str, Any] | None = None, *, origin_client_id: str = "server") -> dict[str, Any]:
        if (ev_name := str(event_type or "").strip()) not in VALID_SSE_EVENT_TYPES: raise ValueError(f"Event type {ev_name!r} is not in frozen 18 SSE events")
        extra = self._extra_secret()
        safe, origin, now = scrub_hub_payload(dict(payload or {}), extra_secret=extra), redact_hub_text(str(origin_client_id or "server").strip()[:64], extra_secret=extra) or "server", self._now()
        with self._lock:
            self._event_seq += 1
            data = {"seq": self._event_seq, "type": ev_name, "ts": round(now, 3), "origin_client_id": origin, "payload": safe if isinstance(safe, dict) else {}}
            frame = _PreencodedSSEFrame(data, _encode_sse_bytes(data))
            if ev_name != "snapshot": self._replay_ring.append(frame)
            subs = list(self._subscribers.values())
        for sub in subs:
            if not sub.closed: sub.enqueue_nonblocking(frame)
        return frame
    broadcast = emit = publish

    # -- Shared Sync State & Lease Arbiter ----------------------------------

    def _pick_best_online_subscriber_locked(self) -> SSESubscriber | None:
        live = []
        for cid, sub in list(self._subscribers.items()):
            if sub.closed or not sub.is_transport_alive(): self._remove_subscriber_locked(cid, expected_sub=sub, reason="dead_transport")
            elif cid != "pet-main-native": live.append(sub)
        if not live: return None
        for pred in (lambda s: s.client_id == "pet-main", lambda s: s.client_kind == "pet"):
            if (hit := next((s for s in live if pred(s)), None)) is not None: return hit
        return max(live, key=lambda s: (float(self._client_last_activity_ts.get(s.client_id, s.last_seen_at)), float(s.connected_at)))

    def _check_disconnect_failover_locked(self, now: float) -> dict[str, Any] | None:
        if self._owner_disconnected_at is None: return None
        if self._owner_client_id in self._subscribers and not self._subscribers[self._owner_client_id].closed:
            self._owner_disconnected_at = None
            return None
        if (now - self._owner_disconnected_at) < self._audio_lease_disconnect_grace_s: return None
        cand = self._pick_best_online_subscriber_locked()
        self._set_lease_owner_locked(cand.client_id if cand else "", cand.client_kind if cand else "", now, bump_epoch=True)
        return self._build_audio_lease_dict_locked(now)

    def _build_audio_lease_dict_locked(self, now: float) -> dict[str, Any]:
        active = self._owner_client_id if (self._owner_client_id and now < self._lease_expires_at) else ""
        return {"owner_client_id": active, "owner_kind": self._owner_kind if active else "",
                "lease_epoch": int(self._lease_epoch), "lease_expires_at": round(float(self._lease_expires_at if active else 0.0), 3)}

    def _build_sync_state_locked(self, now: float) -> dict[str, Any]:
        brain = self._agent_brain
        pair = _call(brain, "get_pending_l2_and_timers_count", now_ts=now)
        if isinstance(pair, tuple) and len(pair) == 2: pending_l2, active_timers = pair[0], int(pair[1])
        else:
            pending_l2 = _call(brain, "get_pending_l2_confirmation", now_ts=now)
            active_timers = int(_call(brain, "get_active_timers_count", default=_call(brain, "count_active_timers", default=0)))
        ek = ek if isinstance(ek := (_call(brain, "get_eventkit_status") or getattr(brain, "eventkit_status", None)), Mapping) else {}
        return {
            "ok": True, "server_ts": round(now, 3), "costume_state": copy.deepcopy(self.state.costume_state),
            "model_profile": self.state.model_profile, "voice_lang_mode": self.state.voice_lang_mode, "screen_mode": self.state.screen_mode,
            "global_muted": bool(self.state.global_muted), "pet_focus_mode": self.state.pet_focus_mode,
            "fullscreen_voice_policy": dict(self.state.fullscreen_voice_policy), "audio_lease": self._build_audio_lease_dict_locked(now),
            "pending_l2_confirm": scrub_hub_payload(pending_l2, extra_secret=self._extra_secret()), "active_timers_count": active_timers,
            "eventkit_status": {"connected": bool(self.has_online_pet_client() or ek.get("connected", False)),
                                "calendar_auth": str(ek.get("calendar_auth") or "not_determined"), "reminders_auth": str(ek.get("reminders_auth") or "not_determined")},
            "ltm_epoch": int(_call(self._memory_consolidator, "get_memory_epoch", default=0)),
        }

    def get_sync_state(self) -> dict[str, Any]:
        now = self._now()
        with self._lock: lease_changed, snap = self._check_disconnect_failover_locked(now), self._build_sync_state_locked(now)
        if lease_changed is not None: self.publish("audio_lease_changed", {"audio_lease": lease_changed, "reason": "disconnect_failover"})
        return snap

    def update_sync_state(self, patch: Mapping[str, Any], *, origin_client_id: str = "") -> tuple[int, dict[str, Any]]:
        if not isinstance(patch, Mapping): return _err("sync state payload must be a JSON object")
        origin, new_costume, parsed = str(origin_client_id or patch.get("client_id") or "server").strip()[:64] or "server", None, {}
        if patch.get("costume_state") is not None:
            if not isinstance(raw_cs := patch["costume_state"], Mapping): return _err("costume_state must be an object")
            if "outfit" in raw_cs and str(raw_cs.get("outfit") or "").strip().lower() not in llm_client.VALID_11_OUTFITS: return _err(f"unknown costume outfit: {raw_cs.get('outfit')!r}")
            new_costume = normalize_sync_costume_state(raw_cs, fallback_vfx=self.state.costume_state.get("vfx_preset", "crimson_magic_circle"))
        valid_profiles = {"deepseek", "gemini_flash", "gemini_hydrogen"} | {str(m["id"]) for m in getattr(_call(self._llm_client, "get_runtime_config"), "available_models", ()) if isinstance(m, Mapping) and m.get("id")}
        for field, allowed, norm in (("model_profile", valid_profiles, lambda s: s), ("voice_lang_mode", VALID_VOICE_LANG_MODES, str.lower), ("screen_mode", VALID_SCREEN_MODES, str.upper), ("pet_focus_mode", VALID_PET_FOCUS_MODES, str.lower)):
            if patch.get(field) is not None:
                if (val := norm(str(patch[field]).strip())) not in allowed: return _err(f"invalid {field}: {val!r}")
                parsed[field] = val
        if patch.get("global_muted") is not None:
            if not isinstance(patch["global_muted"], bool): return _err("global_muted must be boolean")
            parsed["global_muted"] = patch["global_muted"]
        if patch.get("fullscreen_voice_policy") is not None:
            if not isinstance(raw_pol := patch["fullscreen_voice_policy"], Mapping): return _err("fullscreen_voice_policy must be an object")
            merged_pol = dict(self.state.fullscreen_voice_policy)
            for pk in ("video", "game_l2", "game_l3"):
                if raw_pol.get(pk) is not None:
                    if (pv := str(raw_pol[pk]).strip().lower()) not in VALID_FULLSCREEN_VOICE_POLICIES: return _err(f"invalid fullscreen_voice_policy[{pk!r}]: {pv!r}")
                    merged_pol[pk] = pv
            parsed["fullscreen_voice_policy"] = merged_pol
        now, costume_payload, settings_payload = self._now(), None, None
        with self._lock:
            if origin != "server": self._client_last_activity_ts[origin] = now
            if new_costume is not None and new_costume != self.state.costume_state:
                self.state.costume_state = copy.deepcopy(new_costume)
                costume_payload = {"costume_state": copy.deepcopy(new_costume), "origin_client_id": origin}
            prev_sm, diff = self.state.screen_mode, {}
            eff_sm_patch = parsed.get("screen_mode")
            if eff_sm_patch == "L4": parsed["pet_focus_mode"], parsed["global_muted"] = "normal", False
            elif prev_sm == "L4" and eff_sm_patch is None and (parsed.get("pet_focus_mode") == "silent_bubble" or parsed.get("global_muted") is True): parsed["screen_mode"] = "L2"
            for k, v in parsed.items():
                if getattr(self.state, k) != v:
                    vc = dict(v) if isinstance(v, dict) else v
                    setattr(self.state, k, vc)
                    diff[k] = dict(vc) if isinstance(vc, dict) else vc
            if diff.get("global_muted") is True or diff.get("pet_focus_mode") == "silent_bubble": self._deferred_timer_announcements.clear()
            if diff:
                settings_payload = {"updated": diff, "model_profile": self.state.model_profile, "voice_lang_mode": self.state.voice_lang_mode,
                                    "screen_mode": self.state.screen_mode, "global_muted": bool(self.state.global_muted), "pet_focus_mode": self.state.pet_focus_mode,
                                    "fullscreen_voice_policy": dict(self.state.fullscreen_voice_policy), "origin_client_id": origin}
            snap = self._build_sync_state_locked(now)
        if costume_payload is not None: self.publish("costume_changed", costume_payload, origin_client_id=origin)
        if settings_payload is not None:
            self.publish("settings_changed", settings_payload, origin_client_id=origin)
            if "screen_mode" in settings_payload["updated"]:
                new_sm = str(settings_payload["screen_mode"])
                if callable(self._on_screen_mode_changed): _call(self, "_on_screen_mode_changed", prev_sm, new_sm)
                elif new_sm == "L0": _call(self._agent_brain, "flush_pending_proactive_episodes", force=True, reason="screen_mode_l0")
                if prev_sm == "L4" and new_sm != "L4": _call(self._agent_brain, "trigger_deferred_l4_consolidation", reason=f"leave_l4_to_{new_sm.lower()}")
        return 200, snap

    def _stale_lease_err_locked(self, now: float, *, error: str, reason: str, req_cid: str = "") -> dict[str, Any]:
        snap = self._build_audio_lease_dict_locked(now)
        active = snap["owner_client_id"]
        return {"ok": False, "error_code": "AUDIO_LEASE_STALE", "error": error, "reason": reason,
                "preempted_by_other": bool(active and (not req_cid or active != req_cid)),
                "owner_client_id": active, "lease_epoch": int(self._lease_epoch), "audio_lease": snap}

    def update_lease(self, *, client_id: Any, client_kind: Any = None, action: str = "acquire", reason: str = "interaction") -> tuple[int, dict[str, Any]]:
        self._reload_config_params()
        act, raw_cid = str(action or "").strip().lower(), str(client_id or "").strip()
        if act not in VALID_LEASE_ACTIONS: return _err(f"invalid lease action: {act!r}")
        if not raw_cid: return _err("client_id is required")
        cid = normalize_client_id(raw_cid, infer_client_kind(client_kind, raw_cid))
        kind, clean_reason, now, changed, preempted_prev = infer_client_kind(client_kind, cid), redact_hub_text(str(reason or act).strip()[:64]), self._now(), False, ""
        with self._lock:
            self._client_last_activity_ts[cid] = now
            cur_active = self._owner_client_id if (self._owner_client_id and now < self._lease_expires_at) else ""
            if act == "acquire":
                if cur_active != cid: preempted_prev, changed = cur_active, True
                self._set_lease_owner_locked(cid, kind, now, bump_epoch=changed)
            elif act == "renew":
                if cur_active == cid or (not cur_active and self._owner_client_id == cid): self._set_lease_owner_locked(cid, kind, now, bump_epoch=False)
                elif not cur_active:
                    changed = True
                    self._set_lease_owner_locked(cid, kind, now, bump_epoch=True)
                else: return 409, self._stale_lease_err_locked(now, error="cannot renew lease owned by another client", reason="preempted_by_other", req_cid=cid)
            elif cur_active == cid:
                others = [s for scid, s in self._subscribers.items() if scid not in (cid, "pet-main-native") and not s.closed and s.is_transport_alive()]
                cand = next((s for s in others if s.client_id == "pet-main" or s.client_kind == "pet"), others[0] if others else None)
                self._set_lease_owner_locked(cand.client_id if cand else "", cand.client_kind if cand else "", now, bump_epoch=True)
                changed = True
            lease_snap = self._build_audio_lease_dict_locked(now)
        if changed: self.publish("audio_lease_changed", {"audio_lease": lease_snap, "previous_owner_client_id": preempted_prev, "reason": clean_reason}, origin_client_id=cid)
        return 200, {"ok": True, "changed": changed, "audio_lease": lease_snap}

    def acquire_lease_for_turn(self, client_id: str | None) -> dict[str, Any] | None:
        return self.update_lease(client_id=cid, client_kind=infer_client_kind(None, cid), action="acquire", reason="chat_turn")[1].get("audio_lease") if (cid := str(client_id or "").strip()) else None

    def _assign_utterance_audio_target_locked(self, now: float, *, prefer_pet: bool = False) -> tuple[str | None, int]:
        cur_id, cur_sub = self._owner_client_id, (self._subscribers.get(self._owner_client_id) if self._owner_client_id else None)
        cur_ok = bool(cur_id and cur_id != "pet-main-native" and now < self._lease_expires_at and cur_sub is not None and not cur_sub.closed and cur_sub.is_transport_alive())
        cand = self._pick_best_online_subscriber_locked() if (not cur_ok or prefer_pet) else None
        if cur_ok and (not prefer_pet or cand is None or not (cand.client_id == "pet-main" or cand.client_kind == "pet") or cur_id == cand.client_id):
            self._lease_expires_at, self._owner_disconnected_at = now + self._audio_lease_ttl_s, None
            return cur_id, self._lease_epoch
        if cand is None: return None, self._lease_epoch
        prev = self._owner_client_id
        self._set_lease_owner_locked(cand.client_id, cand.client_kind, now, bump_epoch=True)
        self.publish("audio_lease_changed", {"audio_lease": self._build_audio_lease_dict_locked(now), "previous_owner_client_id": prev, "reason": "proactive_target_assigned"}, origin_client_id="server")
        return cand.client_id, self._lease_epoch

    def validate_tts_lease(self, client_id: Any = None, lease_epoch: Any = None) -> tuple[bool, dict[str, Any] | None]:
        has_cid, has_epoch = (client_id is not None and str(client_id).strip() != ""), (lease_epoch is not None and str(lease_epoch).strip() != "")
        if not has_cid and not has_epoch: return True, None
        req_cid, req_epoch, now = (str(client_id).strip() if has_cid else ""), None, self._now()
        if has_epoch:
            try:
                if isinstance(lease_epoch, bool): raise ValueError("bool")
                req_epoch = int(str(lease_epoch).strip())
            except (TypeError, ValueError):
                with self._lock: return False, self._stale_lease_err_locked(now, error="invalid lease_epoch", reason="invalid_lease_epoch", req_cid=req_cid)
        with self._lock:
            cur_epoch = self._lease_epoch
            active_owner = self._owner_client_id if (self._owner_client_id and now < self._lease_expires_at) else ""
            # BUG 2A: unpreempted owner auto-renews seamlessly even past 45s TTL -> 200
            if self._owner_client_id and req_cid == self._owner_client_id and (req_epoch is None or req_epoch == cur_epoch):
                self._lease_expires_at, self._owner_disconnected_at, self._client_last_activity_ts[req_cid] = max(self._lease_expires_at, now + self._audio_lease_ttl_s), None, now
                return True, None
            if not req_cid and active_owner and req_epoch == cur_epoch:
                self._lease_expires_at, self._client_last_activity_ts[active_owner] = max(self._lease_expires_at, now + self._audio_lease_ttl_s), now
                return True, None
            if active_owner and req_cid and req_cid != active_owner:
                return False, self._stale_lease_err_locked(now, error="audio lease owned by another client", reason="preempted_by_other", req_cid=req_cid)
            if req_epoch is not None and req_epoch != cur_epoch:
                r = "preempted_by_other" if (active_owner and (not req_cid or active_owner != req_cid)) else "stale_epoch"
                return False, self._stale_lease_err_locked(now, error="audio lease preempted (stale lease_epoch)", reason=r, req_cid=req_cid)
            return False, self._stale_lease_err_locked(now, error="audio lease expired or unacquired", reason="expired_or_unacquired", req_cid=req_cid)

    # -- Client Activity, P0..P3, Proactive & Timer Daemon ------------------
    def get_chat_epoch(self) -> int:
        if callable(self._get_chat_epoch_fn):
            with contextlib.suppress(Exception): return int(self._get_chat_epoch_fn())
        return self._fallback_chat_epoch
    def begin_p0_turn(self, *, client_id: str = "", turn_id: str | None = None) -> ActiveTurnHandle:
        now = self._now()
        h = ActiveTurnHandle(turn_id=turn_id or f"turn_{secrets.token_hex(6)}", client_id=str(client_id or "").strip(), started_at=now)
        with self._lock:
            self._fallback_chat_epoch += 1
            self._active_turns[h.turn_id] = h
            if h.client_id:
                self._typing_until_by_client.pop(h.client_id, None)
                self._client_last_activity_ts[h.client_id] = now
        return h
    def end_p0_turn(self, handle_or_turn_id: ActiveTurnHandle | str | None, *, completed: bool = True) -> None:
        if handle_or_turn_id is None: return
        tid = handle_or_turn_id.turn_id if isinstance(handle_or_turn_id, ActiveTurnHandle) else str(handle_or_turn_id)
        with self._lock:
            self._active_turns.pop(tid, None)
            if completed: self._last_p0_turn_end_ts = self._now()
    def interrupt_active_turns(self, *, client_id: str = "", reason: str = "manual_stop") -> tuple[int, dict[str, Any]]:
        if (norm_reason := str(reason or "manual_stop").strip().lower()) not in VALID_INTERRUPT_REASONS: return _err(f"unsupported interrupt reason: {norm_reason!r}")
        origin, now, aborted_ids = str(client_id or "server").strip()[:64] or "server", self._now(), []
        with self._lock:
            self._fallback_chat_epoch += 1
            for tid, h in list(self._active_turns.items()):
                h.interrupt_reason = norm_reason
                h.abort_event.set()
                aborted_ids.append(tid)
            self._audio_playing_until_by_client.clear()
        res = _call(self._agent_brain, "cancel_pending_confirmations", decided_by_client_id=origin, now_ts=now) if norm_reason in ("manual_stop", "user_stop") else None
        cancelled_ids = [str(x) for x in res] if isinstance(res, list) else []
        for cid in cancelled_ids:
            self.publish("l2_confirm_resolved", {"confirm_id": cid, "status": "rejected", "decision": "reject", "reason": f"interrupted:{norm_reason}", "decided_by_client_id": origin, "segments": []}, origin_client_id=origin)
        ev = self.publish("turn_interrupted", {"reason": norm_reason, "client_id": origin, "turn_id": aborted_ids[-1] if aborted_ids else "", "aborted_turns": aborted_ids, "cancelled_confirm_ids": cancelled_ids}, origin_client_id=origin)
        return 200, {"ok": True, "interrupted": bool(aborted_ids or cancelled_ids), "reason": norm_reason, "aborted_turns": aborted_ids, "cancelled_confirm_ids": cancelled_ids, "event_seq": ev["seq"]}
    @staticmethod
    def _prune_map(mapping: dict[str, float], now: float) -> bool:
        for k in [k for k, exp in mapping.items() if exp <= now]: mapping.pop(k, None)
        return bool(mapping)
    def update_activity(self, payload: Mapping[str, Any]) -> tuple[int, dict[str, Any]]:
        if not isinstance(payload, Mapping): return _err("activity payload must be a JSON object")
        cid, now, host_idle = normalize_client_id(payload.get("client_id") or "studio-anon"), self._now(), None
        if payload.get("host_idle_seconds") is not None:
            try:
                host_idle = float(payload["host_idle_seconds"])
                if not math.isfinite(host_idle) or host_idle < 0.0: raise ValueError("neg")
            except (TypeError, ValueError): return _err("host_idle_seconds must be a non-negative number")
        if (user_typing := payload.get("user_typing")) is not None and not isinstance(user_typing, bool): return _err("user_typing must be boolean")
        audio_playing = payload.get("audio_playing") if isinstance(payload.get("audio_playing"), bool) else None
        with self._lock:
            self._client_last_activity_ts[cid] = now
            if (sub := self._subscribers.get(cid)) is not None: sub.last_seen_at = now
            if self._owner_client_id == cid: self._lease_expires_at, self._owner_disconnected_at = max(self._lease_expires_at, now + self._audio_lease_ttl_s), None
            if user_typing is True: self._typing_until_by_client[cid] = now + CLIENT_TYPING_WINDOW_S
            elif user_typing is False: self._typing_until_by_client.pop(cid, None)
            if audio_playing is True: self._audio_playing_until_by_client[cid], self._last_p0_turn_end_ts = now + CLIENT_AUDIO_PLAYING_WINDOW_S, now
            elif audio_playing is False and self._audio_playing_until_by_client.pop(cid, None) is not None: self._last_p0_turn_end_ts = now
            typing_active = self._prune_map(self._typing_until_by_client, now)
        tracker = getattr(self._agent_brain, "temporal_tracker", None) if self._agent_brain is not None else None
        if tracker is not None and callable(getattr(tracker, "record_activity", None)): _call(tracker, "record_activity", client_id=cid, user_typing=user_typing, host_idle_seconds=host_idle, now_ts=now)
        elif host_idle is not None: _call(self._agent_brain, "record_host_idle", host_idle, now_ts=now)
        return 200, {"ok": True, "client_id": cid, "user_typing_active": typing_active, "host_idle_seconds": host_idle, "server_ts": round(now, 3)}
    def is_p0_active(self, now_ts: float | None = None) -> bool:
        now = self._now() if now_ts is None else float(now_ts)
        if _call(self._chat_lock, "locked", default=False): return True
        with self._lock:
            if self._active_turns: return True
        return _call(self._agent_brain, "get_pending_l2_confirmation", now_ts=now) is not None
    def check_p2_busy_reason(self, now_ts: float | None = None, *, now: float | None = None, screen_mode: str | None = None) -> str | None:
        self._reload_config_params()
        eff_now = self._now() if (now_ts is None and now is None) else float(now if now is not None else now_ts)
        if self.is_p0_active(eff_now): return "busy"
        with self._lock:
            quiet_busy = (str(screen_mode or self.state.screen_mode or "").strip().upper() != "L4") and self._last_p0_turn_end_ts > 0.0 and (eff_now - self._last_p0_turn_end_ts) < self._proactive_quiet_after_turn_s
            if self._active_p1_count > 0 or self._prune_map(self._typing_until_by_client, eff_now) or self._prune_map(self._audio_playing_until_by_client, eff_now) or quiet_busy: return "busy"
        return None
    def _discard_screen_auto(self, att_id: str | None) -> bool:
        if not (aid := str(att_id or "").strip()) or self._agent_brain is None: return False
        for target, attr in ((self._agent_brain, "discard_staged_attachment"), (getattr(self._agent_brain, "staging_pool", None), "discard")):
            if callable(getattr(target, attr, None)): return bool(_call(target, attr, aid, source_filter="screen_auto", default=False))
        return False
    def _prune_proactive_contexts_locked(self, now: float) -> None:
        if not self._active_proactive_contexts: return
        for uid in [u for u, it in self._active_proactive_contexts.items() if float(it.get("expires_at", 0.0)) <= now]: self._active_proactive_contexts.pop(uid, None)
        while len(self._active_proactive_contexts) > MAX_PROACTIVE_CONTEXT_ITEMS: self._active_proactive_contexts.popitem(last=False)
    def store_proactive_context(self, *, utterance_id: str, source: str, event_type: str | None, event_context: str, segments: Sequence[Mapping[str, Any]], timer_id: str | None = None, now_ts: float | None = None) -> dict[str, Any]:
        now, extra = (self._now() if now_ts is None else float(now_ts)), self._extra_secret()
        clean_segs = [scrub_hub_payload(dict(s), extra_secret=extra) for s in segments if isinstance(s, Mapping)]
        entry = {"utterance_id": utterance_id, "source": source, "event_type": event_type, "timer_id": timer_id, "event_context": redact_hub_text(event_context, extra_secret=extra)[:240],
                 "segments": clean_segs, "zh_text": " ".join(str(s.get("zh") or "").strip() for s in clean_segs if str(s.get("zh") or "").strip()), "created_at": now, "expires_at": now + self._proactive_context_ttl_s}
        with self._lock:
            self._prune_proactive_contexts_locked(now)
            self._active_proactive_contexts[utterance_id] = entry
            self._active_proactive_contexts.move_to_end(utterance_id)
        return copy.deepcopy(entry)
    def _get_proactive_context(self, uid_raw: str | None, *, consume: bool, now_ts: float | None = None) -> dict[str, Any] | None:
        if not (uid := str(uid_raw or "").strip()): return None
        now = self._now() if now_ts is None else float(now_ts)
        with self._lock:
            self._prune_proactive_contexts_locked(now)
            entry = self._active_proactive_contexts.pop(uid, None) if consume else self._active_proactive_contexts.get(uid)
            return copy.deepcopy(entry) if (entry and float(entry.get("expires_at", 0.0)) > now) else None
    def consume_proactive_context(self, proactive_reply_to_id: str | None, *, now_ts: float | None = None) -> dict[str, Any] | None: return self._get_proactive_context(proactive_reply_to_id, consume=True, now_ts=now_ts)
    def peek_proactive_context(self, proactive_reply_to_id: str | None, *, now_ts: float | None = None) -> dict[str, Any] | None: return self._get_proactive_context(proactive_reply_to_id, consume=False, now_ts=now_ts)
    def _prefer_zh_voice(self) -> bool: return (self.state.voice_lang_mode == "zh") if self.state.voice_lang_mode in ("zh", "ja") else (_call(self._memory_store, "get_default_voice_lang", default="ja") == "zh")
    def _emit_proactive(self, *, source: str, event_type: str | None, event_context: str, segments: Sequence[Mapping[str, Any]], should_speak: bool, audio_target_client_id: str | None, lease_epoch: int, origin_client_id: str, now: float, timer_id: str | None = None, screen_mode: str = "", memory_candidate: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
        uid = f"pro_{secrets.token_hex(8)}"
        stored = self.store_proactive_context(utterance_id=uid, source=source, event_type=event_type, event_context=event_context, segments=segments, timer_id=timer_id, now_ts=now)
        payload = {"utterance_id": uid, "source": source, "event_type": event_type, "timer_id": timer_id, "segments": stored["segments"], "should_speak": bool(should_speak), "audio_target_client_id": audio_target_client_id, "lease_epoch": int(lease_epoch), "expires_at": round(float(stored["expires_at"]), 3)}
        ev = self.publish("proactive_utterance", payload, origin_client_id=origin_client_id)
        if source == "screen_proactive":
            rec = {"utterance_id": uid, "source": source, "event_type": event_type, "event_context": stored["event_context"], "segments": stored["segments"], "zh_text": stored["zh_text"], "created_at": now, "screen_mode": screen_mode or self.state.screen_mode, "model_profile": self.state.model_profile, "memory_candidate": dict(memory_candidate) if isinstance(memory_candidate, Mapping) else None}
            if callable(self._on_proactive_emitted): _call(self, "_on_proactive_emitted", rec)
            else: _call(self._agent_brain, "commit_proactive_utterance", rec)
        return payload, ev

    def handle_proactive_trigger(self, payload: Mapping[str, Any], *, generate_fn: Callable[[dict[str, Any]], list[dict[str, Any]]] | None = None) -> tuple[int, dict[str, Any]]:
        if not isinstance(payload, Mapping): return _err("proactive trigger payload must be a JSON object")
        if (ev_type := str(payload.get("event_type") or "").strip().lower()) not in VALID_PROACTIVE_EVENT_TYPES: return _err(f"invalid event_type: {ev_type!r}")
        raw_att, raw_sm = payload.get("attachment_id"), payload.get("screen_mode")
        att_id = str(raw_att).strip() if isinstance(raw_att, str) and raw_att.strip() else None
        eff_sm = str(raw_sm).strip().upper() if (raw_sm is not None and str(raw_sm).strip()) else self.state.screen_mode
        if eff_sm not in VALID_SCREEN_MODES:
            self._discard_screen_auto(att_id)
            return _err(f"invalid screen_mode: {raw_sm!r}")
        if self.state.screen_mode == "L0" or eff_sm == "L0":
            return 200, {"ok": True, "accepted": False, "skip_reason": "screen_mode_l0", "discarded_attachment": self._discard_screen_auto(att_id)}
        is_fs = bool(payload.get("is_fullscreen", payload.get("is_fullscreen_app", False)))
        voice_ov = v if (v := str(payload.get("voice_override") or "auto").strip().lower()) in ("auto", "silent_bubble", "allow_voice") else "auto"
        origin, event_ctx, front_cat = normalize_client_id(payload.get("client_id") or "pet-main", "pet"), redact_hub_text(str(payload.get("event_context") or "").strip()[:500]), str(payload.get("frontmost_category") or payload.get("frontmostCategory") or "").strip().lower()
        app_nm, bnd_id, win_ttl = payload.get("app_name") or payload.get("appName"), payload.get("bundle_id") or payload.get("bundleId"), payload.get("window_title") or payload.get("windowTitle")
        reuse_vis = payload.get("reuse_last_vision") if "reuse_last_vision" in payload else payload.get("reuseLastVision")
        diff_sc = payload.get("frame_diff_score") if "frame_diff_score" in payload else payload.get("frameDiffScore")
        if self.check_p2_busy_reason(self._now(), screen_mode=eff_sm) is not None:
            return 200, {"ok": True, "accepted": False, "skip_reason": "busy", "discarded_attachment": self._discard_screen_auto(att_id)}
        entry_epoch, prefer_zh, mem_cand, err_code = self.get_chat_epoch(), self._prefer_zh_voice(), None, ""
        try:
            segs = generate_fn({"event_type": ev_type, "screen_mode": eff_sm, "event_context": event_ctx, "attachment_id": att_id, "is_fullscreen": is_fs, "model_profile": self.state.model_profile, "prefer_zh": prefer_zh, "frontmost_category": front_cat, "app_name": app_nm, "bundle_id": bnd_id, "window_title": win_ttl, "reuse_last_vision": reuse_vis, "frame_diff_score": diff_sc}) if callable(generate_fn) else None
            if not segs:
                res = _call(self._agent_brain, "generate_proactive_utterance", event_type=ev_type, event_context=event_ctx_or_default(ev_type, event_ctx), attachment_id=att_id, screen_mode=eff_sm, is_fullscreen=is_fs, model_profile=self.state.model_profile, prefer_zh=prefer_zh, llm_client_inst=self._llm_client, frontmost_category=front_cat, frontmost_app=payload.get("frontmost_app"), app_name=app_nm, bundle_id=bnd_id, window_title=win_ttl, reuse_last_vision=reuse_vis, frame_diff_score=diff_sc)
                if isinstance(res, dict):
                    if isinstance(res.get("proactive_memory_candidate"), Mapping): mem_cand = res["proactive_memory_candidate"]
                    err_code = str(res.get("error_code") or (res["meta"].get("error_code") if isinstance(res.get("meta"), Mapping) else "") or "").strip()
                segs = list(res["segments"]) if isinstance(res, dict) and res.get("segments") else (list(res) if isinstance(res, list) and res else None)
            segs = segs or _default_proactive_fallback_segments(ev_type, event_context=event_ctx, prefer_zh=prefer_zh)
        finally: self._discard_screen_auto(att_id)
        if mem_cand is None and (front_cat or app_nm or bnd_id or win_ttl or isinstance(payload.get("frontmost_app"), Mapping)):
            fa = payload.get("frontmost_app") if isinstance(payload.get("frontmost_app"), Mapping) else {}; mem_cand = {"category": front_cat or str(fa.get("category") or ""), "app_name": str(app_nm or fa.get("app_name") or ""), "bundle_id": str(bnd_id or fa.get("bundle_id") or ""), "window_title": str(win_ttl or fa.get("window_title") or ""), "visual_gist": "" if err_code else event_ctx}
        now2 = self._now()
        if self.get_chat_epoch() != entry_epoch or self.check_p2_busy_reason(now2, screen_mode=eff_sm) is not None:
            return 200, {"ok": True, "accepted": False, "skip_reason": "busy", "discarded_attachment": bool(att_id)}
        with self._lock:
            pol_key = "video" if front_cat == "video" else ("game_l3" if eff_sm == "L3" else "game_l2")
            voice_ok = True if eff_sm == "L4" else (not self.state.global_muted and self.state.pet_focus_mode != "silent_bubble" and voice_ov != "silent_bubble" and (voice_ov == "allow_voice" or not is_fs or self.state.fullscreen_voice_policy.get(pol_key, "allow_voice" if pol_key == "game_l3" else "silent_bubble") == "allow_voice"))
            target_id, epoch = self._assign_utterance_audio_target_locked(now2, prefer_pet=True) if voice_ok else (None, self._lease_epoch)
        pro_payload, ev = self._emit_proactive(source="screen_proactive", event_type=ev_type, event_context=event_ctx, segments=segs,
                                               should_speak=voice_ok, audio_target_client_id=target_id, lease_epoch=epoch, origin_client_id=origin, now=now2, screen_mode=eff_sm, memory_candidate=mem_cand)
        return 200, {"ok": True, "accepted": True, **pro_payload, "event_seq": ev["seq"], **({"error_code": err_code} if err_code else {})}

    # -- Background `1s` Timer Daemon & Deferred P1 Replay ------------------

    def wake_timer_loop(self) -> None: self._timer_wakeup_event.set()
    def _timer_loop(self) -> None:
        while not self._shutdown_event.is_set():
            with contextlib.suppress(Exception): self.tick_once()
            self._timer_wakeup_event.wait(timeout=max(0.05, float(self._timer_tick_interval_s)))
            self._timer_wakeup_event.clear()

    def tick_once(self, *, now_ts: float | None = None, sync_announce: bool = False) -> dict[str, Any]:
        if self._shutdown_event.is_set(): return {"fired_timers": 0, "expired_l2": 0, "replayed_deferred": 0}
        self._reload_config_params()
        now = self._now() if now_ts is None else float(now_ts)
        with self._lock:
            lease_changed = self._check_disconnect_failover_locked(now)
            self._prune_proactive_contexts_locked(now)
        if lease_changed is not None: self.publish("audio_lease_changed", {"audio_lease": lease_changed, "reason": "disconnect_failover"})
        brain = self._agent_brain
        exp_attr = "expire_due_confirmations" if callable(getattr(brain, "expire_due_confirmations", None)) else "expire_overdue_confirmations"
        expired_l2 = _call(brain, exp_attr, now_ts=now, default=[])
        for item in (expired_l2 if isinstance(expired_l2, list) else ()):
            cid = str(item["confirm_id"] if isinstance(item, Mapping) else item)
            self.publish("l2_confirm_resolved", {"confirm_id": cid, "status": "expired", "decision": "expired", "decided_by_client_id": "system_timeout",
                                                 "segments": list(item.get("segments", ())) if isinstance(item, Mapping) else []}, origin_client_id="server")
        claimed = res if isinstance(res := _call(brain, "claim_due_timers", now_ts=now), list) else []
        if claimed:
            p0_busy, entry_epoch = self.is_p0_active(now), self.get_chat_epoch()
            for item in claimed:
                self.publish("timer_fired", {"timer_id": item["timer_id"], "kind": item["kind"], "title": item["title"], "pomodoro_phase": item["fired_phase"],
                                             "fired_at": round(now, 3), "deferred_voice": bool(p0_busy and int(item.get("voice_announce", 1)) == 1)}, origin_client_id="server")
                upd: dict[str, Any] = {"op": "fired", "timer": item["updated_row"]}
                if isinstance(snap_t := _call(brain, "list_timers_and_todos", now_ts=now), Mapping):
                    upd.update(timers=snap_t.get("timers", []), todos=snap_t.get("todos", []), active_timers_count=int(snap_t.get("active_timers_count", 0)))
                self.publish("timer_updated", upd, origin_client_id="server")
                job = {"timer": item, "fired_at": now, "entry_chat_epoch": entry_epoch}
                self._process_timer_announcement_job(job, now_override=now) if sync_announce else _put_drop_oldest(self._announce_queue, job, preserve_none=True)
        return {"fired_timers": len(claimed), "expired_l2": len(expired_l2) if isinstance(expired_l2, list) else 0, "replayed_deferred": self._maybe_replay_deferred_announcements(now)}

    def _announce_worker_loop(self) -> None:
        while not self._shutdown_event.is_set():
            try: job = self._announce_queue.get(timeout=0.5)
            except queue.Empty: continue
            if job is None or self._shutdown_event.is_set(): break
            with contextlib.suppress(Exception): self._process_timer_announcement_job(job)

    def _process_timer_announcement_job(self, job: Mapping[str, Any], *, now_override: float | None = None) -> None:
        item, entry_epoch = job["timer"], int(job.get("entry_chat_epoch", 0))
        timer_id, title, kind, phase = str(item["timer_id"]), str(item.get("title") or "定时提醒"), str(item.get("kind") or "reminder"), str(item.get("fired_phase") or "none")
        prefer_zh, timeout_s = self._prefer_zh_voice(), max(0.05, min(4.0, float(self._timer_llm_timeout_s)))
        with self._lock: self._active_p1_count += 1
        try:
            res = _call(self._agent_brain, "generate_timer_reminder_segments", item, title=title, kind=kind, pomodoro_phase=phase,
                        prefer_zh=prefer_zh, llm_client_inst=self._llm_client, model_profile=self.state.model_profile, timeout_s=timeout_s)
            segs = res if (isinstance(res, list) and res) else build_local_megumin_timer_segments(title, kind=kind, pomodoro_phase=phase, prefer_zh=prefer_zh)
            if self._shutdown_event.is_set(): return
            now2 = self._now() if now_override is None else float(now_override)
            p0_busy = self.is_p0_active(now2) or (self.get_chat_epoch() != entry_epoch)
            with self._lock:
                p0_busy = p0_busy or self._prune_map(self._audio_playing_until_by_client, now2)
                voice_ok = int(item.get("voice_announce", 1)) == 1 and not self.state.global_muted and self.state.pet_focus_mode == "normal"
                if p0_busy:
                    should_speak, target_id, epoch = False, None, self._lease_epoch
                    if voice_ok: self._deferred_timer_announcements.append({"timer_id": timer_id, "title": title, "segments": copy.deepcopy(segs), "queued_at": now2, "expires_at": now2 + DEFERRED_TIMER_TTL_S})
                elif voice_ok: target_id, epoch, should_speak = *self._assign_utterance_audio_target_locked(now2), True
                else: should_speak, target_id, epoch = False, None, self._lease_epoch
            self._emit_proactive(source="timer", event_type=None, event_context=f"定时提醒到点：{title}", segments=segs, should_speak=should_speak, audio_target_client_id=target_id, lease_epoch=epoch, origin_client_id="server", now=now2, timer_id=timer_id)
        finally:
            with self._lock:
                if self._active_p1_count > 0: self._active_p1_count -= 1

    def _maybe_replay_deferred_announcements(self, now: float) -> int:
        with self._lock:
            while self._deferred_timer_announcements and float(self._deferred_timer_announcements[0]["expires_at"]) <= now: self._deferred_timer_announcements.popleft()
            if not self._deferred_timer_announcements: return 0
            if self.state.global_muted or self.state.pet_focus_mode != "normal":
                self._deferred_timer_announcements.clear()
                return 0
        if self.is_p0_active(now): return 0
        with self._lock:
            if (not self._deferred_timer_announcements or self._prune_map(self._audio_playing_until_by_client, now)
                    or (self._last_p0_turn_end_ts > 0.0 and (now - self._last_p0_turn_end_ts) < self._deferred_timer_idle_s)): return 0
            item, (target_id, epoch) = self._deferred_timer_announcements.popleft(), self._assign_utterance_audio_target_locked(now)
            self._last_p0_turn_end_ts = now
        self._emit_proactive(source="timer", event_type=None, event_context=f"延迟补播提醒：{item['title']}", segments=item["segments"], should_speak=True, audio_target_client_id=target_id, lease_epoch=epoch, origin_client_id="server", now=now, timer_id=item["timer_id"])
        return 1

    # -- Deterministic Teardown ---------------------------------------------

    def clear_proactive_contexts(self) -> None:
        with self._lock: self._active_proactive_contexts.clear()

    def begin_shutdown(self) -> None:
        self._shutdown_event.set()
        self._timer_wakeup_event.set()
        with self._lock:
            subs = list(self._subscribers.values())
            for h in self._active_turns.values(): h.abort_event.set()
        for sub in subs: sub.close(reason="server_shutdown")

    def close(self) -> None:
        self.begin_shutdown()
        with self._lock:
            self._subscribers.clear()
            self._active_turns.clear()
            self._active_proactive_contexts.clear()
            self._deferred_timer_announcements.clear()
        _put_drop_oldest(self._announce_queue, None)
        for th in (self._timer_thread, self._announce_thread):
            if th is not None and th.is_alive() and th is not threading.current_thread(): th.join(timeout=0.8)

__all__ = [
    "AUDIO_LEASE_DISCONNECT_GRACE_S", "AUDIO_LEASE_TTL_S", "ActiveTurnHandle", "DEFERRED_TIMER_MAX_ITEMS",
    "DEFERRED_TIMER_REPLAY_IDLE_S", "DEFERRED_TIMER_TTL_S", "FROZEN_18_SSE_EVENT_TYPES", "FROZEN_5_PROACTIVE_EVENT_TYPES",
    "MAX_SSE_SUBSCRIBERS", "PROACTIVE_CONTEXT_TTL_S", "PROACTIVE_QUIET_AFTER_TURN_S", "RealtimeHub",
    "SSESubscriber", "SSE_HEARTBEAT_INTERVAL_S", "SSE_QUEUE_MAXSIZE", "SSE_REPLAY_BUFFER_SIZE", "SharedSyncState",
    "TIMER_ANNOUNCE_LLM_TIMEOUT_S", "TIMER_TICK_INTERVAL_S", "VALID_INTERRUPT_REASONS", "VALID_PROACTIVE_EVENT_TYPES",
    "VALID_SCREEN_MODES", "VALID_SSE_EVENT_TYPES", "build_local_megumin_timer_segments", "event_ctx_or_default",
    "infer_client_kind", "normalize_client_id", "normalize_sync_costume_state", "redact_hub_text", "scrub_hub_payload",
]
