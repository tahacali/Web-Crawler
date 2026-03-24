# Product Requirements Document (PRD) — Web Crawler

## 1. Overview

Build a web crawler platform that exposes two core capabilities — **index** and **search** — through a REST API, accompanied by a web-based UI for monitoring and control. The system runs entirely on localhost and uses file-based storage (no external database required).

## 2. Core Requirements

### 2.1 Index (Web Crawling)

| Parameter | Description |
|-----------|-------------|
| `origin` | Starting URL for the crawl |
| `max_depth` (k) | Maximum number of hops from the origin |

**Functional requirements:**
- Breadth-first traversal up to depth `k`.
- **Never crawl the same page twice** — enforced via a global `visited_urls.data` file plus an in-memory set.
- **Back-pressure mechanisms:**
  - A bounded `queue.Queue(maxsize=max_queue_capacity)` — when full, URL discovery pauses automatically.
  - Configurable `hit_rate` (requests/second) — enforced via a token-bucket style rate limiter.
  - Configurable `max_urls_to_visit` — hard cap on total pages per crawl.
- **Scale considerations:**
  - Each crawler runs in its own daemon thread.
  - Word storage is partitioned by first letter (26 files) to reduce lock contention.
  - Thread-safe writes with `threading.Lock`.
- **Resume after interruption:**
  - Queue, logs, and status are persisted to disk on every change.
  - The `resume-from-files` endpoint re-creates a crawler from its saved state.

### 2.2 Search

| Parameter | Description |
|-----------|-------------|
| `query` | Free-text search string |
| `sortBy` | `relevance`, `frequency`, or `depth` |

**Functional requirements:**
- Returns triples: `(relevant_url, origin_url, depth)` plus `frequency` and `relevance_score`.
- **Scoring formula:** `score = (frequency × 10) + 1000 (exact match) − (depth × 5)`.
- Partial matches supported via prefix trimming with scaled bonus.
- **Live results:** Search reads from the same storage files the indexer writes to, so new content appears in real time.
- Pagination via `pageLimit` and `pageOffset`.

## 3. API Endpoints

### Crawler Management
| Method | Path | Description |
|--------|------|-------------|
| POST | `/crawler/create` | Start a new crawl |
| GET | `/crawler/status/<id>` | Get status, logs, queue |
| GET | `/crawler/list` | List all crawlers |
| POST | `/crawler/pause/<id>` | Pause active crawler |
| POST | `/crawler/resume/<id>` | Resume paused crawler |
| POST | `/crawler/stop/<id>` | Stop crawler gracefully |
| POST | `/crawler/resume-from-files/<id>` | Resume from disk |
| POST | `/crawler/clear` | Delete all data |
| GET | `/crawler/stats` | Aggregate statistics |

### Search
| Method | Path | Description |
|--------|------|-------------|
| GET | `/search?query=...&sortBy=...` | Search indexed content |
| GET | `/search/random` | Random word for discovery |

## 4. Storage Format

- **Word index:** `data/storage/{letter}.data`
  - Line format: `word relevant_url origin_url depth frequency`
  - Sorted by word, then frequency descending.

- **Visited URLs:** `data/visited_urls.data`
  - Line format: `url crawler_id iso_datetime`

- **Crawler state:** `data/crawlers/{id}.data` (JSON), `{id}.logs`, `{id}.queue`

## 5. Web UI

Three pages accessible by opening the HTML files directly:
1. **Search** (`demo/search.html`) — Search with results UI and relevance scores.
2. **Create Crawler** (`demo/crawler.html`) — Form + stats + recent crawlers.
3. **Status** (`demo/status.html`) — Real-time monitor with controls.

*Note: The frontend uses a modern premium dark theme with glassmorphism effects, built entirely with native HTML/CSS/JS (no external frameworks).*

## 6. Technology Stack

- **Python 3.7+** with Flask (minimal dependency).
- **Native libraries only:** `urllib`, `html.parser`, `threading`, `queue`, `json`, `re`, `ssl`.
- **No database** — file-based storage.
- **Frontend:** Vanilla HTML/CSS/JS.

## 7. Non-Functional Requirements

- Port: **3600**
- Runs on localhost.
- Designed for large-scale crawls within a single machine.
- Graceful handling of SSL certificate issues (secure + permissive fallback).
- Thread-safe concurrent access to storage files.

## 8. Design Decision: Search While Indexing

The system achieves concurrent index + search through:
1. **File-based storage with append semantics** — the indexer appends to alphabet-partitioned files; the searcher reads the same files.
2. **Short-lived file locks** — only held during individual file writes, minimizing contention.
3. **No in-memory caching in search** — each query reads fresh data from disk, automatically including newly indexed content.

This is a pragmatic approach for a single-machine system. For true production scale, one would introduce a dedicated search index (e.g., inverted index in a database or Elasticsearch) with write-behind buffering.
