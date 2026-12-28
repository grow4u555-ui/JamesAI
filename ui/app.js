document.addEventListener('DOMContentLoaded', () => {
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const terminal = document.getElementById('terminal');
    const statusText = document.getElementById('status-text');
    const reactor = document.getElementById('reactor');

    // The public GitHub Pages build has no access to the visitor's PC or local AI services.
    // Keep connection labels honest until the desktop app/backend supplies real health checks.
    const onlineCount = document.querySelectorAll('.connection-card.is-online').length;
    document.getElementById('connection-count').textContent =
        String(onlineCount).padStart(2, '0') + ' / 08 ONLINE';

    const appendLog = (message) => {
        const line = document.createElement('p');
        line.className = 'term-line';
        line.textContent = message;
        terminal.appendChild(line);
        terminal.scrollTop = terminal.scrollHeight;
    };

    const handleSend = () => {
        const text = userInput.value.trim();
        if (!text) return;
        appendLog('[YOU] ' + text);
        appendLog('[NOTICE] Public demo only. Connect a JamesAI desktop backend to run AI tasks.');
        userInput.value = '';
        statusText.textContent = 'BACKEND NOT CONNECTED';
        reactor.style.filter = 'drop-shadow(0 0 15px #ffc857)';
    };

    sendBtn.addEventListener('click', handleSend);
    userInput.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') handleSend();
    });
});
