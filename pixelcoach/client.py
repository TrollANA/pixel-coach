"""Small Riot API client with rate limiting, retries and an on-disk cache."""
from __future__ import annotations

import json
import os
import time
from collections import deque
from pathlib import Path
from urllib.parse import quote

import requests

CACHE_DIR = Path("cache")


class RateLimiter:
    """Respects development/personal key limits: 20 req/1s and 100 req/120s."""

    def __init__(self, limits=((20, 1.0), (100, 120.0))):
        self.limits = limits
        self.calls: deque[float] = deque()

    def wait(self) -> None:
        while True:
            now = time.monotonic()
            longest = max(w for _, w in self.limits)
            while self.calls and now - self.calls[0] > longest:
                self.calls.popleft()
            sleep_for = 0.0
            for count, window in self.limits:
                recent = [t for t in self.calls if now - t <= window]
                if len(recent) >= count:
                    sleep_for = max(sleep_for, window - (now - recent[0]) + 0.05)
            if sleep_for <= 0:
                self.calls.append(now)
                return
            time.sleep(sleep_for)


class RiotClient:
    def __init__(self, api_key: str, platform: str = "na1", region: str = "americas"):
        if not api_key or "paste" in api_key:
            raise SystemExit("Set RIOT_API_KEY in .env (see .env.example).")
        self.session = requests.Session()
        self.session.headers["X-Riot-Token"] = api_key
        self.platform = platform
        self.region = region
        self.limiter = RateLimiter()

    @classmethod
    def from_env(cls) -> "RiotClient":
        from dotenv import load_dotenv

        load_dotenv()
        return cls(
            os.getenv("RIOT_API_KEY", ""),
            os.getenv("PLATFORM", "na1"),
            os.getenv("REGION", "americas"),
        )

    # ---- low level -------------------------------------------------------
    def _get(self, host: str, path: str, params: dict | None = None):
        url = f"https://{host}.api.riotgames.com{path}"
        for attempt in range(5):
            self.limiter.wait()
            r = self.session.get(url, params=params, timeout=20)
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", "5")))
                continue
            if r.status_code in (500, 502, 503, 504):
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 403:
                raise SystemExit("403 from Riot API: your key is invalid or expired. Regenerate it.")
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"Gave up on {url}")

    def _cached(self, key: str, fetch):
        path = CACHE_DIR / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        data = fetch()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return data

    # ---- endpoints -------------------------------------------------------
    def account_by_riot_id(self, riot_id: str) -> dict:
        name, tag = riot_id.split("#", 1)
        return self._cached(
            f"account/{name}_{tag}".lower(),
            lambda: self._get(
                self.region,
                f"/riot/account/v1/accounts/by-riot-id/{quote(name)}/{quote(tag)}",
            ),
        )

    def ranked_entries(self, puuid: str) -> list[dict]:
        # not cached: rank changes
        return self._get(self.platform, f"/lol/league/v4/entries/by-puuid/{puuid}")

    def match_ids(self, puuid: str, count: int = 20, queue: int | None = None, start: int = 0) -> list[str]:
        params = {"start": start, "count": min(count, 100), "type": "ranked"}
        if queue:
            params["queue"] = queue
        return self._get(self.region, f"/lol/match/v5/matches/by-puuid/{puuid}/ids", params)

    def match(self, match_id: str) -> dict:
        return self._cached(f"match/{match_id}", lambda: self._get(self.region, f"/lol/match/v5/matches/{match_id}"))

    def timeline(self, match_id: str) -> dict:
        return self._cached(
            f"timeline/{match_id}",
            lambda: self._get(self.region, f"/lol/match/v5/matches/{match_id}/timeline"),
        )
