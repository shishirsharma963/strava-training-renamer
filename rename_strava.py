#!/usr/bin/env python3
"""Automatically rename Strava run uploads to `<title_prefix> W#D#`.

Uses only the Python 3 standard library (zero pip dependencies).
Reads defaults from `config.json` in the repo root, with env/CLI overrides.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TOKEN_URL = "https://www.strava.com/oauth/token"
ACTIVITIES_URL = "https://www.strava.com/api/v3/athlete/activities"
ACTIVITY_URL_TEMPLATE = "https://www.strava.com/api/v3/activities/{activity_id}"

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.json"

RUN_SPORT_TYPES = {"Run", "TrailRun", "VirtualRun"}
DEFAULT_STRAVA_TITLES = {
    "Run",
    "Morning Run",
    "Lunch Run",
    "Afternoon Run",
    "Evening Run",
    "Night Run",
    "Trail Run",
    "Morning Trail Run",
    "Lunch Trail Run",
    "Afternoon Trail Run",
    "Evening Trail Run",
    "Night Trail Run",
    "Virtual Run",
    "Morning Virtual Run",
    "Lunch Virtual Run",
    "Afternoon Virtual Run",
    "Evening Virtual Run",
    "Night Virtual Run",
    "Treadmill Run",
}


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load training block settings from config.json."""
    with config_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {config_path}")
    return data


def parse_local_activity_date(start_date_local: str) -> date:
    """Extract the YYYY-MM-DD local calendar date from Strava's start_date_local."""
    if not start_date_local or len(start_date_local) < 10:
        raise ValueError(f"Invalid start_date_local: {start_date_local!r}")
    return date.fromisoformat(start_date_local[:10])


def compute_block_title(
    activity_date: date,
    start_date: date,
    end_date: date,
    prefix: str,
) -> str | None:
    """Return `<prefix> W#D#` if activity_date is within [start_date, end_date], else None."""
    if activity_date < start_date or activity_date > end_date:
        return None
    delta_days = (activity_date - start_date).days
    week = (delta_days // 7) + 1
    day = (delta_days % 7) + 1
    return f"{prefix} W{week}D{day}"


def is_run_activity(activity: dict[str, Any]) -> bool:
    """Return True if the Strava activity is a run."""
    sport_type = activity.get("sport_type") or activity.get("type") or ""
    return sport_type in RUN_SPORT_TYPES


def should_rename_activity(
    activity: dict[str, Any],
    start_date: date,
    end_date: date,
    prefix: str,
    rename_all: bool = False,
) -> str | None:
    """Return the new title if the activity should be renamed, or None to skip.

    By default, only renames Strava's auto-generated default titles (e.g. 'Morning Run')
    so custom titles are preserved.
    """
    if not is_run_activity(activity):
        return None

    start_date_local = activity.get("start_date_local", "")
    try:
        activity_date = parse_local_activity_date(start_date_local)
    except ValueError:
        return None

    target_title = compute_block_title(
        activity_date, start_date=start_date, end_date=end_date, prefix=prefix
    )
    if not target_title:
        return None

    current_name = (activity.get("name") or "").strip()
    if current_name == target_title or current_name.startswith(f"{prefix} W"):
        return None

    if not rename_all and current_name not in DEFAULT_STRAVA_TITLES:
        return None

    return target_title


def _mask_ci_secret(value: str | None) -> None:
    """Register a runtime secret with GitHub Actions log masking."""
    if value and os.getenv("GITHUB_ACTIONS") == "true":
        print(f"::add-mask::{value}", flush=True)


def _http_json(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    timeout: int = 20,
) -> Any:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"HTTP {exc.code} for {method} {url}: {body}") from exc


def refresh_access_token(
    client_id: str, client_secret: str, refresh_token: str
) -> tuple[str, str | None]:
    """Exchange a Strava refresh token for a fresh access token."""
    payload = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }
    ).encode("utf-8")
    resp = _http_json(
        TOKEN_URL,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data=payload,
    )
    access_token = resp.get("access_token")
    new_refresh = resp.get("refresh_token")
    _mask_ci_secret(access_token)
    _mask_ci_secret(new_refresh)
    if not access_token:
        keys = sorted(resp.keys()) if isinstance(resp, dict) else []
        raise RuntimeError(f"No access_token in Strava token response (keys={keys})")
    return access_token, new_refresh


