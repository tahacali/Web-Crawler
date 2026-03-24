/**
 * Search Page JavaScript
 * Handles search queries, result display, pagination, and "I'm Feeling Lucky"
 */

const API_BASE = 'http://localhost:3600';
const PAGE_SIZE = 10;
let currentOffset = 0;
let currentQuery = '';

// ---- DOM References ----

const searchForm = document.getElementById('searchForm');
const searchInput = document.getElementById('searchInput');
const luckyBtn = document.getElementById('luckyBtn');
const resultsContainer = document.getElementById('resultsContainer');
const resultsInfo = document.getElementById('resultsInfo');
const resultsList = document.getElementById('resultsList');
const paginationEl = document.getElementById('pagination');
const loadingSpinner = document.getElementById('loadingSpinner');
const errorMessage = document.getElementById('errorMessage');

// ---- Event Listeners ----

searchForm.addEventListener('submit', (e) => {
    e.preventDefault();
    currentOffset = 0;
    currentQuery = searchInput.value.trim();
    if (currentQuery) performSearch();
});

luckyBtn.addEventListener('click', async () => {
    try {
        showLoading(true);
        hideError();
        const resp = await fetch(`${API_BASE}/search/random`);
        const data = await resp.json();
        if (data.word) {
            searchInput.value = data.word;
            currentQuery = data.word;
            currentOffset = 0;
            performSearch();
        } else {
            showError(data.error || 'No words found in database');
            showLoading(false);
        }
    } catch (err) {
        showError('Cannot connect to API. Is the server running?');
        showLoading(false);
    }
});

// ---- Search Logic ----

async function performSearch() {
    showLoading(true);
    hideError();
    resultsContainer.classList.add('hidden');

    try {
        const url = `${API_BASE}/search?query=${encodeURIComponent(currentQuery)}&pageLimit=${PAGE_SIZE}&pageOffset=${currentOffset}&sortBy=relevance`;
        const resp = await fetch(url);
        const data = await resp.json();

        if (data.error) {
            showError(data.error);
            showLoading(false);
            return;
        }

        renderResults(data);
        showLoading(false);
    } catch (err) {
        showError('Cannot connect to API server. Make sure it is running on port 3600.');
        showLoading(false);
    }
}

// ---- Rendering ----

function renderResults(data) {
    const total = data.total_results || 0;
    const results = data.results || [];

    resultsInfo.textContent = `Found ${total} result${total !== 1 ? 's' : ''} for "${data.query}" (searched ${data.files_searched || 0} index file${(data.files_searched || 0) !== 1 ? 's' : ''})`;

    resultsList.innerHTML = results.length === 0
        ? '<p style="color: var(--text-muted); text-align: center; padding: 2rem;">No results found. Try a different query or crawl more content.</p>'
        : results.map((r, i) => `
            <div class="result-item">
                <a href="${escapeHtml(r.relevant_url)}" target="_blank" class="result-url">${escapeHtml(r.relevant_url)}</a>
                <div class="result-meta">
                    <span>📊 Score: <strong>${r.relevance_score}</strong></span>
                    <span>🔤 Word: <strong>${escapeHtml(r.word)}</strong></span>
                    <span>📈 Freq: <strong>${r.frequency}</strong></span>
                    <span>🏗️ Depth: <strong>${r.depth}</strong></span>
                    <span>🌐 Origin: ${escapeHtml(r.origin_url)}</span>
                </div>
            </div>
        `).join('');

    renderPagination(total);
    resultsContainer.classList.remove('hidden');
}

function renderPagination(total) {
    if (total <= PAGE_SIZE) {
        paginationEl.innerHTML = '';
        return;
    }

    const totalPages = Math.ceil(total / PAGE_SIZE);
    const currentPage = Math.floor(currentOffset / PAGE_SIZE) + 1;
    let html = '';

    if (currentPage > 1) {
        html += `<button class="btn btn-secondary btn-sm" onclick="goToPage(${currentPage - 1})">← Prev</button>`;
    }

    html += `<span style="color: var(--text-muted); font-size: 0.85rem; padding: 0 0.5rem;">Page ${currentPage} of ${totalPages}</span>`;

    if (currentPage < totalPages) {
        html += `<button class="btn btn-secondary btn-sm" onclick="goToPage(${currentPage + 1})">Next →</button>`;
    }

    paginationEl.innerHTML = html;
}

function goToPage(page) {
    currentOffset = (page - 1) * PAGE_SIZE;
    performSearch();
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ---- Helpers ----

function showLoading(show) {
    loadingSpinner.classList.toggle('hidden', !show);
}

function showError(msg) {
    errorMessage.textContent = '⚠️ ' + msg;
    errorMessage.classList.remove('hidden');
}

function hideError() {
    errorMessage.classList.add('hidden');
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
