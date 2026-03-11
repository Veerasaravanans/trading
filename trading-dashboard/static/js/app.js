/**
 * VEERA'S TRADING COMMAND CENTER — Main Application Logic
 * SPA navigation, API calls, WebSocket client, state management.
 */

// ══════════════════════════════════════
// STATE
// ══════════════════════════════════════
let currentView = 'home';
let currentSymbol = 'RELIANCE.NS';
let currentTimeframe = '1d';
let ws = null;
let agentLogEntries = [];

// ══════════════════════════════════════
// NAVIGATION
// ══════════════════════════════════════
document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const view = btn.dataset.view;
        switchView(view);
    });
});

function switchView(view) {
    currentView = view;
    document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    document.querySelector(`[data-view="${view}"]`).classList.add('active');
    document.getElementById(`view-${view}`).classList.add('active');

    // Load data for view
    if (view === 'home') loadHome();
    if (view === 'chart') loadChart(currentSymbol, currentTimeframe);
    if (view === 'watchlist') loadWatchlist();
    if (view === 'agents') loadAgents();
    if (view === 'chat') loadChat();
}

// ══════════════════════════════════════
// API HELPERS
// ══════════════════════════════════════
async function api(url) {
    const res = await fetch(url);
    return res.json();
}

async function apiPost(url, body) {
    const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    });
    return res.json();
}

async function apiDelete(url) {
    const res = await fetch(url, { method: 'DELETE' });
    return res.json();
}

// ══════════════════════════════════════
// HOME VIEW
// ══════════════════════════════════════
async function loadHome() {
    loadMarketCards();
    loadMovers();
    loadHomeAgentLog();
}

async function loadMarketCards() {
    const data = await api('/api/market');
    const container = document.getElementById('market-cards');
    container.innerHTML = '';

    const indices = [
        { key: 'NIFTY_50', label: 'NIFTY 50' },
        { key: 'BANK_NIFTY', label: 'BANK NIFTY' },
        { key: 'SP500', label: 'S&P 500' },
        { key: 'SENSEX', label: 'SENSEX' },
    ];

    for (const idx of indices) {
        const d = data[idx.key] || { value: 0, change_pct: 0 };
        const isPositive = d.change_pct >= 0;
        container.innerHTML += `
            <div class="card">
                <div class="card-label">${idx.label}</div>
                <div class="card-value">${d.value.toLocaleString()}</div>
                <div class="card-change ${isPositive ? 'positive' : 'negative'}">
                    ${isPositive ? '+' : ''}${d.change_pct.toFixed(2)}%
                </div>
            </div>
        `;
    }
}

async function loadMovers() {
    const data = await api('/api/market/movers?universe=Nifty 50');

    renderMoverTable('gainers-table', data.gainers || []);
    renderMoverTable('losers-table', data.losers || []);
}

function renderMoverTable(tableId, rows) {
    const tbody = document.querySelector(`#${tableId} tbody`);
    if (!rows.length) {
        tbody.innerHTML = '<tr><td colspan="3" class="muted">No data</td></tr>';
        return;
    }
    tbody.innerHTML = rows.map(r => `
        <tr onclick="openChart('${r.symbol}')">
            <td><strong>${r.name}</strong></td>
            <td>${r.price}</td>
            <td class="${r.change_pct >= 0 ? 'positive' : 'negative'}">
                ${r.change_pct >= 0 ? '+' : ''}${r.change_pct.toFixed(2)}%
            </td>
        </tr>
    `).join('');
}

async function loadHomeAgentLog() {
    const data = await api('/api/agents/status');
    renderAgentLog('home-agent-log', data.log || []);
}

// ══════════════════════════════════════
// SCANNER VIEW
// ══════════════════════════════════════
document.getElementById('scan-btn').addEventListener('click', runScan);

