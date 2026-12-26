"""Coordinate L3 streaming early-publish, inline frame staging, and lock-free memory commits."""
from __future__ import annotations

import contextlib
import importlib
import collections
import re
import uuid
import math
import queue
import secrets
import threading
import time
from typing import Mapping


def _send_l3_preview(hub, sub, route, segment=None):
    """Under hub._lock. Never publish, replay or store a draft as an utterance."""
    if sub.closed:
        return False
    preview = dict(route, phase="prefetch" if segment else "cancel",
                   should_speak=bool(segment), partial_zh=bool(segment),
                   segments=[segment] if segment else [])
    # Distinct from the last snapshot; other clients never receive the hint.
    hub._event_seq += 1
    frame = {"seq": hub._event_seq, "type": "proactive_utterance", "ts": hub._now(),
             "origin_client_id": "server", "payload": preview}
    # A speculative draft may be dropped. Its cancellation must displace
    # the oldest frame and signal resync when the owner's queue is full.
    if segment is None:
        return sub.enqueue_nonblocking(frame)
    try:
        sub.queue.put_nowait(frame)
        return True
    except queue.Full:
        return False


def _commit_proactive_outside_lock(hub, rec, call):
    """Commit emitted proactive utterance outside hub._lock to avoid blocking SSE/leases."""
    if callable(getattr(hub, "_on_proactive_emitted", None)):
        call(hub, "_on_proactive_emitted", rec)
    else:
        call(hub._agent_brain, "commit_proactive_utterance", rec)


def _sync_inline_perception(hub, payload, eff_sm, app_nm, bnd_id, win_ttl, front_cat, is_fs, diff_sc, captured_at, origin, call):
    """Refresh screen perception snapshot when the native client skips /api/perception/screen."""
    if eff_sm != "L3":
        return
    has_inline = isinstance(payload.get("inline_frame"), Mapping)
    has_ocr = "ocr_text" in payload or "ocrText" in payload
    if not (has_inline or has_ocr or payload.get("permission_denied") or payload.get("capture_degraded")):
        return
    if not (app_nm or bnd_id or payload.get("permission_denied") or payload.get("capture_degraded")):
        return
    ocr_text = payload.get("ocr_text") if "ocr_text" in payload else payload.get("ocrText")
    ocr_chars = payload.get("ocr_char_count") if "ocr_char_count" in payload else payload.get("ocrCharCount")
    ocr_density = payload.get("ocr_char_density") if "ocr_char_density" in payload else payload.get("ocrCharDensity")
    if not (has_inline or payload.get("attachment_id") or ocr_text or
            payload.get("permission_denied") or payload.get("capture_degraded")):
        # A missing frame plus empty OCR is not evidence of recovered permission.
        return
    front_app = payload.get("frontmost_app")
    if not isinstance(front_app, Mapping):
        front_app = {
            "bundle_id": str(bnd_id or ""),
            "app_name": str(app_nm or ""),
            "window_title": str(win_ttl or ""),
            "category": front_cat or "other",
            "is_fullscreen": bool(is_fs),
        }
    snap_payload = {
        "client_id": origin,
        "captured_at": captured_at,
        "screen_mode": eff_sm,
        "frontmost_app": dict(front_app),
        "frame_diff_score": float(diff_sc) if isinstance(diff_sc, (int, float)) else 0.0,
        "ocr_text": str(ocr_text or ""),
        "ocr_char_count": int(ocr_chars) if isinstance(ocr_chars, int) and not isinstance(ocr_chars, bool) else len(str(ocr_text or "")),
        "ocr_char_density": float(ocr_density) if isinstance(ocr_density, (int, float)) else 0.0,
        "capture_degraded": bool(payload.get("capture_degraded")),
        "permission_denied": bool(payload.get("permission_denied")),
    }
    call(hub._agent_brain, "record_screen_perception", snap_payload)


