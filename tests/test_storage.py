"""Tests for the latest-prices store and the CLI run that fills it."""
from __future__ import annotations

import json
from pathlib import Path

from steam_price_tracker import AppInfo, JsonPriceStore, PriceOverview, __main__ as cli
from steam_price_tracker.exceptions import SteamAPIError

ARK, EVOLVED = 2399830, 346110
FULL = PriceOverview("USD", 4499, 4499, 0, "$44.99")
SALE = PriceOverview("USD", 4499, 2249, 50, "$22.49", "$44.99")


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_price_entry_shape(tmp_path: Path):
    path = tmp_path / "data" / "prices.json"  # the directory does not exist yet
    JsonPriceStore(path).save_many({ARK: SALE}, {ARK: "ARK: Survival Ascended"})

    entry = _read(path)[str(ARK)]
    assert entry.pop("fetched_at")
    assert entry == {
        "name": "ARK: Survival Ascended",
        "final": 2249,
        "initial": 4499,
        "discount_percent": 50,
        "final_formatted": "$22.49",
    }


def test_other_entries_are_kept(tmp_path: Path):
    path = tmp_path / "prices.json"
    store = JsonPriceStore(path)
    store.save_many({ARK: FULL, EVOLVED: SALE}, {})
    before = _read(path)

    store.save_many({ARK: SALE}, {})

    after = _read(path)
    assert after[str(ARK)]["final"] == 2249
    assert after[str(EVOLVED)] == before[str(EVOLVED)]


def test_nothing_fetched_leaves_the_file_alone(tmp_path: Path):
    path = tmp_path / "prices.json"
    JsonPriceStore(path).save_many({}, {})
    assert not path.exists()


def test_cli_saves_prices_and_keeps_the_old_one_on_failure(tmp_path: Path, monkeypatch):
    failing: set[int] = set()

    class Source:
        def __init__(self, **_):
            pass

        def fetch_price(self, app_id):
            if app_id in failing:
                raise SteamAPIError("down")
            return FULL

        def fetch_app_info(self, app_id):
            return AppInfo(app_id=app_id, name=f"Game {app_id}")

    monkeypatch.setattr("steam_price_tracker.tracker.SteamStoreClient", Source)
    monkeypatch.setattr(cli.config, "alert_thresholds", lambda: {})
    prices = tmp_path / "prices.json"
    argv = [str(ARK), str(EVOLVED), "--prices-path", str(prices),
            "--app-info-path", str(tmp_path / "apps.json"),
            "--alert-state-path", str(tmp_path / "alerts.json")]

    assert cli.main(argv) == 0
    first = _read(prices)
    failing.add(EVOLVED)
    assert cli.main(argv) == 0
    second = _read(prices)

    assert first[str(ARK)]["name"] == f"Game {ARK}"
    assert second[str(EVOLVED)] == first[str(EVOLVED)]
    assert second[str(ARK)]["fetched_at"] > first[str(ARK)]["fetched_at"]