async function runScan() {
    const universe = document.getElementById('scan-universe').value;
    const interval = document.getElementById('scan-interval').value;
    const statusEl = document.getElementById('scan-status');
    const btn = document.getElementById('scan-btn');

    btn.disabled = true;
    statusEl.textContent = 'Scanning... this may take a minute';

    const data = await apiPost('/api/agents/scan-now', { universe, interval });
    const signals = data.signals || [];

    btn.disabled = false;
    statusEl.textContent = `Found ${signals.length} signals`;

    const tbody = document.getElementById('scan-results-body');
    if (!signals.length) {
        tbody.innerHTML = '<tr><td colspan="6" class="muted">No signals found</td></tr>';
        return;
    }

    tbody.innerHTML = signals.map(s => {
        const strength = s.enabled > 0 ? (s.score / s.enabled * 100) : 0;
        const strengthLabel = strength >= 80 ? 'STRONG' : strength >= 60 ? 'MODERATE' : 'WEAK';
        return `
            <tr onclick="openChart('${s.symbol}')">
                <td><strong>${s.name}</strong></td>
                <td>${s.price}</td>
                <td class="${s.change_pct >= 0 ? 'positive' : 'negative'}">
                    ${s.change_pct >= 0 ? '+' : ''}${s.change_pct.toFixed(2)}%
                </td>
                <td><span class="signal-badge ${s.signal.toLowerCase()}">${s.signal}</span></td>
                <td>${s.score}/${s.enabled}</td>
                <td>${strengthLabel}</td>
            </tr>
        `;
    }).join('');
}

// ══════════════════════════════════════
// CHART VIEW
// ══════════════════════════════════════
document.getElementById('chart-load-btn').addEventListener('click', () => {
    const sym = document.getElementById('chart-symbol-input').value.trim();
    if (sym) openChart(sym);
});

document.getElementById('chart-symbol-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
        const sym = e.target.value.trim();
        if (sym) openChart(sym);
    }
});

document.querySelectorAll('.tf-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('.tf-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        currentTimeframe = btn.dataset.tf;
        loadChart(currentSymbol, currentTimeframe);
    });
});

function openChart(symbol) {
    currentSymbol = symbol;
    document.getElementById('chart-symbol-input').value = symbol;
    switchView('chart');
}

async function loadChart(symbol, interval) {
    if (!symbol) return;

    // Determine period based on interval
    const periodMap = { '5m': '5d', '15m': '10d', '1h': '1mo', '1d': '6mo' };
    const period = periodMap[interval] || '3mo';

    // Init chart if not exists
    if (!chart) initChart('chart-container');

    // Fetch indicator data (includes OHLCV + Hull MA + signals)
    const data = await api(`/api/stock/${symbol}/indicator?interval=${interval}&period=${period}`);

    if (data.error) {
        document.getElementById('chart-stock-info').innerHTML =
            `<p class="muted">Error: ${data.error}</p>`;
        return;
    }

    updateChart(data.ohlcv || [], data.hull_ma || [], data.signal_points || []);

    // Load stock info + news
    loadStockInfo(symbol);
    loadStockNews(symbol);
    renderFilterStatus(data.filter_status, data.enabled_count);
}

async function loadStockInfo(symbol) {
    const data = await api(`/api/stock/${symbol}/price`);
    const nameEl = document.getElementById('chart-stock-name');
    const infoEl = document.getElementById('chart-stock-info');

    nameEl.textContent = data.name || symbol;

    const changeCls = data.change_pct >= 0 ? 'positive' : 'negative';
    infoEl.innerHTML = `
        <div class="info-row"><span class="info-label">Price</span><span class="${changeCls}">${data.price}</span></div>
        <div class="info-row"><span class="info-label">Change</span><span class="${changeCls}">${data.change_pct >= 0 ? '+' : ''}${data.change_pct}%</span></div>
        <div class="info-row"><span class="info-label">Volume</span><span>${(data.volume || 0).toLocaleString()}</span></div>
        <div class="info-row"><span class="info-label">Day High</span><span>${data.day_high}</span></div>
        <div class="info-row"><span class="info-label">Day Low</span><span>${data.day_low}</span></div>
        <div class="info-row"><span class="info-label">Sector</span><span>${data.sector || 'N/A'}</span></div>
        <div class="info-row"><span class="info-label">52W High</span><span>${data.fifty_two_week_high}</span></div>
        <div class="info-row"><span class="info-label">52W Low</span><span>${data.fifty_two_week_low}</span></div>
    `;
}

