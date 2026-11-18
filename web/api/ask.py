"""Vercel serverless function: POST /api/ask  {"question": "..."}  ->  SQL + result + exact/estimate label.

Runs the Data Copilot against web/db/demo.db (SYNTHETIC data only), opened read-only.
All prompt text and safety checks come from _core.py, a generated copy of copilot/core.py.
ANTHROPIC_API_KEY is set in the Vercel project settings, never in code.
"""
import json
import os
import sqlite3
import sys
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _core as core  # noqa: E402

DB = Path(__file__).resolve().parent.parent / "db" / "demo.db"
MODEL = "claude-sonnet-5-5"
MAX_QUESTION_CHARS = 300
PER_IP_PER_HOUR = 15           # best effort: counted per warm function instance
_recent = defaultdict(deque)
_client = None


def _connect():
    # immutable=1: the file never changes, so SQLite needs no lock files on Vercel's read-only disk
    return sqlite3.connect(f"file:{DB.as_posix()}?mode=ro&immutable=1", uri=True)


def _rate_limited(ip):
    now, q = time.time(), _recent[ip]
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= PER_IP_PER_HOUR:
        return True
    q.append(now)
    return False


def _generate_sql(question, schema):
    global _client
    _client = _client or anthropic.Anthropic()
    last_error = "no answer"
    for _ in range(2):  # retry once on a bad answer
        response = _client.beta.messages.create(
            model=MODEL, max_tokens=4000, system=core.SYSTEM,
            messages=[{"role": "user", "content": core.build_prompt(schema, question)}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": core.SCHEMA_JSON}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise ValueError("The model declined this question.")
        try:
            text = next(b.text for b in response.content if b.type == "text")
            answer = json.loads(text)
            return answer["sql"], answer["plan"]
        except (StopIteration, json.JSONDecodeError, KeyError) as e:
            last_error = str(e)
    raise ValueError(f"No valid answer from the model ({last_error}).")


def answer(question):
    conn = _connect()
    try:
        sql, plan = _generate_sql(question, core.schema_text(conn))
        out = {"sql": sql, "plan": plan}
        checked = core.check_sql(sql)
        columns, rows = core.run_query(conn, checked)
        kind, reasons = core.label(checked)
        return {**out, "columns": columns, "rows": rows, "label": kind, "label_reasons": reasons}
    finally:
        conn.close()


class handler(BaseHTTPRequestHandler):
    def _send(self, status, body):
        data = json.dumps(body, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return self._send(503, {"error": "The Copilot is not configured on this deployment (no API key)."})
        ip = (self.headers.get("x-forwarded-for") or "unknown").split(",")[0].strip()
        if _rate_limited(ip):
            return self._send(429, {"error": f"Limit reached ({PER_IP_PER_HOUR} questions per hour). Try again later."})
        try:
            length = min(int(self.headers.get("Content-Length") or 0), 4000)
            question = str(json.loads(self.rfile.read(length) or b"{}").get("question", "")).strip()
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {"error": "Send JSON like {\"question\": \"What is total revenue?\"}"})
        if not 3 <= len(question) <= MAX_QUESTION_CHARS:
            return self._send(400, {"error": f"Ask a question between 3 and {MAX_QUESTION_CHARS} characters."})
        try:
            return self._send(200, answer(question))
        except (ValueError, sqlite3.Error) as e:
            return self._send(200, {"error": str(e)})
        except anthropic.RateLimitError:
            return self._send(429, {"error": "The AI service is busy. Try again in a minute."})
        except anthropic.APIStatusError as e:
            return self._send(502, {"error": f"The AI service returned an error ({e.status_code})."})
        except anthropic.APIConnectionError:
            return self._send(502, {"error": "Could not reach the AI service."})

    def do_GET(self):
        self._send(405, {"error": "Use POST with {\"question\": \"...\"}"})
