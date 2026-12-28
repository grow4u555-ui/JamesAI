"""JamesAI local desktop web server with hardware and Ollama status APIs."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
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


def get_gpu_info():
    """Read NVIDIA GPU telemetry when nvidia-smi is installed."""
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
        first_line = result.stdout.strip().splitlines()[0]
        name, utilization, memory_total, memory_used = [part.strip() for part in first_line.split(",", 3)]
        return {
            "available": True,
            "name": name,
            "utilization_percent": int(float(utilization)),
            "memory_total_mb": int(float(memory_total)),
            "memory_used_mb": int(float(memory_used)),
        }
    except (subprocess.SubprocessError, ValueError, IndexError, OSError):
        return {"available": False, "name": None, "utilization_percent": None,
                "memory_total_mb": None, "memory_used_mb": None}


def get_ollama_info():
    installed = shutil.which("ollama") is not None
    try:
        response = requests.get(OLLAMA_TAGS_URL, timeout=1.5)
        response.raise_for_status()
        payload = response.json()
        models = [{"name": item.get("name", "unknown")} for item in payload.get("models", [])]
        return {"installed": installed, "running": True, "models": models,
                "model_count": len(models), "error": None}
    except requests.RequestException:
        return {"installed": installed, "running": False, "models": [],
                "model_count": 0, "error": "Ollama API is not responding on 127.0.0.1:11434"}


def get_system_info():
    memory = psutil.virtual_memory()
    ollama = get_ollama_info()
    return {
        "ok": True,
        "cpu_percent": psutil.cpu_percent(interval=0.25),
        "ram": {
            "used_percent": memory.percent,
            "total_gb": round(memory.total / (1024 ** 3), 1),
            "used_gb": round(memory.used / (1024 ** 3), 1),
        },
        "gpu": get_gpu_info(),
        "ollama": ollama,
    }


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

    def do_GET(self):
        if self.path == "/api/health":
            self._send_json({"ok": True, "service": "JamesAI Desktop API"})
            return
        if self.path == "/api/system":
            self._send_json(get_system_info())
            return
        if self.path == "/api/ollama":
            self._send_json(get_ollama_info())
            return
        if self.path.startswith("/api/"):
            self._send_json({"ok": False, "error": "API endpoint not found"}, 404)
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        return


def main():
    if not (ROOT / "index.html").is_file():
        raise SystemExit(f"JamesAI UI was not found: {ROOT}")
    server = ThreadingHTTPServer((HOST, PORT), JamesAIHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"JamesAI desktop API and UI running at http://{HOST}:{PORT}")
    webbrowser.open(f"http://{HOST}:{PORT}")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
