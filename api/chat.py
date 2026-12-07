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
    req  = urllib.request.Request(url, data=data,
                                   headers={"Content-Type": "application/json"},
                                   method="POST")
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=120) as resp:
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
    resp = jsonify({
        "persona_active": bool(DEFAULT_PERSONA),
        "kl5_active": bool(KL5_API_KEY),
        "knowledge_active": bool(KNOWLEDGE_API_KEY),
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
        def generate():
            try:
                for chunk in stream_generate_content(model, history, thinking=thinking):
                    yield f"data: {chunk}\n"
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
