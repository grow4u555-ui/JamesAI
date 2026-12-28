"""Structured diagnostics and allow-listed recovery actions for JamesAI.

This module never executes arbitrary commands. It only describes detected issues;
the launcher owns the small set of explicit, user-triggered repair operations.
"""
import importlib.util
import re

MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,99}$")


def validate_model_id(value):
    value = (value or "").strip()
    if not MODEL_ID_RE.fullmatch(value):
        raise ValueError("Invalid Ollama model name. Use a model ID such as qwen3.5:4b.")
    return value


def build_diagnostics(snapshot):
    """Convert real runtime measurements into stable issue/capability records."""
    issues = []
    ollama = snapshot.get("ollama") or {}
    ai = snapshot.get("ai") or {}
    gpu = snapshot.get("gpu") or {}

    missing = []
    for module in ("psutil", "requests", "fpdf"):
        if importlib.util.find_spec(module) is None:
            missing.append(module)
    if missing:
        issues.append({
            "id": "python_dependencies_missing", "component": "DESKTOP RUNTIME",
            "severity": "critical", "state": "DEPENDENCIES MISSING",
            "problem": "Required Python modules are missing: " + ", ".join(missing),
            "solution": "Use REPAIR DEPENDENCIES. JamesAI will install only its pinned requirements into its own virtual environment.",
            "action": "repair-dependencies", "requires_confirmation": True,
        })

    if not ollama.get("installed"):
        issues.append({
            "id": "ollama_not_installed", "component": "OLLAMA",
            "severity": "warning", "state": "NOT INSTALLED",
            "problem": "Ollama was not found on this Windows PC.",
            "solution": "Install Ollama from its official Windows installer, then return and run RECHECK. Software installation requires your approval.",
            "action": "open-ollama-installer", "requires_confirmation": False,
        })
    elif not ollama.get("running"):
        issues.append({
            "id": "ollama_stopped", "component": "OLLAMA",
            "severity": "warning", "state": "INSTALLED · STOPPED",
            "problem": ollama.get("error") or "The local Ollama API is not responding.",
            "solution": "Click FIX NOW to start the installed Ollama service, then JamesAI will check it again.",
            "action": "start-ollama", "requires_confirmation": False,
        })
    elif not ollama.get("models"):
        issues.append({
            "id": "ollama_no_models", "component": "OLLAMA MODEL",
            "severity": "warning", "state": "NO MODEL INSTALLED",
            "problem": "Ollama is running, but it has no downloaded models.",
            "solution": "Enter a model ID and choose DOWNLOAD MODEL. The download can be several GB and starts only after confirmation.",
            "action": "install-model", "requires_confirmation": True,
        })

    if ollama.get("running") and ollama.get("models") and not ai.get("ready"):
        state = ai.get("state") or "unchecked"
        issues.append({
            "id": "ai_inference_unavailable", "component": "LOCAL AI ENGINE",
            "severity": "critical" if state == "error" else "warning",
            "state": "MODEL TEST " + state.upper(),
            "problem": ai.get("message") or "A real model response has not yet been verified.",
            "solution": "Click RETEST AI. If it fails again, check the model name, available RAM/VRAM, and the detailed desktop log.",
            "action": "retest-ai", "requires_confirmation": False,
        })

    if not gpu.get("available"):
        issues.append({
            "id": "gpu_telemetry_unavailable", "component": "GPU TELEMETRY",
            "severity": "info", "state": "NOT DETECTED",
            "problem": gpu.get("error") or "NVIDIA GPU telemetry is unavailable.",
            "solution": "If this PC has an NVIDIA GPU, install/update its official driver and verify nvidia-smi in Command Prompt. CPU and RAM telemetry do not depend on GPU detection.",
            "action": "open-gpu-driver-help", "requires_confirmation": False,
        })

    capabilities = [
        {"id": "cloud-routing", "state": "NOT IMPLEMENTED",
         "detail": "Cloud-provider inference is not connected to the request pipeline in this build."},
        {"id": "secure-sandbox", "state": "NOT IMPLEMENTED",
         "detail": "An isolated code-execution sandbox is not implemented. Do not run untrusted code."},
        {"id": "personal-memory", "state": "NOT IMPLEMENTED",
         "detail": "Persistent personal-memory storage is not implemented in this build."},
        {"id": "voice", "state": "BROWSER PERMISSION ONLY",
         "detail": "Microphone permission can be tested, but speech-to-text and voice output are not yet integrated."},
    ]
    return {
        "ok": True,
        "checked_at": snapshot.get("checked_at"),
        "issue_count": len(issues),
        "issues": issues,
        "capabilities": capabilities,
        "repair_policy": "Only allow-listed, user-triggered repairs run. Software/model installation requires explicit confirmation.",
    }
