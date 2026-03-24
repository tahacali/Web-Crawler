/**
 * Status Page JavaScript
 * Handles real-time crawler monitoring with auto-refresh,
 * pause/resume/stop controls, and log display
 */

const API_BASE = 'http://localhost:3600';
let refreshInterval = null;
let expandedCrawlers = new Set(); // Track which crawler logs are expanded

// ---- DOM References ----

const crawlerList = document.getElementById('crawlerList');
const refreshBtn = document.getElementById('refreshBtn');

// ---- Init ----

document.addEventListener('DOMContentLoaded', () => {
    loadStats();
    loadAllCrawlers();
    startAutoRefresh();
});

refreshBtn.addEventListener('click', () => {
    loadStats();
    loadAllCrawlers();
});

// ---- Auto Refresh ----

function startAutoRefresh() {
    if (refreshInterval) clearInterval(refreshInterval);
    refreshInterval = setInterval(() => {
        loadStats();
        loadAllCrawlers();
    }, 3000);
}

// ---- Stats ----

async function loadStats() {
    try {
        const resp = await fetch(`${API_BASE}/crawler/stats`);
        const data = await resp.json();
        document.getElementById('statVisitedUrls').textContent = (data.total_visited_urls || 0).toLocaleString();
        document.getElementById('statWordsInDb').textContent = (data.total_words_in_database || 0).toLocaleString();
        document.getElementById('statActiveCrawlers').textContent = data.total_active_crawlers || 0;
        document.getElementById('statTotalCrawlers').textContent = data.total_crawlers_created || 0;
    } catch (err) { /* silent */ }
}

// ---- Load All Crawlers ----

async function loadAllCrawlers() {
    try {
        const resp = await fetch(`${API_BASE}/crawler/list`);
        const listData = await resp.json();

        if (!listData.crawlers || listData.crawlers.length === 0) {
            crawlerList.innerHTML = `
                <div style="text-align: center; padding: 3rem; color: var(--text-muted);">
                    <p style="font-size: 2rem; margin-bottom: 0.5rem;">🕷️</p>
                    <p>No crawlers found. <a href="crawler.html" style="color: var(--accent-light);">Create one</a> to get started.</p>
                </div>`;
            return;
        }

        // Fetch detailed status for each crawler
        const detailedPromises = listData.crawlers.map(c =>
            fetch(`${API_BASE}/crawler/status/${c.crawler_id}`)
                .then(r => r.json())
                .catch(() => c)
        );

        const detailedCrawlers = await Promise.all(detailedPromises);
        renderCrawlers(detailedCrawlers);

    } catch (err) {
        crawlerList.innerHTML = `
            <div class="toast toast-error">
                ⚠️ Cannot connect to API. Is the server running on port 3600?
            </div>`;
    }
}

// ---- Render Crawlers ----

