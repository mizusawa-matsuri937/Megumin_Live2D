"""Single-request L3 transport with incremental multi-segment streaming callbacks."""
from __future__ import annotations

import contextlib
import contextvars
import socket
import threading
import json
import select
import time

import llm_client


_CANCEL_POLL_S = 0.2  # Match chat stream polling without querying the hub per token.


_OBSERVATION = contextvars.ContextVar("l3_observation", default=None)


@contextlib.contextmanager
def observation():
    """Scope timings to one dispatch, including staging and prompt construction."""
    stats = {"started": time.monotonic(), "caption_count": 0}
    token = _OBSERVATION.set(stats)
    try:
        yield stats
    finally:
        _OBSERVATION.reset(token)


def report_caption_count(count):
    if (stats := _OBSERVATION.get()) is not None:
        stats["caption_count"] = max(0, min(6, int(count)))


class _WireGuard:
    """Wake any blocking HTTP read/write by shutting down only our borrowed socket."""

    def __init__(self, deadline, check):
        self.deadline = deadline
        self.check = check
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.failure = None

    def _watch(self, sock):
        while not self.done.wait(min(0.08, max(0, self.deadline - time.monotonic()))):
            try:
                self.check()
            except Exception as exc:
                with self.lock:
                    if not self.done.is_set():
                        self.failure = exc
                        with contextlib.suppress(OSError):
                            sock.shutdown(socket.SHUT_RDWR)
                return

    def _connect(self, conn):
        # getaddrinfo can ignore the socket timeout. Only dial on this thread:
        # late completion cannot upload anything or return a socket to the pool.
        ready = threading.Event()
        abandoned = threading.Event()
        errors = []

        def dial():
            try:
                conn.connect()
            except Exception as exc:
                errors.append(exc)
            finally:
                ready.set()
                if abandoned.is_set():
                    conn.close()

        threading.Thread(target=dial, daemon=True, name="L3-dial").start()
        try:
            while not ready.wait(min(0.08, max(0, self.deadline - time.monotonic()))):
                self.check()
            if errors:
                raise errors[0]
        except BaseException:
            abandoned.set()
            if conn.sock is not None:
                with contextlib.suppress(OSError):
                    conn.sock.shutdown(socket.SHUT_RDWR)
            raise

    def prepare(self, conn):
        self.check()
        if conn.sock is None:
            self._connect(conn)
        self.check()
        stats = _OBSERVATION.get()
        if stats is not None and time.monotonic() >= stats.get("audio_expires", float("inf")):
            raise ConnectionAbortedError("L3 caption expired before upload")
        conn.sock.settimeout(max(0.001, self.deadline - time.monotonic()))
        threading.Thread(target=self._watch, args=(conn.sock,), daemon=True, name="L3-watch").start()
        if (stats := _OBSERVATION.get()) is not None:
            stats["submitted"] = True

    def disarm(self):
        # Synchronize with shutdown before letting the pool lend this socket again.
        with self.lock:
            self.done.set()
            if self.failure is not None:
                raise self.failure
        if time.monotonic() >= self.deadline:
            raise TimeoutError("L3 stream deadline exceeded")


def remaining(timeout_s):
    """A continuation can shorten, but never restart, the original L3 budget."""
    stats = _OBSERVATION.get()
    if stats is None:
        return timeout_s
    limit = min(stats["started"] + min(12.0, float(timeout_s)), stats.get("deadline", float("inf")))
    return max(0.0, limit - time.monotonic())


def request_json(pool, url, headers, body, timeout_s, abort_check):
    """Single L3 text/tool continuation, bounded by the visual request's deadline."""
    now = time.monotonic()
    stats = _OBSERVATION.get() or {}
    deadline = min(now + float(timeout_s), stats.get("deadline", stats.get("started", now) + 12.0))

    def check():
        if time.monotonic() >= deadline:
            raise TimeoutError("L3 continuation deadline exceeded")
        if abort_check and abort_check():
            raise ConnectionAbortedError("L3 observation invalidated")

    check()
    timeout = max(0.001, deadline - time.monotonic())
    if not isinstance(pool, llm_client.KeepAliveHTTPSPool):
        result = pool.request("POST", url, body=body, headers=headers, timeout=timeout)
        check()
        return result
    guard = _WireGuard(deadline, check)
    response = None
    try:
        response = pool.open_stream(
            "POST", url, body=body, headers=headers, timeout=timeout, request_guard=guard,
        )
        data = response.read() if response.status == 200 else b""
        check()
        guard.disarm()
        response.finish(reusable=response.status == 200)
        return response.status, dict(response.headers.items()), data
    except BaseException:
        try:
            guard.disarm()
        finally:
            if response is not None:
                response.abort()
        raise


