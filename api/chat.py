"""
Gemini Chat – Vercel Serverless Function (Flask)
Built-in models: Gemma 4, Gemini Flash, KnowledgeAI, KL5
"""

from flask import Flask, request, jsonify, Response, stream_with_context
import os
import urllib.request
import urllib.error
import json
import time

app = Flask(__name__)

# ── Environment Variables ─────────────────────────────────────────────────
GEMINI_API_KEY    = os.environ.get("GEMINI_API_KEY", "")
KNOWLEDGE_API_KEY = os.environ.get("KNOWLEDGE_API_KEY", "")
KL5_API_KEY       = os.environ.get("KL5_API_KEY", "")
DEFAULT_PERSONA   = os.environ.get("PERSONA", "")

# ── Built-in endpoints ────────────────────────────────────────────────────
KNOWLEDGE_ENDPOINT   = "https://knowledgeai-six.vercel.app/api/v1/chat/completions"
KL5_ENDPOINT         = "https://knowledgeai-six.vercel.app/api/v1/chat/completions"
KL5_COLLECTION       = "demo"

GROUNDING_MODELS      = {"gemini-2.5-flash-lite", "gemini-3.1-flash-lite"}
GEMMA_THINKING_MODELS = {"gemma-4-31b-it", "gemma-4-26b-a4b-it"}
KNOWLEDGE_MODELS      = {"knowledgeai"}
KL5_MODELS            = {"kl5"}


# ── Fallback / retry ──────────────────────────────────────────────────────
# Models to switch to automatically when the primary one is overloaded.
# gemma-* is often throttled (very slow TTFB / 503) while gemini-3.5-flash-lite
# responds in ~1s, so the gemini flash model is the universal fallback.
FALLBACK_MODELS = {
    "gemma-4-31b-it":        "gemini-3.5-flash-lite",
    "gemma-4-26b-a4b-it":    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite": "gemini-3.5-flash-lite",
    "gemini-3.5-flash-lite": "gemma-4-31b-it",
}


class ModelBusyError(Exception):
    """Raised when the upstream model is overloaded (429/503 / high demand)."""


def _is_busy_error(e):
    if isinstance(e, urllib.error.HTTPError) and e.code in (429, 500, 503):
        return True
    msg = getattr(e, "message", "") or ""
    return any(k in msg.lower() for k in ("high demand", "overloaded", "try again later"))


# ── Helpers ───────────────────────────────────────────────────────────────
def _cors_headers():
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    }