function renderCrawlers(crawlers) {
    crawlerList.innerHTML = crawlers.map(c => {
        const cid = c.crawler_id || 'unknown';
        const status = c.status || 'Unknown';
        const badgeClass = getBadgeClass(status);
        const isExpanded = expandedCrawlers.has(cid);

        const created = c.created_at ? new Date(c.created_at * 1000).toLocaleString() : 'N/A';
        const updated = c.updated_at ? new Date(c.updated_at * 1000).toLocaleString() : 'N/A';
        const completed = c.completed_at ? new Date(c.completed_at * 1000).toLocaleString() : '—';

        // Queue info
        const queueItems = c.queue || [];
        const queueDepth = queueItems.length;

        // Back-pressure indicator
        const maxCap = c.max_queue_capacity || 10000;
        const queuePercent = maxCap > 0 ? Math.round((queueDepth / maxCap) * 100) : 0;
        let bpLabel = '🟢 Normal';
        let bpColor = 'var(--success)';
        if (queuePercent > 80) { bpLabel = '🔴 High'; bpColor = 'var(--danger)'; }
        else if (queuePercent > 50) { bpLabel = '🟡 Medium'; bpColor = 'var(--warning)'; }

        // Logs
        const logs = c.logs || [];
        const logsHtml = logs.length > 0
            ? logs.map(l => escapeHtml(l)).join('\n')
            : 'No logs available';

        // Actions
        let actionsHtml = '';
        if (status === 'Active') {
            actionsHtml = `
                <button class="btn btn-warning btn-sm" onclick="pauseCrawler('${cid}')">⏸️ Pause</button>
                <button class="btn btn-danger btn-sm" onclick="stopCrawler('${cid}')">⏹️ Stop</button>
            `;
        } else if (status === 'Paused') {
            actionsHtml = `
                <button class="btn btn-success btn-sm" onclick="resumeCrawler('${cid}')">▶️ Resume</button>
                <button class="btn btn-danger btn-sm" onclick="stopCrawler('${cid}')">⏹️ Stop</button>
            `;
        } else {
            actionsHtml = `
                <button class="btn btn-secondary btn-sm" onclick="resumeFromFiles('${cid}')">🔄 Resume from Files</button>
            `;
        }

        return `
            <div class="crawler-card">
                <div class="crawler-header">
                    <span class="crawler-id">${escapeHtml(cid)}</span>
                    <span class="badge ${badgeClass}">${escapeHtml(status)}</span>
                </div>

                <div class="crawler-meta">
                    <div class="meta-item">
                        <span class="meta-label">Origin</span>
                        <span class="meta-value" style="word-break: break-all; font-size: 0.8rem;">${escapeHtml(c.origin || 'N/A')}</span>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">URLs Visited</span>
                        <span class="meta-value">${c.visited_count || 0}</span>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Max Depth</span>
                        <span class="meta-value">${c.max_depth || 'N/A'}</span>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Hit Rate</span>
                        <span class="meta-value">${c.hit_rate || 'N/A'}/s</span>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Queue Depth</span>
                        <span class="meta-value">${queueDepth}</span>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Back-pressure</span>
                        <span class="meta-value" style="color: ${bpColor}">${bpLabel} (${queuePercent}%)</span>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Created</span>
                        <span class="meta-value" style="font-size: 0.8rem;">${created}</span>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Updated</span>
                        <span class="meta-value" style="font-size: 0.8rem;">${updated}</span>
                    </div>
                </div>

                <div class="crawler-actions">
                    ${actionsHtml}
                    <button class="btn btn-secondary btn-sm" onclick="toggleLogs('${cid}')">
                        ${isExpanded ? '📋 Hide Logs' : '📋 Show Logs'}
                    </button>
                </div>

                <div id="logs-${cid}" class="${isExpanded ? '' : 'hidden'}" style="margin-top: 1rem;">
                    <div class="logs-panel">${logsHtml}</div>
                </div>
            </div>
        `;
    }).join('');
}

// ---- Actions ----

async function pauseCrawler(id) {
    try {
        await fetch(`${API_BASE}/crawler/pause/${id}`, { method: 'POST' });
        loadAllCrawlers();
    } catch (err) { alert('Failed to pause crawler'); }
}

async function resumeCrawler(id) {
    try {
        await fetch(`${API_BASE}/crawler/resume/${id}`, { method: 'POST' });
        loadAllCrawlers();
    } catch (err) { alert('Failed to resume crawler'); }
}

async function stopCrawler(id) {
    if (!confirm('Stop this crawler?')) return;
    try {
        await fetch(`${API_BASE}/crawler/stop/${id}`, { method: 'POST' });
        loadAllCrawlers();
    } catch (err) { alert('Failed to stop crawler'); }
}

async function resumeFromFiles(id) {
    try {
        const resp = await fetch(`${API_BASE}/crawler/resume-from-files/${id}`, { method: 'POST' });
        const data = await resp.json();
        if (data.error) {
            alert(data.error);
        } else {
            loadAllCrawlers();
        }
    } catch (err) { alert('Failed to resume from files'); }
}

function toggleLogs(id) {
    if (expandedCrawlers.has(id)) {
        expandedCrawlers.delete(id);
    } else {
        expandedCrawlers.add(id);
    }
    loadAllCrawlers();
}

// ---- Helpers ----

function getBadgeClass(status) {
    const map = {
        'Active': 'badge-active',
        'Paused': 'badge-paused',
        'Finished': 'badge-finished',
        'Stopped': 'badge-stopped',
        'Interrupted': 'badge-interrupted',
    };
    return map[status] || 'badge-stopped';
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text || '';
    return div.innerHTML;
}