def validate_trigger(self, payload, VALID_SCREEN_MODES, VALID_PROACTIVE_EVENT_TYPES, _err):
    raw_att, raw_sm = payload.get("attachment_id"), payload.get("screen_mode")
    att_id = str(raw_att).strip() if isinstance(raw_att, str) and raw_att.strip() else None
    if "invalidate_scope" in payload:
        return 200, {"ok": self.invalidate_l3_scope(payload["invalidate_scope"]), "accepted": False, "outcome": "cancelled"}
    if payload.get("discard_only") is True:
        return 200, {"ok": True, "accepted": False, "skip_reason": "cancelled",
                     "discarded_attachment": self._discard_screen_auto(att_id)}
    eff_sm = str(raw_sm).strip().upper() if (raw_sm is not None and str(raw_sm).strip()) else self.state.screen_mode
    if eff_sm not in VALID_SCREEN_MODES:
        self._discard_screen_auto(att_id)
        return _err(f"invalid screen_mode: {raw_sm!r}")
    eff_sm = min(self.state.screen_mode, eff_sm)
    if eff_sm == "L0" or (eff_sm == "L1" and att_id):
        return 200, {"ok": True, "accepted": False, "skip_reason": f"screen_mode_{eff_sm.lower()}", "discarded_attachment": self._discard_screen_auto(att_id)}
    ev_type = str(payload.get("event_type") or "").strip().lower()
    if ev_type not in VALID_PROACTIVE_EVENT_TYPES:
        self._discard_screen_auto(att_id)
        return _err(f"invalid event_type: {ev_type!r}")
    return att_id, eff_sm, ev_type


def _uuid(value):
    if isinstance(value, str) and re.fullmatch(r"[\da-fA-F]{8}(?:-[\da-fA-F]{4}){3}-[\da-fA-F]{12}", value, re.ASCII):
        return value
    return ""


class L3Scopes:
    """Session-only scope tombstones and cancellation routes. All access under hub._lock."""

    def __init__(self):
        self.revoked = collections.OrderedDict()
        self.live = collections.OrderedDict()
        self.finishing = None  # at most one audio owner, routing only, never a live generation
        self.current = ""
        self.observations = collections.OrderedDict()
        self.window = None
        self.playing = {}
        self.draft = None  # single flight, routing metadata only

    def user_audio(self, hub, cid, playing, now):
        """Bind playback to the source at onset, even if cancelled before the falling edge."""
        active = hub._audio_playing_until_by_client
        if playing is None:
            return False
        if not playing:
            own = self.playing.pop(cid, None)
            if own and self.finishing and self.finishing[1]["utterance_id"] == own[0]:
                self.finishing = None
            return own is None and cid in active
        self.playing = {k: v for k, v in self.playing.items() if active.get(k, 0) > now}
        if active.get(cid, 0) > now:
            # A chat takeover can start new speech without a quiet frame.
            own = self.playing.get(cid)
            if own and own[2] == hub._fallback_chat_epoch:
                return False
            self.playing.pop(cid, None)
            return True
        if cid == hub._l3_speaker and hub.state.screen_mode == "L3":
            # Device onset may be reported just after the foreground changed.
            routes = list(reversed(self.live.values()))
            if self.finishing:
                routes.append(self.finishing)
            for _, route in routes:
                if (cid == route["audio_target_client_id"] and route["lease_epoch"] == hub._lease_epoch
                        and route["expires_at"] > now):
                    self.playing[cid] = (route["utterance_id"], route["lease_epoch"], hub._fallback_chat_epoch)
                    return False
        return True

    def admit(self, hub, scope, observation_id, window):
        # Only retain a process-salted hash of the source identity. A late
        # packet cannot reuse an observation, or attach its scope to a new title.
        if scope == self.current and self.window != window:
            self.revoke(hub, scope)
            return False
        if scope in self.revoked or observation_id in self.observations:
            return False
        if scope != self.current:
            self.revoke(hub, self.current)
            self.current, self.window = scope, window
        self.observations[observation_id] = True
        if len(self.observations) > 1024:
            self.observations.popitem(last=False)
        return True

    def settings_changed(self, hub):
        self.revoke(hub, self.current)
        self.cancel(hub)

    @staticmethod
    def replay_copy(frame):
        if frame["type"] == "proactive_utterance" and frame["payload"].get("screen_mode") == "L3":
            # Late speech cannot be replayed. Keep only sequencing metadata;
            # a generated line can quote a transient caption.
            return type(frame)({**frame, "payload": {k: v for k, v in frame["payload"].items() if k != "segments"}})
        return frame

    def track(self, scope, payload):
        # Keep metadata only. Never duplicate a generated caption or a picture here.
        self.live[payload["utterance_id"]] = (scope, {key: payload.get(key) for key in (
            "source", "event_type", "screen_mode", "model_profile", "lease_epoch",
            "lease_expires_at", "expires_at", "utterance_id", "observation_id", "audio_target_client_id",
        )})
        while len(self.live) > 24:
            self.live.popitem(last=False)

    def revoke(self, hub, raw, *, window_changed=False):
        scope = _uuid(raw).lower()
        if not scope:
            return False
        with hub._lock:
            self.revoked[scope] = True
            if len(self.revoked) > 1024:
                self.revoked.popitem(last=False)
            self.cancel(hub, scope=scope, finish_current=window_changed)
            if self.current == scope:
                self.current = ""
            return True

    def cancel(self, hub, *, scope=None, uid=None, voiced_only=False, keep_context=False, finish_current=False):
        # Generation cleanup (uid only) must not interrupt audio left to finish.
        # Explicit revocation, user turns and lease changes still take priority.
        if self.finishing and uid is None and not finish_current:
            old_scope, route = self.finishing
            if scope is None or scope == old_scope:
                self.finishing = None
                if route["expires_at"] > hub._now():
                    hub.publish("proactive_utterance", dict(route, phase="cancel", should_speak=False))
        if self.draft:
            draft_scope, sub_id, route = self.draft
            if ((scope is None or scope == draft_scope) and (uid is None or uid == route["utterance_id"])):
                self.draft = None
                sub = hub._subscribers.get(route["audio_target_client_id"])
                if sub and sub.sub_id == sub_id:
                    _send_l3_preview(hub, sub, route)
        for key, (owner, fields) in list(self.live.items()):
            if scope is not None and owner != scope or uid is not None and key != uid:
                continue
            if voiced_only and not fields["audio_target_client_id"]:
                continue
            self.live.pop(key)
            if not keep_context:
                hub._active_proactive_contexts.pop(key, None)
            if fields["expires_at"] > hub._now():
                packet = dict(fields, phase="cancel", should_speak=False)
                if finish_current and fields["audio_target_client_id"] and fields["observation_id"]:
                    self.finishing = (owner, fields)
                    packet["finish_current"] = True
                hub.publish("proactive_utterance", packet)


