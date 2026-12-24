#!/usr/bin/env python3
"""Local macOS Apple Podcasts sync agent for Itera.

Reads the local Apple Podcasts Core Data SQLite database safely (by copying the
database and its WAL/SHM sidecar files to a temporary directory and opening the
copy read-only) and pushes listening progress and completed episodes to Itera.

Zero external dependencies: uses Python 3.11+ standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

SCRIPT_VERSION = "1.0.0"
CORE_DATA_EPOCH_OFFSET = 978307200  # 2001-01-01T00:00:00Z
DEFAULT_DB_PATH = (
    Path.home()
    / "Library"
    / "Group Containers"
    / "243LU875E5.groups.com.apple.podcasts"
    / "Documents"
    / "MTLibrary.sqlite"
)
DEFAULT_CONFIG_DIR = Path.home() / ".config" / "itera-podcast-sync"
DEFAULT_ENV_FILE = DEFAULT_CONFIG_DIR / "config.env"
DEFAULT_STATE_FILE = DEFAULT_CONFIG_DIR / "state.json"
DEFAULT_LOOKBACK_DAYS = 365
DEFAULT_BATCH_SIZE = 200
MAX_BATCH_SIZE = 500
DESCRIPTION_MAX_LENGTH = 800
WATERMARK_OVERLAP = timedelta(hours=1)
HTTP_TIMEOUT_SECONDS = 30

KNOWN_PODCAST_COLUMNS: tuple[str, ...] = (
    "Z_PK",
    "ZTITLE",
    "ZAUTHOR",
    "ZCATEGORY",
    "ZFEEDURL",
    "ZSTORECOLLECTIONID",
    "ZWEBPAGEURL",
    "ZIMAGEURL",
)

KNOWN_EPISODE_COLUMNS: tuple[str, ...] = (
    "Z_PK",
    "ZPODCAST",
    "ZGUID",
    "ZUUID",
    "ZSTORETRACKID",
    "ZTITLE",
    "ZCLEANEDTITLE",
    "ZAUTHOR",
    "ZITEMDESCRIPTION",
    "ZITEMDESCRIPTIONWITHOUTHTML",
    "ZDURATION",
    "ZPLAYHEAD",
    "ZPLAYCOUNT",
    "ZPLAYSTATE",
    "ZHASBEENPLAYED",
    "ZLASTDATEPLAYED",
    "ZPUBDATE",
    "ZWEBPAGEURL",
    "ZENCLOSUREURL",
)

_BLOCK_TAGS = frozenset(
    {
        "p",
        "br",
        "div",
        "li",
        "tr",
        "td",
        "th",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "blockquote",
        "hr",
        "section",
        "article",
        "header",
        "footer",
    }
)
_IGNORED_TAGS = frozenset({"script", "style"})


class _HTMLStripper(HTMLParser):
    """Minimal stdlib HTML-to-plain-text converter."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._ignore_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in _IGNORED_TAGS:
            self._ignore_depth += 1
        elif tag_lower in _BLOCK_TAGS:
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in _IGNORED_TAGS and self._ignore_depth > 0:
            self._ignore_depth -= 1
        elif tag_lower in _BLOCK_TAGS:
            self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._ignore_depth == 0:
            self._parts.append(data)

    def get_text(self) -> str:
        return "".join(self._parts)


def clean_text(text: str | None, *, max_length: int | None = None) -> str | None:
    """Collapse whitespace and optionally truncate text."""
    if text is None:
        return None
    collapsed = " ".join(str(text).split())
    if not collapsed:
        return None
    if max_length is not None and len(collapsed) > max_length:
        return collapsed[:max_length].rstrip()
    return collapsed


def strip_html(raw_html: str | None, *, max_length: int = DESCRIPTION_MAX_LENGTH) -> str | None:
    """Strip HTML tags, collapse whitespace, and truncate."""
    if not raw_html:
        return None
    parser = _HTMLStripper()
    parser.feed(str(raw_html))
    parser.close()
    return clean_text(parser.get_text(), max_length=max_length)


