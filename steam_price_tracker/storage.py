"""Persistence layer for app metadata, latest prices and email-alert dedup state."""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Mapping, Optional

from .models import AppInfo, PriceOverview, _utcnow_iso


class _JsonFile:
    """Shared JSON-document read/write with atomic replace.

    The whole document is rewritten on each save, which is fine for the modest
    number of apps this tracker targets.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> dict:
        if not self.path.exists():
            return {}
        with self.path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def write(self, raw: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(raw, fh, indent=2, sort_keys=True)
            fh.write("\n")
        tmp.replace(self.path)


# --------------------------------------------------------------------------- #
# App metadata
# --------------------------------------------------------------------------- #
class AppInfoStore(ABC):
    """Abstract store of app-specific metadata, keyed by app id."""

    @abstractmethod
    def has(self, app_id: int) -> bool:
        """Whether metadata for ``app_id`` has ever been stored."""

    @abstractmethod
    def get(self, app_id: int) -> Optional[AppInfo]:
        """Return stored :class:`AppInfo` for ``app_id`` or ``None``."""

    @abstractmethod
    def save(self, info: AppInfo) -> None:
        """Persist ``info`` for its app id."""


class JsonAppInfoStore(AppInfoStore):
    """Stores app metadata in a single JSON file, keyed by app id.

    File shape::

        {"2399830": {"name": "ARK: Survival Ascended", "fetched_at": "..."}}
    """

    def __init__(self, path: str | Path = "data/apps.json") -> None:
        self._file = _JsonFile(path)

    @property
    def path(self) -> Path:
        return self._file.path

    def has(self, app_id: int) -> bool:
        return str(app_id) in self._file.load()

    def get(self, app_id: int) -> Optional[AppInfo]:
        entry = self._file.load().get(str(app_id))
        return AppInfo.from_dict(app_id, entry) if entry else None

    def save(self, info: AppInfo) -> None:
        raw = self._file.load()
        raw[str(info.app_id)] = info.to_dict()
        self._file.write(raw)


# --------------------------------------------------------------------------- #
# Latest prices
# --------------------------------------------------------------------------- #
class PriceStore(ABC):
    """Abstract store of the latest fetched price per app id (no history)."""

    @abstractmethod
    def save_many(
        self, prices: Mapping[int, PriceOverview], names: Mapping[int, str]
    ) -> None:
        """Replace the entries of the apps in ``prices``; leave all others as they are."""


class JsonPriceStore(PriceStore):
    """Stores the latest prices in a single JSON file, keyed by app id.

    An app whose fetch failed is simply not passed to :meth:`save_many`, so its
    older entry stays, with the ``fetched_at`` of when it was still true.

    File shape::

        {"2399830": {"name": "ARK: Survival Ascended", "final": 2249,
                     "initial": 4499, "discount_percent": 50,
                     "final_formatted": "$22.49", "fetched_at": "..."}}
    """

    def __init__(self, path: str | Path = "data/prices.json") -> None:
        self._file = _JsonFile(path)

    @property
    def path(self) -> Path:
        return self._file.path

    def save_many(
        self, prices: Mapping[int, PriceOverview], names: Mapping[int, str]
    ) -> None:
        if not prices:
            return
        raw = self._file.load()
        fetched_at = _utcnow_iso()
        for app_id, price in prices.items():
            raw[str(app_id)] = {
                "name": names.get(app_id, str(app_id)),
                "final": price.final,
                "initial": price.initial,
                "discount_percent": price.discount_percent,
                "final_formatted": price.final_formatted,
                "fetched_at": fetched_at,
            }
        self._file.write(raw)


# --------------------------------------------------------------------------- #
# Alert delivery state (dedup)
# --------------------------------------------------------------------------- #
class AlertStateStore(ABC):
    """Abstract record of when each app was last alerted-on, for dedup."""

    @abstractmethod
    def last_emailed(self, app_id: int) -> Optional[str]:
        """Return the last date (``YYYY-MM-DD``) an email fired for ``app_id``."""

    @abstractmethod
    def mark_emailed(self, app_id: int, date: str) -> None:
        """Record that an email fired for ``app_id`` on ``date``."""


class JsonAlertStateStore(AlertStateStore):
    """Stores last-emailed dates in a single JSON file, keyed by app id.

    File shape::

        {"2399830": {"last_emailed": "2026-08-06"}}
    """

    def __init__(self, path: str | Path = "data/alert_state.json") -> None:
        self._file = _JsonFile(path)

    @property
    def path(self) -> Path:
        return self._file.path

    def last_emailed(self, app_id: int) -> Optional[str]:
        entry = self._file.load().get(str(app_id))
        return entry.get("last_emailed") if entry else None

    def mark_emailed(self, app_id: int, date: str) -> None:
        raw = self._file.load()
        raw[str(app_id)] = {"last_emailed": date}
        self._file.write(raw)
