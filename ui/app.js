document.addEventListener('DOMContentLoaded', () => {
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const pilotToggle = document.getElementById('pilot-toggle');
    const terminal = document.getElementById('terminal');
    const statusText = document.getElementById('status-text');
    const reactor = document.getElementById('reactor');
    const isLocalApp = ['127.0.0.1', 'localhost'].includes(window.location.hostname);
    const LOCAL_AGENT_ORIGIN = 'http://127.0.0.1:8765';
    const API_BASE = isLocalApp ? '' : LOCAL_AGENT_ORIGIN;

    function setCoreStatus(online, detail) {
        // The reactor is a background layer; keep status updates safe if markup changes.
        if (statusText) {
            statusText.textContent = online ? 'JAMESAI SYSTEM ONLINE' : 'JAMESAI SYSTEM OFFLINE';
            statusText.classList.toggle('is-online', online);
            statusText.classList.toggle('is-offline', !online);
            if (detail) statusText.setAttribute('title', detail);
        }
        if (reactor) {
            reactor.classList.toggle('is-online', online);
            reactor.classList.toggle('is-offline', !online);
        }
    }

    setCoreStatus(false, 'Waiting for a connected AI engine and at least one available model.');

    const setService = (name, state, detail, online = false) => {
        const card = document.querySelector('[data-service="' + name + '"]');
        if (!card) return;
        card.classList.toggle('is-online', online);
        card.classList.toggle('is-pending', !online);
        const small = card.querySelector('.connection-copy small');
        const label = card.querySelector('.connection-state');
        if (small) small.textContent = detail;
        if (label) label.innerHTML = '<i></i> ' + state;
    };

    const diagnosticGuidance = {
        'local-ai': {
            title: 'LOCAL AI ENGINE',
            issue: 'The desktop AI engine is not reachable or has no responding model.',
            fix: 'Launch the installed JamesAI desktop app. Then make sure Ollama is running and at least one model is installed.',
            action: 'OPEN CONNECT'
        },
        'ollama': {
            title: 'OLLAMA RUNTIME',
            issue: 'The local Ollama service cannot currently be reached.',
            fix: 'Start Ollama on this PC, then press RECHECK. If it is not installed, install Ollama and download a model.',
            action: 'OPEN CONNECT'
        },
        'cloud': {
            title: 'CLOUD MODEL ROUTER',
            issue: 'No cloud provider credentials are configured.',
            fix: 'If you want cloud models, open the desktop setup and add a provider API key. Local Ollama does not require a cloud key.',
            action: 'OPEN SETUP'
        },
        'agents': {
            title: 'MULTI-AGENT CORE',
            issue: 'The multi-agent service is not ready.',
            fix: 'Start the desktop agent, start Ollama, and confirm that a local model responds. Then recheck the connection.',
            action: 'OPEN CONNECT'
        },
        'sandbox': {
            title: 'SECURE SANDBOX',
            issue: 'An isolated execution runtime has not been detected.',
            fix: 'Install and configure the supported sandbox runtime in the JamesAI desktop app before enabling isolated task execution.',
            action: 'OPEN SETUP'
        },
        'voice': {
            title: 'VOICE INTERFACE',
            issue: 'Microphone permission or a speech engine is not ready.',
            fix: 'Allow microphone access for this site, check your Windows microphone input, and enable a supported speech engine.',
            action: 'OPEN SETUP'
        },
        'memory': {
            title: 'PERSONAL MEMORY',
            issue: 'The local memory database is not configured.',
            fix: 'Open the desktop app setup and initialize the local memory database before using persistent memory.',
            action: 'OPEN SETUP'
        }
    };

    function renderDiagnostics() {
        const list = document.getElementById('diagnostics-list');
        const summary = document.getElementById('diagnostics-summary');
        if (!list || !summary) return;

        const issues = [];
        Object.entries(diagnosticGuidance).forEach(([service, guidance]) => {
            const card = document.querySelector('[data-service="' + service + '"]');
            if (!card || card.classList.contains('is-online')) return;
            const state = card.querySelector('.connection-state')?.textContent.trim() || 'UNKNOWN';
            const detail = card.querySelector('.connection-copy small')?.textContent.trim() || '';
            let fix = guidance.fix;
            let issue = guidance.issue;

            let action = guidance.action;
            if (service === 'ollama' && state === 'STOPPED') {
                issue = 'Ollama is installed but its local API is not responding.';
                fix = 'Click START OLLAMA. JamesAI will start the local Ollama service, wait for its API, and refresh the model list.';
                action = 'START OLLAMA';
            } else if (service === 'ollama' && state === 'NOT INSTALLED') {
                issue = 'Ollama was not found on this computer.';
                fix = 'Install Ollama for Windows, open it once, then return here and press RECHECK. After that download a model.';
                action = 'INSTALL OLLAMA';
            } else if (service === 'local-ai' && state === 'NOT READY' && detail) {
                issue = detail;
            } else if (service === 'agents' && detail) {
                issue = detail;
            }

            issues.push({ service, title: guidance.title, state, issue, fix, action });
        });

        const desktopUnavailable = document.getElementById('hardware-state')?.textContent.includes('DESKTOP AGENT NOT FOUND');
        if (desktopUnavailable) {
            issues.unshift({
                service: 'desktop-agent',
                title: 'JAMESAI DESKTOP AGENT',
                state: 'NOT RUNNING',
                issue: 'GitHub Pages cannot read this PC hardware directly. The local Windows desktop service is not responding.',
                fix: 'Install JamesAI for Windows, launch it, keep it running, then click RECHECK. CPU and RAM will appear after the desktop agent connects.',
                action: 'OPEN DESKTOP APP'
            });
        }

        const gpuUnavailable = document.getElementById('hardware-state')?.textContent === 'DESKTOP LINK ACTIVE' &&
            document.getElementById('gpu-value')?.textContent === '--';
        if (gpuUnavailable) {
            issues.push({
                service: 'gpu-driver',
                title: 'NVIDIA GPU TELEMETRY',
                state: 'NOT DETECTED',
                issue: 'The desktop agent is running, but nvidia-smi could not read the NVIDIA driver.',
                fix: 'Install or update the NVIDIA Windows driver, then confirm nvidia-smi works in Command Prompt and press RECHECK.',
                action: 'NVIDIA DRIVER HELP'
            });
        }

        list.replaceChildren();
        if (!issues.length) {
            summary.textContent = 'ALL DETECTABLE CONNECTIONS ARE ONLINE';
            summary.classList.add('is-clear');
            const clear = document.createElement('p');
            clear.className = 'diagnostic-empty';
            clear.textContent = 'No connection problems detected. JamesAI will keep monitoring the available services.';
            list.appendChild(clear);
            return;
        }

        summary.classList.remove('is-clear');
        summary.textContent = issues.length + ' CONNECTION ISSUE' + (issues.length === 1 ? '' : 'S') + ' DETECTED  |  RECOMMENDED FIXES';
        issues.forEach(item => {
            const row = document.createElement('div');
            row.className = 'diagnostic-item';
            const copy = document.createElement('div');
            copy.className = 'diagnostic-copy';
            const title = document.createElement('strong');
            title.textContent = item.title + '  /  ' + item.state;
            const problem = document.createElement('span');
            problem.textContent = 'ISSUE: ' + item.issue;
            const solution = document.createElement('span');
            solution.textContent = 'FIX: ' + item.fix;
            copy.append(title, problem, solution);
            const action = document.createElement('button');
            action.type = 'button';
            action.className = 'diagnostic-action';
            action.textContent = item.action;
            action.addEventListener('click', async () => {
                if (item.service === 'desktop-agent') {
                    appendLog('[LAUNCH] Requesting the installed JamesAI Windows app...');
                    // Windows opens this registered protocol and runs the installed launcher.
                    // Browsers cannot execute CMD/Python directly for security reasons.
                    window.location.href = 'jamesai://launch';
                    appendLog('[LAUNCH] If Windows asks for permission, choose Open JamesAI. The app will start its local server and open the dashboard.');
                    return;
                }
                if (item.service === 'ollama' && item.state === 'STOPPED') {
                    action.disabled = true;
                    action.textContent = 'STARTING...';
                    try {
                        const response = await fetch(API_BASE + '/api/actions/start-ollama', {
                            method: 'POST', cache: 'no-store'
                        });
                        const result = await response.json();
                        if (!response.ok || !result.ok) throw new Error(result.message || 'Could not start Ollama.');
                        appendLog('[SUCCESS] ' + result.message);
                        await refreshHardware();
                    } catch (error) {
                        appendLog('[ERROR] ' + error.message + ' Launch Ollama manually, then press RECHECK.');
                    } finally {
                        action.disabled = false;
                        action.textContent = 'START OLLAMA';
                    }
                    return;
                }
                if (item.service === 'ollama' && item.state === 'NOT INSTALLED') {
                    window.open('https://ollama.com/download/windows', '_blank', 'noopener');
                    appendLog('[SETUP] Download and install Ollama for Windows. Then return and press RECHECK.');
                    return;
                }
                if (item.service === 'gpu-driver') {
                    window.open('https://www.nvidia.com/Download/index.aspx', '_blank', 'noopener');
                    appendLog('[SETUP] Install/update the NVIDIA driver, then restart JamesAI and press RECHECK.');
                    return;
                }
                const connect = document.querySelector('[data-connect="' + item.service + '"]');
                if (connect) connect.click();
                else appendLog('[INFO] Open the installed JamesAI desktop app to configure ' + item.title + '.');
            });
            row.append(copy, action);
            list.appendChild(row);
        });
    }

    const setMetric = (valueId, barId, value, suffix = '%') => {
        const valueNode = document.getElementById(valueId);
        const barNode = document.getElementById(barId);
        const valid = Number.isFinite(value);
        valueNode.textContent = valid ? Math.round(value) + suffix : '--';
        barNode.style.width = valid ? Math.max(0, Math.min(100, value)) + '%' : '0%';
    };

    const appendLog = (message) => {
        const line = document.createElement('p');
        line.className = 'term-line';
        line.textContent = message;
        terminal.appendChild(line);
        terminal.scrollTop = terminal.scrollHeight;
    };

    async function refreshHardware() {
        try {
            const response = await fetch(API_BASE + '/api/system', { cache: 'no-store' });
            if (!response.ok) throw new Error('Local desktop API unavailable');
            const data = await response.json();
            if (!data.ok) throw new Error('Telemetry endpoint returned an error');

            document.getElementById('hardware-state').textContent = 'DESKTOP LINK ACTIVE';
            document.getElementById('telemetry-footnote').textContent = 'CPU and RAM are read live from this PC. GPU telemetry requires a working NVIDIA driver and nvidia-smi.';
            document.querySelector('.hardware-monitor').classList.add('is-live');
            setMetric('cpu-value', 'cpu-bar', data.cpu_percent);
            setMetric('ram-value', 'ram-bar', data.ram?.used_percent);
            document.getElementById('ram-total').textContent = '(' + (data.ram?.total_gb ?? '--') + ' GB)';

            if (data.gpu?.available) {
                setMetric('gpu-value', 'gpu-bar', data.gpu.utilization_percent);
                document.getElementById('gpu-name').textContent = '(' + data.gpu.name + ')';
            } else {
                setMetric('gpu-value', 'gpu-bar', NaN);
                document.getElementById('gpu-name').textContent = '(NVIDIA DRIVER TOOL UNAVAILABLE)';
            }

            const ollama = data.ollama || {};
            const aiReady = Boolean(data.ai && data.ai.ready === true);
            setCoreStatus(aiReady, aiReady
                ? 'Local AI engine is responding and at least one Ollama model is available.'
                : 'Desktop agent is reachable, but no usable local AI model is ready.');
            terminalState.textContent = aiReady ? 'AI ENGINE ONLINE' : (data.ai?.state === 'testing' ? 'AI ENGINE TESTING' : 'AI ENGINE OFFLINE');
            if (ollama.running) {
                const count = ollama.model_count || 0;
                document.getElementById('ollama-summary').textContent =
                    'OLLAMA: ONLINE  |  ' + count + ' MODEL(S) FOUND';
                document.getElementById('model-list').textContent = count
                    ? 'MODELS: ' + ollama.models.map(model => model.name).join(' · ')
                    : 'NO MODELS DOWNLOADED YET';
                setService('ollama', 'ONLINE', count + ' local model(s) available', true);
                setService('local-ai', aiReady ? 'READY' : (data.ai?.state === 'testing' ? 'TESTING' : 'NOT READY'), data.ai?.message || 'Checking local model response', aiReady);
            setService('agents', aiReady ? 'READY' : 'WAITING', aiReady ? 'Local multi-agent pipeline available' : 'Requires a working local model', aiReady);
            } else {
                document.getElementById('ollama-summary').textContent =
                    ollama.installed ? 'OLLAMA: INSTALLED, NOT RUNNING' : 'OLLAMA: NOT INSTALLED';
                document.getElementById('model-list').textContent = ollama.error || 'Install Ollama to use local models.';
                setService('ollama', ollama.installed ? 'STOPPED' : 'NOT INSTALLED',
                    ollama.installed ? 'Start Ollama to connect' : 'Install Ollama on this PC', false);
                setService('local-ai', 'NOT READY', 'Waiting for a running local model', false);
                setService('agents', 'OFFLINE', 'Requires Ollama and a working local model', false);
            }

            renderDiagnostics();
            const onlineCount = document.querySelectorAll('.connection-card.is-online').length;
            document.getElementById('connection-count').textContent =
                String(onlineCount).padStart(2, '0') + ' / 08 ONLINE';
        } catch (error) {
            setCoreStatus(false, 'The JamesAI desktop agent could not be reached. The system remains offline.');
            terminalState.textContent = 'AGENT OFFLINE';
            document.getElementById('hardware-state').textContent = 'DESKTOP AGENT NOT FOUND';
            document.querySelector('.hardware-monitor').classList.remove('is-live');
            document.getElementById('telemetry-footnote').textContent =
                'CPU/RAM/GPU are not shown because the local Windows desktop agent is not running. Install and launch JamesAI on this PC, then press RECHECK.';
            document.getElementById('ollama-summary').textContent = 'OLLAMA: LOCAL CONNECTION UNAVAILABLE';
            document.getElementById('model-list').textContent = 'Open the installed desktop app to detect local models.';
            setMetric('cpu-value', 'cpu-bar', NaN);
            setMetric('ram-value', 'ram-bar', NaN);
            setMetric('gpu-value', 'gpu-bar', NaN);
            setService('web', 'PAGE LOADED', 'Public interface only; AI is not connected', false);
            setService('local-ai', 'NOT LINKED', 'Waiting for a reachable desktop agent and AI model', false);
            setService('ollama', 'NOT LINKED', 'Local runtime not accessible', false);
            setService('agents', 'OFFLINE', 'Desktop agent is not reachable', false);
            renderDiagnostics();
            const onlineCount = document.querySelectorAll('.connection-card.is-online').length;
            document.getElementById('connection-count').textContent =
                String(onlineCount).padStart(2, '0') + ' / 08 ONLINE';
        }
    }

    const diagnosticsRefresh = document.getElementById('diagnostics-refresh');
    if (diagnosticsRefresh) {
        diagnosticsRefresh.addEventListener('click', async () => {
            diagnosticsRefresh.disabled = true;
            diagnosticsRefresh.textContent = 'SCANNING...';
            await refreshHardware();
            diagnosticsRefresh.disabled = false;
            diagnosticsRefresh.textContent = 'RECHECK';
        });
    }

    const targetInput = document.getElementById('target-input');
    const terminalState = document.getElementById('terminal-state');

    async function runTool(tool, target) {
        if (!isLocalApp) {
            const params = new URLSearchParams({ tool, target });
            const opened = window.open('http://127.0.0.1:8765/?' + params.toString(), '_blank');
            appendLog(opened ? '[CONNECT] Opening the installed JamesAI desktop agent...' :
                '[ERROR] Browser blocked the local app window. Start JamesAI and open http://127.0.0.1:8765 manually.');
            return;
        }
        if (tool !== 'pdfgen' && !target) {
            appendLog('[INPUT REQUIRED] Enter a target URL or domain first.');
            targetInput.focus();
            return;
        }
        if (tool !== 'pdfgen' && !window.confirm('Confirm that you own this target or have explicit written authorization to assess it. Continue?')) {
            appendLog('[CANCELLED] Authorization was not confirmed.');
            return;
        }

        const button = document.querySelector('[data-tool="' + tool + '"]');
        if (button) { button.disabled = true; button.textContent = 'RUNNING...'; }
        terminalState.textContent = tool.toUpperCase() + ' RUNNING';
        appendLog('[TASK] ' + tool.toUpperCase() + (target ? ' -> ' + target : ' -> latest assessment'));
        try {
            const response = await fetch('/api/tools/' + tool, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ target })
            });
            if (!response.ok) {
                let message = 'Request failed (' + response.status + ')';
                try { const data = await response.json(); message = data.error || message; } catch (_) {}
                throw new Error(message);
            }
            if (tool === 'pdfgen') {
                const blob = await response.blob();
                const url = URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = url;
                link.download = 'JamesAI-Security-Report.pdf';
                link.click();
                URL.revokeObjectURL(url);
                appendLog('[SUCCESS] PDF report generated and downloaded.');
            } else {
                const data = await response.json();
                (data.lines || [JSON.stringify(data)]).forEach(line => appendLog(line));
                appendLog('[SUCCESS] ' + tool.toUpperCase() + ' completed.');
            }
            terminalState.textContent = 'TASK COMPLETE';
        } catch (error) {
            appendLog('[ERROR] ' + error.message);
            terminalState.textContent = 'TASK FAILED';
        } finally {
            if (button) {
                button.disabled = false;
                button.textContent = tool.toUpperCase();
            }
        }
    }

    document.querySelectorAll('[data-tool]').forEach(button => {
        button.addEventListener('click', () => runTool(button.dataset.tool, targetInput.value.trim()));
    });

    async function handleSend() {
        const message = userInput.value.trim();
        if (!message) return;
        const pilotMode = pilotToggle ? pilotToggle.getAttribute('aria-pressed') === 'true' : true;
        appendLog('[YOU] ' + message);
        userInput.value = '';
        sendBtn.disabled = true;
        sendBtn.textContent = pilotMode ? 'PILOT RUNNING...' : 'THINKING...';
        terminalState.textContent = pilotMode ? 'PILOT MODE RUNNING' : 'LOCAL AI RUNNING';
        try {
            const endpoint = pilotMode ? '/api/agents/run' : '/api/chat';
            const payload = pilotMode ? { message, pilot_mode: true } : { message };
            const response = await fetch(API_BASE + endpoint, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
                cache: 'no-store'
            });
            const data = await response.json();
            if (!response.ok || !data.ok) throw new Error(data.error || 'Local AI request failed.');
            if (pilotMode) {
                (data.agents || []).forEach(agent => {
                    appendLog('[AGENT ' + agent.agent + '] ' + agent.status.toUpperCase());
                    appendLog(agent.output);
                });
                appendLog('[PILOT COMPLETE / ' + data.model + '] ' + data.response);
                appendLog('[SCOPE] ' + data.execution_scope);
            } else {
                appendLog('[JAMESAI / ' + data.model + '] ' + data.response);
            }
            setCoreStatus(true, 'A real local AI response was generated by ' + data.model + '.');
            terminalState.textContent = pilotMode ? 'PILOT TASK COMPLETE' : 'AI ENGINE ONLINE';
            refreshHardware();
        } catch (error) {
            appendLog('[AI ERROR] ' + error.message);
            setCoreStatus(false, error.message);
            terminalState.textContent = 'TASK FAILED';
        } finally {
            sendBtn.disabled = false;
            sendBtn.textContent = 'EXECUTE';
        }
    }

    if (pilotToggle) {
        pilotToggle.addEventListener('click', () => {
            const enabled = pilotToggle.getAttribute('aria-pressed') !== 'true';
            pilotToggle.setAttribute('aria-pressed', String(enabled));
            pilotToggle.classList.toggle('is-active', enabled);
            pilotToggle.textContent = enabled ? 'PILOT MODE: ON' : 'PILOT MODE: OFF';
            appendLog(enabled
                ? '[MODE] Pilot Mode enabled: Planner -> Specialist -> Reviewer.'
                : '[MODE] Pilot Mode disabled: direct local model chat.');
        });
    }
    sendBtn.addEventListener('click', handleSend);
    userInput.addEventListener('keydown', event => { if (event.key === 'Enter') handleSend(); });

    const params = new URLSearchParams(window.location.search);
    const requestedTool = params.get('tool');
    if (requestedTool && ['recon', 'vulnscan', 'exploit', 'pdfgen'].includes(requestedTool)) {
        targetInput.value = params.get('target') || '';
        if (isLocalApp) window.setTimeout(() => runTool(requestedTool, targetInput.value.trim()), 500);
    }

    document.querySelectorAll('[data-connect]').forEach((button) => {
        button.addEventListener('click', () => {
            const service = button.dataset.connect;
            const url = 'http://127.0.0.1:8765/connect?service=' + encodeURIComponent(service);
            appendLog('[CONNECT] Opening local setup for ' + service.toUpperCase() + '...');
            button.disabled = true;
            button.textContent = 'OPENING';
            const opened = window.open(url, '_blank', 'noopener');
            window.setTimeout(() => {
                button.disabled = false;
                button.textContent = 'CONNECT';
                if (!opened) appendLog('[INFO] Allow pop-ups, or open ' + url + ' manually. Start the JamesAI desktop app first.');
            }, 1200);
        });
    });

    // Render a useful initial hint immediately; refresh with real local telemetry next.
    renderDiagnostics();
    refreshHardware();
    window.setInterval(refreshHardware, 5000);
});