# Match the native exact-ID allowlist (AppCategoryClassifier.knownPlayer/knownBrowser).
# A browser additionally needs a per-window grant in ScreenPerceptionEngine.
_VIDEO_SOURCES = frozenset({
    "com.colliderli.iina", "org.videolan.vlc", "com.apple.quicktimeplayerx", "io.mpv",
    "com.firecore.infuse", "com.apple.tv", "com.cocoable.movist", "com.bilibili.bilibilipc",
    "tv.plex.desktop", "com.eltima.elmedia6", "com.tencent.tenvideo", "com.iqiyi.player", "com.youku.mac",
    "com.apple.safari", "com.google.chrome", "company.thebrowser.browser", "company.thebrowser.dia",
    "org.mozilla.firefox", "com.microsoft.edgemac", "com.brave.browser", "com.operasoftware.opera",
    "com.vivaldi.vivaldi", "com.kagi.kagimacos", "app.zen-browser.zen", "org.chromium.chromium",
})


def _has_audio_scope(hub, payload, origin, att_id, scope, category, bundle):
    version = payload.get("caption_version")
    front = payload.get("frontmost_app")
    if isinstance(front, Mapping) and (front.get("category") != "video" or front.get("bundle_id") != bundle):
        return False
    if not (att_id and scope and _uuid(payload.get("observation_id"))
            and type(version) is int and version > 0
            and category == "video" and isinstance(bundle, str) and bundle.lower() in _VIDEO_SOURCES
            and payload.get("screen_mode") == "L3" and hub.state.screen_mode == "L3"
            and payload.get("permission_denied") is False and payload.get("capture_degraded") is False
            and origin == payload.get("client_id")
            and (origin == "pet-main" or getattr(hub._subscribers.get(origin), "client_kind", None) == "pet")):
        return False
    stage = getattr(hub._agent_brain, "staging_pool", None)
    frame = stage.get(att_id) if callable(getattr(stage, "get", None)) else None
    return bool(frame and frame.source == "screen_auto" and frame.client_id == origin)


def _aged_captions(raw, captured_at, now):
    """The native snapshot's relative ages do not include local delivery time."""
    if type(captured_at) not in (int, float) or not now - 15 <= captured_at <= now:
        return []
    elapsed = now - captured_at
    entries = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        age = item.get("seconds_ago", item.get("secondsAgo"))
        if type(age) in (int, float) and 0 <= age <= 15 - elapsed:
            entries.append(dict(item, seconds_ago=age + elapsed))
    return entries


