"""
SearchService — Full-text search over the crawler's word index.

Scoring formula:
  score = (frequency × 10) + 1000 (exact match bonus) - (depth × 5)

For partial matches (prefix overlap):
  score = (frequency × 10) + 500 × (match_len / query_len) - (depth × 5)

The index files live in data/storage/{letter}.data with format:
  word relevant_url origin_url depth frequency
"""

import os
import re
import random

DATA_DIR = "data"
STORAGE_DIR = os.path.join(DATA_DIR, "storage")


class SearchService:
    """Search indexed content with relevance ranking and pagination."""

    def __init__(self):
        self.storage_dir = STORAGE_DIR

    # ---- Query Normalization ----

    def _normalize_query(self, query):
        """Extract alphabetic words (2+ chars) from the query string."""
        return re.findall(r"\b[a-zA-Z]{2,}\b", query.lower())

    # ---- File Selection ----

    def _get_alphabet_files(self, words):
        """Determine which alphabet files need to be searched."""
        files = set()
        for word in words:
            letter = word[0].lower()
            if not letter.isalpha():
                letter = "other"
            path = os.path.join(self.storage_dir, f"{letter}.data")
            if os.path.exists(path):
                files.add(path)
        return list(files)

    # ---- Index Loading ----

    def _load_word_data(self, filepath):
        """
        Load all entries from an alphabet file into a dict.
        Returns: { word: [ {relevant_url, origin_url, depth, frequency}, ... ] }
        """
        data = {}
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    parts = line.split(" ", 4)
                    if len(parts) >= 5:
                        word, rel_url, origin_url, depth_s, freq_s = parts
                        try:
                            entry = {
                                "relevant_url": rel_url,
                                "origin_url": origin_url,
                                "depth": int(depth_s),
                                "frequency": int(freq_s),
                            }
                            data.setdefault(word, []).append(entry)
                        except ValueError:
                            continue
        except FileNotFoundError:
            pass
        return data

    # ---- Matching ----

    def _find_word_matches(self, query_word, word_data):
        """
        Find matching words using key-based lookup with suffix trimming.
        Short words (<3 chars): exact match only.
        Longer words: try progressively shorter prefixes.
        """
        matches = set()
        qw = query_word.lower()

        if len(qw) < 3:
            if qw in word_data:
                matches.add(qw)
            return matches

        # Check progressively shorter prefixes (full word first)
        for i in range(len(qw), 2, -1):
            prefix = qw[:i]
            if prefix in word_data:
                matches.add(prefix)

        return matches

    # ---- Scoring ----

    def _calculate_score(self, query_word, matched_word, entry):
        """
        Calculate relevance score.

        Formula:
          Exact match:   score = (freq × 10) + 1000 - (depth × 5)
          Partial match:  score = (freq × 10) + 500 × (match_ratio) - (depth × 5)
        """
        score = entry["frequency"] * 10

        if query_word.lower() == matched_word.lower():
            score += 1000  # exact match bonus
        else:
            ratio = len(matched_word) / len(query_word)
            score += int(500 * ratio)

        score -= entry["depth"] * 5

        return max(score, 0)

    # ---- Per-File Search ----

    def _search_in_file(self, filepath, query_words):
        """Search a single alphabet file for all relevant query words."""
        results = []
        word_data = self._load_word_data(filepath)
        letter = os.path.basename(filepath).split(".")[0].lower()

        for qw in query_words:
            if not qw.startswith(letter):
                continue

            for matched_word in self._find_word_matches(qw, word_data):
                for entry in word_data.get(matched_word, []):
                    score = self._calculate_score(qw, matched_word, entry)
                    if score > 0:
                        results.append(
                            {
                                "word": matched_word,
                                "relevant_url": entry["relevant_url"],
                                "origin_url": entry["origin_url"],
                                "depth": entry["depth"],
                                "frequency": entry["frequency"],
                                "relevance_score": score,
                            }
                        )
        return results

    # ---- Main Search ----

    def search(self, query, page_limit=10, page_offset=0, sort_by="relevance"):
        """
        Search the index and return paginated results.

        Args:
            query:       free-text search query
            page_limit:  results per page
            page_offset: starting offset
            sort_by:     "relevance" | "frequency" | "depth"

        Returns dict with keys: results, total_results, query_words, files_searched
        """
        try:
            query_words = self._normalize_query(query)
            if not query_words:
                return {"results": [], "total_results": 0, "message": "No valid search terms"}

            files = self._get_alphabet_files(query_words)
            if not files:
                return {"results": [], "total_results": 0, "message": "No indexed content"}

            # Collect results from all relevant files
            all_results = []
            for fp in files:
                all_results.extend(self._search_in_file(fp, query_words))

            # De-duplicate by URL (keep highest score)
            unique = {}
            for r in all_results:
                url = r["relevant_url"]
                if url not in unique or r["relevance_score"] > unique[url]["relevance_score"]:
                    unique[url] = r
            results = list(unique.values())

            # Sort
            if sort_by == "frequency":
                results.sort(key=lambda x: x["frequency"], reverse=True)
            elif sort_by == "depth":
                results.sort(key=lambda x: x["depth"])
            else:
                results.sort(key=lambda x: x["relevance_score"], reverse=True)

            total = len(results)
            page = results[page_offset : page_offset + page_limit]

            return {
                "results": page,
                "total_results": total,
                "query_words": query_words,
                "files_searched": len(files),
            }

        except Exception as exc:
            return {"error": f"Search error: {exc}"}

    # ---- Random Word (I'm Feeling Lucky) ----

    def get_random_word(self):
        """Pick a random word from the index for discovery."""
        try:
            files = []
            if os.path.exists(self.storage_dir):
                files = [
                    os.path.join(self.storage_dir, f)
                    for f in os.listdir(self.storage_dir)
                    if f.endswith(".data")
                ]
            if not files:
                return {"error": "No words in database"}

            data = self._load_word_data(random.choice(files))
            if not data:
                return {"error": "No words in selected file"}

            return {"word": random.choice(list(data.keys()))}

        except Exception as exc:
            return {"error": f"Random word error: {exc}"}


# ---- Module-level singleton ----

search_service = SearchService()


def search_words(query, page_limit=10, page_offset=0, sort_by="relevance"):
    return search_service.search(query, page_limit, page_offset, sort_by)


def get_random_word():
    return search_service.get_random_word()
