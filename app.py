"""
Web Crawler API Server

Flask application exposing REST endpoints for:
  - Crawler lifecycle (create, status, pause, resume, stop, resume-from-files, clear, stats)
  - Search (query, random word)

Runs on port 3600 by default.
"""

import os
from flask import Flask, request, jsonify, send_from_directory, redirect
from urllib.parse import urlparse
from services.crawler_service import (
    create_crawler,
    get_crawler_status,
    list_all_crawlers,
    stop_crawler,
    pause_crawler,
    resume_crawler,
    resume_crawler_from_files,
    clear_all_data,
    get_crawler_statistics,
)
from services.search_service import search_words, get_random_word

# ---- Constants ----

MIN_DEPTH, MAX_DEPTH = 1, 1000
MIN_HIT_RATE, MAX_HIT_RATE, DEFAULT_HIT_RATE = 0.1, 1000.0, 100.0
MIN_QUEUE_CAP, MAX_QUEUE_CAP, DEFAULT_QUEUE_CAP = 100, 100000, 10000
MIN_MAX_URLS, MAX_MAX_URLS, DEFAULT_MAX_URLS = 0, 10000, 1000

DEMO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo")

app = Flask(__name__)


# ---- Static file serving for the web UI ----

@app.route("/")
def index():
    return redirect("/demo/search.html")


@app.route("/demo/<path:filename>")
def serve_demo(filename):
    return send_from_directory(DEMO_DIR, filename)


# ---- CORS ----

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET,PUT,POST,DELETE,OPTIONS"
    return response


# ---- Helpers ----

def _valid_url(url):
    try:
        r = urlparse(url)
        return all([r.scheme, r.netloc])
    except Exception:
        return False


def _json_error(msg, code=400):
    return jsonify({"error": msg}), code


# ========== CRAWLER ENDPOINTS ==========


@app.route("/crawler/create", methods=["POST"])
def create_crawler_endpoint():
    """Start a new crawler job."""
    try:
        if not request.is_json:
            return _json_error("Content-Type must be application/json")

        data = request.get_json()
        if not data:
            return _json_error("Request body must contain valid JSON")

        # --- Validate origin ---
        if "origin" not in data:
            return _json_error("Missing required parameter: origin")
        if not isinstance(data["origin"], str) or not data["origin"].strip():
            return _json_error("'origin' must be a non-empty string")
        if not _valid_url(data["origin"]):
            return _json_error("'origin' must be a valid URL")

        # --- Validate max_depth ---
        if "max_depth" not in data:
            return _json_error("Missing required parameter: max_depth")
        if not isinstance(data["max_depth"], int):
            return _json_error("'max_depth' must be an integer")
        if not (MIN_DEPTH <= data["max_depth"] <= MAX_DEPTH):
            return _json_error(f"'max_depth' must be between {MIN_DEPTH} and {MAX_DEPTH}")

        # --- Optional params ---
        hit_rate = data.get("hit_rate", DEFAULT_HIT_RATE)
        if not isinstance(hit_rate, (int, float)) or not (MIN_HIT_RATE <= hit_rate <= MAX_HIT_RATE):
            return _json_error(f"'hit_rate' must be between {MIN_HIT_RATE} and {MAX_HIT_RATE}")

        queue_cap = data.get("max_queue_capacity", DEFAULT_QUEUE_CAP)
        if not isinstance(queue_cap, int) or not (MIN_QUEUE_CAP <= queue_cap <= MAX_QUEUE_CAP):
            return _json_error(f"'max_queue_capacity' must be between {MIN_QUEUE_CAP} and {MAX_QUEUE_CAP}")

        max_urls = data.get("max_urls_to_visit", DEFAULT_MAX_URLS)
        if not isinstance(max_urls, int) or not (MIN_MAX_URLS <= max_urls <= MAX_MAX_URLS):
            return _json_error(f"'max_urls_to_visit' must be between {MIN_MAX_URLS} and {MAX_MAX_URLS}")

        result = create_crawler(
            origin=data["origin"].strip(),
            max_depth=data["max_depth"],
            hit_rate=hit_rate,
            max_queue_capacity=queue_cap,
            max_urls_to_visit=max_urls,
        )

        if "error" in result:
            return jsonify(result), 500

        return jsonify({"crawler_id": result["crawler_id"], "status": result["status"]}), 201

    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/crawler/status/<crawler_id>", methods=["GET"])
def crawler_status(crawler_id):
    try:
        data = get_crawler_status(crawler_id)
        if "error" in data:
            return jsonify(data), 404
        return jsonify(data), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/crawler/list", methods=["GET"])
def list_crawlers():
    try:
        result = list_all_crawlers()
        if "error" in result:
            return jsonify(result), 500
        return jsonify(result), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/crawler/stop/<crawler_id>", methods=["POST"])
def stop_crawler_endpoint(crawler_id):
    try:
        result = stop_crawler(crawler_id)
        if "error" in result:
            return jsonify(result), 500
        return jsonify(result), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/crawler/pause/<crawler_id>", methods=["POST"])
def pause_crawler_endpoint(crawler_id):
    try:
        result = pause_crawler(crawler_id)
        if "error" in result:
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/crawler/resume/<crawler_id>", methods=["POST"])
def resume_crawler_endpoint(crawler_id):
    try:
        result = resume_crawler(crawler_id)
        if "error" in result:
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/crawler/resume-from-files/<crawler_id>", methods=["POST"])
def resume_from_files_endpoint(crawler_id):
    try:
        result = resume_crawler_from_files(crawler_id)
        if "error" in result:
            return jsonify(result), 404
        return jsonify(result), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/crawler/clear", methods=["POST"])
def clear_data():
    try:
        result = clear_all_data()
        if result.get("status") == "error":
            return jsonify(result), 500
        return jsonify(result), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/crawler/stats", methods=["GET"])
def crawler_stats():
    try:
        result = get_crawler_statistics()
        if "error" in result:
            return jsonify(result), 500
        return jsonify(result), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


# ========== SEARCH ENDPOINTS ==========


@app.route("/search", methods=["GET"])
def search():
    """Search indexed content by query string."""
    try:
        query = request.args.get("query")
        page_limit = request.args.get("pageLimit", 10, type=int)
        page_offset = request.args.get("pageOffset", 0, type=int)
        sort_by = request.args.get("sortBy", "relevance")

        if not query or not query.strip():
            return _json_error("Missing or empty: query")
        if page_limit <= 0:
            return _json_error("pageLimit must be > 0")
        if page_offset < 0:
            return _json_error("pageOffset must be >= 0")
        if sort_by not in ("relevance", "frequency", "depth"):
            return _json_error("sortBy must be one of: relevance, frequency, depth")

        result = search_words(query.strip(), page_limit, page_offset, sort_by)
        if "error" in result:
            return jsonify(result), 500

        response = {
            "query": query.strip(),
            "results": result["results"],
            "total_results": result["total_results"],
            "page_limit": page_limit,
            "page_offset": page_offset,
            "sort_by": sort_by,
        }
        if "query_words" in result:
            response["query_words"] = result["query_words"]
        if "files_searched" in result:
            response["files_searched"] = result["files_searched"]

        return jsonify(response), 200

    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


@app.route("/search/random", methods=["GET"])
def random_word():
    try:
        result = get_random_word()
        if "error" in result:
            return jsonify(result), 500
        return jsonify(result), 200
    except Exception as exc:
        return jsonify({"error": "Internal server error", "details": str(exc)}), 500


# ---- Error Handlers ----

@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Endpoint not found"}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({"error": "Method not allowed"}), 405


# ---- Entry Point ----

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=3600)
