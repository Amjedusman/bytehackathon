import json
import subprocess
import time
from typing import Any

from pathlib import Path

from app.core.config import settings


def _workdir() -> str:
    p = Path(settings.opencode_workdir)
    if not p.is_absolute():
        # Prefer the project root (Hackie) when running from backend/.
        cwd = Path.cwd().resolve()
        if cwd.name == "backend" and (cwd.parent / "docs").exists():
            base = cwd.parent
        else:
            base = cwd
        p = (base / p).resolve()
    return str(p)


class LLMServiceError(Exception):
    pass


def _run_opencode_api(method: str, path: str, body: dict | None = None, timeout: int = 120) -> Any:
    cmd = [settings.opencode_bin, "api", method.upper(), path]
    if body is not None:
        cmd += ["-d", json.dumps(body)]
    try:
        proc = subprocess.run(cmd, cwd=settings.opencode_workdir, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as e:
        raise LLMServiceError(f"opencode CLI not found at '{settings.opencode_bin}'.") from e
    except subprocess.TimeoutExpired as e:
        raise LLMServiceError("opencode API timed out.") from e
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise LLMServiceError(f"opencode API failed ({method} {path}): {err[:1000]}")
    out = (proc.stdout or "").strip()
    if not out:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return out


def _extract_json_object(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise LLMServiceError("Model returned an empty response.")
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    raise LLMServiceError("Model did not return valid JSON.")


def _extract_text_from_messages(payload: Any) -> str | None:
    # payload may be {"data":[...]} or list
    messages = None
    if isinstance(payload, dict):
        if isinstance(payload.get("data"), list):
            messages = payload["data"]
        elif isinstance(payload.get("messages"), list):
            messages = payload["messages"]
    elif isinstance(payload, list):
        messages = payload
    if not messages:
        return None

    candidates: list[str] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role") or (msg.get("info") or {}).get("role") or msg.get("type")
        if role != "assistant":
            continue

        # shape A: {type:"assistant", content:[{type:"text", text:"..."}]}
        content = msg.get("content")
        if isinstance(content, list):
            texts = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    t = part.get("text")
                    if isinstance(t, str) and t.strip():
                        texts.append(t)
            if texts:
                candidates.append("\n".join(texts).strip())
                continue

        # shape B: {parts:[{type:"text", text:"..."}]}
        parts = msg.get("parts") or []
        if isinstance(parts, list):
            texts = []
            for part in parts:
                if isinstance(part, dict) and part.get("type") == "text":
                    t = part.get("text")
                    if isinstance(t, str) and t.strip():
                        texts.append(t)
            if texts:
                candidates.append("\n".join(texts).strip())
                continue

        # shape C: plain text/content
        for key in ("text",):
            v = msg.get(key)
            if isinstance(v, str) and v.strip():
                candidates.append(v.strip())

    if not candidates:
        return None
    # Prefer one that looks like JSON object
    for t in reversed(candidates):
        if "{" in t and "}" in t:
            return t
    return candidates[-1]


def _create_session(agent: str) -> str:
    body = {
        "agent": agent,
        "title": f"{agent} turn",
        "location": {"directory": _workdir()},
    }
    res = _run_opencode_api("POST", "/api/session", body=body, timeout=30)
    # response shape may be {"data": {...}} or {...}
    data = res.get("data") if isinstance(res, dict) else None
    if isinstance(data, dict) and data.get("id"):
        return str(data["id"])
    if isinstance(res, dict) and res.get("id"):
        return str(res["id"])
    raise LLMServiceError(f"Could not create opencode session: {res}")


def _prompt_session(session_id: str, text: str) -> None:
    _run_opencode_api("POST", f"/api/session/{session_id}/prompt", body={"text": text}, timeout=30)


def _wait_session(session_id: str) -> None:
    # Try experimental wait endpoint; if unavailable, fall back to polling.
    try:
        _run_opencode_api("POST", f"/api/experimental/session/{session_id}/wait", body={}, timeout=150)
        return
    except LLMServiceError:
        pass

    # Fallback polling
    deadline = time.time() + 150
    while time.time() < deadline:
        try:
            res = _run_opencode_api("GET", f"/api/session/{session_id}", timeout=15)
            data = res.get("data") if isinstance(res, dict) else res
            if isinstance(data, dict):
                t = data.get("time") or {}
                # busy cleared or idle set means done
                if t.get("idle") and not t.get("busy"):
                    return
        except Exception:
            pass
        time.sleep(1)
    raise LLMServiceError("Timed out waiting for DECLARE response.")


def _get_session_text(session_id: str) -> str:
    res = _run_opencode_api("GET", f"/api/session/{session_id}/message", timeout=30)
    text = _extract_text_from_messages(res)
    if text:
        return text
    # Try alternate endpoint shape
    res2 = _run_opencode_api("GET", f"/api/session/{session_id}", timeout=30)
    if isinstance(res2, dict):
        # sometimes session contains last message
        pass
    raise LLMServiceError("No assistant text response received from opencode session.")


def chat_json(
    *,
    system: str,
    user: str,
    agent: str | None = None,
    model: str | None = None,
    temperature: float = 0.2,
) -> dict[str, Any]:
    """
    Uses persistent opencode server API (warm background service) instead of spawning `opencode run` per turn.

    `agent` selects the opencode agent (defaults to the DECLARE interview agent). Non-interview tasks
    (proposal extraction/matching/gap-fill) must pass `settings.proposal_agent_name`; otherwise the
    DECLARE agent answers with its own interview JSON and restarts screening questions.
    The opencode prompt API has no separate system field, so `system` is sent at the top of the message.
    """
    agent = agent or settings.declare_agent_name
    parts = []
    if system:
        parts.append("TASK INSTRUCTIONS:\n" + system.strip())
    parts.append("Return ONLY the required JSON object.\n\nINPUT:\n" + user)
    message = "\n\n".join(parts)

    session_id = _create_session(agent)
    _prompt_session(session_id, message)
    _wait_session(session_id)
    text = _get_session_text(session_id)
    return _extract_json_object(text)
