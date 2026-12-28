"""Local Ollama multi-agent pipeline for JamesAI.

Agents are separate model calls with bounded roles. Pilot mode coordinates
planning, specialist analysis and a safety/quality review. It does not run
arbitrary shell commands, exploit payloads, or unattended network actions.
"""
import requests

OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
MAX_PROMPT_CHARS = 8000
MAX_STAGE_OUTPUT = 1800


def _ask_agent(model, role, system_prompt, user_prompt, timeout=150):
    response = requests.post(
        OLLAMA_CHAT_URL,
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "keep_alive": "5m",
            "options": {"temperature": 0.2, "num_predict": 420},
        },
        timeout=(3, timeout),
    )
    response.raise_for_status()
    answer = response.json().get("message", {}).get("content", "").strip()
    if not answer:
        raise RuntimeError(role + " returned an empty response.")
    return answer[:MAX_STAGE_OUTPUT]


def run_agent_pipeline(prompt, model, pilot_mode=True):
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("Enter a task for the multi-agent team.")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError("Task is too long (maximum 8,000 characters).")
    if not model:
        raise ValueError("No local Ollama model is available.")

    events = []
    plan = _ask_agent(
        model,
        "PLANNER",
        "You are JamesAI Planner. Break the user's request into at most 3 "
        "clear, ordered work steps. Identify missing information and risks. "
        "Do not claim that any external action has been performed. Keep it concise.",
        prompt,
    )
    events.append({"agent": "PLANNER", "status": "complete", "output": plan})

    specialist = _ask_agent(
        model,
        "SPECIALIST",
        "You are the JamesAI execution specialist. Carry out the analytical "
        "work described by the plan using only information in the request and "
        "plan. Produce useful concrete output, commands or code when relevant. "
        "Never claim to have run commands, accessed the user's PC, scanned a "
        "target, changed files, or completed external actions. For cybersecurity "
        "requests, restrict guidance to authorized defensive work and safe "
        "verification. Do not provide exploit payloads, credential theft, "
        "persistence, malware, or destructive actions.",
        "USER TASK:\n" + prompt + "\n\nPLANNER'S WORK PLAN:\n" + plan,
    )
    events.append({"agent": "SPECIALIST", "status": "complete", "output": specialist})

    review = _ask_agent(
        model,
        "REVIEWER",
        "You are the independent JamesAI quality and safety reviewer. Check "
        "the specialist output for correctness, missing steps, unsafe actions, "
        "and unsupported claims. Correct mistakes. Return a concise final answer "
        "that clearly distinguishes completed analysis from actions the user "
        "must still approve or perform. Never say an action was executed unless "
        "it truly was.",
        "USER TASK:\n" + prompt + "\n\nPLAN:\n" + plan
        + "\n\nSPECIALIST OUTPUT:\n" + specialist,
    )
    events.append({"agent": "REVIEWER", "status": "complete", "output": review})

    return {
        "ok": True,
        "mode": "PILOT" if pilot_mode else "ASSIST",
        "model": model,
        "agents": events,
        "response": review,
        "execution_scope": "Local AI analysis only. No shell commands or network actions were run.",
    }
