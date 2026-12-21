"""Tiny cached JSON HTTP client built on the standard library."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import USER_AGENT


class HttpClient:
    """GET JSON over HTTP with an on-disk cache and bounded retries.

    Every response is cached under ``cache_dir`` keyed by the URL hash, so
    re-running an ingest is free and reproducible offline.
    """

    def __init__(
        self,
        cache_dir: Path,
        timeout: float = 30.0,
        retries: int = 3,
        pause: float = 1.5,
    ) -> None:
        self.cache_dir = cache_dir
        self.timeout = timeout
        self.retries = retries
        self.pause = pause
        self._lock = threading.Lock()
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def get_json(self, url: str, allow_404: bool = False, cache: bool = True) -> dict | None:
        """Fetch ``url`` as JSON, returning a cached copy when available.

        When ``allow_404`` is set, a 404 response yields ``None`` instead of
        raising, which callers use for optional resources such as per-game odds.
        When ``cache`` is false the response is neither read from nor written
        to the disk cache (used for large payloads we only extract fields from).
        """
        path = self._cache_path(url)
        if cache and path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                path.unlink(missing_ok=True)

        last_error: Exception | None = None
        for attempt in range(self.retries):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                if cache:
                    with self._lock:
                        tmp = path.with_suffix(".tmp")
                        tmp.write_text(json.dumps(payload), encoding="utf-8")
                        tmp.replace(path)
                return payload
            except urllib.error.HTTPError as exc:
                if exc.code == 404 and allow_404:
                    return None
                last_error = exc
                if exc.code in (400, 401, 403, 404):
                    raise
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
            time.sleep(self.pause * (attempt + 1))

        raise RuntimeError(f"GET failed after {self.retries} attempts: {url}") from last_error
