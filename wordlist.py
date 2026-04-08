"""
wordlist.py — Download, parse, and cache the Wiktionary Latin word list.

Source: https://kaikki.org/dictionary/Latin/kaikki.org-dictionary-Latin.json
Format: Newline-delimited JSON; each line is one entry with 'word' and 'forms'.
Cache:  ocr-app/data/latin_words.txt (one lowercase form per line)

Graceful degradation: if the download fails, returns an empty frozenset.
All callers treat an empty set as "word list unavailable — skip validation."
"""

import json
import logging
import os
import urllib.request

logger = logging.getLogger(__name__)

_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
_CACHE_FILE = os.path.join(_DATA_DIR, "latin_words.txt")
_SOURCE_URL = "https://kaikki.org/dictionary/Latin/kaikki.org-dictionary-Latin.jsonl"

_latin_words = None  # type: frozenset | None


def ensure_latin_wordlist() -> None:
    """Download and parse kaikki.org JSON if cache is missing.

    Saves one lowercase word/form per line to ocr-app/data/latin_words.txt.
    Safe to call from a background thread; no-ops if cache already exists.
    """
    if os.path.exists(_CACHE_FILE):
        return

    os.makedirs(_DATA_DIR, exist_ok=True)
    print("Downloading Latin word list…", flush=True)
    logger.info("Downloading Latin word list from %s", _SOURCE_URL)

    try:
        req = urllib.request.Request(
            _SOURCE_URL,
            headers={"User-Agent": "ocr-app/1.0 (Latin wordlist cache)"},
        )
        words: set = set()
        with urllib.request.urlopen(req, timeout=120) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8").strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                # Add the headword
                w = entry.get("word", "")
                if w:
                    words.add(w.lower())
                # Add all inflected forms
                for form in entry.get("forms", []):
                    f = form.get("form", "")
                    if f and f != "-":
                        words.add(f.lower())

        with open(_CACHE_FILE, "w", encoding="utf-8") as fh:
            fh.write("\n".join(sorted(words)))

        print(f"Latin word list cached ({len(words):,} words).", flush=True)
        logger.info("Latin word list cached (%d words).", len(words))

    except Exception as exc:
        logger.warning("Could not download Latin word list: %s", exc)
        print(f"Warning: Latin word list unavailable ({exc}).", flush=True)


def get_latin_words() -> frozenset:
    """Lazy-load the cached word list into memory.

    Returns a frozenset for O(1) membership lookup.
    Returns an empty frozenset if the cache is missing or unreadable
    (callers treat this as "validation disabled").
    """
    global _latin_words
    if _latin_words is not None:
        return _latin_words

    if not os.path.exists(_CACHE_FILE):
        # Attempt a synchronous download (first call with no background thread)
        ensure_latin_wordlist()

    if not os.path.exists(_CACHE_FILE):
        logger.warning("Latin word list cache not found; validation disabled.")
        _latin_words = frozenset()
        return _latin_words

    try:
        with open(_CACHE_FILE, "r", encoding="utf-8") as fh:
            _latin_words = frozenset(line.strip() for line in fh if line.strip())
        logger.info("Latin word list loaded (%d words).", len(_latin_words))
        return _latin_words
    except OSError as exc:
        logger.warning("Could not read Latin word list cache: %s", exc)
        _latin_words = frozenset()
        return _latin_words


def is_latin_word(w: str) -> bool:
    """Return True if w (case-insensitive) is in the Latin word list."""
    return w.lower() in get_latin_words()