def core_data_to_datetime(value: Any) -> datetime | None:
    """Convert an Apple Core Data timestamp (seconds since 2001-01-01 UTC) to datetime."""
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric):
        return None
    unix_ts = numeric + CORE_DATA_EPOCH_OFFSET
    try:
        return datetime.fromtimestamp(unix_ts, tz=timezone.utc).replace(microsecond=0)
    except (OverflowError, OSError, ValueError):
        return None


def core_data_to_iso(value: Any) -> str | None:
    """Convert an Apple Core Data timestamp to an ISO-8601 UTC string."""
    dt = core_data_to_datetime(value)
    return dt.isoformat() if dt is not None else None


def parse_iso_datetime(value: str | None) -> datetime | None:
    """Parse an ISO-8601 datetime string into a UTC-aware datetime."""
    if not value:
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(numeric):
        return default
    return int(round(numeric))


def _optional_positive_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric) or numeric <= 0:
        return None
    return int(round(numeric))


def _non_zero_id(value: Any) -> str | None:
    text = _clean_str(value)
    if text is None or text == "0":
        return None
    return text


MAX_EXTERNAL_ID_LENGTH = 255
MAX_SHOW_TITLE_LENGTH = 300
MAX_EPISODE_TITLE_LENGTH = 500
MAX_CREATOR_LENGTH = 250
MAX_URL_LENGTH = 1000


def _pick_safe_url(*candidates: str | None) -> str | None:
    """Return the first http(s) URL candidate that fits within MAX_URL_LENGTH."""
    for candidate in candidates:
        if not candidate:
            continue
        cleaned = candidate.strip()
        if not cleaned or len(cleaned) > MAX_URL_LENGTH:
            continue
        lower = cleaned.lower()
        if lower.startswith("http://") or lower.startswith("https://"):
            return cleaned
    return None


def build_external_id(
    *,
    zguid: Any,
    zstoretrackid: Any,
    zuuid: Any,
    show_title: str,
    episode_title: str,
) -> str:
    """Build a deterministic Apple Podcasts external_id within MAX_EXTERNAL_ID_LENGTH."""
    guid = _clean_str(zguid)
    if guid:
        prefixed = f"apple:{guid}"
        if len(prefixed) <= MAX_EXTERNAL_ID_LENGTH:
            return prefixed
        guid_digest = hashlib.sha256(guid.encode("utf-8")).hexdigest()[:32]
        return f"apple:guidhash:{guid_digest}"
    store_id = _non_zero_id(zstoretrackid)
    if store_id and len(f"apple:store:{store_id}") <= MAX_EXTERNAL_ID_LENGTH:
        return f"apple:store:{store_id}"
    ep_uuid = _clean_str(zuuid)
    if ep_uuid and len(f"apple:uuid:{ep_uuid}") <= MAX_EXTERNAL_ID_LENGTH:
        return f"apple:uuid:{ep_uuid}"
    digest = hashlib.sha256(f"{show_title}||{episode_title}".encode("utf-8")).hexdigest()[:24]
    return f"apple:hash:{digest}"


def build_show_id(
    *,
    zstorecollectionid: Any,
    feed_url: str | None,
    podcast_pk: Any,
) -> str | None:
    """Build a deterministic Apple Podcasts show_id."""
    store_col = _non_zero_id(zstorecollectionid)
    if store_col:
        return f"apple_show:{store_col}"
    if feed_url:
        digest = hashlib.sha256(feed_url.encode("utf-8")).hexdigest()[:16]
        return f"apple_show:feed:{digest}"
    if podcast_pk is not None:
        return f"apple_show:pk:{podcast_pk}"
    return None


def _get_table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    cursor = conn.execute(f"PRAGMA table_info({table_name})")
    return {str(row[1]).upper() for row in cursor.fetchall()}


def _copy_sqlite_bundle(db_path: Path, dest_dir: Path) -> Path:
    """Copy SQLite DB and optional -wal / -shm sidecar files into dest_dir."""
    if not db_path.exists():
        raise FileNotFoundError(f"Apple Podcasts database not found: {db_path}")

    dest_db = dest_dir / db_path.name
    shutil.copy2(db_path, dest_db)

    for suffix in ("-wal", "-shm"):
        sidecar = db_path.parent / f"{db_path.name}{suffix}"
        if sidecar.exists():
            shutil.copy2(sidecar, dest_dir / sidecar.name)

    return dest_db


