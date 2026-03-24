/**
 * Crawler Page JavaScript
 * Handles crawler creation, stats display, and recent crawlers list
 */

const API_BASE = 'http://localhost:3600';

// ---- DOM References ----

const crawlerForm = document.getElementById('crawlerForm');
const submitBtn = document.getElementById('submitBtn');
const successMsg = document.getElementById('successMessage');
const errorMsg = document.getElementById('errorMessage');
const loadingSpinner = document.getElementById('loadingSpinner');
const recentCrawlers = document.getElementById('recentCrawlers');
const clearDataBtn = document.getElementById('clearDataBtn');
const refreshStatsBtn = document.getElementById('refreshStatsBtn');

// ---- Init ----

document.addEventListener('DOMContentLoaded', () => {
    loadStats();
    loadRecentCrawlers();
    setInterval(() => {
        loadStats();
        loadRecentCrawlers();
    }, 5000);
});

// ---- Form Submit ----

crawlerForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    hideMessages();
    showLoading(true);
    submitBtn.disabled = true;

    const payload = {
        origin: document.getElementById('origin').value.trim(),
        max_depth: parseInt(document.getElementById('maxDepth').value),
        hit_rate: parseFloat(document.getElementById('hitRate').value),
        max_queue_capacity: parseInt(document.getElementById('queueCapacity').value),
        max_urls_to_visit: parseInt(document.getElementById('maxUrlsToVisit').value),
    };

    try {
        const resp = await fetch(`${API_BASE}/crawler/create`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });

        const data = await resp.json();

        if (resp.ok) {
            showSuccess(`✅ Crawler created! ID: ${data.crawler_id}`);
            loadRecentCrawlers();
            loadStats();
        } else {
            showError(data.error || 'Failed to create crawler');
        }
    } catch (err) {
        showError('Cannot connect to API. Is the server running on port 3600?');
    }

    showLoading(false);
    submitBtn.disabled = false;
});

// ---- Stats ----

async function loadStats() {
    try {
        const resp = await fetch(`${API_BASE}/crawler/stats`);
        const data = await resp.json();

        document.getElementById('statVisitedUrls').textContent = (data.total_visited_urls || 0).toLocaleString();
        document.getElementById('statWordsInDb').textContent = (data.total_words_in_database || 0).toLocaleString();
        document.getElementById('statActiveCrawlers').textContent = data.total_active_crawlers || 0;
        document.getElementById('statTotalCrawlers').textContent = data.total_crawlers_created || 0;
    } catch (err) {
        // Silently handle — stats bar just shows "—"
    }
}

// ---- Recent Crawlers ----

async function loadRecentCrawlers() {
    try {
        const resp = await fetch(`${API_BASE}/crawler/list`);
        const data = await resp.json();

        if (!data.crawlers || data.crawlers.length === 0) {
            recentCrawlers.innerHTML = '<p style="color: var(--text-muted); text-align: center; padding: 1rem;">No crawlers created yet. Start one above!</p>';
            return;
        }

        recentCrawlers.innerHTML = data.crawlers.map(c => {
            const badgeClass = getBadgeClass(c.status);
            const created = c.created_at ? new Date(c.created_at * 1000).toLocaleString() : 'N/A';

            return `
                <div class="crawler-card" style="margin-bottom: 0.75rem;">
                    <div class="crawler-header">
                        <span class="crawler-id">${escapeHtml(c.crawler_id)}</span>
                        <span class="badge ${badgeClass}">${escapeHtml(c.status)}</span>
                    </div>
                    <div class="crawler-meta">
                        <div class="meta-item">
                            <span class="meta-label">Origin</span>
                            <span class="meta-value" style="word-break: break-all; font-size: 0.8rem;">${escapeHtml(c.origin)}</span>
                        </div>
                        <div class="meta-item">
                            <span class="meta-label">URLs Visited</span>
                            <span class="meta-value">${c.visited_count || 0}</span>
                        </div>
                        <div class="meta-item">
                            <span class="meta-label">Created</span>
                            <span class="meta-value" style="font-size: 0.8rem;">${created}</span>
                        </div>
                    </div>
                    <a href="status.html" class="btn btn-secondary btn-sm">View Details →</a>
                </div>
            `;
        }).join('');

    } catch (err) {
        recentCrawlers.innerHTML = '<p style="color: var(--text-muted); text-align: center; padding: 1rem;">Could not load crawlers. Is the API running?</p>';
    }
}

// ---- Clear Data ----

clearDataBtn.addEventListener('click', async () => {
    if (!confirm('⚠️ This will delete ALL crawler data, storage files, and visited URLs. Are you sure?')) return;

    try {
        const resp = await fetch(`${API_BASE}/crawler/clear`, { method: 'POST' });
        const data = await resp.json();

        if (resp.ok) {
            showSuccess(`🗑️ Cleared: ${data.files_deleted} files deleted`);
            loadStats();
            loadRecentCrawlers();
        } else {
            showError(data.error || 'Failed to clear data');
        }
    } catch (err) {
        showError('Cannot connect to API');
    }
});

refreshStatsBtn.addEventListener('click', () => {
    loadStats();
    loadRecentCrawlers();
});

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

function showLoading(show) { loadingSpinner.classList.toggle('hidden', !show); }
function showSuccess(msg) { successMsg.textContent = msg; successMsg.classList.remove('hidden'); }
function showError(msg) { errorMsg.textContent = '⚠️ ' + msg; errorMsg.classList.remove('hidden'); }
function hideMessages() { successMsg.classList.add('hidden'); errorMsg.classList.add('hidden'); }

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text || '';
    return div.innerHTML;
}