def list_recent_activities(
    access_token: str, after_epoch: int, per_page: int = 50
) -> list[dict[str, Any]]:
    """Fetch athlete activities after the given Unix timestamp."""
    activities: list[dict[str, Any]] = []
    page = 1
    while True:
        query = urllib.parse.urlencode(
            {"after": after_epoch, "per_page": per_page, "page": page}
        )
        batch = _http_json(
            f"{ACTIVITIES_URL}?{query}",
            method="GET",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if not batch:
            break
        activities.extend(batch)
        if len(batch) < per_page:
            break
        page += 1
    return activities


def update_activity_name(
    access_token: str, activity_id: int, new_name: str
) -> dict[str, Any]:
    """Rename a Strava activity via PUT /api/v3/activities/{id}."""
    url = ACTIVITY_URL_TEMPLATE.format(activity_id=activity_id)
    body = json.dumps({"name": new_name}).encode("utf-8")
    return _http_json(
        url,
        method="PUT",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        data=body,
    )


def persist_rotated_refresh_token(
    new_refresh_token: str,
    repo: str | None = None,
    gh_token: str | None = None,
) -> bool:
    """Persist a rotated Strava refresh token back to GitHub Actions secrets (optional)."""
    repo = (repo or os.getenv("GITHUB_REPOSITORY", "")).strip()
    gh_token = (gh_token or os.getenv("GH_SECRETS_TOKEN", "")).strip()
    if not (repo and gh_token):
        return False

    _mask_ci_secret(new_refresh_token)
    env = os.environ.copy()
    env["GH_TOKEN"] = gh_token
    try:
        subprocess.run(
            ["gh", "secret", "set", "STRAVA_REFRESH_TOKEN", "--repo", repo],
            input=new_refresh_token,
            text=True,
            env=env,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise RuntimeError(
            f"Failed to persist rotated STRAVA_REFRESH_TOKEN to {repo}: {detail.strip()}"
        ) from exc
    return True


def sync_activity_names(
    client_id: str,
    client_secret: str,
    refresh_token: str,
    start_date: date,
    end_date: date,
    prefix: str,
    lookback_days: int = 7,
    backfill: bool = False,
    dry_run: bool = False,
) -> list[tuple[int, str, str]]:
    """Fetch recent runs and rename any matching default-titled runs."""
    access_token, new_refresh = refresh_access_token(
        client_id, client_secret, refresh_token
    )
    if new_refresh and new_refresh != refresh_token:
        if persist_rotated_refresh_token(new_refresh):
            print("[INFO] Strava rotated refresh_token; updated STRAVA_REFRESH_TOKEN secret.")
        else:
            print(
                "[WARN] Strava rotated your refresh_token, but GH_SECRETS_TOKEN is not set. "
                "Update STRAVA_REFRESH_TOKEN manually in GitHub Secrets if future runs fail.",
                file=sys.stderr,
            )

    if backfill:
        after_dt = datetime(
            start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc
        ) - timedelta(days=1)
    else:
        after_dt = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    after_epoch = int(after_dt.timestamp())

    activities = list_recent_activities(access_token, after_epoch=after_epoch)
    renamed: list[tuple[int, str, str]] = []

    for act in activities:
        new_title = should_rename_activity(
            act, start_date=start_date, end_date=end_date, prefix=prefix
        )
        if not new_title:
            continue

        act_id = int(act["id"])
        old_name = (act.get("name") or "").strip()
        if dry_run:
            print(f"[DRY RUN] Would rename {act_id}: {old_name!r} -> {new_title!r}")
        else:
            update_activity_name(access_token, act_id, new_title)
            print(f"[RENAMED] {act_id}: {old_name!r} -> {new_title!r}")
            time.sleep(0.25)
        renamed.append((act_id, old_name, new_title))

    if not renamed:
        print("No runs needed renaming.")
    return renamed


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(
        description="Auto-rename Strava runs to `<title_prefix> W#D#`."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=_env_bool("DRY_RUN", False),
        help="Preview renames without modifying Strava.",
    )
    parser.add_argument(
        "--backfill",
        action="store_true",
        default=_env_bool("BACKFILL", False),
        help="Check all runs since config.json start_date.",
    )
    parser.add_argument(
        "--lookback-days",
        type=int,
        default=int(os.getenv("LOOKBACK_DAYS", str(cfg.get("lookback_days", 7)))),
        help="Days to look back when not backfilling.",
    )
    args = parser.parse_args()

    client_id = os.getenv("STRAVA_CLIENT_ID", "").strip()
    client_secret = os.getenv("STRAVA_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("STRAVA_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh_token):
        print(
            "Error: STRAVA_CLIENT_ID, STRAVA_CLIENT_SECRET, and STRAVA_REFRESH_TOKEN "
            "must be set in the environment.",
            file=sys.stderr,
        )
        return 1

    prefix = os.getenv("TITLE_PREFIX", str(cfg["title_prefix"])).strip()
    start_date = date.fromisoformat(os.getenv("PLAN_START_DATE", str(cfg["start_date"])))
    end_date = date.fromisoformat(os.getenv("PLAN_END_DATE", str(cfg["end_date"])))

    sync_activity_names(
        client_id=client_id,
        client_secret=client_secret,
        refresh_token=refresh_token,
        start_date=start_date,
        end_date=end_date,
        prefix=prefix,
        lookback_days=args.lookback_days,
        backfill=args.backfill,
        dry_run=args.dry_run,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
