"""JamesAI local desktop server with hardware, Ollama and service-connect routes."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import html
import json
import shutil
import subprocess
import threading
import webbrowser

import psutil
import requests

ROOT = Path(__file__).resolve().parent / "ui"
HOST = "127.0.0.1"
PORT = 8765
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"

SERVICE_INFO = {
    "local-ai": ("Local AI Engine", "Uses the Ollama runtime on this computer. Install and start Ollama, then download at least one model."),
    "ollama": ("Ollama Runtime", "Checks the Ollama API and lists locally installed models."),
    "cloud": ("Cloud Model Router", "Cloud provider configuration is not implemented yet. Do not enter API keys on the public GitHub Pages website."),
    "agents": ("Multi-Agent Core", "The agent orchestration service is not implemented yet."),
    "sandbox": ("Secure Sandbox", "The isolated execution environment is not implemented yet. No commands will be run from this connection page."),
    "voice": ("Voice Interface", "Voice engine integration is not implemented yet."),
    "memory": ("Personal Memory", "Persistent local memory storage is not implemented yet."),
}


def get_gpu_info():
    executable = shutil.which("nvidia-smi")
    if not executable:
        return {"available": False, "name": None, "utilization_percent": None,
                "memory_total_mb": None, "memory_used_mb": None}
    try:
        result = subprocess.run(
            [executable, "--query-gpu=name,utilization.gpu,memory.total,memory.used",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2, check=True
        )
        name, utilization, memory_total, memory_used = [
            part.strip() for part in result.stdout.strip().splitlines()[0].split(",", 3)
        ]
        return {"available": True, "name": name,
                "utilization_percent": int(float(utilization)),
                "memory_total_mb": int(float(memory_total)),
                "memory_used_mb": int(float(memory_used))}
    except (subprocess.SubprocessError, ValueError, IndexError, OSError):
        return {"available": False, "name": None, "utilization_percent": None,
                "memory_total_mb": None, "memory_used_mb": None}


def get_ollama_info():
    installed = shutil.which("ollama") is not None
    try:
        response = requests.get(OLLAMA_TAGS_URL, timeout=1.5)
        response.raise_for_status()
        models = [{"name": item.get("name", "unknown")}
                  for item in response.json().get("models", [])]
        return {"installed": installed, "running": True, "models": models,
                "model_count": len(models), "error": None}
    except requests.RequestException:
        return {"installed": installed, "running": False, "models": [],
                "model_count": 0, "error": "Ollama API is not responding on 127.0.0.1:11434"}


def get_system_info():
    memory = psutil.virtual_memory()
    return {"ok": True, "cpu_percent": psutil.cpu_percent(interval=0.25),
            "ram": {"used_percent": memory.percent,
                    "total_gb": round(memory.total / (1024 ** 3), 1),
                    "used_gb": round(memory.used / (1024 ** 3), 1)},
            "gpu": get_gpu_info(), "ollama": get_ollama_info()}


class JamesAIHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_connect_page(self, service):
        title, detail = SERVICE_INFO.get(service, ("Unknown service", "This service is not recognized."))
        status = "SETUP REQUIRED"
        if service in ("ollama", "local-ai"):
            ollama = get_ollama_info()
            if ollama["running"] and ollama["model_count"]:
                status = "CONNECTED"
                detail = "Ollama is responding. Models detected: " + ", ".join(
                    model["name"] for model in ollama["models"]
                )
            elif ollama["running"]:
                status = "RUNTIME ONLINE, NO MODELS"
                detail = "Ollama is running, but no models are installed. Download a model using the Ollama application or CLI."
            elif ollama["installed"]:
                status = "OLLAMA INSTALLED, NOT RUNNING"
                detail = "Start Ollama from the Windows Start menu, then return and refresh the JamesAI page."
            else:
                status = "OLLAMA NOT INSTALLED"
                detail = "Install Ollama from https://ollama.com/download, start it, and then return to JamesAI."
        safe_title = html.escape(title)
        safe_status = html.escape(status)
        safe_detail = html.escape(detail)
        page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>JamesAI | Connect {safe_title}</title>
<style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#030a16;color:#eafaff;font:18px Segoe UI,sans-serif}}
main{{width:min(620px,88vw);padding:30px;border:1px solid #087b91;border-radius:14px;background:#07172a;box-shadow:0 0 35px #00d9ff18}}
h1{{color:#00eaff;font:700 22px Segoe UI,sans-serif;letter-spacing:2px}}
.state{{color:#48ffd0;font-weight:700;letter-spacing:1px}}p{{line-height:1.6;color:#b5c9d8}}
a{{display:inline-block;margin-top:18px;padding:12px 18px;border-radius:7px;background:linear-gradient(90deg,#0877ff,#00eaff);color:#00101c;text-decoration:none;font-weight:700}}
</style><main><h1>JAMESAI CONNECTION</h1><h2>{safe_title}</h2>
<div class="state">{safe_status}</div><p>{safe_detail}</p>
<p>This page is served by the JamesAI desktop service on this computer. It does not send your local data to GitHub Pages.</p>
<a href="/">RETURN TO JAMESAI</a></main></html>"""
        body = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self._send_json({"ok": True, "service": "JamesAI Desktop API"})
            return
        if parsed.path == "/api/system":
            self._send_json(get_system_info())
            return
        if parsed.path == "/api/ollama":
            self._send_json(get_ollama_info())
            return
        if parsed.path == "/connect":
            service = parse_qs(parsed.query).get("service", [""])[0]
            self._send_connect_page(service)
            return
        if parsed.path.startswith("/api/"):
            self._send_json({"ok": False, "error": "API endpoint not found"}, 404)
            return
        self.path = parsed.path
        super().do_GET()

    def log_message(self, fmt, *args):
        return


def main():
    if not (ROOT / "index.html").is_file():
        raise SystemExit(f"JamesAI UI was not found: {ROOT}")
    server = ThreadingHTTPServer((HOST, PORT), JamesAIHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"JamesAI desktop service running at http://{HOST}:{PORT}")
    webbrowser.open(f"http://{HOST}:{PORT}")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
