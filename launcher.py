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
import sys

from sandbox.diagnostics import build_diagnostics, validate_model_id

import psutil
import requests
from fpdf import FPDF
from sandbox.local_agents import run_agent_pipeline
from sandbox.security_assessment import assess_web_target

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

def get_diagnostics():
    snapshot = get_system_info()
    snapshot["checked_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return build_diagnostics(snapshot)


def run_repair_action(action, payload):
    """Run only explicit, allow-listed repairs. Never accept arbitrary commands."""
    if action == "start-ollama":
        return start_ollama_service()

    if action == "install-model":
        if payload.get("confirm") is not True:
            raise ValueError("Model download requires explicit confirmation.")
        model = validate_model_id(payload.get("model", ""))
        executable = find_ollama_executable()
        if not executable:
            raise RuntimeError("Ollama is not installed. Install it first.")
        if not get_ollama_info().get("running"):
            started = start_ollama_service()
            if not started.get("ok"):
                raise RuntimeError(started.get("message", "Could not start Ollama."))
        result = subprocess.run(
            [executable, "pull", model], capture_output=True, text=True,
            timeout=1800, check=False
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "Ollama model download failed.")[-1200:]
            raise RuntimeError(detail)
        return {"ok": True, "message": "Model downloaded successfully: " + model}

    if action == "repair-dependencies":
        if payload.get("confirm") is not True:
            raise ValueError("Dependency repair requires explicit confirmation.")
        requirements = Path(__file__).resolve().parent / "sandbox" / "requirements.txt"
        if not requirements.is_file():
            raise RuntimeError("JamesAI requirements file is missing.")
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
             "-r", str(requirements)],
            capture_output=True, text=True, timeout=900, check=False
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "Dependency repair failed.")[-1200:]
            raise RuntimeError(detail)
        return {"ok": True, "message": "JamesAI dependencies repaired in its Python environment."}

    if action == "retest-ai":
        ollama = get_ollama_info()
        schedule_ai_probe(ollama)
        return {"ok": True, "message": "Local AI health test queued. Press RECHECK in a few seconds."}

    raise ValueError("This repair action is not allow-listed.")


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



