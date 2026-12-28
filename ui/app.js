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
        statusText.textContent = online ? 'JAMESAI SYSTEM ONLINE' : 'JAMESAI SYSTEM OFFLINE';
        statusText.classList.toggle('is-online', online);
        statusText.classList.toggle('is-offline', !online);
        reactor.classList.toggle('is-online', online);
        reactor.classList.toggle('is-offline', !online);
        if (detail) statusText.setAttribute('title', detail);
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
            document.getElementById('telemetry-footnote').textContent = 'Telemetry is read from this computer by the local JamesAI desktop service.';
            document.querySelector('.hardware-monitor').classList.add('is-live');
            setMetric('cpu-value', 'cpu-bar', data.cpu_percent);
            setMetric('ram-value', 'ram-bar', data.ram?.used_percent);
            document.getElementById('ram-total').textContent = '(' + (data.ram?.total_gb ?? '--') + ' GB)';

            if (data.gpu?.available) {
                setMetric('gpu-value', 'gpu-bar', data.gpu.utilization_percent);
                document.getElementById('gpu-name').textContent = '(' + data.gpu.name + ')';
            } else {
                setMetric('gpu-value', 'gpu-bar', NaN);
                document.getElementById('gpu-name').textContent = '(NVIDIA GPU NOT DETECTED)';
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

            const onlineCount = document.querySelectorAll('.connection-card.is-online').length;
            document.getElementById('connection-count').textContent =
                String(onlineCount).padStart(2, '0') + ' / 08 ONLINE';
        } catch (error) {
            setCoreStatus(false, 'The JamesAI desktop agent could not be reached. The system remains offline.');
            terminalState.textContent = 'AGENT OFFLINE';
            document.getElementById('hardware-state').textContent = 'DESKTOP AGENT NOT FOUND';
            document.getElementById('telemetry-footnote').textContent =
                'Desktop agent is offline. Launch the installed JamesAI app to enable local tools and hardware telemetry.';
            document.getElementById('ollama-summary').textContent = 'OLLAMA: LOCAL CONNECTION UNAVAILABLE';
            document.getElementById('model-list').textContent = 'Open the installed desktop app to detect local models.';
            setMetric('cpu-value', 'cpu-bar', NaN);
            setMetric('ram-value', 'ram-bar', NaN);
            setMetric('gpu-value', 'gpu-bar', NaN);
            setService('web', 'PAGE LOADED', 'Public interface only; AI is not connected', false);
            setService('local-ai', 'NOT LINKED', 'Waiting for a reachable desktop agent and AI model', false);
            setService('ollama', 'NOT LINKED', 'Local runtime not accessible', false);
            setService('agents', 'OFFLINE', 'Desktop agent is not reachable', false);
            const onlineCount = document.querySelectorAll('.connection-card.is-online').length;
            document.getElementById('connection-count').textContent =
                String(onlineCount).padStart(2, '0') + ' / 08 ONLINE';
        }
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

    refreshHardware();
    window.setInterval(refreshHardware, 5000);
});