async function loadStockNews(symbol) {
    const data = await api(`/api/news/${symbol}`);
    const el = document.getElementById('chart-news');
    const news = data.news || [];

    if (!news.length) {
        el.innerHTML = '<p class="muted">No recent news</p>';
        return;
    }

    el.innerHTML = news.map(n => `
        <div class="news-item">
            <div class="news-title" onclick="window.open('${n.link}', '_blank')">${n.title}</div>
            <div class="news-meta">${n.publisher} ${n.published ? '| ' + n.published : ''}</div>
        </div>
    `).join('');
}

function renderFilterStatus(status, enabledCount) {
    const el = document.getElementById('filter-dashboard');
    if (!status) {
        el.innerHTML = '<p class="muted">No filter data</p>';
        return;
    }

    const buyScore = status.buy_score || 0;
    const sellScore = status.sell_score || 0;
    const isGood = enabledCount > 0 && (buyScore / enabledCount >= 0.6 || sellScore / enabledCount >= 0.6);

    el.innerHTML = `
        <div class="filter-row"><span>Enabled Filters</span><span>${enabledCount}</span></div>
        <div class="filter-row"><span>Buy Score</span><span class="${buyScore >= 3 ? 'filter-pass' : 'filter-fail'}">${buyScore}/${enabledCount}</span></div>
        <div class="filter-row"><span>Sell Score</span><span class="${sellScore >= 3 ? 'filter-pass' : 'filter-fail'}">${sellScore}/${enabledCount}</span></div>
        <div class="filter-score ${isGood ? 'good' : 'bad'}">
            Score: ${Math.max(buyScore, sellScore)}/${enabledCount}
        </div>
    `;
}

// ══════════════════════════════════════
// WATCHLIST VIEW
// ══════════════════════════════════════
document.getElementById('watchlist-add-btn').addEventListener('click', addToWatchlist);
document.getElementById('watchlist-add-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') addToWatchlist();
});

async function addToWatchlist() {
    const input = document.getElementById('watchlist-add-input');
    const symbol = input.value.trim().toUpperCase();
    if (!symbol) return;

    await apiPost('/api/watchlist', { symbol });
    input.value = '';
    loadWatchlist();
}

async function removeFromWatchlist(symbol) {
    await apiDelete(`/api/watchlist/${symbol}`);
    loadWatchlist();
}

async function loadWatchlist() {
    const data = await api('/api/watchlist');
    const watchlist = data.watchlist || [];
    const tbody = document.getElementById('watchlist-body');

    if (!watchlist.length) {
        tbody.innerHTML = '<tr><td colspan="5" class="muted">Watchlist is empty. Add stocks above.</td></tr>';
        return;
    }

    tbody.innerHTML = watchlist.map(sym => `
        <tr>
            <td onclick="openChart('${sym}')" style="cursor:pointer"><strong>${sym.replace('.NS','')}</strong></td>
            <td class="price-cell" id="wl-price-${sym.replace(/[^a-zA-Z0-9]/g, '')}">...</td>
            <td class="change-cell" id="wl-change-${sym.replace(/[^a-zA-Z0-9]/g, '')}">...</td>
            <td id="wl-signal-${sym.replace(/[^a-zA-Z0-9]/g, '')}">—</td>
            <td><button class="btn btn-danger" onclick="removeFromWatchlist('${sym}')">Remove</button></td>
        </tr>
    `).join('');

    // Fetch prices in background
    for (const sym of watchlist) {
        fetchWatchlistPrice(sym);
    }
}

