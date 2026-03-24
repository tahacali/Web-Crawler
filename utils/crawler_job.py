"""
CrawlerJob — Multi-threaded web crawler with back-pressure and rate limiting.

Design decisions:
  - Uses Python's native urllib + html.parser (no requests/BeautifulSoup).
  - Thread-safe queue.Queue enforces max capacity (back-pressure).
  - Token-bucket rate limiter controls request rate.
  - File-based persistence enables resume after interruption.
  - Global visited_urls.data file prevents re-crawling across sessions.
"""

import threading
import time
import os
import json
import queue
import urllib.request
import urllib.parse
import urllib.error
import ssl
import re
from collections import Counter
from utils.html_parser import parse_html_content

# Storage directories
DATA_DIR = "data"
STORAGE_DIR = os.path.join(DATA_DIR, "storage")
CRAWLER_DIR = os.path.join(DATA_DIR, "crawlers")

# Ensure directories exist at import time
os.makedirs(STORAGE_DIR, exist_ok=True)
os.makedirs(CRAWLER_DIR, exist_ok=True)

# Lock for file writes to storage (word index files)
_storage_lock = threading.Lock()
# Lock for visited_urls.data writes
_visited_lock = threading.Lock()


class CrawlerJob(threading.Thread):
    """
    A self-contained crawler job that runs in its own thread.

    Features:
      - Breadth-first crawl up to max_depth hops from origin.
      - Rate limiting via configurable hit_rate (requests/sec).
      - Back-pressure via bounded queue (max_queue_capacity).
      - Pause / resume / stop controls.
      - File-based state persistence for resume-after-crash.
    """

    def __init__(
        self,
        crawler_id,
        origin,
        max_depth,
        hit_rate=100.0,
        max_queue_capacity=10000,
        max_urls_to_visit=1000,
        resume_from_files=False,
    ):
        super().__init__(daemon=True)
        self.crawler_id = crawler_id
        self.origin = origin
        self.max_depth = max_depth
        self.hit_rate = hit_rate
        self.max_queue_capacity = max_queue_capacity
        self.max_urls_to_visit = max_urls_to_visit
        self.resume_from_files = resume_from_files

        # Thread-safe bounded queue → back-pressure when full
        self.url_queue = queue.Queue(maxsize=max_queue_capacity)
        self.visited_urls = set()
        self.urls_visited_this_session = 0
        self.status = "Active"
        self.logs = []

        # Pause / stop signals
        self._pause_event = threading.Event()
        self._pause_event.set()  # Start unpaused
        self._stop_event = threading.Event()

        # Timestamps
        self.created_at = time.time()
        self.completed_at = None

        # Rate-limiter state
        self.last_request_time = 0
        self.request_interval = 1.0 / max(hit_rate, 0.001)

        # File paths
        self.status_file = os.path.join(CRAWLER_DIR, f"{crawler_id}.data")
        self.logs_file = os.path.join(CRAWLER_DIR, f"{crawler_id}.logs")
        self.queue_file = os.path.join(CRAWLER_DIR, f"{crawler_id}.queue")
        self.visited_file = os.path.join(DATA_DIR, "visited_urls.data")

        # Resume from saved files if requested
        if self.resume_from_files:
            self._resume_from_files()

        # SSL contexts
        self._setup_ssl_contexts()

        # Persist initial status
        if not self.resume_from_files:
            self._update_status_file()

    # ---- SSL Setup ----

    def _setup_ssl_contexts(self):
        """Create secure + permissive SSL contexts for HTTPS sites."""
        self.ssl_ctx_secure = ssl.create_default_context()

        self.ssl_ctx_permissive = ssl.create_default_context()
        self.ssl_ctx_permissive.check_hostname = False
        self.ssl_ctx_permissive.verify_mode = ssl.CERT_NONE

        self._log("SSL contexts ready (secure + permissive fallback)")

    # ---- Resume Logic ----

    def _resume_from_files(self):
        """Restore queue, visited-set, and timestamps from disk."""
        try:
            # Restore logs
            if os.path.exists(self.logs_file):
                with open(self.logs_file, "r", encoding="utf-8") as f:
                    existing = [ln.strip() for ln in f if ln.strip()]
                    self.logs.extend(existing)
                self._log(f"Loaded {len(existing)} previous log entries")

            # Restore queue
            if os.path.exists(self.queue_file):
                count = 0
                with open(self.queue_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            parts = line.rsplit(" ", 1)
                            if len(parts) == 2:
                                url, depth_str = parts
                                try:
                                    self.url_queue.put((url, int(depth_str)), block=False)
                                    count += 1
                                except (ValueError, queue.Full):
                                    continue
                self._log(f"Restored {count} URLs to queue")

            # Restore visited URLs
            self._load_visited_urls()

            # Preserve original creation timestamp
            if os.path.exists(self.status_file):
                try:
                    with open(self.status_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if "created_at" in data:
                        self.created_at = data["created_at"]
                    self.completed_at = None
                except Exception as exc:
                    self._log(f"Could not restore timestamps: {exc}")

            self.status = "Active"
            self._log("Crawler resumed from saved files")
            self._update_status_file()

        except Exception as exc:
            self._log(f"Error during resume: {exc}")
            self._update_status_file()

    # ---- Logging ----

    def _log(self, message):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        entry = f"{ts} - {message}"
        self.logs.append(entry)
        print(f"[{self.crawler_id}] {entry}")
        self._update_logs_file()
        self._update_status_file()

    # ---- Controls ----

    def pause(self):
        self._pause_event.clear()
        self.status = "Paused"
        self._log("Crawler paused")
        self._update_status_file()

    def resume(self):
        self._pause_event.set()
        self.status = "Active"
        self._log("Crawler resumed")
        self._update_status_file()

    def stop(self):
        self._stop_event.set()
        self._pause_event.set()  # unblock if paused
        self.status = "Interrupted"
        self._log("Stop requested")
        self._update_status_file()

    def is_paused(self):
        return not self._pause_event.is_set()

    def is_stopped(self):
        return self._stop_event.is_set()

    # ---- File I/O Helpers ----

    def _update_logs_file(self):
        try:
            with open(self.logs_file, "w", encoding="utf-8") as f:
                f.write("\n".join(self.logs) + "\n")
        except Exception:
            pass

    def _update_queue_file(self):
        """Snapshot current queue to disk for resume capability."""
        try:
            items = []
            tmp = queue.Queue()
            while not self.url_queue.empty():
                try:
                    item = self.url_queue.get_nowait()
                    items.append(item)
                    tmp.put(item)
                except queue.Empty:
                    break
            while not tmp.empty():
                self.url_queue.put(tmp.get_nowait())

            with open(self.queue_file, "w", encoding="utf-8") as f:
                for url, depth in items:
                    f.write(f"{url} {depth}\n")
        except Exception:
            pass

    def _update_status_file(self):
        try:
            data = {
                "crawler_id": self.crawler_id,
                "status": self.status,
                "origin": self.origin,
                "max_depth": self.max_depth,
                "hit_rate": self.hit_rate,
                "max_queue_capacity": self.max_queue_capacity,
                "max_urls_to_visit": self.max_urls_to_visit,
                "visited_count": self.urls_visited_this_session,
                "created_at": self.created_at,
                "updated_at": time.time(),
            }
            if self.completed_at is not None:
                data["completed_at"] = self.completed_at

            with open(self.status_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    # ---- Visited URL Tracking ----

    def _load_visited_urls(self):
        """Load globally visited URLs from the shared file."""
        try:
            if os.path.exists(self.visited_file):
                with open(self.visited_file, "r", encoding="utf-8") as f:
                    for line in f:
                        parts = line.strip().split()
                        if len(parts) >= 3 and parts[0].startswith(("http://", "https://")):
                            self.visited_urls.add(parts[0])
                self._log(f"Loaded {len(self.visited_urls)} previously visited URLs")
            else:
                self._log("No visited-URLs file found, starting fresh")
        except Exception as exc:
            self._log(f"Error loading visited URLs: {exc}")

    def _save_visited_url(self, url):
        """Append a visited URL to the global visited-URLs file (thread-safe)."""
        try:
            from datetime import datetime

            visited_at = datetime.now().isoformat()
            with _visited_lock:
                with open(self.visited_file, "a", encoding="utf-8") as f:
                    f.write(f"{url} {self.crawler_id} {visited_at}\n")
            self.visited_urls.add(url)
            self.urls_visited_this_session += 1
        except Exception as exc:
            self._log(f"Error saving visited URL: {exc}")

    # ---- Rate Limiting ----

    def _rate_limit(self):
        """Token-bucket style rate limiter."""
        now = time.time()
        elapsed = now - self.last_request_time
        if elapsed < self.request_interval:
            time.sleep(self.request_interval - elapsed)
        self.last_request_time = time.time()

    # ---- Content Extraction ----

    def _extract_text_and_urls(self, html_content, base_url):
        """Parse HTML → word frequencies + discovered URLs."""
        try:
            text, urls = parse_html_content(html_content, base_url)
            words = re.findall(r"\b[a-zA-Z]{2,}\b", text.lower())
            return Counter(words), urls
        except Exception as exc:
            self._log(f"HTML parse error: {exc}")
            return Counter(), []

    # ---- Word Storage ----

    # Track write count per file for periodic sorting
    _write_counts = {}
    _SORT_INTERVAL = 50  # Sort file every N appends for search quality

    def _store_words(self, word_freq, url, depth):
        """
        Persist word frequencies to alphabet-bucketed files.
        Format per line: word relevant_url origin_url depth frequency

        Uses append-only writes with duplicate detection for scalability.
        Files are periodically sorted (every _SORT_INTERVAL appends) to
        maintain search performance without destroying write throughput.
        """
        try:
            # Group words by first letter
            buckets = {}
            for word, frequency in word_freq.items():
                if len(word) >= 2:
                    letter = word[0].lower()
                    if not letter.isalpha():
                        letter = "other"
                    buckets.setdefault(letter, []).append((word, frequency))

            with _storage_lock:
                for letter, word_list in buckets.items():
                    filepath = os.path.join(STORAGE_DIR, f"{letter}.data")

                    # Build set of existing (word, url) pairs for dedup
                    existing_keys = set()
                    if os.path.exists(filepath):
                        with open(filepath, "r", encoding="utf-8") as f:
                            for ln in f:
                                parts = ln.strip().split(" ", 4)
                                if len(parts) >= 2:
                                    existing_keys.add((parts[0], parts[1]))

                    # Append-only: write new entries without rewriting file
                    new_entries = []
                    for word, freq in word_list:
                        if (word, url) not in existing_keys:
                            new_entries.append(f"{word} {url} {self.origin} {depth} {freq}")

                    if new_entries:
                        with open(filepath, "a", encoding="utf-8") as f:
                            for entry in new_entries:
                                f.write(entry + "\n")

                    # Periodic sort for search quality
                    CrawlerJob._write_counts[letter] = CrawlerJob._write_counts.get(letter, 0) + 1
                    if CrawlerJob._write_counts[letter] >= CrawlerJob._SORT_INTERVAL:
                        self._sort_storage_file(filepath)
                        CrawlerJob._write_counts[letter] = 0

            self._log(f"Stored {len(word_freq)} unique words from {url}")

        except Exception as exc:
            self._log(f"Error storing words: {exc}")

    @staticmethod
    def _sort_storage_file(filepath):
        """Sort a storage file by word then frequency desc. Called periodically."""
        try:
            if not os.path.exists(filepath):
                return
            with open(filepath, "r", encoding="utf-8") as f:
                lines = [ln.strip() for ln in f if ln.strip()]

            def sort_key(line):
                parts = line.split(" ", 4)
                if len(parts) >= 5:
                    try:
                        return (parts[0], -int(parts[4]))
                    except ValueError:
                        pass
                return (line, 0)

            lines.sort(key=sort_key)
            with open(filepath, "w", encoding="utf-8") as f:
                for entry in lines:
                    f.write(entry + "\n")
        except Exception:
            pass

    # ---- Single URL Crawl ----

    def _crawl_url(self, url, depth):
        """Fetch, parse, index a single URL. Returns newly discovered links."""
        try:
            self._rate_limit()

            if url in self.visited_urls:
                return []

            self._log(f"Crawling {url} at depth {depth}")

            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; WebCrawlerHW/1.0; +educational-project)"
                },
            )

            html_content = None
            for attempt, ctx in enumerate([self.ssl_ctx_secure, self.ssl_ctx_permissive], 1):
                try:
                    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                        if resp.status != 200:
                            self._log(f"HTTP {resp.status} for {url}")
                            return []

                        raw = resp.read()
                        try:
                            html_content = raw.decode("utf-8")
                        except UnicodeDecodeError:
                            try:
                                html_content = raw.decode("latin1")
                            except UnicodeDecodeError:
                                self._log(f"Could not decode {url}")
                                return []

                        if attempt == 2:
                            self._log(f"Used permissive SSL for {url}")
                        break

                except ssl.SSLError as exc:
                    if attempt == 1:
                        self._log(f"SSL fail for {url}, retrying permissive: {exc}")
                        continue
                    self._log(f"SSL error even permissive for {url}: {exc}")
                    return []
                except Exception:
                    if attempt == 2:
                        raise
                    continue

            if html_content is None:
                self._log(f"No content from {url}")
                return []

            # Mark visited
            self._save_visited_url(url)

            # Extract & index
            word_freq, urls = self._extract_text_and_urls(html_content, url)
            self._store_words(word_freq, url, depth)

            new_urls = [u for u in urls if u not in self.visited_urls]
            self._log(f"Found {len(new_urls)} new URLs at {url}")
            return new_urls

        except urllib.error.URLError as exc:
            self._log(f"URL error for {url}: {exc}")
            return []
        except urllib.error.HTTPError as exc:
            self._log(f"HTTP error {exc.code} for {url}")
            return []
        except Exception as exc:
            self._log(f"Error crawling {url}: {exc}")
            return []

    # ---- Main Thread Loop ----

    def run(self):
        """BFS crawl loop with depth tracking."""
        try:
            self._log("Crawler thread started")
            self._load_visited_urls()

            # Seed the queue
            self.url_queue.put((self.origin, 0))
            self._update_queue_file()

            while not self.url_queue.empty() and not self.is_stopped():
                # Block if paused
                self._pause_event.wait()
                if self.is_stopped():
                    break

                try:
                    url, depth = self.url_queue.get(timeout=1)
                    self._update_queue_file()

                    if depth > self.max_depth:
                        continue

                    new_urls = self._crawl_url(url, depth)

                    # Check URL visit limit
                    if self.max_urls_to_visit > 0 and self.urls_visited_this_session >= self.max_urls_to_visit:
                        self._log(f"Reached max URL limit ({self.max_urls_to_visit}). Stopping.")
                        break

                    # Enqueue discovered URLs for next depth
                    if depth < self.max_depth and not self.is_stopped():
                        added = False
                        for new_url in new_urls:
                            try:
                                self.url_queue.put((new_url, depth + 1), timeout=1)
                                added = True
                            except queue.Full:
                                self._log("Queue full — back-pressure active, pausing URL discovery")
                                break
                        if added:
                            self._update_queue_file()

                except queue.Empty:
                    break
                except Exception as exc:
                    self._log(f"Loop error: {exc}")
                    self.status = "Interrupted"
                    self._update_status_file()
                    return

            # Determine final status
            if self.is_stopped():
                self.status = "Interrupted"
                self.completed_at = time.time()
                self._log("Stopped by user")
            else:
                self.status = "Finished"
                self.completed_at = time.time()
                self._log("Crawl completed successfully")

            self._update_queue_file()

        except Exception as exc:
            self.status = "Interrupted"
            self.completed_at = time.time()
            self._log(f"Crawler interrupted: {exc}")
        finally:
            if self.status != "Finished":
                self.status = "Interrupted"
                if self.completed_at is None:
                    self.completed_at = time.time()
                self._log("Thread closing — marked Interrupted")
            self._update_status_file()