def render_connect_page(service):
    """Render a real, service-specific setup page on the local desktop server."""
    service = service if service in {
        "local-ai", "ollama", "cloud", "agents", "sandbox", "voice", "memory"
    } else "unknown"

    ollama = get_ollama_info()
    ai = get_ai_health()
    pages = {
        "local-ai": {
            "title": "LOCAL AI ENGINE",
            "description": "JamesAI uses a model running locally through Ollama. The desktop agent must stay open.",
            "steps": [
                "Make sure the Ollama runtime is installed and running.",
                "Download at least one model in Ollama, for example: ollama pull qwen3.5:4b",
                "Return to the main JamesAI page and press RECHECK."
            ],
            "state": ("AI MODEL READY" if ai.get("ready") else
                      "OLLAMA RUNNING, MODEL CHECK PENDING" if ollama.get("running") and ollama.get("models") else
                      "OLLAMA NOT RUNNING" if ollama.get("installed") else "OLLAMA NOT INSTALLED"),
            "action": '<button id="check-service" class="action">CHECK LOCAL AI</button><a class="secondary" href="/connect?service=ollama">SET UP OLLAMA</a>'
        },
        "ollama": {
            "title": "OLLAMA RUNTIME",
            "description": "Control the Ollama service installed on this Windows PC.",
            "steps": [
                "If Ollama is not installed, install it using the official Windows installer.",
                "If it is installed but stopped, use START OLLAMA below.",
                "Download a model after Ollama starts, for example: ollama pull qwen3.5:4b."
            ],
            "state": ("RUNNING · " + str(ollama.get("model_count", 0)) + " MODEL(S)" if ollama.get("running") else
                      "INSTALLED · STOPPED" if ollama.get("installed") else "NOT INSTALLED"),
            "action": ('<button id="start-ollama" class="action">START OLLAMA</button>' if ollama.get("installed") and not ollama.get("running") else
                       '<button id="check-service" class="action">RECHECK STATUS</button>') +
                      '<a class="secondary" href="https://ollama.com/download/windows" target="_blank" rel="noopener">OFFICIAL OLLAMA INSTALLER</a>'
        },
        "cloud": {
            "title": "CLOUD MODEL ROUTER",
            "description": "This repository currently runs local Ollama inference. Cloud-provider routing is not yet connected to the desktop request pipeline.",
            "steps": [
                "Do not paste API keys into this public website or commit them to GitHub.",
                "The .env.example file lists provider key names, but setting a key alone will not enable cloud inference in this build.",
                "Use the Local AI Engine with Ollama until cloud routing is implemented."
            ],
            "state": "CLOUD ROUTING NOT IMPLEMENTED",
            "action": '<a class="secondary" href="/connect?service=local-ai">OPEN LOCAL AI SETUP</a>'
        },
        "agents": {
            "title": "MULTI-AGENT CORE",
            "description": "The multi-agent pipeline runs through the local desktop service and requires a responding Ollama model.",
            "steps": [
                "Start the JamesAI desktop app.",
                "Start Ollama and make sure at least one model is installed.",
                "Run a small task from the main page with Pilot Mode enabled."
            ],
            "state": "READY" if ai.get("ready") else "WAITING FOR A WORKING LOCAL MODEL",
            "action": '<button id="check-service" class="action">CHECK AGENT STATUS</button><a class="secondary" href="/connect?service=ollama">SET UP OLLAMA</a>'
        },
        "sandbox": {
            "title": "SECURE SANDBOX",
            "description": "A dedicated isolated execution runtime is not implemented in this build yet.",
            "steps": [
                "No sandbox connection can be established from this page at present.",
                "Do not use the current agent to execute untrusted code or files.",
                "Sandbox support must be added and tested before this service can report ONLINE."
            ],
            "state": "NOT IMPLEMENTED · OFFLINE",
            "action": '<span class="notice">No connect action is available until the isolated runtime is implemented.</span>'
        },
        "voice": {
            "title": "VOICE INTERFACE",
            "description": "Check whether this browser can grant microphone access. Microphone permission alone does not mean speech recognition is configured.",
            "steps": [
                "Click TEST MICROPHONE and allow access when the browser asks.",
                "Use a working microphone input in Windows Sound Settings.",
                "Speech-to-text integration is a separate feature and is not activated by microphone permission alone."
            ],
            "state": "MICROPHONE PERMISSION NOT CHECKED",
            "action": '<button id="test-mic" class="action">TEST MICROPHONE</button>'
        },
        "memory": {
            "title": "PERSONAL MEMORY",
            "description": "Persistent personal-memory storage is not implemented in this build yet.",
            "steps": [
                "No local memory database is currently connected.",
                "Chat messages are not saved as persistent personal memory by this service.",
                "A database schema, storage layer, and privacy controls are required before this can be enabled."
            ],
            "state": "NOT IMPLEMENTED · OFFLINE",
            "action": '<span class="notice">Memory setup will be available after the local storage layer is implemented.</span>'
        },
        "unknown": {
            "title": "UNKNOWN SERVICE",
            "description": "The requested connection service is not recognized.",
            "steps": ["Return to the JamesAI dashboard and choose a listed service."],
            "state": "INVALID SERVICE",
            "action": '<a class="secondary" href="/">BACK TO JAMESAI</a>'
        }
    }
    item = pages[service]
    steps = "".join("<li>" + html.escape(step) + "</li>" for step in item["steps"])
    title = html.escape(item["title"])
    description = html.escape(item["description"])
    state = html.escape(item["state"])
    action = item["action"]
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#030a16"><title>JamesAI Connect · """ + title + """</title>
<style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;padding:24px;background:radial-gradient(circle at 50% 0,#0b2850,#030a16 68%);color:#e8faff;font-family:Segoe UI,Arial,sans-serif;display:grid;place-items:center}
main{width:min(760px,100%);padding:clamp(20px,5vw,38px);border:1px solid #00f3ff55;border-radius:16px;background:#061429ed;box-shadow:0 0 42px #008cff18}
.kicker{font:600 11px monospace;letter-spacing:2px;color:#48ffd0}h1{font:700 clamp(22px,4vw,32px) monospace;color:#00f3ff;margin:10px 0 14px}
p,li{line-height:1.6;color:#a9c0d2}.state{margin:22px 0;padding:14px;border:1px solid #ffc85766;border-left:3px solid #ffc857;border-radius:8px;color:#ffc857;font:600 13px monospace}
h2{font:600 14px monospace;color:#48ffd0;letter-spacing:1px}ol{padding-left:22px}li{padding:5px 0}
.actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:24px}button,.secondary{display:inline-block;padding:12px 15px;border:1px solid #00f3ff88;border-radius:7px;background:#007dff22;color:#00f3ff;text-decoration:none;font:700 12px monospace;cursor:pointer}
.notice{color:#ffc857;font-size:13px}#result{margin-top:16px;color:#48ffd0;white-space:pre-wrap;line-height:1.5}.back{display:inline-block;margin-top:25px;color:#8ba7bd}
</style></head><body><main>
<div class="kicker">JAMESAI LOCAL DESKTOP SERVICE</div><h1>""" + title + """</h1>
<p>""" + description + """</p><div class="state" id="state">STATUS: """ + state + """</div>
<h2>SETUP / RECOVERY STEPS</h2><ol>""" + steps + """</ol>
<div class="actions">""" + action + """</div><div id="result" role="status" aria-live="polite"></div>
<a class="back" href="/">← BACK TO JAMESAI DASHBOARD</a>
</main><script>
const result=document.getElementById('result'),state=document.getElementById('state');
async function check(){try{const r=await fetch('/api/system',{cache:'no-store'});if(!r.ok)throw new Error('Desktop service check failed');const d=await r.json();const o=d.ollama||{};const a=d.ai||{};state.textContent='STATUS: '+(a.ready?'AI MODEL READY':o.running?'OLLAMA RUNNING · '+(o.model_count||0)+' MODEL(S)':o.installed?'OLLAMA INSTALLED · STOPPED':'OLLAMA NOT INSTALLED');result.textContent='Desktop API connected. '+(a.message||o.error||'Status refreshed.');}catch(e){result.textContent=e.message;}}
const start=document.getElementById('start-ollama');if(start)start.addEventListener('click',async()=>{start.disabled=true;start.textContent='STARTING...';result.textContent='Starting local Ollama service...';try{const r=await fetch('/api/actions/start-ollama',{method:'POST'});const d=await r.json();if(!r.ok||!d.ok)throw new Error(d.message||'Ollama could not start');result.textContent=d.message;await check();}catch(e){result.textContent=e.message+' Open Ollama manually and retry.';}finally{start.disabled=false;start.textContent='START OLLAMA';}});
const checkButton=document.getElementById('check-service');if(checkButton)checkButton.addEventListener('click',check);
const mic=document.getElementById('test-mic');if(mic)mic.addEventListener('click',async()=>{try{const stream=await navigator.mediaDevices.getUserMedia({audio:true});stream.getTracks().forEach(t=>t.stop());state.textContent='STATUS: MICROPHONE ACCESS GRANTED';result.textContent='Microphone permission works. Speech recognition still needs its own engine integration.';}catch(e){state.textContent='STATUS: MICROPHONE ACCESS DENIED';result.textContent='Allow microphone permission in your browser and Windows privacy settings. '+e.message;}});
</script></body></html>"""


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
        if parsed.path == "/connect":
            service = parse_qs(parsed.query).get("service", ["unknown"])[0]
            body = render_connect_page(service).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path == "/api/health":
            self._send_json({"ok": True, "service": "JamesAI Desktop API"})
            return
        if parsed.path == "/api/system":
            self._send_json(get_system_info())
            return
        if parsed.path == "/api/diagnostics":
            self._send_json(get_diagnostics())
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
        if parsed.path == "/api/diagnostics/repair":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 2048:
                    raise ValueError("Repair request is too large.")
                payload = json.loads(self.rfile.read(length) or b"{}")
                result = run_repair_action(payload.get("action", ""), payload)
                self._send_json(result, 200 if result.get("ok") else 400)
            except (ValueError, RuntimeError, OSError, subprocess.SubprocessError,
                    json.JSONDecodeError) as exc:
                self._send_json({"ok": False, "message": str(exc)[:1200]}, 400)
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
        if parsed.path == "/api/security/assess":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 4096:
                    raise ValueError("Assessment request is too large.")
                payload = json.loads(self.rfile.read(length) or b"{}")
                result = assess_web_target(
                    payload.get("target", ""),
                    authorization_confirmed=payload.get("authorization_confirmed") is True,
                )
                self._send_json(result)
            except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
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