async function fetchWatchlistPrice(symbol) {
    const safe = symbol.replace(/[^a-zA-Z0-9]/g, '');
    try {
        const data = await api(`/api/stock/${symbol}/price`);
        const priceEl = document.getElementById(`wl-price-${safe}`);
        const changeEl = document.getElementById(`wl-change-${safe}`);
        if (priceEl) priceEl.textContent = data.price || '—';
        if (changeEl) {
            const cls = data.change_pct >= 0 ? 'positive' : 'negative';
            changeEl.className = `change-cell ${cls}`;
            changeEl.textContent = `${data.change_pct >= 0 ? '+' : ''}${(data.change_pct || 0).toFixed(2)}%`;
        }
    } catch (e) {}
}

// ══════════════════════════════════════
// AGENTS VIEW
// ══════════════════════════════════════
document.getElementById('agents-scan-btn').addEventListener('click', async () => {
    const btn = document.getElementById('agents-scan-btn');
    btn.disabled = true;
    btn.textContent = 'Scanning...';
    await apiPost('/api/agents/scan-now', { universe: 'Nifty 50', interval: '1d' });
    btn.disabled = false;
    btn.textContent = 'Trigger Scanner Now';
    loadAgents();
});

document.getElementById('agents-news-btn').addEventListener('click', async () => {
    await api('/api/news');
    loadAgents();
});

async function loadAgents() {
    const data = await api('/api/agents/status');

    // Status cards
    const cardsEl = document.getElementById('agent-status-cards');
    const agents = [
        { key: 'scanner', name: 'Scanner Agent', icon: '🔍' },
        { key: 'analyst', name: 'Analyst Agent', icon: '📊' },
        { key: 'news', name: 'News Agent', icon: '📰' },
        { key: 'signal', name: 'Signal Agent', icon: '🎯' },
    ];

    cardsEl.innerHTML = agents.map(a => {
        const s = data.statuses[a.key] || {};
        return `
            <div class="agent-card">
                <div class="agent-name">${a.name}</div>
                <div class="agent-status ${s.status || 'idle'}">${(s.status || 'idle').toUpperCase()}</div>
                <div style="font-size:11px;color:var(--text-muted);margin-top:4px">
                    Last run: ${s.last_run || 'Never'}
                </div>
            </div>
        `;
    }).join('');

    // Log
    renderAgentLog('agent-log', data.log || []);
}

function renderAgentLog(containerId, entries) {
    const el = document.getElementById(containerId);
    if (!entries.length) {
        el.innerHTML = '<p class="muted">No agent activity yet</p>';
        return;
    }

    el.innerHTML = entries.reverse().map(e => `
        <div class="log-entry ${e.status || 'info'}">
            <span class="log-time">${e.time}</span>
            <span class="log-agent">${e.agent}</span>
            <span class="log-action">${e.action}</span>
        </div>
    `).join('');
}

// ══════════════════════════════════════
// SEARCH
// ══════════════════════════════════════
const searchInput = document.getElementById('stock-search');
const searchResults = document.getElementById('search-results');
let searchTimeout = null;

searchInput.addEventListener('input', () => {
    clearTimeout(searchTimeout);
    const q = searchInput.value.trim();
    if (q.length < 2) {
        searchResults.classList.remove('show');
        return;
    }
    searchTimeout = setTimeout(async () => {
        const data = await api(`/api/search?q=${encodeURIComponent(q)}`);
        const results = data.results || [];
        if (!results.length) {
            searchResults.classList.remove('show');
            return;
        }
        searchResults.innerHTML = results.map(r => `
            <div class="search-item" onclick="openChart('${r.symbol}')">${r.name} <span style="color:var(--text-muted)">(${r.symbol})</span></div>
        `).join('');
        searchResults.classList.add('show');
    }, 300);
});

searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
        const sym = searchInput.value.trim().toUpperCase();
        if (sym) openChart(sym);
        searchResults.classList.remove('show');
    }
});

