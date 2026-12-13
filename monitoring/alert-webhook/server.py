"""Легковаговий webhook-приймач для Alertmanager (лог сповіщень + /health + /alerts)."""
import json
import os
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "9094"))
RECENT_ALERTS: deque[dict] = deque(maxlen=100)


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "received": len(RECENT_ALERTS)})
        elif self.path == "/alerts":
            self._send_json(200, {"alerts": list(RECENT_ALERTS)})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/alerts":
            self._send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except json.JSONDecodeError:
            self._send_json(400, {"error": "invalid json"})
            return

        record = {
            "received_at": datetime.now(timezone.utc).isoformat(),
            "status": data.get("status"),
            "alerts": data.get("alerts", []),
        }
        RECENT_ALERTS.append(record)
        print(f"[ALERTMANAGER WEBHOOK] {json.dumps(record, ensure_ascii=False)}", flush=True)
        self._send_json(200, {"status": "accepted"})

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"alert-webhook listening on :{PORT}", flush=True)
    server.serve_forever()