def dispatch(hub, payload, generate_fn, eff_sm, *args):
    stream = importlib.import_module("l3_stream")
    ephemeral = (importlib.import_module("agent_brain").ephemeral_video_text()
                 if eff_sm == "L3" else contextlib.nullcontext())
    with stream.observation() as stats, ephemeral:
        stats["observation_id"] = _uuid(payload.get("observation_id")) or str(uuid.uuid4())
        code, body = _dispatch(hub, payload, generate_fn, eff_sm, *args, stats=stats)
        if eff_sm == "L3":
            body.update({k: stats[k] for k in ("observation_id", "caption_count", "first_segment_ms") if k in stats})
            reason = body.get("skip_reason")
            outcome = "published" if body.get("accepted") else (
                reason if reason in ("observed", "busy", "cancelled") else "failed")
            body.setdefault("outcome", outcome)
            if body["outcome"] in ("failed", "timeout", "tail_timeout", "tail_error"):
                body["failure_stage"] = ("after_first" if "first_segment_ms" in stats else
                                         "before_first" if stats.get("submitted") else "before_request")
        return code, body


def _dispatch(hub, payload, generate_fn, eff_sm, ev_type, att_id, origin, event_ctx, default_context, call, scrub, *, stats):
    inline_frame = payload.get("inline_frame")
    has_inline = isinstance(inline_frame, Mapping)
    if has_inline and eff_sm == "L1":
        return 200, {"ok": True, "accepted": False, "skip_reason": "screen_mode_l1", "discarded_attachment": True}

    is_fs = bool(payload.get("is_fullscreen", payload.get("is_fullscreen_app", False)))
    voice_ov = (
        v
        if (v := str(payload.get("voice_override") or "auto").strip().lower())
        in ("auto", "silent_bubble", "allow_voice")
        else "auto"
    )
    front_cat = str(payload.get("frontmost_category") or payload.get("frontmostCategory") or "").strip().lower()
    app_nm = payload.get("app_name") or payload.get("appName")
    bnd_id = payload.get("bundle_id") or payload.get("bundleId")
    win_ttl = payload.get("window_title") or payload.get("windowTitle")
    reuse_vis = payload.get("reuse_last_vision") if "reuse_last_vision" in payload else payload.get("reuseLastVision")
    diff_sc = payload.get("frame_diff_score") if "frame_diff_score" in payload else payload.get("frameDiffScore")
    raw_audio_captions = payload.get("audio_captions") if "audio_captions" in payload else payload.get("audioCaptions")
    scope = _uuid(payload.get("audio_scope")).lower() if eff_sm == "L3" else ""
    guard = None
    captured_at = payload.get("captured_at", hub._now())
    requested_profile = payload.get("model_profile")
    deadline = stats["started"] + (12.0 if eff_sm == "L3" else 30.0)

    uid = f"pro_{secrets.token_hex(8)}"
    stream_lock = threading.Lock()
    stream_state = {
        "started": False,
        "drafted": False,
        "done_sent": False,
        "voice_ok": False,
        "target_id": None,
        "lease_epoch": 0,
        "now": 0.0,
        "segments": [],
        "first_ev_seq": 0,
        "first_payload": None,
    }

    def epoch():
        return (hub.get_chat_epoch(), hub._fallback_chat_epoch, hub._proactive_epoch)

    def _other_client_audio_busy_locked(now_val: float, own_target: str | None) -> bool:
        hub._prune_map(hub._audio_playing_until_by_client, now_val)
        return any(cid != own_target for cid in hub._audio_playing_until_by_client)

    def stale() -> bool:
        if (
            entry_epoch != epoch()
            or (scope and scope in hub._l3.revoked)
            or hub._shutdown_event.is_set()
            or hub.state.screen_mode == "L0"
            or bool(call(hub._agent_brain, "proactive_expired", captured_at))
        ):
            return True
        # A cancellation poll can race the transition from draft to live.
        # Read both under the same lock used to publish the first segment.
        with hub._lock:
            started = stream_state["started"]
            own_target = stream_state["target_id"]
            if not started and stream_state["drafted"]:
                draft = hub._l3.draft
                owner = hub._subscribers.get(hub.owner_client_id)
                if (not draft or not owner or draft[1] != owner.sub_id
                        or owner.closed or draft[2]["lease_epoch"] != hub._lease_epoch):
                    return True
        if not started:
            return bool(hub.check_p2_busy_reason(screen_mode=eff_sm))
        # Once segment 0 has been early-published, our own audio_playing heartbeat on
        # own_target must NOT self-abort the tail of the same streaming observation.
        if hub.is_p0_active():
            return True
        now_val = hub._now()
        with hub._lock:
            if uid not in hub._l3.live:
                return True
            if hub._active_p1_count > 0:
                return True
            if hub._prune_map(hub._typing_until_by_client, now_val):
                return True
            if _other_client_audio_busy_locked(now_val, own_target):
                return True
        return False

    # Keep the legacy text-only L4 lease probe. L3 perception and audio
    # always require the matching mode, even if no frame survived capture.
    has_visual = bool(att_id or has_inline or raw_audio_captions or scope
                      or "ocr_text" in payload or "ocrText" in payload)
    with hub._lock:
        entry_epoch = epoch()
        selected_model = hub.state.model_profile
        if (
            (has_visual and eff_sm == "L3" and hub.state.screen_mode != "L3")
            or hub.state.screen_mode < eff_sm
            or (has_visual and str(payload.get("screen_mode") or "").strip().upper() == "L3" and eff_sm != "L3")
            or (requested_profile and requested_profile != selected_model)
        ):
            return 200, {
                "ok": True,
                "accepted": False,
                "skip_reason": "settings_changed",
                "discarded_attachment": hub._discard_screen_auto(att_id) or has_inline,
            }
        if eff_sm == "L3" and (payload.get("permission_denied") or payload.get("capture_degraded")):
            _sync_inline_perception(
                hub, payload, eff_sm, app_nm, bnd_id, win_ttl, front_cat, is_fs, diff_sc, captured_at, origin, call
            )
            hub._l3.revoke(hub, scope)
            return 200, {"ok": True, "accepted": False, "skip_reason": "cancelled",
                         "discarded_attachment": hub._discard_screen_auto(att_id) or has_inline}
        if scope in hub._l3.revoked:
            return 200, {"ok": True, "accepted": False, "skip_reason": "cancelled",
                         "discarded_attachment": hub._discard_screen_auto(att_id) or has_inline}
        if stale():
            return 200, {
                "ok": True,
                "accepted": False,
                "skip_reason": "busy",
                "discarded_attachment": hub._discard_screen_auto(att_id) or has_inline,
            }
        if scope and not hub._l3.admit(hub, scope, stats["observation_id"].lower(),
                                       hash((origin, str(bnd_id), str(win_ttl)))):
            return 200, {"ok": True, "accepted": False, "skip_reason": "cancelled",
                         "discarded_attachment": hub._discard_screen_auto(att_id) or has_inline}
        hub._proactive_epoch += 1
        entry_epoch = epoch()

    pol_key = "video" if front_cat == "video" else ("game_l3" if eff_sm in ("L3", "L4") else "game_l2")

    def can_voice():
        return (
            not hub.state.global_muted
            and hub.state.pet_focus_mode != "silent_bubble"
            and voice_ov != "silent_bubble"
            and (
                voice_ov == "allow_voice"
                or not is_fs
                or hub.state.fullscreen_voice_policy.get(
                    pol_key, "allow_voice" if pol_key == "game_l3" else "silent_bubble"
                )
                == "allow_voice"
            )
        )

    def prefetch(segment):
        # No assignment, renewal or publication here. Only the existing, live
        # owner can receive this ephemeral hint, never a reconnect or peer.
        with hub._lock:
            sub = hub._subscribers.get(hub.owner_client_id)
            remaining = stats.get("deadline", deadline) - time.monotonic()
            if (remaining <= 0 or stale() or not can_voice() or hub._prefer_zh_voice()
                    or hub.state.screen_mode != "L3" or hub.state.model_profile != selected_model
                    or not sub or not sub.l3_prefetch or sub.client_id != "pet-main"
                    or sub.client_kind != "pet" or not sub.is_transport_alive()
                    or hub._l3.draft or stream_state["started"]):
                return
            route = dict(utterance_id=uid, observation_id=stats["observation_id"], segment_index=0,
                         source="screen_proactive", screen_mode="L3", model_profile=selected_model,
                         lease_epoch=hub._lease_epoch, lease_expires_at=hub._lease_expires_at,
                         expires_at=min(hub._lease_expires_at, hub._now() + remaining),
                         audio_target_client_id=sub.client_id)
            safe = scrub(segment, extra_secret=hub._extra_secret())
            if _send_l3_preview(hub, sub, route, safe):
                hub._l3.draft = (scope, sub.sub_id, route)
                stream_state["drafted"] = True

    def stamp(pro_payload):
        if eff_sm != "L3":
            return
        stats["first_segment_ms"] = round((time.monotonic() - stats["started"]) * 1000)
        pro_payload.update(
            observation_id=stats["observation_id"], screen_mode=eff_sm, model_profile=selected_model,
            segment_index=0, lease_expires_at=hub._lease_expires_at,
        )
        if stream_state["drafted"]:
            hub._l3.draft = None
        hub._l3.track(scope, pro_payload)

    def emit_stream_done(cancel=False):
        with stream_lock:
            if not stream_state["started"] or stream_state["done_sent"]:
                return
            stream_state["done_sent"] = True
            total_segs = len(stream_state["segments"])
        with hub._lock:
            if cancel or stale():
                hub._l3.cancel(hub, uid=uid)
                return
            if uid not in hub._l3.live:
                return
            hub.publish("proactive_utterance", {
                **hub._l3.live[uid][1], "phase": "stream_done", "streaming": False,
                "total_segments": total_segs, "segment_index": total_segs - 1,
            }, origin_client_id=origin)

    def on_segment(segment, index):
        if time.monotonic() >= stats.get("deadline", deadline):
            return
        clean_seg = scrub(segment)
        if not isinstance(clean_seg, Mapping):
            return
        if not (str(clean_seg.get("zh") or "").strip() or str(clean_seg.get("ja") or "").strip()):
            return
        if index == 0:
            with hub._lock:
                if (
                    stale()
                    or hub.state.screen_mode != "L3"
                    or hub.state.model_profile != selected_model
                ):
                    return
                with stream_lock:
                    if stream_state["started"]:
                        return
                now1 = hub._now()
                voice_ok = can_voice()
                target_id, lease = (
                    hub._assign_utterance_audio_target_locked(now1, prefer_pet=True)
                    if voice_ok
                    else (None, hub._lease_epoch)
                )
                hub._l3_speaker = target_id if voice_ok else None
                stored = hub.store_proactive_context(
                    caption_guard=guard,
                    utterance_id=uid,
                    source="screen_proactive",
                    event_type=ev_type,
                    event_context=event_ctx,
                    segments=[clean_seg],
                    timer_id=None,
                    now_ts=now1,
                )
                pro_payload = {
                    "phase": "stream_start",
                    "streaming": True,
                    "utterance_id": uid,
                    "source": "screen_proactive",
                    "event_type": ev_type,
                    "timer_id": None,
                    "segments": stored["segments"],
                    "should_speak": bool(voice_ok),
                    "audio_target_client_id": target_id,
                    "lease_epoch": int(lease),
                    "expires_at": round(float(stored["expires_at"]), 3),
                }
                stamp(pro_payload)
                with stream_lock:
                    stream_state["started"] = True
                    stream_state["voice_ok"] = bool(voice_ok)
                    stream_state["target_id"] = target_id
                    stream_state["lease_epoch"] = int(lease)
                    stream_state["now"] = now1
                    stream_state["segments"] = list(stored["segments"])
                    stream_state["first_payload"] = dict(pro_payload)
                ev = hub.publish("proactive_utterance", pro_payload, origin_client_id=origin)
                with stream_lock:
                    stream_state["first_ev_seq"] = ev["seq"]
        else:
            with stream_lock:
                if not stream_state["started"] or stream_state["done_sent"]:
                    return
                prev_voice = stream_state["voice_ok"]
                target_id = stream_state["target_id"]
                lease = int(stream_state["lease_epoch"])
                started_now = stream_state["now"]
            with hub._lock:
                if (
                    stale()
                    or hub.state.screen_mode != "L3"
                    or hub.state.model_profile != selected_model
                ):
                    return
                voice_still_ok = bool(prev_voice and can_voice() and hub._lease_epoch == lease)
                if target_id and hub.owner_client_id != target_id:
                    hub._l3.cancel(hub, uid=uid)
                    return
                if prev_voice and not voice_still_ok:
                    return
                with stream_lock:
                    if stream_state["done_sent"] or index != len(stream_state["segments"]) or uid not in hub._l3.live:
                        return
                    all_segs = [*stream_state["segments"], clean_seg]
                stored = hub.store_proactive_context(
                    caption_guard=guard,
                    utterance_id=uid,
                    source="screen_proactive",
                    event_type=ev_type,
                    event_context=event_ctx,
                    segments=all_segs,
                    timer_id=None,
                    now_ts=started_now,
                )
                with stream_lock:
                    stream_state["segments"] = list(stored["segments"])
                    seg_idx = len(stream_state["segments"]) - 1
                    latest_seg = stream_state["segments"][-1]
                append_payload = {
                    **hub._l3.live[uid][1],
                    "phase": "stream_append",
                    "streaming": True,
                    "utterance_id": uid,
                    "source": "screen_proactive",
                    "event_type": ev_type,
                    "timer_id": None,
                    "segment_index": seg_idx,
                    "segments": [latest_seg],
                    "should_speak": bool(voice_still_ok),
                    "audio_target_client_id": target_id,
                    "lease_epoch": lease,
                    "expires_at": round(float(stored["expires_at"]), 3),
                }
                hub.publish("proactive_utterance", append_payload, origin_client_id=origin)

    try:
        if not att_id and has_inline:
            src = str(inline_frame.get("source") or "screen_auto").strip().lower()
            if src != "screen_auto":
                return 400, {
                    "ok": False,
                    "error_code": "INVALID_REQUEST",
                    "error": "inline_frame source must be screen_auto",
                }
            staging_pool = getattr(hub._agent_brain, "staging_pool", None)
            if staging_pool is None or not callable(getattr(staging_pool, "stage", None)):
                return 503, {
                    "ok": False,
                    "error_code": "AGENT_BRAIN_UNAVAILABLE",
                    "error": "AgentBrain unavailable",
                }
            stage_req = dict(inline_frame)
            stage_req["source"] = "screen_auto"
            stage_req.setdefault("client_id", origin)
            st_code, st_body = staging_pool.stage(stage_req)
            if st_code != 200 or not st_body.get("attachment_id"):
                return st_code, st_body
            att_id = str(st_body["attachment_id"])

        _sync_inline_perception(
            hub, payload, eff_sm, app_nm, bnd_id, win_ttl, front_cat, is_fs, diff_sc, captured_at, origin, call
        )

        context = dict(
            event_type=ev_type,
            screen_mode=eff_sm,
            event_context=event_ctx,
            attachment_id=att_id,
            is_fullscreen=is_fs,
            model_profile=selected_model,
            prefer_zh=hub._prefer_zh_voice(),
            frontmost_category=front_cat,
            app_name=app_nm,
            bundle_id=bnd_id,
            window_title=win_ttl,
            reuse_last_vision=reuse_vis,
            frame_diff_score=diff_sc,
        )
        if stale():
            return 200, {"ok": True, "accepted": False, "skip_reason": "cancelled"}
        if (isinstance(raw_audio_captions, (list, tuple)) and raw_audio_captions
                and _has_audio_scope(hub, payload, origin, att_id, scope, front_cat, bnd_id)):
            checked_at = time.monotonic()
            fresh = _aged_captions(raw_audio_captions, payload.get("captured_at"), hub._now())
            guard = hub._agent_brain.video_caption_guard(fresh)
            if guard:
                context["audio_captions"] = fresh
                stats["audio_expires"] = checked_at + 15 - max(c["seconds_ago"] for c in fresh)
        res = {}
        segs = generate_fn(dict(context)) if callable(generate_fn) else None
        if not segs:
            if eff_sm == "L3" and att_id:
                context["on_segment"] = on_segment
                if scope and guard and can_voice() and not context["prefer_zh"]:
                    context["on_prefetch"] = prefetch
            context["event_context"] = default_context
            generated = call(
                hub._agent_brain,
                "generate_proactive_utterance",
                **context,
                abort_check=stale,
                llm_client_inst=hub._llm_client,
                frontmost_app=payload.get("frontmost_app"),
            )
            res = generated if isinstance(generated, dict) else {}
            segs = generated if isinstance(generated, list) else res.get("segments")

        candidate = res.get("proactive_memory_candidate")
        meta = res.get("meta") or {}
        err = res.get("error_code") or (meta.get("error_code") if isinstance(meta, dict) else None)
        timing = {}
        timed_out = (res.get("failure_reason") == "timeout" or err == "VISION_TIMEOUT"
                     or time.monotonic() >= stats.get("deadline", deadline))
        hint = res.get("next_look_s")
        if eff_sm == "L3" and type(hint) in (float, int) and 0 < hint < math.inf:
            timing["next_look_s"] = hint

        with stream_lock:
            early_started = stream_state["started"]

        if early_started:
            with hub._lock:
                aborted_tail = bool(res.get("aborted") or stale())
                eff_profile = hub.state.model_profile
                emit_stream_done(cancel=aborted_tail)
            if aborted_tail:
                return 200, {"ok": True, "accepted": False, "skip_reason": "cancelled", "utterance_id": uid}
            with stream_lock:
                emitted_segs = list(stream_state["segments"])
                started_now = stream_state["now"]
                first_seq = stream_state["first_ev_seq"]
                final_payload = dict(stream_state["first_payload"] or {})
            cand_obj = (
                dict(candidate)
                if isinstance(candidate, Mapping)
                else dict(
                    category=front_cat,
                    app_name=app_nm,
                    bundle_id=bnd_id,
                    window_title=win_ttl,
                    frontmost_app=payload.get("frontmost_app"),
                    visual_gist="",
                )
            )
            zh_text = " ".join(
                str(s.get("zh") or "").strip()
                for s in emitted_segs
                if isinstance(s, Mapping) and str(s.get("zh") or "").strip()
            )
            rec = {
                "utterance_id": uid,
                "source": "screen_proactive",
                "event_type": ev_type,
                "event_context": event_ctx,
                "segments": emitted_segs,
                "zh_text": zh_text,
                "created_at": started_now,
                "screen_mode": eff_sm,
                "model_profile": eff_profile,
                "memory_candidate": cand_obj,
            }
            if guard:
                rec = guard.record(rec)
            if rec and not stale():
                _commit_proactive_outside_lock(hub, rec, call)
            final_payload["segments"] = emitted_segs
            final_payload["streaming"] = False
            return 200, {
                "ok": True,
                "accepted": True,
                **final_payload,
                "event_seq": first_seq,
                "outcome": "tail_timeout" if timed_out else "tail_error" if err else "published",
                **timing,
                **({"error_code": err} if err else {}),
            }

        # Non-streaming path (silent observation, tool call, non-L3, JSON gateway, or generate_fn stub).
        with hub._lock:
            if res.get("aborted") or stale():
                return 200, {
                    "ok": True,
                    "accepted": False,
                    "skip_reason": "busy",
                    **({"outcome": "cancelled"} if eff_sm == "L3" else {}),
                    "discarded_attachment": bool(att_id),
                }
            if timed_out:
                return 200, {"ok": True, "accepted": False, "outcome": "timeout",
                             "skip_reason": err or "VISION_NET_ERROR"}
            if not segs:
                if eff_sm == "L3" and res.get("observed") and not err:
                    obs_now = hub._now()
                else:
                    return 200, {"ok": True, "accepted": False, "skip_reason": err or "generation_failed"}
            else:
                if not isinstance(candidate, Mapping):
                    candidate = dict(
                        category=front_cat,
                        app_name=app_nm,
                        bundle_id=bnd_id,
                        window_title=win_ttl,
                        frontmost_app=payload.get("frontmost_app"),
                        visual_gist="",
                    )
                now2 = hub._now()
                voice_ok = can_voice()
                target_id, lease = (
                    hub._assign_utterance_audio_target_locked(now2, prefer_pet=True)
                    if voice_ok
                    else (None, hub._lease_epoch)
                )
                stored = hub.store_proactive_context(
                    caption_guard=guard,
                    utterance_id=uid,
                    source="screen_proactive",
                    event_type=ev_type,
                    event_context=event_ctx,
                    segments=segs,
                    timer_id=None,
                    now_ts=now2,
                )
                pro_payload = {
                    "utterance_id": uid,
                    "source": "screen_proactive",
                    "event_type": ev_type,
                    "timer_id": None,
                    "segments": stored["segments"],
                    "should_speak": bool(voice_ok),
                    "audio_target_client_id": target_id,
                    "lease_epoch": int(lease),
                    "expires_at": round(float(stored["expires_at"]), 3),
                }
                hub._l3_speaker = target_id if eff_sm == "L3" else None
                rec = {
                    "utterance_id": uid,
                    "source": "screen_proactive",
                    "event_type": ev_type,
                    "event_context": stored["event_context"],
                    "segments": stored["segments"],
                    "zh_text": stored["zh_text"],
                    "created_at": now2,
                    "screen_mode": eff_sm or hub.state.screen_mode,
                    "model_profile": hub.state.model_profile,
                    "memory_candidate": dict(candidate),
                }

                stamp(pro_payload)
                ev = hub.publish("proactive_utterance", pro_payload, origin_client_id=origin)

        # Keep SQLite commits outside hub._lock.
        if not segs:
            if candidate and guard:
                candidate = guard.candidate(candidate)
            if candidate and not stale():
                call(hub._agent_brain, "commit_silent_observation", candidate, now_ts=obs_now)
            return 200, {"ok": True, "accepted": False, "skip_reason": "observed", **timing}

        if guard:
            rec = guard.record(rec)
        if rec and not stale():
            _commit_proactive_outside_lock(hub, rec, call)
        return 200, {
            "ok": True,
            "accepted": True,
            **pro_payload,
            "event_seq": ev["seq"],
            **timing,
            **({"error_code": err} if err else {}),
        }
    finally:
        with hub._lock:
            if stream_state["drafted"] and hub._l3.draft:
                hub._l3.cancel(hub, uid=uid)
        emit_stream_done()
        hub._discard_screen_auto(att_id)