def _post_json(url, payload_dict, headers=None, timeout=60):
    hdrs = {"Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    data = json.dumps(payload_dict).encode("utf-8")
    req  = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    t0   = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    return result, round((time.monotonic() - t0) * 1000)


def _history_to_messages(history):
    messages = []
    for msg in history:
        role  = "user" if msg.get("role") == "user" else "assistant"
        parts = msg.get("parts", [])
        text  = " ".join(p.get("text", "") for p in parts
                         if isinstance(p, dict) and "text" in p)
        if text:
            messages.append({"role": role, "content": text})
    return messages


# ── KnowledgeAI ───────────────────────────────────────────────────────────
def call_knowledge(history, thinking=False):
    payload = {
        "collection_id": "demo",
        "messages": _history_to_messages(history),
        "thinking": thinking,
    }
    data, elapsed = _post_json(
        KNOWLEDGE_ENDPOINT, payload,
        headers={"Authorization": f"Bearer {KNOWLEDGE_API_KEY}"}
    )
    reply = (data.get("choices") or [{}])[0].get("message", {}).get("content", "(ไม่มีข้อความตอบกลับ)")
    return reply, elapsed


# ── KL5 ───────────────────────────────────────────────────────────────────
def call_kl5(history, thinking=False):
    payload = {
        "collection_id": KL5_COLLECTION,
        "messages": _history_to_messages(history),
        "thinking": thinking,
    }
    data, elapsed = _post_json(
        KL5_ENDPOINT, payload,
        headers={"Authorization": f"Bearer {KL5_API_KEY}"}
    )
    reply = (data.get("choices") or [{}])[0].get("message", {}).get("content", "(ไม่มีข้อความตอบกลับ)")
    return reply, elapsed


# ── Gemini streaming ──────────────────────────────────────────────────────
def stream_generate_content(model, contents, thinking=False):
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:streamGenerateContent?alt=sse&key={GEMINI_API_KEY}"
    )
    payload_dict = {"contents": contents}
    if thinking and model in GEMMA_THINKING_MODELS:
        payload_dict["generationConfig"] = {"thinkingConfig": {"thinkingLevel": "high"}}

    data = json.dumps(payload_dict).encode("utf-8")

    # At most one quick retry on busy errors — falling back to another
    # model is more effective than retrying a throttled one.
    for attempt in range(2):
        req  = urllib.request.Request(url, data=data,
                                      headers={"Content-Type": "application/json"},
                                      method="POST")
        try:
            resp = urllib.request.urlopen(req, timeout=30)
            break
        except urllib.error.HTTPError as e:
            e.read()
            if _is_busy_error(e):
                if attempt < 1:
                    time.sleep(0.5)
                    continue
                raise ModelBusyError(f"model {model} is overloaded (HTTP {e.code})")
            raise
        except Exception:
            if attempt < 1:
                time.sleep(0.5)
                continue
            raise ModelBusyError(f"model {model} is not responding (timeout)")
    else:
        raise ModelBusyError(f"model {model} is overloaded")

    t0 = time.monotonic()
    with resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8").rstrip("\n")
            if not line.startswith("data: "):
                continue
            chunk_str = line[6:]
            if chunk_str == "[DONE]":
                break
            try:
                chunk = json.loads(chunk_str)
            except json.JSONDecodeError:
                continue
            parts = (chunk.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            text  = "".join(p.get("text", "") for p in parts if "text" in p)
            if text:
                yield json.dumps({"delta": text, "elapsed_ms": round((time.monotonic() - t0) * 1000)}) + "\n"

    yield json.dumps({"done": True, "elapsed_ms": round((time.monotonic() - t0) * 1000)}) + "\n"


# ── Gemini Interactions (grounding) ──────────────────────────────────────
def call_interactions(model, history):
    last_user = ""
    for msg in reversed(history):
        if msg.get("role") == "user":
            parts     = msg.get("parts", [])
            last_user = " ".join(p.get("text", "") for p in parts
                                 if isinstance(p, dict) and "text" in p)
            break

    data, elapsed = _post_json(
        f"https://generativelanguage.googleapis.com/v1beta/interactions?key={GEMINI_API_KEY}",
        {"model": model, "input": last_user, "tools": [{"type": "google_search"}]}
    )

    steps = data.get("steps", [])
    text, citations = "", []
    for step in reversed(steps):
        if step.get("type") == "model_output":
            content = step.get("content", [])
            text    = "".join(c.get("text", "") for c in content if c.get("type") == "text")
            seen    = set()
            for c in content:
                for ann in c.get("annotations", []):
                    if ann.get("type") == "url_citation":
                        u = ann.get("url", "")
                        if u and u not in seen:
                            seen.add(u)
                            citations.append({"title": ann.get("title", "") or u, "url": u})
            break

    return text or "(ไม่มีข้อความตอบกลับ)", elapsed, citations


# ── /api/status ───────────────────────────────────────────────────────────
@app.route("/api/status", methods=["GET", "OPTIONS"])
def status():
    if request.method == "OPTIONS":
        return Response("", status=204, headers=_cors_headers())

    diag = {}
    try:
        import socket as _socket
        import ssl as _ssl
        host, port = "generativelanguage.googleapis.com", 443

        # 1) DNS: what address families do we resolve to?
        t = time.monotonic()
        addrs = _socket.getaddrinfo(host, port)
        dns_ms = round((time.monotonic() - t) * 1000)
        families = sorted({a[0].name for a in addrs})

        def _connect_ttfb(family_filter):
            t = time.monotonic()
            infos = [a for a in addrs if family_filter(a[0])]
            if not infos:
                return None
            s = _socket.socket(infos[0][0], _socket.SOCK_STREAM)
            s.settimeout(10)
            try:
                s.connect(infos[0][4])
                connect_ms = round((time.monotonic() - t) * 1000)
                ctx = _ssl.create_default_context()
                with ctx.wrap_socket(s, server_hostname=host) as ts:
                    ts.sendall(f"GET /v1beta/models?key=x HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                    ts.recv(64)
                    return {"connect_ms": connect_ms,
                            "ttfb_ms": round((time.monotonic() - t) * 1000),
                            "peer": infos[0][4][0]}
            except Exception as ex:
                return {"error": str(ex), "elapsed_ms": round((time.monotonic() - t) * 1000)}
            finally:
                try: s.close()
                except Exception: pass

        diag = {
            "dns_ms": dns_ms,
            "families": families,
            "default": _connect_ttfb(lambda f: True),
            "ipv4": _connect_ttfb(lambda f: f == _socket.AF_INET),
            "ipv6": _connect_ttfb(lambda f: f == _socket.AF_INET6),
        }
    except Exception as e:
        diag = {"error": str(e)}

    resp = jsonify({
        "persona_active": bool(DEFAULT_PERSONA),
        "kl5_active": bool(KL5_API_KEY),
        "knowledge_active": bool(KNOWLEDGE_API_KEY),
        "diag": diag,
    })
    resp.headers.update(_cors_headers())
    return resp


# ── /api/chat ─────────────────────────────────────────────────────────────
@app.route("/api/chat", methods=["POST", "OPTIONS"])
def chat():
    if request.method == "OPTIONS":
        return Response("", status=204, headers=_cors_headers())

    if not GEMINI_API_KEY:
        return jsonify({"error": "ยังไม่ได้ตั้งค่า GEMINI_API_KEY"}), 500

    body      = request.get_json(silent=True) or {}
    history   = body.get("history", [])
    model     = body.get("model") or "gemma-4-31b-it"
    grounding = body.get("grounding", False)
    thinking  = body.get("thinking", False)

    if not history:
        return jsonify({"error": "ไม่มีข้อความสนทนาส่งมา"}), 400

    # Inject server-side persona
    if DEFAULT_PERSONA:
        history = [
            {"role": "user",  "parts": [{"text": f"[System]: {DEFAULT_PERSONA}"}]},
            {"role": "model", "parts": [{"text": "เข้าใจแล้ว"}]},
            *history
        ]

    try:
        # ── KL5 ──────────────────────────────────────────────────────
        if model in KL5_MODELS:
            if not KL5_API_KEY:
                return jsonify({"error": "ยังไม่ได้ตั้งค่า KL5_API_KEY"}), 500
            reply, elapsed = call_kl5(history, thinking=thinking)
            resp = jsonify({"reply": reply, "elapsed_ms": elapsed, "model": model, "citations": []})
            resp.headers.update(_cors_headers())
            return resp

        # ── KnowledgeAI ───────────────────────────────────────────────
        if model in KNOWLEDGE_MODELS:
            if not KNOWLEDGE_API_KEY:
                return jsonify({"error": "ยังไม่ได้ตั้งค่า KNOWLEDGE_API_KEY"}), 500
            reply, elapsed = call_knowledge(history, thinking=thinking)
            resp = jsonify({"reply": reply, "elapsed_ms": elapsed, "model": model, "citations": []})
            resp.headers.update(_cors_headers())
            return resp

        # ── Grounding ─────────────────────────────────────────────────
        if grounding and model in GROUNDING_MODELS:
            reply, elapsed, citations = call_interactions(model, history)
            resp = jsonify({"reply": reply, "elapsed_ms": elapsed, "model": model, "citations": citations})
            resp.headers.update(_cors_headers())
            return resp

        # ── Gemini streaming ──────────────────────────────────────────
        def _thinking_for(m):
            return thinking and m in GEMMA_THINKING_MODELS

        def _stream(m):
            for chunk in stream_generate_content(m, history, thinking=_thinking_for(m)):
                yield f"data: {chunk}\n"

        def generate():
            used_model = model
            try:
                yield from _stream(used_model)
            except ModelBusyError:
                # Primary model overloaded -> switch to fallback model
                fallback = FALLBACK_MODELS.get(model)
                if fallback:
                    try:
                        yield from _stream(fallback)
                        return
                    except ModelBusyError:
                        pass
                yield f"data: {json.dumps({'error': 'โมเดลกำลังมีผู้ใช้หนาแน่น กรุณาลองใหม่อีกครั้ง'})}\n"
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="ignore")
                try:
                    msg = json.loads(err_body).get("error", {}).get("message", str(e))
                except Exception:
                    msg = str(e)
                yield f"data: {json.dumps({'error': msg})}\n"
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n"

        return Response(
            stream_with_context(generate()),
            mimetype="text/event-stream",
            headers={**_cors_headers(), "X-Model": model},
        )

    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        try:
            message = json.loads(err_body).get("error", {}).get("message", str(e))
        except Exception:
            message = str(e)
        resp = jsonify({"error": message})
        resp.status_code = e.code
        resp.headers.update(_cors_headers())
        return resp
    except Exception as e:
        resp = jsonify({"error": f"เกิดข้อผิดพลาด: {e}"})
        resp.status_code = 500
        resp.headers.update(_cors_headers())
        return resp