def extract_episodes(db_path: Path) -> list[dict[str, Any]]:
    """Safely copy and extract played/in-progress episodes from MTLibrary.sqlite."""
    expanded_path = db_path.expanduser()

    with tempfile.TemporaryDirectory(prefix="itera-apple-podcasts-") as tmp_dir:
        copy_path = _copy_sqlite_bundle(expanded_path, Path(tmp_dir))
        uri = f"{copy_path.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        try:
            ep_cols = _get_table_columns(conn, "ZMTEPISODE")
            if not ep_cols:
                raise RuntimeError(
                    "ZMTEPISODE table not found in Apple Podcasts SQLite database."
                )

            pod_cols = _get_table_columns(conn, "ZMTPODCAST")
            can_join_podcast = bool(
                pod_cols and "ZPODCAST" in ep_cols and "Z_PK" in pod_cols
            )

            select_parts: list[str] = []
            for col in KNOWN_EPISODE_COLUMNS:
                if col in ep_cols:
                    select_parts.append(f"e.{col} AS ep_{col.lower()}")
            if can_join_podcast:
                for col in KNOWN_PODCAST_COLUMNS:
                    if col in pod_cols:
                        select_parts.append(f"p.{col} AS pod_{col.lower()}")

            if not select_parts:
                return []

            query = f"SELECT {', '.join(select_parts)} FROM ZMTEPISODE e"
            if can_join_podcast:
                query += " LEFT JOIN ZMTPODCAST p ON e.ZPODCAST = p.Z_PK"

            rows = conn.execute(query).fetchall()
        finally:
            conn.close()

    episodes: list[dict[str, Any]] = []
    for row in rows:
        row_dict = dict(row)
        normalized = _normalize_row(row_dict)
        if normalized is not None:
            episodes.append(normalized)

    episodes.sort(key=lambda ep: (ep.get("last_played_at") or "", ep["external_id"]))
    return episodes


def _normalize_row(row: dict[str, Any]) -> dict[str, Any] | None:
    """Convert a joined Core Data row into the Itera API episode payload or None."""
    last_played_iso = core_data_to_iso(row.get("ep_zlastdateplayed"))
    published_iso = core_data_to_iso(row.get("ep_zpubdate"))

    play_count = max(0, _safe_int(row.get("ep_zplaycount"), default=0))
    has_been_played = _safe_int(row.get("ep_zhasbeenplayed"), default=0)
    play_state_raw = row.get("ep_zplaystate")
    play_state = _safe_int(play_state_raw) if play_state_raw is not None else None
    playhead_seconds = max(0, _safe_int(row.get("ep_zplayhead"), default=0))

    is_completed = (
        (play_count >= 1)
        or (has_been_played == 1)
        or (play_state == 0 and (last_played_iso is not None or play_count > 0))
    )

    should_include = (
        is_completed
        or (playhead_seconds > 0)
        or (play_state == 1 and last_played_iso is not None)
    )
    if not should_include:
        return None

    show_title = (_clean_str(row.get("pod_ztitle")) or "Unknown Podcast")[:MAX_SHOW_TITLE_LENGTH]
    episode_title = (
        _clean_str(row.get("ep_ztitle"))
        or _clean_str(row.get("ep_zcleanedtitle"))
        or "Untitled Episode"
    )[:MAX_EPISODE_TITLE_LENGTH]
    raw_creator = _clean_str(row.get("ep_zauthor")) or _clean_str(row.get("pod_zauthor"))
    creator = raw_creator[:MAX_CREATOR_LENGTH] if raw_creator else None

    description = clean_text(
        row.get("ep_zitemdescriptionwithouthtml"),
        max_length=DESCRIPTION_MAX_LENGTH,
    )
    if description is None:
        description = strip_html(
            row.get("ep_zitemdescription"),
            max_length=DESCRIPTION_MAX_LENGTH,
        )

    ep_webpage = _clean_str(row.get("ep_zwebpageurl"))
    ep_enclosure = _clean_str(row.get("ep_zenclosureurl"))
    pod_webpage = _clean_str(row.get("pod_zwebpageurl"))
    pod_feed = _clean_str(row.get("pod_zfeedurl"))

    episode_url = _pick_safe_url(ep_webpage, ep_enclosure, pod_webpage)
    show_url = _pick_safe_url(pod_webpage, pod_feed)
    artwork_url = _pick_safe_url(_clean_str(row.get("pod_zimageurl")))

    category = _clean_str(row.get("pod_zcategory"))
    genres = [category] if category else []

    external_id = build_external_id(
        zguid=row.get("ep_zguid"),
        zstoretrackid=row.get("ep_zstoretrackid"),
        zuuid=row.get("ep_zuuid"),
        show_title=show_title,
        episode_title=episode_title,
    )
    show_id = build_show_id(
        zstorecollectionid=row.get("pod_zstorecollectionid"),
        feed_url=pod_feed,
        podcast_pk=row.get("pod_z_pk") if row.get("pod_z_pk") is not None else row.get("ep_zpodcast"),
    )

    return {
        "external_id": external_id,
        "show_title": show_title,
        "episode_title": episode_title,
        "creator": creator,
        "description": description,
        "url": episode_url,
        "duration_seconds": _optional_positive_int(row.get("ep_zduration")),
        "playhead_seconds": playhead_seconds,
        "is_completed": is_completed,
        "last_played_at": last_played_iso,
        "published_at": published_iso,
        "genres": genres,
        "show_id": show_id,
        "show_url": show_url,
        "artwork_url": artwork_url,
    }


