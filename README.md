<<<<<<< HEAD
# 🕷️ Web Crawler

A web crawling platform built with Python Flask that indexes web content and provides a search API with relevance ranking. Designed for scalability on a single machine, using only Python's native libraries for the core crawling and parsing logic.

## 🌟 Features

- **Breadth-first web crawler** with configurable depth, rate limiting, and back-pressure
- **Real-time search** over indexed content with relevance scoring
- **Responsive web interface** for crawler management, monitoring, and search
- **File-based storage** — no database required
- **Pause / Resume / Stop** controls for active crawlers
- **Resume after interruption** from saved queue and state files
- **Thread-safe design** with bounded queues and file locks
- **SSL fallback** handling for HTTPS sites with certificate issues

## 🚀 Quick Start

### Prerequisites

- Python 3.7+
- Web browser

### Installation & Setup

1. **Install dependencies:**
   ```bash
   pip install flask
   ```

2. **Start the API server:**
   ```bash
   python app.py
   ```
   The server starts on `http://localhost:3600`

3. **Open the web interface:**
   - **Search:** `demo/search.html`
   - **Create Crawler:** `demo/crawler.html`
   - **Status Monitor:** `demo/status.html`

## 📖 How It Works

### Crawling (Index)

When you create a crawler with an `origin` URL and `max_depth` (k):

1. The crawler starts a BFS traversal from the origin URL.
2. For each page, it fetches the HTML using Python's native `urllib`.
3. The HTML is parsed with Python's `html.parser` to extract visible text and links.
4. Words (2+ alphabetic characters) are counted and stored in alphabet-partitioned files.
5. Discovered links are added to a bounded queue for the next depth level.
6. The process continues until `max_depth` is reached, the URL limit is hit, or the queue is exhausted.

**Back-pressure mechanisms:**
- **Bounded queue** (`queue.Queue(maxsize=N)`) — when full, URL discovery pauses automatically.
- **Rate limiter** — configurable requests/second to control crawl speed.
- **URL cap** — hard limit on total pages to visit per crawl.

### Searching

The search API reads from the word index and scores results using:

```
score = (frequency × 10) + 1000 (exact match bonus) − (depth × 5)
```

Search works **while indexing is active** — it reads directly from the same storage files the indexer writes to, so newly discovered content appears in search results immediately.

### Storage Format

Word index files live in `data/storage/{letter}.data` with the format:
```
word relevant_url origin_url depth frequency
```

Example from `data/storage/p.data`:
```
page https://en.wikipedia.org/ https://www.wikipedia.org/ 1 8
page https://fr.wikipedia.org/ https://www.wikipedia.org/ 1 5
python https://en.wikipedia.org/ https://www.wikipedia.org/ 1 3
```

## 🔧 API Reference

### Crawler Management

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/crawler/create` | Start a new crawl |
| `GET` | `/crawler/status/<id>` | Get status, logs, queue |
| `GET` | `/crawler/list` | List all crawlers |
| `POST` | `/crawler/pause/<id>` | Pause active crawler |
| `POST` | `/crawler/resume/<id>` | Resume paused crawler |
| `POST` | `/crawler/stop/<id>` | Stop crawler |
| `POST` | `/crawler/resume-from-files/<id>` | Resume from disk |
| `POST` | `/crawler/clear` | Delete all data |
| `GET` | `/crawler/stats` | Get statistics |

### Search

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/search?query=<word>&sortBy=relevance` | Search content |
| `GET` | `/search/random` | Random word |

### Example: Create a crawler

```bash
curl -X POST http://localhost:3600/crawler/create \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "https://www.wikipedia.org/",
    "max_depth": 2,
    "max_urls_to_visit": 50
  }'
```

### Example: Search for a word

```bash
curl "http://localhost:3600/search?query=page&sortBy=relevance"
```

## 📁 Project Structure

```
├── app.py                      # Flask API server (port 3600)
├── services/
│   ├── crawler_service.py      # Crawler lifecycle management
│   └── search_service.py       # Search & scoring logic
├── utils/
│   ├── crawler_job.py          # Threaded crawler with BFS
│   └── html_parser.py          # Native Python HTML parser
├── demo/                       # Web UI
│   ├── search.html
│   ├── crawler.html
│   ├── status.html
│   ├── css/style.css
│   └── js/
│       ├── search.js
│       ├── crawler.js
│       └── status.js
├── data/                       # Storage (auto-created)
│   ├── visited_urls.data
│   ├── crawlers/
│   └── storage/
├── product_prd.md              # Product requirements
├── recommendation.md           # Production recommendations
├── requirements.txt
└── README.md
```

## ⚙️ Configuration

| Parameter | Default | Range | Description |
|-----------|---------|-------|-------------|
| Max Depth | 3 | 1–1000 | Hops from origin |
| Hit Rate | 100 req/s | 0.1–1000 | Requests per second |
| Queue Capacity | 10000 | 100–100000 | Back-pressure threshold |
| Max URLs | 1000 | 0–10000 | Total pages to crawl |

## 🏗️ Architecture

### Design Decisions

1. **Native Python libraries only** — `urllib`, `html.parser`, `threading`, `queue` — as specified in the requirements.
2. **File-based storage** — alphabet-partitioned files for the word index, space-separated format for fast line-by-line reading.
3. **Thread-per-crawler** with bounded queue — provides natural back-pressure without complex async machinery.
4. **Append-only optimize writes** — indexer appends to files (with deduplication check) and only periodically re-sorts them to prevent massive I/O bottlenecks.
5. **Search while indexing** — the search service reads fresh file data on every query; no stale cache.
6. **Resume support** — queue, logs, and status are saved to disk after every operation.

### How Search During Indexing Works

The system allows search while indexing through a simple but effective pattern:
- The indexer appends entries to storage files using a thread lock (`new_entries.append`), reducing write contention.
- The searcher reads those same files on each query (no in-memory cache).
- This means every search reflects the latest indexed content with minimal delay.
- For a production system, this would be replaced with a proper inverted index or search engine.
=======
# Web-Crawler
>>>>>>> d4759abef1560cd82a6a692d4c0cbe1fbe372489
