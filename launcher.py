"""JamesAI local desktop server and safe, authorized security assessment tools."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import datetime
import html
import ipaddress
import json
import os
import shutil
import socket
import ssl
import subprocess
import threading
import time
import webbrowser

import psutil
import requests
from fpdf import FPDF
from sandbox.local_agents import run_agent_pipeline

ROOT = Path(__file__).resolve().parent / "ui"
HOST = "127.0.0.1"
PORT = 8765
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
LAST_ASSESSMENT = []
AI_HEALTH = {"state": "unchecked", "ready": False, "model": None, "last_check": 0.0, "message": "AI inference test has not run."}
AI_HEALTH_LOCK = threading.Lock()
AI_PROBE_RUNNING = False


def _probe_ollama_model(model_name):
    global AI_PROBE_RUNNING
    try:
        response = requests.post(
            "http://127.0.0.1:11434/api/generate",
            json={"model": model_name, "prompt": "Reply with exactly: OK",
                  "stream": False, "keep_alive": "30s",
                  "options": {"num_predict": 4, "temperature": 0}},
            timeout=(3, 55)
        )
        response.raise_for_status()
        answer = response.json().get("response", "").strip()
        if not answer:
            raise RuntimeError("Ollama returned an empty model response.")
        with AI_HEALTH_LOCK:
            AI_HEALTH.update({"state": "ready", "ready": True, "model": model_name,
                              "last_check": time.time(), "message": "Real local model inference succeeded."})
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        with AI_HEALTH_LOCK:
            AI_HEALTH.update({"state": "error", "ready": False, "model": model_name,
                              "last_check": time.time(), "message": str(exc)[:220]})
    finally:
        AI_PROBE_RUNNING = False


def schedule_ai_probe(ollama_info):
    global AI_PROBE_RUNNING
    if not ollama_info.get("running") or not ollama_info.get("models"):
        with AI_HEALTH_LOCK:
            AI_HEALTH.update({"state": "offline", "ready": False, "model": None,
                              "last_check": 0.0, "message": "Ollama or an installed model is unavailable."})
        return
    now = time.time()
    with AI_HEALTH_LOCK:
        if now - AI_HEALTH["last_check"] < 90 or AI_PROBE_RUNNING:
            return
        AI_PROBE_RUNNING = True
        AI_HEALTH.update({"state": "testing", "ready": False,
                          "message": "Testing a real response from the local AI model..."})
    model_name = ollama_info["models"][0]["name"]
    threading.Thread(target=_probe_ollama_model, args=(model_name,), daemon=True).start()


def get_ai_health():
    with AI_HEALTH_LOCK:
        return dict(AI_HEALTH)


def run_local_chat(message):
    message = (message or "").strip()
    if not message:
        raise ValueError("Write a message first.")
    if len(message) > 12000:
        raise ValueError("Message is too long (maximum 12,000 characters).")
    ollama = get_ollama_info()
    if not ollama.get("running") or not ollama.get("models"):
        raise RuntimeError("Ollama is not running or no local model is installed.")
    model_name = ollama["models"][0]["name"]
    response = requests.post(
        "http://127.0.0.1:11434/api/chat",
        json={"model": model_name, "messages": [{"role": "user", "content": message}],
              "stream": False, "keep_alive": "2m", "options": {"num_predict": 512}},
        timeout=(3, 180)
    )
    response.raise_for_status()
    answer = response.json().get("message", {}).get("content", "").strip()
    if not answer:
        raise RuntimeError("The local model returned an empty response.")
    with AI_HEALTH_LOCK:
        AI_HEALTH.update({"state": "ready", "ready": True, "model": model_name,
                          "last_check": time.time(), "message": "A real local chat response was generated."})
    return {"ok": True, "model": model_name, "response": answer}


def find_nvidia_smi():
    executable = shutil.which("nvidia-smi")
    if executable:
        return executable
    candidates = []
    program_files = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles")
    system_root = os.environ.get("SystemRoot", r"C:\\Windows")
    if program_files:
        candidates.append(Path(program_files) / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe")
    candidates.extend([
        Path(system_root) / "System32" / "nvidia-smi.exe",
        Path(system_root) / "Sysnative" / "nvidia-smi.exe",
    ])
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def get_gpu_info():
    executable = find_nvidia_smi()
    if not executable:
        return {"available": False, "name": None, "utilization_percent": None,
                "memory_total_mb": None, "memory_used_mb": None,
                "error": "nvidia-smi was not found in PATH or standard NVIDIA driver folders"}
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
                "memory_used_mb": int(float(memory_used)), "error": None}
    except (subprocess.SubprocessError, ValueError, IndexError, OSError) as exc:
        return {"available": False, "name": None, "utilization_percent": None,
                "memory_total_mb": None, "memory_used_mb": None, "error": str(exc)[:180]}


def find_ollama_executable():
    executable = shutil.which("ollama")
    if executable:
        return executable
    local_app_data = os.environ.get("LOCALAPPDATA")
    candidates = []
    if local_app_data:
        candidates.extend([
            Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe",
            Path(local_app_data) / "Programs" / "Ollama" / "ollama app.exe",
        ])
    program_files = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles")
    if program_files:
        candidates.append(Path(program_files) / "Ollama" / "ollama.exe")
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def start_ollama_service():
    executable = find_ollama_executable()
    if not executable:
        return {"ok": False, "installed": False,
                "message": "Ollama was not found. Install it first from https://ollama.com/download/windows"}
    try:
        subprocess.Popen(
            [executable, "serve"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) |
                          getattr(subprocess, "DETACHED_PROCESS", 0),
            close_fds=True
        )
    except OSError as exc:
        return {"ok": False, "installed": True, "message": "Could not start Ollama: " + str(exc)[:180]}
    for _ in range(20):
        try:
            response = requests.get(OLLAMA_TAGS_URL, timeout=1)
            response.raise_for_status()
            return {"ok": True, "installed": True, "message": "Ollama is running and responding."}
        except requests.RequestException:
            time.sleep(0.5)
    return {"ok": False, "installed": True,
            "message": "Ollama launch was requested, but its API did not respond within 10 seconds."}


def get_ollama_info():
    executable = find_ollama_executable()
    installed = executable is not None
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
    ollama = get_ollama_info()
    schedule_ai_probe(ollama)
    return {"ok": True, "cpu_percent": psutil.cpu_percent(interval=0.1),
            "ram": {"used_percent": memory.percent,
                    "total_gb": round(memory.total / (1024 ** 3), 1),
                    "used_gb": round(memory.used / (1024 ** 3), 1)},
            "gpu": get_gpu_info(), "ollama": ollama, "ai": get_ai_health()}


def normalize_target(value):
    value = (value or "").strip()
    if not value or len(value) > 253:
        raise ValueError("Enter a valid domain or HTTP/HTTPS URL.")
    if "://" not in value:
        value = "https://" + value
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only valid HTTP or HTTPS targets are supported.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing embedded credentials are not accepted.")
    if parsed.port and parsed.port not in (80, 443, 8080, 8443):
        raise ValueError("Only standard web ports 80, 443, 8080 and 8443 are allowed.")
    host = parsed.hostname.encode("idna").decode("ascii")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    return value, host


def safe_http_get(url):
    request = Request(url, headers={"User-Agent": "JamesAI-Authorized-Audit/1.0"})
    with urlopen(request, timeout=8, context=ssl.create_default_context()) as response:
        body = response.read(512 * 1024)
        return response.status, dict(response.headers.items()), body


def run_recon(target):
    url, host = normalize_target(target)
    addresses = sorted({item[4][0] for item in socket.getaddrinfo(host, None)})
    status, headers, body = safe_http_get(url)
    lines = [
        "[RECON] Target: " + url,
        "[RECON] DNS addresses: " + ", ".join(addresses),
        "[RECON] HTTP response: " + str(status),
        "[RECON] Server header: " + headers.get("Server", "Not disclosed"),
        "[RECON] Content type: " + headers.get("Content-Type", "Unknown"),
        "[RECON] Response bytes inspected: " + str(len(body)),
        "[RECON] Scope: passive DNS + one HTTP GET. No port scan or exploit was run."
    ]
    return lines


def run_vulnscan(target):
    url, host = normalize_target(target)
    status, headers, body = safe_http_get(url)
    expected = {
        "Strict-Transport-Security": "HSTS",
        "Content-Security-Policy": "CSP",
        "X-Content-Type-Options": "X-Content-Type-Options",
        "Referrer-Policy": "Referrer-Policy",
        "Permissions-Policy": "Permissions-Policy"
    }
    lines = ["[VULNSCAN] Target: " + url, "[VULNSCAN] HTTP status: " + str(status)]
    missing = []
    for header, label in expected.items():
        if header in headers:
            lines.append("[PASS] " + label + " header present")
        else:
            missing.append(label)
            lines.append("[FINDING] Missing " + label + " response header")
    if url.startswith("http://"):
        lines.append("[FINDING] Target uses HTTP. HTTPS is recommended.")
    else:
        try:
            context = ssl.create_default_context()
            with socket.create_connection((host, 443), timeout=5) as raw:
                with context.wrap_socket(raw, server_hostname=host) as tls:
                    cert = tls.getpeercert()
                    expiry = cert.get("notAfter")
                    if expiry:
                        lines.append("[TLS] Certificate expires: " + expiry)
                    lines.append("[PASS] TLS certificate validated by system trust store")
        except (OSError, ssl.SSLError) as exc:
            lines.append("[FINDING] TLS check failed: " + str(exc)[:180])
    lines.append("[SUMMARY] " + str(len(missing)) + " recommended security header(s) missing.")
    lines.append("[SCOPE] Non-intrusive HTTP/TLS checks only. No fuzzing, brute force or exploit traffic.")
    return lines


def run_safe_exploit_review():
    if not LAST_ASSESSMENT:
        raise ValueError("Run RECON or VULNSCAN first. Exploit mode creates a safe verification plan, not an exploit payload.")
    lines = [
        "[SAFE-POC] Active exploitation is disabled in this build.",
        "[SAFE-POC] No payload, shellcode, persistence, credential theft or remote command is generated.",
        "[SAFE-POC] Verification plan based on the latest assessment:"
    ]
    for finding in LAST_ASSESSMENT:
        if "[FINDING]" in finding:
            lines.append("[CHECK] " + finding.replace("[FINDING]", "").strip())
    lines.extend([
        "[SAFE-POC] Reproduce only in an isolated lab with a disposable test account.",
        "[SAFE-POC] Capture request/response evidence, confirm impact, then apply the recommended fix."
    ])
    return lines


def make_pdf(lines):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, "JamesAI Security Assessment", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 8, "Generated: " + datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    for line in lines:
        safe_line = line.encode("latin-1", "replace").decode("latin-1")
        pdf.multi_cell(0, 6, safe_line)
    return bytes(pdf.output())


class JamesAIHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def _send_cors_headers(self):
        # Restrict browser access to the official Pages origin and local UI.
        origin = self.headers.get("Origin", "")
        allowed_origins = {
            "https://grow4u555-ui.github.io",
            "http://127.0.0.1:8765",
            "http://localhost:8765",
        }
        if origin in allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            if self.headers.get("Access-Control-Request-Private-Network") == "true":
                self.send_header("Access-Control-Allow-Private-Network", "true")

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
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
        if parsed.path == "/api/ai/health":
            self._send_json({"ok": True, **get_ai_health()})
            return
        if parsed.path.startswith("/api/"):
            self._send_json({"ok": False, "error": "API endpoint not found"}, 404)
            return
        self.path = parsed.path
        super().do_GET()

    def do_POST(self):
        global LAST_ASSESSMENT
        parsed = urlparse(self.path)
        if parsed.path == "/api/actions/start-ollama":
            result = start_ollama_service()
            self._send_json(result, 200 if result.get("ok") else 503)
            return
        if parsed.path == "/api/agents/run":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 12000:
                    raise ValueError("Request is too large.")
                payload = json.loads(self.rfile.read(length) or b"{}")
                task = payload.get("message", "")
                pilot_mode = bool(payload.get("pilot_mode", True))
                ollama = get_ollama_info()
                if not ollama.get("running") or not ollama.get("models"):
                    raise RuntimeError("Ollama is not running or no local model is installed.")
                model_name = ollama["models"][0]["name"]
                result = run_agent_pipeline(task, model_name, pilot_mode)
                with AI_HEALTH_LOCK:
                    AI_HEALTH.update({"state": "ready", "ready": True, "model": model_name,
                                      "last_check": time.time(),
                                      "message": "Multi-agent pipeline completed real local inference."})
                self._send_json(result)
            except (ValueError, RuntimeError, requests.RequestException, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)[:400]}, 400)
            return
        if parsed.path == "/api/chat":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 16000:
                    raise ValueError("Request is too large.")
                payload = json.loads(self.rfile.read(length) or b"{}")
                self._send_json(run_local_chat(payload.get("message", "")))
            except (ValueError, RuntimeError, requests.RequestException, json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "error": str(exc)[:400]}, 400)
            return
        if not parsed.path.startswith("/api/tools/"):
            self._send_json({"ok": False, "error": "Endpoint not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 4096:
                raise ValueError("Request is too large.")
            payload = json.loads(self.rfile.read(length) or b"{}")
            tool = parsed.path.rsplit("/", 1)[-1]
            if tool == "pdfgen":
                if not LAST_ASSESSMENT:
                    raise ValueError("No assessment report exists yet. Run RECON or VULNSCAN first.")
                body = make_pdf(LAST_ASSESSMENT)
                self.send_response(200)
                self._send_cors_headers()
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Disposition", 'attachment; filename="JamesAI-Security-Report.pdf"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if tool == "recon":
                lines = run_recon(payload.get("target", ""))
            elif tool == "vulnscan":
                lines = run_vulnscan(payload.get("target", ""))
            elif tool == "exploit":
                lines = run_safe_exploit_review()
            else:
                self._send_json({"ok": False, "error": "Unknown tool."}, 404)
                return
            LAST_ASSESSMENT = LAST_ASSESSMENT + lines if tool == "exploit" else lines
            self._send_json({"ok": True, "tool": tool, "lines": lines})
        except (ValueError, OSError, URLError, HTTPError, ssl.SSLError,
                socket.gaierror, json.JSONDecodeError) as exc:
            self._send_json({"ok": False, "error": str(exc)[:400]}, 400)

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