def filter_episodes(
    episodes: list[dict[str, Any]],
    *,
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    watermark: datetime | None = None,
    full: bool = False,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Filter episodes by lookback window and incremental watermark (with 1h overlap)."""
    current_time = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    lookback_cutoff = (
        current_time - timedelta(days=lookback_days) if lookback_days > 0 else None
    )
    watermark_cutoff = (
        watermark.astimezone(timezone.utc) - WATERMARK_OVERLAP
        if (not full and watermark is not None)
        else None
    )

    filtered: list[dict[str, Any]] = []
    for ep in episodes:
        last_played_dt = parse_iso_datetime(ep.get("last_played_at"))
        published_dt = parse_iso_datetime(ep.get("published_at"))

        if lookback_cutoff is not None:
            ref_dt = last_played_dt or published_dt
            if ref_dt is not None and ref_dt < lookback_cutoff:
                continue

        if watermark_cutoff is not None:
            if last_played_dt is None or last_played_dt < watermark_cutoff:
                continue

        filtered.append(ep)

    return filtered


def load_env_file(env_path: Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE .env file."""
    expanded = env_path.expanduser()
    if not expanded.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in expanded.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        val = raw_val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


def resolve_config(env_file: Path | None) -> dict[str, str]:
    """Load config from .env file with process environment variables taking precedence."""
    config: dict[str, str] = {}
    if env_file is not None:
        config.update(load_env_file(env_file))

    for key in (
        "ITERA_SYNC_URL",
        "ITERA_PODCAST_WEBHOOK_TOKEN",
        "APPLE_PODCASTS_DB_PATH",
        "ITERA_TRIGGER_SPOTIFY",
    ):
        env_val = os.environ.get(key)
        if env_val is not None and env_val != "":
            config[key] = env_val

    return config


def parse_bool(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load_watermark(state_file: Path) -> datetime | None:
    """Read last_synced_at watermark from state.json, returning None if absent/invalid."""
    expanded = state_file.expanduser()
    if not expanded.exists():
        return None
    try:
        data = json.loads(expanded.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Warning: could not read state file {expanded}: {exc}", file=sys.stderr)
        return None
    if not isinstance(data, dict):
        return None
    return parse_iso_datetime(data.get("last_synced_at"))


def save_watermark(
    state_file: Path,
    *,
    synced_at: datetime,
    episode_count: int,
) -> None:
    """Atomically write the sync watermark to state.json."""
    expanded = state_file.expanduser()
    expanded.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "last_synced_at": synced_at.astimezone(timezone.utc)
        .replace(microsecond=0)
        .isoformat(),
        "last_episode_count": episode_count,
        "script_version": SCRIPT_VERSION,
    }
    fd, tmp_name = tempfile.mkstemp(
        prefix=".state-",
        suffix=".tmp",
        dir=str(expanded.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.write("\n")
        os.replace(tmp_name, expanded)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def chunk_episodes(
    episodes: list[dict[str, Any]],
    batch_size: int,
) -> list[list[dict[str, Any]]]:
    """Split episodes into fixed-size batches."""
    return [episodes[i : i + batch_size] for i in range(0, len(episodes), batch_size)]


def post_batch(
    *,
    sync_url: str,
    token: str,
    episodes: list[dict[str, Any]],
    trigger_spotify_sync: bool,
    client_info: dict[str, str],
    timeout: int = HTTP_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """POST one episode batch to the Itera Apple Podcasts webhook endpoint."""
    body_obj = {
        "episodes": episodes,
        "trigger_spotify_sync": trigger_spotify_sync,
        "client_info": client_info,
    }
    body_bytes = json.dumps(body_obj, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        sync_url,
        data=body_bytes,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"itera-apple-podcasts-sync/{SCRIPT_VERSION}",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", None)
        if status is None:
            status = resp.getcode()
        raw_body = resp.read().decode("utf-8", errors="replace")
        if not (200 <= int(status) < 300):
            raise RuntimeError(f"Unexpected HTTP status {status}: {raw_body[:300]}")
        if not raw_body.strip():
            return {}
        try:
            parsed = json.loads(raw_body)
            return parsed if isinstance(parsed, dict) else {"raw": parsed}
        except json.JSONDecodeError:
            return {"raw": raw_body[:300]}


def _batch_size_type(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("batch-size must be an integer") from exc
    if value < 1 or value > MAX_BATCH_SIZE:
        raise argparse.ArgumentTypeError(
            f"batch-size must be between 1 and {MAX_BATCH_SIZE}"
        )
    return value


def _lookback_days_type(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("lookback-days must be an integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("lookback-days must be >= 0")
    return value


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sync Apple Podcasts listening history from macOS to Itera."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract and summarize shows & episodes without sending HTTP requests or updating state.",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Ignore incremental watermark and sync all matching episodes within --lookback-days.",
    )
    parser.add_argument(
        "--lookback-days",
        type=_lookback_days_type,
        default=DEFAULT_LOOKBACK_DAYS,
        help=f"Only include episodes played/published within N days (0 = unlimited, default: {DEFAULT_LOOKBACK_DAYS}).",
    )
    parser.add_argument(
        "--batch-size",
        type=_batch_size_type,
        default=DEFAULT_BATCH_SIZE,
        help=f"Number of episodes per HTTP request (default: {DEFAULT_BATCH_SIZE}, max: {MAX_BATCH_SIZE}).",
    )
    parser.add_argument(
        "--trigger-spotify",
        action="store_true",
        help="Request Spotify podcast sync on the final batch.",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="Path to Apple Podcasts MTLibrary.sqlite (overrides APPLE_PODCASTS_DB_PATH).",
    )
    parser.add_argument(
        "--state-file",
        type=Path,
        default=DEFAULT_STATE_FILE,
        help=f"Path to incremental watermark JSON file (default: {DEFAULT_STATE_FILE}).",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=DEFAULT_ENV_FILE,
        help=f"Path to config.env file (default: {DEFAULT_ENV_FILE}).",
    )
    return parser


def _print_permission_error(db_path: Path) -> None:
    print(
        "\n[PermissionError] Impossibile leggere il database di Apple Podcasts:\n"
        f"  {db_path}\n\n"
        "macOS protegge il Group Container di Apple Podcasts tramite Full Disk Access.\n"
        "Come risolvere (IT):\n"
        "  1. Apri Impostazioni di Sistema -> Privacy e sicurezza -> Accesso completo al disco.\n"
        "  2. Abilita il tuo Terminale (es. Terminal / iTerm2) e, per launchd, il binario Python\n"
        f"     usato dallo script ({sys.executable}).\n"
        "  3. Riavvia il terminale o ricarica il servizio launchd.\n\n"
        "How to fix (EN):\n"
        "  1. Open System Settings -> Privacy & Security -> Full Disk Access.\n"
        "  2. Grant access to your terminal app and, for launchd jobs, the Python binary\n"
        f"     running this script ({sys.executable}).\n",
        file=sys.stderr,
    )


def _print_dry_run_summary(episodes: list[dict[str, Any]], *, watermark: datetime | None, full: bool) -> None:
    shows = sorted({ep["show_title"] for ep in episodes})
    completed = sum(1 for ep in episodes if ep["is_completed"])
    in_progress = len(episodes) - completed
    mode = "full" if full or watermark is None else f"incremental (watermark={watermark.isoformat()})"
    print(f"[DRY RUN] Mode: {mode}")
    print(
        f"[DRY RUN] Extracted {len(episodes)} episodes across {len(shows)} shows "
        f"({completed} completed, {in_progress} in progress)."
    )
    for show in shows[:20]:
        count = sum(1 for ep in episodes if ep["show_title"] == show)
        print(f"  - {show}: {count}")
    if len(shows) > 20:
        print(f"  ... and {len(shows) - 20} more shows")


def main(argv: list[str] | None = None, *, now: datetime | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    config = resolve_config(args.env_file)
    db_path = (
        args.db_path
        if args.db_path is not None
        else Path(config["APPLE_PODCASTS_DB_PATH"])
        if "APPLE_PODCASTS_DB_PATH" in config
        else DEFAULT_DB_PATH
    )
    trigger_spotify = bool(args.trigger_spotify) or parse_bool(
        config.get("ITERA_TRIGGER_SPOTIFY")
    )

    try:
        all_episodes = extract_episodes(db_path)
    except PermissionError:
        _print_permission_error(db_path.expanduser())
        return 2
    except FileNotFoundError as exc:
        print(f"[Error] {exc}", file=sys.stderr)
        return 1
    except (sqlite3.Error, RuntimeError) as exc:
        print(f"[Error] Failed to read Apple Podcasts database: {exc}", file=sys.stderr)
        return 1

    watermark = None if args.full else load_watermark(args.state_file)
    current_time = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    episodes_to_sync = filter_episodes(
        all_episodes,
        lookback_days=args.lookback_days,
        watermark=watermark,
        full=args.full,
        now=current_time,
    )

    if args.dry_run:
        _print_dry_run_summary(episodes_to_sync, watermark=watermark, full=args.full)
        return 0

    sync_url = config.get("ITERA_SYNC_URL", "").strip()
    token = config.get("ITERA_PODCAST_WEBHOOK_TOKEN", "").strip()
    if not sync_url or not token:
        print(
            "[Error] Missing ITERA_SYNC_URL or ITERA_PODCAST_WEBHOOK_TOKEN.\n"
            f"Configure them in {args.env_file.expanduser()} or as environment variables.",
            file=sys.stderr,
        )
        return 1

    batches = chunk_episodes(episodes_to_sync, args.batch_size)
    if not batches:
        if not trigger_spotify:
            print("No new Apple Podcasts episodes to sync.")
            return 0
        batches = [[]]

    client_info = {
        "hostname": socket.gethostname(),
        "script_version": SCRIPT_VERSION,
    }

    total_batches = len(batches)
    for idx, batch in enumerate(batches):
        is_final = idx == total_batches - 1
        try:
            resp_data = post_batch(
                sync_url=sync_url,
                token=token,
                episodes=batch,
                trigger_spotify_sync=trigger_spotify and is_final,
                client_info=client_info,
            )
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            print(
                f"[Error] Batch {idx + 1}/{total_batches} failed with HTTP {exc.code}: {err_body}",
                file=sys.stderr,
            )
            return 1
        except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
            print(
                f"[Error] Batch {idx + 1}/{total_batches} failed: {exc}",
                file=sys.stderr,
            )
            return 1

        if isinstance(resp_data, dict) and resp_data.get("accepted") is False:
            reason = resp_data.get("reason") or "rejected"
            print(
                f"Apple Podcasts sync not accepted by server (reason={reason}); "
                "stopping without advancing watermark."
            )
            return 0

    save_watermark(
        args.state_file,
        synced_at=current_time,
        episode_count=len(episodes_to_sync),
    )
    print(
        f"Synced {len(episodes_to_sync)} Apple Podcasts episodes in {total_batches} "
        f"batch(es) (trigger_spotify_sync={trigger_spotify})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