document.addEventListener('click', (e) => {
    if (!searchResults.contains(e.target) && e.target !== searchInput) {
        searchResults.classList.remove('show');
    }
});

// ══════════════════════════════════════
// WEBSOCKET
// ══════════════════════════════════════
function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

    ws.onopen = () => console.log('WebSocket connected');

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === 'agent_log') {
            agentLogEntries.push(msg.data);
            if (currentView === 'agents') {
                renderAgentLog('agent-log', agentLogEntries.slice(-50));
            }
            if (currentView === 'home') {
                renderAgentLog('home-agent-log', agentLogEntries.slice(-10));
            }
        }
    };

    ws.onclose = () => {
        console.log('WebSocket disconnected, reconnecting...');
        setTimeout(connectWebSocket, 3000);
    };

    ws.onerror = () => ws.close();
}

// ══════════════════════════════════════
// CHAT VIEW
// ══════════════════════════════════════
let chatLoaded = false;
let chatSending = false;

function loadChat() {
    if (chatLoaded) return;
    chatLoaded = true;

    const input = document.getElementById('chat-input');
    const btn = document.getElementById('chat-send-btn');

    btn.addEventListener('click', sendChatMessage);
    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendChatMessage();
        }
    });

    // Load history
    loadChatHistory();
}

async function loadChatHistory() {
    try {
        const data = await api('/api/chat/history');
        const history = data.history || [];
        if (history.length > 0) {
            const container = document.getElementById('chat-messages');
            // Clear welcome screen if there's history
            container.innerHTML = '';
            for (const msg of history) {
                appendChatMessage(msg.role, msg.content);
            }
            scrollChatToBottom();
        }
    } catch (e) {}
}

function sendSuggestion(text) {
    const input = document.getElementById('chat-input');
    input.value = text;
    sendChatMessage();
}

async function sendChatMessage() {
    if (chatSending) return;

    const input = document.getElementById('chat-input');
    const message = input.value.trim();
    if (!message) return;

    input.value = '';
    chatSending = true;

    const container = document.getElementById('chat-messages');

    // Remove welcome screen on first message
    const welcome = container.querySelector('.chat-welcome');
    if (welcome) welcome.remove();

    // Show user message
    appendChatMessage('user', message);

    // Show typing indicator
    const typingEl = document.createElement('div');
    typingEl.className = 'chat-typing';
    typingEl.textContent = 'Thinking';
    container.appendChild(typingEl);
    scrollChatToBottom();

    try {
        const data = await apiPost('/api/chat', { message });
        typingEl.remove();

        if (data.error) {
            appendChatMessage('error', data.error);
        } else {
            appendChatMessage('assistant', data.response, data.tools_used);
        }
    } catch (e) {
        typingEl.remove();
        appendChatMessage('error', 'Failed to connect to server.');
    }

    chatSending = false;
    scrollChatToBottom();
}

function appendChatMessage(role, content, toolsUsed) {
    const container = document.getElementById('chat-messages');
    const msgEl = document.createElement('div');
    msgEl.className = `chat-msg ${role}`;

    // Simple markdown-like rendering for assistant messages
    if (role === 'assistant') {
        let html = content
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/\n/g, '<br>');
        msgEl.innerHTML = html;

        // Show tools used
        if (toolsUsed && toolsUsed.length > 0) {
            const toolsEl = document.createElement('div');
            toolsEl.className = 'chat-tools-used';
            toolsEl.textContent = 'Tools used: ' + toolsUsed.map(t => t.tool).join(', ');
            msgEl.appendChild(toolsEl);
        }
    } else {
        msgEl.textContent = content;
    }

    container.appendChild(msgEl);
    scrollChatToBottom();
}

function scrollChatToBottom() {
    const container = document.getElementById('chat-messages');
    container.scrollTop = container.scrollHeight;
}

// ══════════════════════════════════════
// INIT
// ══════════════════════════════════════
window.addEventListener('load', () => {
    loadHome();
    connectWebSocket();
});
