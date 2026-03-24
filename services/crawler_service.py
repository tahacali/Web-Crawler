"""
CrawlerService — Manages the lifecycle of crawler jobs.

Responsibilities:
  - Create, start, pause, resume, stop crawler threads.
  - Track active crawlers in memory.
  - Read crawler status/logs/queue from disk.
  - Resume crawlers from saved files after interruption.
  - Clear all data and gather statistics.
"""

import os
import json
import time
import threading
import glob
from utils.crawler_job import CrawlerJob

# Storage directories
DATA_DIR = "data"
CRAWLER_DIR = os.path.join(DATA_DIR, "crawlers")
STORAGE_DIR = os.path.join(DATA_DIR, "storage")


class CrawlerService:
    """Thread-safe service for managing crawler operations."""

    def __init__(self):
        self.active_crawlers = {}  # crawler_id → CrawlerJob thread
        self._lock = threading.Lock()

    def create_crawler(
        self, origin, max_depth, hit_rate=100.0, max_queue_capacity=10000, max_urls_to_visit=1000
    ):
        """Create and start a new crawler job, returning its ID."""
        try:
            epoch = int(time.time())
            tid = threading.get_ident()
            crawler_id = f"{epoch}_{tid}"

            crawler = CrawlerJob(
                crawler_id=crawler_id,
                origin=origin,
                max_depth=max_depth,
                hit_rate=hit_rate,
                max_queue_capacity=max_queue_capacity,
                max_urls_to_visit=max_urls_to_visit,
            )
            crawler.start()

            with self._lock:
                self.active_crawlers[crawler_id] = crawler

            return {"crawler_id": crawler_id, "status": "Active", "message": "Crawler started"}

        except Exception as exc:
            return {"error": f"Failed to create crawler: {exc}"}

    def get_crawler_status(self, crawler_id):
        """Return full status dict for a crawler, reading from disk + thread state."""
        try:
            status_file = os.path.join(CRAWLER_DIR, f"{crawler_id}.data")
            logs_file = os.path.join(CRAWLER_DIR, f"{crawler_id}.logs")
            queue_file = os.path.join(CRAWLER_DIR, f"{crawler_id}.queue")

            if not os.path.exists(status_file):
                return {"error": "Crawler not found"}

            with open(status_file, "r", encoding="utf-8") as f:
                status_data = json.load(f)

            # Read logs (last 50)
            logs = []
            if os.path.exists(logs_file):
                with open(logs_file, "r", encoding="utf-8") as f:
                    logs = [ln.strip() for ln in f if ln.strip()]

            # Read queue
            queue_items = []
            if os.path.exists(queue_file):
                with open(queue_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            parts = line.rsplit(" ", 1)
                            if len(parts) == 2:
                                queue_items.append(f"{parts[0]} (depth: {parts[1]})")
                            else:
                                queue_items.append(line)

            status_data["logs"] = logs[-50:]
            status_data["queue"] = queue_items

            # Determine live status from thread
            with self._lock:
                if crawler_id in self.active_crawlers:
                    thread = self.active_crawlers[crawler_id]
                    if thread.is_alive():
                        status_data["status"] = "Paused" if thread.is_paused() else "Active"
                        status_data["thread_alive"] = True
                    else:
                        del self.active_crawlers[crawler_id]
                        status_data["status"] = "Stopped"
                        status_data["thread_alive"] = False
                else:
                    status_data["status"] = "Stopped"
                    status_data["thread_alive"] = False

            return status_data

        except Exception as exc:
            return {"error": f"Error reading crawler status: {exc}"}

    def list_crawlers(self):
        """List all crawlers (from disk) with basic metadata."""
        try:
            crawlers = []
            if os.path.exists(CRAWLER_DIR):
                for fname in os.listdir(CRAWLER_DIR):
                    if fname.endswith(".data"):
                        cid = fname[:-5]
                        try:
                            with open(os.path.join(CRAWLER_DIR, fname), "r", encoding="utf-8") as f:
                                data = json.load(f)
                            crawlers.append(
                                {
                                    "crawler_id": cid,
                                    "status": data.get("status", "Unknown"),
                                    "origin": data.get("origin", "Unknown"),
                                    "visited_count": data.get("visited_count", 0),
                                    "created_at": data.get("created_at"),
                                    "updated_at": data.get("updated_at"),
                                    "completed_at": data.get("completed_at"),
                                }
                            )
                        except json.JSONDecodeError:
                            continue

            crawlers.sort(key=lambda x: x.get("created_at") or 0, reverse=True)
            return {
                "crawlers": crawlers,
                "total_count": len(crawlers),
                "active_count": len(self.active_crawlers),
            }

        except Exception as exc:
            return {"error": f"Error listing crawlers: {exc}"}

    def stop_crawler(self, crawler_id):
        """Signal a running crawler to stop gracefully."""
        try:
            with self._lock:
                if crawler_id in self.active_crawlers:
                    thread = self.active_crawlers[crawler_id]
                    if thread.is_alive():
                        thread.stop()
                        return {"message": "Stop signal sent", "status": "stop_requested"}
                    else:
                        del self.active_crawlers[crawler_id]
                        return {"message": "Already finished", "status": "already_finished"}
                return {"message": "Not active", "status": "not_active"}
        except Exception as exc:
            return {"error": f"Error stopping: {exc}"}

    def pause_crawler(self, crawler_id):
        try:
            with self._lock:
                if crawler_id in self.active_crawlers:
                    thread = self.active_crawlers[crawler_id]
                    if thread.is_alive():
                        thread.pause()
                        return {"message": "Paused", "status": "paused"}
                    del self.active_crawlers[crawler_id]
                    return {"message": "Already finished", "status": "already_finished"}
                return {"error": "Crawler not found in active crawlers"}
        except Exception as exc:
            return {"error": f"Error pausing: {exc}"}

    def resume_crawler(self, crawler_id):
        try:
            with self._lock:
                if crawler_id in self.active_crawlers:
                    thread = self.active_crawlers[crawler_id]
                    if thread.is_alive():
                        thread.resume()
                        return {"message": "Resumed", "status": "resumed"}
                    del self.active_crawlers[crawler_id]

            # Not active → try resume from files
            result = self.resume_crawler_from_files(crawler_id)
            if "error" in result:
                return {"error": "Not active and could not resume from files", "details": result["error"]}
            return {"message": "Resumed from files", "status": "resumed_from_files"}

        except Exception as exc:
            return {"error": f"Error resuming: {exc}"}

    def resume_crawler_from_files(self, crawler_id):
        """Re-create a crawler from its saved state on disk."""
        try:
            status_file = os.path.join(CRAWLER_DIR, f"{crawler_id}.data")
            if not os.path.exists(status_file):
                return {"error": "Crawler files not found"}

            with self._lock:
                if crawler_id in self.active_crawlers:
                    if self.active_crawlers[crawler_id].is_alive():
                        return {"error": "Already active"}
                    del self.active_crawlers[crawler_id]

            with open(status_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            origin = data.get("origin")
            max_depth = data.get("max_depth")
            if not origin or max_depth is None:
                return {"error": "Invalid crawler config in files"}

            crawler = CrawlerJob(
                crawler_id=crawler_id,
                origin=origin,
                max_depth=max_depth,
                hit_rate=data.get("hit_rate", 100),
                max_queue_capacity=data.get("max_queue_capacity", 10000),
                max_urls_to_visit=data.get("max_urls_to_visit", 1000),
                resume_from_files=True,
            )
            crawler.start()

            with self._lock:
                self.active_crawlers[crawler_id] = crawler

            return {"message": "Resumed from files", "status": "active"}

        except Exception as exc:
            return {"error": f"Error resuming from files: {exc}"}

    def clear_all_data(self):
        """Delete all crawler data files, storage files, and visited URLs."""
        try:
            deleted = 0

            visited = os.path.join(DATA_DIR, "visited_urls.data")
            if os.path.exists(visited):
                os.remove(visited)
                deleted += 1

            for directory in [CRAWLER_DIR, STORAGE_DIR]:
                if os.path.exists(directory):
                    for fp in glob.glob(os.path.join(directory, "*")):
                        if os.path.isfile(fp):
                            os.remove(fp)
                            deleted += 1

            active_count = len(self.active_crawlers)
            with self._lock:
                self.active_crawlers.clear()

            return {
                "message": "All data cleared",
                "files_deleted": deleted,
                "active_crawlers_cleared": active_count,
                "status": "success",
            }

        except Exception as exc:
            return {"error": f"Error clearing data: {exc}", "status": "error"}

    def get_statistics(self):
        """Return aggregate statistics across all crawlers."""
        try:
            stats = {
                "total_visited_urls": 0,
                "total_words_in_database": 0,
                "total_active_crawlers": 0,
                "total_crawlers_created": 0,
                "active_crawler_ids": [],
                "storage_files": [],
                "timestamp": time.time(),
            }

            visited = os.path.join(DATA_DIR, "visited_urls.data")
            if os.path.exists(visited):
                with open(visited, "r", encoding="utf-8") as f:
                    stats["total_visited_urls"] = sum(1 for ln in f if ln.strip())

            if os.path.exists(STORAGE_DIR):
                for fp in glob.glob(os.path.join(STORAGE_DIR, "*.data")):
                    stats["storage_files"].append(os.path.basename(fp))
                    with open(fp, "r", encoding="utf-8") as f:
                        stats["total_words_in_database"] += sum(1 for ln in f if ln.strip())

            if os.path.exists(CRAWLER_DIR):
                stats["total_crawlers_created"] = len(glob.glob(os.path.join(CRAWLER_DIR, "*.data")))

            with self._lock:
                alive = []
                dead_ids = []
                for cid, thread in self.active_crawlers.items():
                    if thread.is_alive():
                        alive.append(cid)
                    else:
                        dead_ids.append(cid)
                for cid in dead_ids:
                    del self.active_crawlers[cid]
                stats["active_crawler_ids"] = alive
                stats["total_active_crawlers"] = len(alive)

            return stats

        except Exception as exc:
            return {"error": f"Error getting stats: {exc}"}


# ---- Module-level singleton & helper functions ----

crawler_service = CrawlerService()


def create_crawler(origin, max_depth, hit_rate=100.0, max_queue_capacity=10000, max_urls_to_visit=1000):
    return crawler_service.create_crawler(origin, max_depth, hit_rate, max_queue_capacity, max_urls_to_visit)


def get_crawler_status(crawler_id):
    return crawler_service.get_crawler_status(crawler_id)


def list_all_crawlers():
    return crawler_service.list_crawlers()


def stop_crawler(crawler_id):
    return crawler_service.stop_crawler(crawler_id)


def pause_crawler(crawler_id):
    return crawler_service.pause_crawler(crawler_id)


def resume_crawler(crawler_id):
    return crawler_service.resume_crawler(crawler_id)


def resume_crawler_from_files(crawler_id):
    return crawler_service.resume_crawler_from_files(crawler_id)


def clear_all_data():
    return crawler_service.clear_all_data()


def get_crawler_statistics():
    return crawler_service.get_statistics()
