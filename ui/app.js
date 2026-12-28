document.addEventListener('DOMContentLoaded', () => {
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const terminal = document.getElementById('terminal');
    const statusText = document.getElementById('status-text');
    const reactor = document.getElementById('reactor');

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
            const response = await fetch('/api/system', { cache: 'no-store' });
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
            if (ollama.running) {
                const count = ollama.model_count || 0;
                document.getElementById('ollama-summary').textContent =
                    'OLLAMA: ONLINE  |  ' + count + ' MODEL(S) FOUND';
                document.getElementById('model-list').textContent = count
                    ? 'MODELS: ' + ollama.models.map(model => model.name).join(' · ')
                    : 'NO MODELS DOWNLOADED YET';
                setService('ollama', 'ONLINE', count + ' local model(s) available', true);
                setService('local-ai', count ? 'READY' : 'NO MODEL', count ? 'Ollama model runtime ready' : 'Ollama is running, download a model', count > 0);
            } else {
                document.getElementById('ollama-summary').textContent =
                    ollama.installed ? 'OLLAMA: INSTALLED, NOT RUNNING' : 'OLLAMA: NOT INSTALLED';
                document.getElementById('model-list').textContent = ollama.error || 'Install Ollama to use local models.';
                setService('ollama', ollama.installed ? 'STOPPED' : 'NOT INSTALLED',
                    ollama.installed ? 'Start Ollama to connect' : 'Install Ollama on this PC', false);
                setService('local-ai', 'NOT READY', 'Waiting for a running local model', false);
            }

            const onlineCount = document.querySelectorAll('.connection-card.is-online').length;
            document.getElementById('connection-count').textContent =
                String(onlineCount).padStart(2, '0') + ' / 08 ONLINE';
        } catch (error) {
            document.getElementById('hardware-state').textContent = 'DESKTOP AGENT NOT FOUND';
            document.getElementById('telemetry-footnote').textContent =
                'This is the public web demo. Install and launch JamesAI on Windows to read local hardware and Ollama status.';
            document.getElementById('ollama-summary').textContent = 'OLLAMA: LOCAL CONNECTION UNAVAILABLE';
            document.getElementById('model-list').textContent = 'Open the installed desktop app to detect local models.';
            setMetric('cpu-value', 'cpu-bar', NaN);
            setMetric('ram-value', 'ram-bar', NaN);
            setMetric('gpu-value', 'gpu-bar', NaN);
            setService('local-ai', 'NOT LINKED', 'Available in installed desktop app', false);
            setService('ollama', 'NOT LINKED', 'Local runtime not accessible from public Pages', false);
        }
    }

    const handleSend = () => {
        const text = userInput.value.trim();
        if (!text) return;
        appendLog('[YOU] ' + text);
        appendLog('[NOTICE] AI task execution will be enabled after the agent API is integrated.');
        userInput.value = '';
        statusText.textContent = 'AGENT BACKEND NOT CONNECTED';
        reactor.style.filter = 'drop-shadow(0 0 15px #ffc857)';
    };

    sendBtn.addEventListener('click', handleSend);
    userInput.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') handleSend();
    });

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
