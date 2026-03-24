import html.parser
import urllib.parse


class HTMLContentParser(html.parser.HTMLParser):
    """
    Custom HTML parser using Python's native html.parser module.
    Extracts visible text content and hyperlinks from HTML documents.
    Filters out script/style content and non-HTTP links.
    """

    # Tags whose content should be ignored (not visible text)
    IGNORED_TAGS = frozenset(["script", "style", "noscript", "svg", "math"])

    def __init__(self):
        super().__init__()
        self._links = []
        self._text_parts = []
        self._ignore_depth = 0  # Track nested ignored tags

    def handle_starttag(self, tag, attrs):
        tag_lower = tag.lower()

        # Track entry into ignored sections
        if tag_lower in self.IGNORED_TAGS:
            self._ignore_depth += 1

        # Extract href from anchor tags
        if tag_lower == "a":
            for attr_name, attr_value in attrs:
                if attr_name.lower() == "href" and attr_value:
                    cleaned = attr_value.strip()
                    if cleaned and not cleaned.startswith(("#", "javascript:", "mailto:", "tel:")):
                        self._links.append(cleaned)

    def handle_endtag(self, tag):
        if tag.lower() in self.IGNORED_TAGS:
            self._ignore_depth = max(0, self._ignore_depth - 1)

    def handle_data(self, data):
        if self._ignore_depth == 0:
            stripped = data.strip()
            if stripped:
                self._text_parts.append(stripped)

    def handle_entityref(self, name):
        """Handle named character references like &amp;"""
        if self._ignore_depth == 0:
            try:
                char = chr(html.parser.name2codepoint.get(name, 0))
                if char and char.strip():
                    self._text_parts.append(char)
            except (ValueError, KeyError):
                pass

    def get_text(self):
        """Return all extracted visible text joined by spaces."""
        return " ".join(self._text_parts)

    def get_links(self):
        """Return all extracted href values."""
        return list(self._links)

    def reset(self):
        """Reset parser state for reuse."""
        super().reset()
        self._links = []
        self._text_parts = []
        self._ignore_depth = 0


def parse_html_content(html_content, base_url):
    """
    Parse HTML content and extract visible text and absolute URLs.

    Uses Python's native html.parser — no external libraries.

    Args:
        html_content (str): Raw HTML string to parse.
        base_url (str): Base URL for resolving relative links.

    Returns:
        tuple: (cleaned_text: str, absolute_urls: list[str])
    """
    parser = HTMLContentParser()

    try:
        parser.feed(html_content)
    except Exception:
        # Gracefully handle malformed HTML
        pass

    text = parser.get_text()

    # Resolve relative URLs to absolute and deduplicate
    seen_urls = set()
    absolute_urls = []

    for link in parser.get_links():
        try:
            full_url = urllib.parse.urljoin(base_url, link)
            # Strip fragments for deduplication
            parsed = urllib.parse.urlparse(full_url)
            clean_url = urllib.parse.urlunparse(
                (parsed.scheme, parsed.netloc, parsed.path, parsed.params, parsed.query, "")
            )

            if clean_url.startswith(("http://", "https://")) and clean_url not in seen_urls:
                seen_urls.add(clean_url)
                absolute_urls.append(clean_url)
        except Exception:
            continue

    return text, absolute_urls
