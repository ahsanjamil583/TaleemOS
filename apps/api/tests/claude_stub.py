"""A local server that answers in the Claude streaming format or, for Groq and NVIDIA, OpenAI's.

Used only by tests, so the real SDK and our real code run without contacting
Anthropic. It does not read images: each test says what the "reading" will be.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class ClaudeStub:
    def __init__(self, port: int = 0) -> None:
        self.requests: list[dict] = []
        self.replies: list[dict] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.requests.append({"headers": dict(self.headers), "body": body})
                self.openai_style = self.path.endswith("/chat/completions")
                stub.answer(self, stub.replies.pop(0) if len(stub.replies) > 1 else stub.replies[0])

            def log_message(self, *_: object) -> None:
                return None

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    @staticmethod
    def answer(handler: BaseHTTPRequestHandler, reply: dict) -> None:
        if "error" in reply:
            data = json.dumps({"type": "error", "error": {"type": "api_error", "message": reply["message"]}}).encode()
            handler.send_response(reply["error"])
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)
            return
        text = reply.get("text") or json.dumps(reply["page"], ensure_ascii=False)
        if handler.openai_style:
            choice = {
                "index": 0,
                "finish_reason": reply.get("stop", "stop"),
                "message": {"role": "assistant", "content": text},
            }
            data = json.dumps(
                {
                    "id": "chat-test",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "stub",
                    "choices": [choice],
                }
            ).encode()
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)
            return
        usage = {"input_tokens": 1, "output_tokens": 1}
        events = [
            {
                "type": "message_start",
                "message": {
                    "id": "msg_test",
                    "type": "message",
                    "role": "assistant",
                    "model": "claude-test-stub",
                    "content": [],
                    "stop_reason": None,
                    "stop_sequence": None,
                    "usage": usage,
                },
            },
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": text},
            },
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": reply.get("stop", "end_turn"), "stop_sequence": None},
                "usage": usage,
            },
            {"type": "message_stop"},
        ]
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.end_headers()
        for event in events:
            handler.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())


def record(**values: object) -> dict:
    fields = "admission_no student_name section roll_no guardian_ref phone gender date_of_birth".split()
    return {**dict.fromkeys(fields), "unsure": [], **values}


def page(*records: dict, year: str | None = "Year", section: str | None = "Grade 7 Section A") -> dict:
    return {
        "page": {
            "year": year,
            "section": section,
            "heading_unsure": False,
            "records": list(records),
        }
    }