def _events(stream, check, deadline):
    """Reassemble UTF-8 SSE events across arbitrary HTTP chunks, including split CRLF."""
    data = []
    pending = b""
    read = getattr(stream, "read1", None) or stream.readline
    while True:
        check(poll=True)
        fp = stream.fp
        if fp is not None and not stream.has_buffered():
            wait = max(0, min(_CANCEL_POLL_S, deadline - time.monotonic()))
            if not select.select([fp], [], [], wait)[0]:
                continue
        # Never set a short sub-deadline socket timeout here: Python's socket.SocketIO
        # permanently poisons `_timeout_occurred = True` on the first socket.timeout and
        # raises `OSError("cannot read from timed out object")` on every subsequent read.
        # Cancel polling happens cleanly via select() above without tripping SocketIO.
        sock = getattr(stream, "sock", None)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("L3 stream deadline exceeded")
        if sock is not None:
            sock.settimeout(max(0.001, remaining))
        chunk = read()
        if not chunk:
            if data:
                yield b"\n".join(data)
                data.clear()
            return
        *lines, pending = (pending + chunk).split(b"\n")
        for line in lines:
            line = line.removesuffix(b"\r")
            if line.startswith(b"data:"):
                data.append(line[5:].removeprefix(b" "))
            elif not line and data:
                yield b"\n".join(data)
                data.clear()


def _is_complete_json_object(raw_text: str) -> bool:
    text = raw_text.strip()
    if not text.startswith("{") or not text.endswith("}"):
        return False
    try:
        return isinstance(json.loads(text), dict)
    except json.JSONDecodeError:
        return False


def request(
    pool,
    url,
    headers,
    payload,
    timeout_s,
    *,
    meter,
    on_first_segment=None,
    on_segment=None,
    on_prefetch=None,
    abort_check=None,
    caption_count=0,
):
    """Stream one selected-model request and return pool.request-compatible bytes."""
    started = (_OBSERVATION.get() or {}).get("started", time.monotonic())
    deadline = started + min(12.0, float(timeout_s))
    if (stats := _OBSERVATION.get()) is not None:
        stats["deadline"] = min(deadline, stats.get("deadline", deadline))
        deadline = stats["deadline"]
    next_poll = 0.0

    def check(*, poll=False):
        nonlocal next_poll
        now = time.monotonic()
        if now >= deadline:
            raise TimeoutError("L3 stream deadline exceeded")
        if abort_check and (not poll or now >= next_poll):
            next_poll = now + _CANCEL_POLL_S
            if abort_check():
                raise ConnectionAbortedError("L3 observation invalidated")

    gemini = "contents" in payload
    responses = "input" in payload
    if gemini:
        url = url.removesuffix(":generateContent") + ":streamGenerateContent?alt=sse"
    else:
        payload = dict(payload, stream=True)
        if not responses:
            llm_client.enable_stream_usage(payload, url)
    body = json.dumps(payload, ensure_ascii=False).encode()
    check()
    guard = _WireGuard(deadline, check)
    try:
        stream = pool.open_stream(
            "POST",
            url,
            body=body,
            headers=dict(headers, Accept="text/event-stream"),
            timeout=max(0.001, deadline - time.monotonic()),
            request_guard=guard,
        )
    except BaseException:
        guard.disarm()
        raise
    parser = llm_client.IncrementalSegmentStreamParser(max_segments=2)
    usage = None
    emitted_count = 0
    try:
        check()
        out_headers = dict(stream.headers.items())
        if stream.status != 200:
            # Do not forward an upstream error body that may echo private frames.
            guard.disarm()
            stream.finish(reusable=False)
            return stream.status, out_headers, b""
        report_caption_count(caption_count)
        mime = next((v.lower() for k, v in out_headers.items() if k.lower() == "content-type"), "")
        if "application/json" in mime:
            # Some gateways ignore streaming. Consume the reply without re-uploading.
            sock = getattr(stream, "sock", None)
            if sock is not None:
                sock.settimeout(max(0.001, deadline - time.monotonic()))
            raw = stream.read()
            check()
            guard.disarm()
            stream.finish(reusable=True)
            return stream.status, out_headers, raw

        finish = None
        complete = None
        for data in _events(stream, check, deadline):
            if data == b"[DONE]":
                if not gemini and not responses and finish == "stop":
                    complete = {"choices": [{"message": {"content": parser.raw_text}, "finish_reason": finish}]}
                break
            try:
                event = json.loads(data)
            except json.JSONDecodeError:
                # Ignore non-JSON heartbeat/keepalive payloads safely.
                continue
            if not isinstance(event, dict):
                continue
            if event.get("error"):
                raise ConnectionError("L3 stream error")
            if responses:
                kind = event.get("type")
                if kind in ("response.completed", "response.incomplete", "response.failed", "error"):
                    response = event.get("response") or {}
                    usage = response
                    if kind == "response.completed" and response.get("status") == "completed":
                        complete = response
                    break
                if kind != "response.output_text.delta":
                    continue
                raw_delta = event.get("delta")
                delta = raw_delta if isinstance(raw_delta, str) else ""
            elif gemini:
                if event.get("usageMetadata"):
                    usage = {"usageMetadata": event["usageMetadata"]}
                candidates = event.get("candidates")
                candidate = candidates[0] if isinstance(candidates, list) and candidates and isinstance(candidates[0], dict) else {}
                finish = candidate.get("finishReason") or finish
                content = candidate.get("content")
                parts = content.get("parts") if isinstance(content, dict) else None
                delta = "".join(
                    p.get("text", "")
                    for p in (parts or ())
                    if isinstance(p, dict) and not p.get("thought") and isinstance(p.get("text"), str)
                )
            else:
                if event.get("usage"):
                    usage = {"usage": event["usage"]}
                choices = event.get("choices")
                choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
                finish = choice.get("finish_reason") or finish
                delta = llm_client._extract_sse_delta_content(event)
            segments = parser.feed(delta)
            if on_prefetch is not None and not emitted_count and not segments:
                draft = parser.first_ja_draft()
                if draft:
                    check()
                    with contextlib.suppress(Exception):
                        on_prefetch(draft)
                    on_prefetch = None
            for seg in segments:
                idx = emitted_count
                emitted_count += 1
                if on_segment is not None:
                    check()
                    with contextlib.suppress(Exception):
                        on_segment(seg, idx)
                elif idx == 0 and on_first_segment is not None:
                    check()
                    # A speculative synthesis failure cannot invalidate the actual response.
                    with contextlib.suppress(Exception):
                        on_first_segment(seg)
                    on_first_segment = None

        check()
        if gemini and finish == "STOP":
            complete = {
                "candidates": [
                    {"content": {"parts": [{"text": parser.raw_text}]}, "finishReason": finish}
                ]
            }
        elif (
            complete is None
            and not gemini
            and not responses
            and finish == "stop"
            and _is_complete_json_object(parser.raw_text)
        ):
            # Tolerate OpenAI-compatible gateways that close cleanly on finish_reason="stop" without trailing [DONE].
            complete = {"choices": [{"message": {"content": parser.raw_text}, "finish_reason": finish}]}
        if complete is None:
            raise ConnectionError("Incomplete L3 stream")
        if usage and not responses:
            complete.update(usage)
        reusable = stream.drain_eof_quickly()
        guard.disarm()
        stream.finish(reusable=reusable)
        return stream.status, out_headers, json.dumps(complete, ensure_ascii=False).encode()
    except BaseException:
        try:
            guard.disarm()
        finally:
            stream.abort()
        raise
    finally:
        if usage:
            meter.report(usage)
