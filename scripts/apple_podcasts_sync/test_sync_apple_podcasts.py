"""Unit tests for the macOS Apple Podcasts local sync agent.

Uses Python standard library ``unittest`` so the suite runs cleanly under both
``pytest`` (e.g. ``backend/.venv/bin/pytest``) and ``python3 -m unittest``.
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import sync_apple_podcasts as sync_mod  # noqa: E402

CORE_DATA_EPOCH = 978307200


def _to_core_data(dt: datetime) -> float:
    return dt.astimezone(timezone.utc).timestamp() - CORE_DATA_EPOCH


def _create_full_schema_db(db_path: Path, *, wal_mode: bool = False) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    if wal_mode:
        conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE ZMTPODCAST (
            Z_PK INTEGER PRIMARY KEY,
            ZTITLE VARCHAR,
            ZAUTHOR VARCHAR,
            ZCATEGORY VARCHAR,
            ZFEEDURL VARCHAR,
            ZSTORECOLLECTIONID INTEGER,
            ZWEBPAGEURL VARCHAR,
            ZIMAGEURL VARCHAR
        );
        CREATE TABLE ZMTEPISODE (
            Z_PK INTEGER PRIMARY KEY,
            ZPODCAST INTEGER,
            ZGUID VARCHAR,
            ZUUID VARCHAR,
            ZSTORETRACKID INTEGER,
            ZTITLE VARCHAR,
            ZCLEANEDTITLE VARCHAR,
            ZAUTHOR VARCHAR,
            ZITEMDESCRIPTION VARCHAR,
            ZITEMDESCRIPTIONWITHOUTHTML VARCHAR,
            ZDURATION FLOAT,
            ZPLAYHEAD FLOAT,
            ZPLAYCOUNT INTEGER,
            ZPLAYSTATE INTEGER,
            ZHASBEENPLAYED INTEGER,
            ZLASTDATEPLAYED TIMESTAMP,
            ZPUBDATE TIMESTAMP,
            ZWEBPAGEURL VARCHAR,
            ZENCLOSUREURL VARCHAR
        );
        """
    )
    conn.commit()
    return conn


class FakeHTTPResponse:
    def __init__(self, status: int = 200, body: dict | None = None) -> None:
        self.status = status
        self._body = json.dumps(body or {"status": "ok"}).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeHTTPResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


class TestCoreDataAndHelpers(unittest.TestCase):
    def test_core_data_timestamp_conversion(self) -> None:
        # 2001-01-01T00:00:00Z + 0s
        self.assertEqual(
            sync_mod.core_data_to_iso(0),
            "2001-01-01T00:00:00+00:00",
        )
        # Concrete recent timestamp
        dt = datetime(2026, 12, 16, 18, 30, 0, tzinfo=timezone.utc)
        cd_ts = dt.timestamp() - CORE_DATA_EPOCH
        self.assertEqual(sync_mod.core_data_to_iso(cd_ts), "2026-12-16T18:30:00+00:00")
        self.assertIsNone(sync_mod.core_data_to_iso(None))

    def test_strip_html_collapses_whitespace_and_truncates(self) -> None:
        raw = (
            "<p>Hello   <b>world</b>!</p><br/>"
            "<script>alert('x')</script>"
            "<div>Line &amp; <em>two</em></div>"
        )
        cleaned = sync_mod.strip_html(raw)
        self.assertEqual(cleaned, "Hello world! Line & two")

        long_html = "<p>" + ("word " * 300) + "</p>"
        truncated = sync_mod.strip_html(long_html, max_length=800)
        self.assertIsNotNone(truncated)
        assert truncated is not None
        self.assertLessEqual(len(truncated), 800)

    def test_env_file_parsing_and_env_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / "config.env"
            env_path.write_text(
                "\n".join(
                    [
                        "# Comment line",
                        "",
                        "ITERA_SYNC_URL='https://api.example.com/sync'",
                        'export ITERA_PODCAST_WEBHOOK_TOKEN="secret-from-file"',
                        "ITERA_TRIGGER_SPOTIFY=true",
                        "APPLE_PODCASTS_DB_PATH=/tmp/custom.sqlite",
                    ]
                ),
                encoding="utf-8",
            )
            parsed = sync_mod.load_env_file(env_path)
            self.assertEqual(parsed["ITERA_SYNC_URL"], "https://api.example.com/sync")
            self.assertEqual(parsed["ITERA_PODCAST_WEBHOOK_TOKEN"], "secret-from-file")
            self.assertEqual(parsed["ITERA_TRIGGER_SPOTIFY"], "true")
            self.assertEqual(parsed["APPLE_PODCASTS_DB_PATH"], "/tmp/custom.sqlite")

            with mock.patch.dict(
                os.environ,
                {"ITERA_PODCAST_WEBHOOK_TOKEN": "secret-from-env"},
                clear=False,
            ):
                merged = sync_mod.resolve_config(env_path)
                self.assertEqual(merged["ITERA_PODCAST_WEBHOOK_TOKEN"], "secret-from-env")
                self.assertEqual(merged["ITERA_SYNC_URL"], "https://api.example.com/sync")


class TestDatabaseExtraction(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_extracts_completed_and_in_progress_and_skips_unplayed(self) -> None:
        db_path = self.tmp_path / "MTLibrary.sqlite"
        conn = _create_full_schema_db(db_path)
        conn.execute(
            """
            INSERT INTO ZMTPODCAST
                (Z_PK, ZTITLE, ZAUTHOR, ZCATEGORY, ZFEEDURL, ZSTORECOLLECTIONID, ZWEBPAGEURL, ZIMAGEURL)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                "Pulp Podcast",
                "Show Host",
                "Society & Culture",
                "https://feeds.example.com/pulp.xml",
                123456,
                "https://pulp.example.com",
                "https://cdn.example.com/pulp.jpg",
            ),
        )

        recent = _to_core_data(self.now - timedelta(hours=2))
        pub = _to_core_data(self.now - timedelta(days=5))

        # 1. Completed via ZPLAYCOUNT >= 1
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZUUID, ZSTORETRACKID, ZTITLE, ZCLEANEDTITLE,
                ZAUTHOR, ZITEMDESCRIPTION, ZITEMDESCRIPTIONWITHOUTHTML,
                ZDURATION, ZPLAYHEAD, ZPLAYCOUNT, ZPLAYSTATE, ZHASBEENPLAYED,
                ZLASTDATEPLAYED, ZPUBDATE, ZWEBPAGEURL, ZENCLOSUREURL
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                10,
                1,
                "guid-completed-1",
                "uuid-10",
                9001,
                "Ep 1 Completed",
                "Ep 1",
                "Guest Author",
                "<p>HTML desc</p>",
                "Plain   description\nwithout html",
                3600.0,
                3600.0,
                1,
                0,
                1,
                recent,
                pub,
                "https://pulp.example.com/ep1",
                "https://cdn.example.com/ep1.mp3",
            ),
        )

        # 2. Completed via ZPLAYSTATE == 0 and last_played_at present (even with play_count == 0)
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZUUID, ZSTORETRACKID, ZTITLE, ZCLEANEDTITLE,
                ZAUTHOR, ZITEMDESCRIPTION, ZITEMDESCRIPTIONWITHOUTHTML,
                ZDURATION, ZPLAYHEAD, ZPLAYCOUNT, ZPLAYSTATE, ZHASBEENPLAYED,
                ZLASTDATEPLAYED, ZPUBDATE, ZWEBPAGEURL, ZENCLOSUREURL
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                11,
                1,
                "",
                "uuid-11",
                9002,
                "Ep 2 Playstate Zero",
                None,
                None,
                "<p>Rich <b>HTML</b> summary</p>",
                None,
                1800.0,
                0.0,
                0,
                0,
                0,
                recent,
                pub,
                None,
                "https://cdn.example.com/ep2.mp3",
            ),
        )

        # 3. In-progress (ZPLAYSTATE == 1, ZPLAYHEAD > 0)
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZUUID, ZSTORETRACKID, ZTITLE, ZCLEANEDTITLE,
                ZAUTHOR, ZITEMDESCRIPTION, ZITEMDESCRIPTIONWITHOUTHTML,
                ZDURATION, ZPLAYHEAD, ZPLAYCOUNT, ZPLAYSTATE, ZHASBEENPLAYED,
                ZLASTDATEPLAYED, ZPUBDATE, ZWEBPAGEURL, ZENCLOSUREURL
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                12,
                1,
                None,
                "uuid-12",
                0,
                "Ep 3 In Progress",
                None,
                None,
                None,
                None,
                2400.0,
                1440.0,
                0,
                1,
                0,
                recent,
                pub,
                None,
                None,
            ),
        )

        # 4. Purely unplayed (ZPLAYSTATE == 2, playhead 0, playcount 0, last_played None) -> SKIP
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZUUID, ZSTORETRACKID, ZTITLE, ZCLEANEDTITLE,
                ZAUTHOR, ZITEMDESCRIPTION, ZITEMDESCRIPTIONWITHOUTHTML,
                ZDURATION, ZPLAYHEAD, ZPLAYCOUNT, ZPLAYSTATE, ZHASBEENPLAYED,
                ZLASTDATEPLAYED, ZPUBDATE, ZWEBPAGEURL, ZENCLOSUREURL
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                13,
                1,
                "guid-unplayed",
                "uuid-13",
                9004,
                "Ep 4 Unplayed",
                None,
                None,
                None,
                None,
                1200.0,
                0.0,
                0,
                2,
                0,
                None,
                pub,
                None,
                None,
            ),
        )

        # 5. Hash fallback for external_id (no guid, storetrackid, or uuid) + play_state 1 w/ last_played_at
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZUUID, ZSTORETRACKID, ZTITLE, ZCLEANEDTITLE,
                ZAUTHOR, ZITEMDESCRIPTION, ZITEMDESCRIPTIONWITHOUTHTML,
                ZDURATION, ZPLAYHEAD, ZPLAYCOUNT, ZPLAYSTATE, ZHASBEENPLAYED,
                ZLASTDATEPLAYED, ZPUBDATE, ZWEBPAGEURL, ZENCLOSUREURL
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                14,
                1,
                None,
                None,
                None,
                "Ep 5 Hash Fallback",
                None,
                None,
                None,
                None,
                900.0,
                0.0,
                0,
                1,
                0,
                recent,
                pub,
                None,
                None,
            ),
        )
        conn.commit()
        conn.close()

        episodes = sync_mod.extract_episodes(db_path)
        by_title = {ep["episode_title"]: ep for ep in episodes}

        self.assertEqual(len(episodes), 4)
        self.assertNotIn("Ep 4 Unplayed", by_title)

        ep1 = by_title["Ep 1 Completed"]
        self.assertEqual(ep1["external_id"], "apple:guid-completed-1")
        self.assertTrue(ep1["is_completed"])
        self.assertEqual(ep1["show_title"], "Pulp Podcast")
        self.assertEqual(ep1["creator"], "Guest Author")
        self.assertEqual(ep1["description"], "Plain description without html")
        self.assertEqual(ep1["url"], "https://pulp.example.com/ep1")
        self.assertEqual(ep1["duration_seconds"], 3600)
        self.assertEqual(ep1["playhead_seconds"], 3600)
        self.assertEqual(ep1["genres"], ["Society & Culture"])
        self.assertEqual(ep1["show_id"], "apple_show:123456")
        self.assertEqual(ep1["show_url"], "https://pulp.example.com")
        self.assertEqual(ep1["artwork_url"], "https://cdn.example.com/pulp.jpg")

        ep2 = by_title["Ep 2 Playstate Zero"]
        self.assertEqual(ep2["external_id"], "apple:store:9002")
        self.assertTrue(ep2["is_completed"])
        self.assertEqual(ep2["creator"], "Show Host")
        self.assertEqual(ep2["description"], "Rich HTML summary")
        self.assertEqual(ep2["url"], "https://cdn.example.com/ep2.mp3")

        ep3 = by_title["Ep 3 In Progress"]
        self.assertEqual(ep3["external_id"], "apple:uuid:uuid-12")
        self.assertFalse(ep3["is_completed"])
        self.assertEqual(ep3["playhead_seconds"], 1440)
        # Fallback to podcast webpage URL
        self.assertEqual(ep3["url"], "https://pulp.example.com")

        ep5 = by_title["Ep 5 Hash Fallback"]
        self.assertTrue(ep5["external_id"].startswith("apple:hash:"))
        self.assertEqual(len(ep5["external_id"]), len("apple:hash:") + 24)
        self.assertFalse(ep5["is_completed"])

    def test_wal_sidecar_is_copied_and_uncheckpointed_rows_are_read(self) -> None:
        db_path = self.tmp_path / "MTLibrary.sqlite"
        conn = _create_full_schema_db(db_path, wal_mode=True)
        # Disable auto-checkpoint so newly inserted rows live only in the -wal file.
        conn.execute("PRAGMA wal_autocheckpoint = 0")
        conn.execute(
            "INSERT INTO ZMTPODCAST (Z_PK, ZTITLE) VALUES (?, ?)",
            (1, "WAL Show"),
        )
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZTITLE, ZDURATION, ZPLAYHEAD,
                ZPLAYCOUNT, ZPLAYSTATE, ZLASTDATEPLAYED
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                1,
                "wal-guid-1",
                "WAL Uncheckpointed Episode",
                1200.0,
                600.0,
                0,
                1,
                _to_core_data(self.now - timedelta(minutes=15)),
            ),
        )
        conn.commit()
        try:
            wal_path = self.tmp_path / "MTLibrary.sqlite-wal"
            self.assertTrue(wal_path.exists() and wal_path.stat().st_size > 0)

            episodes = sync_mod.extract_episodes(db_path)
            self.assertEqual(len(episodes), 1)
            self.assertEqual(episodes[0]["external_id"], "apple:wal-guid-1")
            self.assertEqual(episodes[0]["episode_title"], "WAL Uncheckpointed Episode")
        finally:
            conn.close()

    def test_resilient_when_optional_columns_are_missing(self) -> None:
        db_path = self.tmp_path / "minimal.sqlite"
        conn = sqlite3.connect(str(db_path))
        # Deliberately omit ZITEMDESCRIPTIONWITHOUTHTML, ZIMAGEURL, ZHASBEENPLAYED,
        # ZCLEANEDTITLE, ZCATEGORY, ZSTORECOLLECTIONID, ZWEBPAGEURL, etc.
        conn.executescript(
            """
            CREATE TABLE ZMTPODCAST (
                Z_PK INTEGER PRIMARY KEY,
                ZTITLE VARCHAR,
                ZAUTHOR VARCHAR
            );
            CREATE TABLE ZMTEPISODE (
                Z_PK INTEGER PRIMARY KEY,
                ZPODCAST INTEGER,
                ZGUID VARCHAR,
                ZTITLE VARCHAR,
                ZITEMDESCRIPTION VARCHAR,
                ZDURATION FLOAT,
                ZPLAYHEAD FLOAT,
                ZPLAYCOUNT INTEGER,
                ZPLAYSTATE INTEGER,
                ZLASTDATEPLAYED TIMESTAMP
            );
            """
        )
        conn.execute(
            "INSERT INTO ZMTPODCAST (Z_PK, ZTITLE, ZAUTHOR) VALUES (?, ?, ?)",
            (7, "Minimal Show", "Minimal Author"),
        )
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZTITLE, ZITEMDESCRIPTION,
                ZDURATION, ZPLAYHEAD, ZPLAYCOUNT, ZPLAYSTATE, ZLASTDATEPLAYED
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                7,
                "min-guid",
                "Minimal Ep",
                "<div>Only <i>HTML</i> desc</div>",
                600.0,
                600.0,
                1,
                0,
                _to_core_data(self.now - timedelta(hours=1)),
            ),
        )
        conn.commit()
        conn.close()

        episodes = sync_mod.extract_episodes(db_path)
        self.assertEqual(len(episodes), 1)
        ep = episodes[0]
        self.assertEqual(ep["external_id"], "apple:min-guid")
        self.assertEqual(ep["description"], "Only HTML desc")
        self.assertEqual(ep["creator"], "Minimal Author")
        self.assertEqual(ep["genres"], [])
        self.assertIsNone(ep["artwork_url"])
        self.assertIsNone(ep["url"])
        self.assertIsNone(ep["published_at"])
        self.assertEqual(ep["show_id"], "apple_show:pk:7")
        self.assertTrue(ep["is_completed"])


class TestFilteringAndSyncBehavior(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
        self.db_path = self.tmp_path / "MTLibrary.sqlite"
        self.state_path = self.tmp_path / "state.json"
        self.env_path = self.tmp_path / "config.env"

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _seed_episodes(self, specs: list[tuple[str, datetime | None]]) -> None:
        conn = _create_full_schema_db(self.db_path)
        conn.execute(
            "INSERT INTO ZMTPODCAST (Z_PK, ZTITLE) VALUES (1, 'Test Show')"
        )
        for idx, (guid, last_played) in enumerate(specs, start=1):
            conn.execute(
                """
                INSERT INTO ZMTEPISODE (
                    Z_PK, ZPODCAST, ZGUID, ZTITLE, ZDURATION, ZPLAYHEAD,
                    ZPLAYCOUNT, ZPLAYSTATE, ZLASTDATEPLAYED, ZPUBDATE
                ) VALUES (?, 1, ?, ?, 1800.0, 900.0, 1, 0, ?, ?)
                """,
                (
                    idx,
                    guid,
                    f"Episode {idx}",
                    _to_core_data(last_played) if last_played is not None else None,
                    _to_core_data(last_played - timedelta(days=1))
                    if last_played is not None
                    else None,
                ),
            )
        conn.commit()
        conn.close()

    def test_lookback_days_and_watermark_overlap_and_full_bypass(self) -> None:
        watermark = self.now - timedelta(hours=5)
        self._seed_episodes(
            [
                ("ep-very-old", self.now - timedelta(days=400)),  # outside 365d lookback
                ("ep-before-overlap", watermark - timedelta(hours=2)),  # older than watermark - 1h
                ("ep-inside-overlap", watermark - timedelta(minutes=30)),  # within 1h overlap -> keep
                ("ep-after-watermark", watermark + timedelta(hours=1)),  # newer than watermark -> keep
            ]
        )

        all_extracted = sync_mod.extract_episodes(self.db_path)
        self.assertEqual(len(all_extracted), 4)

        # Incremental with watermark & default 365 lookback
        inc = sync_mod.filter_episodes(
            all_extracted,
            lookback_days=365,
            watermark=watermark,
            full=False,
            now=self.now,
        )
        self.assertEqual(
            [e["external_id"] for e in inc],
            ["apple:ep-inside-overlap", "apple:ep-after-watermark"],
        )

        # --full bypasses watermark, still applies 365-day lookback
        full_365 = sync_mod.filter_episodes(
            all_extracted,
            lookback_days=365,
            watermark=watermark,
            full=True,
            now=self.now,
        )
        self.assertEqual(
            [e["external_id"] for e in full_365],
            [
                "apple:ep-before-overlap",
                "apple:ep-inside-overlap",
                "apple:ep-after-watermark",
            ],
        )

        # --full with --lookback-days 0 (unlimited) includes everything
        full_unlimited = sync_mod.filter_episodes(
            all_extracted,
            lookback_days=0,
            watermark=watermark,
            full=True,
            now=self.now,
        )
        self.assertEqual(len(full_unlimited), 4)

    def test_batch_chunking_trigger_spotify_only_on_final_batch(self) -> None:
        self._seed_episodes(
            [(f"ep-{i}", self.now - timedelta(minutes=60 - i)) for i in range(5)]
        )
        self.env_path.write_text(
            "ITERA_SYNC_URL=https://itera.example.com/api/v1/integrations/podcasts/apple/sync\n"
            "ITERA_PODCAST_WEBHOOK_TOKEN=tok-123\n",
            encoding="utf-8",
        )

        captured_requests: list[tuple[str, dict[str, str], dict]] = []

        def fake_urlopen(req, timeout=30):
            headers = {k.lower(): v for k, v in req.header_items()}
            payload = json.loads(req.data.decode("utf-8"))
            captured_requests.append((req.full_url, headers, payload))
            return FakeHTTPResponse(200, {"synced": len(payload["episodes"])})

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            exit_code = sync_mod.main(
                [
                    "--db-path",
                    str(self.db_path),
                    "--state-file",
                    str(self.state_path),
                    "--env-file",
                    str(self.env_path),
                    "--batch-size",
                    "2",
                    "--trigger-spotify",
                ],
                now=self.now,
            )

        self.assertEqual(exit_code, 0)
        self.assertEqual(len(captured_requests), 3)

        batch_sizes = [len(p["episodes"]) for _, _, p in captured_requests]
        self.assertEqual(batch_sizes, [2, 2, 1])

        spotify_flags = [p["trigger_spotify_sync"] for _, _, p in captured_requests]
        self.assertEqual(spotify_flags, [False, False, True])

        for url, headers, payload in captured_requests:
            self.assertEqual(
                url,
                "https://itera.example.com/api/v1/integrations/podcasts/apple/sync",
            )
            self.assertEqual(headers["authorization"], "Bearer tok-123")
            self.assertEqual(headers["content-type"], "application/json")
            self.assertIn("hostname", payload["client_info"])
            self.assertEqual(payload["client_info"]["script_version"], sync_mod.SCRIPT_VERSION)

        # Watermark written after all 3 batches succeeded
        self.assertTrue(self.state_path.exists())
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertIn("last_synced_at", state)
        self.assertEqual(state["last_episode_count"], 5)

    def test_watermark_not_updated_when_a_batch_fails(self) -> None:
        self._seed_episodes(
            [(f"ep-{i}", self.now - timedelta(minutes=30 - i)) for i in range(4)]
        )
        self.env_path.write_text(
            "ITERA_SYNC_URL=https://itera.example.com/api/v1/integrations/podcasts/apple/sync\n"
            "ITERA_PODCAST_WEBHOOK_TOKEN=tok-123\n",
            encoding="utf-8",
        )

        call_count = 0

        def flaky_urlopen(req, timeout=30):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise HTTPError(
                    req.full_url,
                    500,
                    "Internal Server Error",
                    hdrs=None,
                    fp=io.BytesIO(b'{"detail":"boom"}'),
                )
            return FakeHTTPResponse(200)

        with mock.patch("urllib.request.urlopen", side_effect=flaky_urlopen):
            exit_code = sync_mod.main(
                [
                    "--db-path",
                    str(self.db_path),
                    "--state-file",
                    str(self.state_path),
                    "--env-file",
                    str(self.env_path),
                    "--batch-size",
                    "2",
                ],
                now=self.now,
            )

        self.assertNotEqual(exit_code, 0)
        self.assertEqual(call_count, 2)
        self.assertFalse(self.state_path.exists())

    def test_dry_run_makes_zero_http_requests_and_does_not_write_watermark(self) -> None:
        self._seed_episodes(
            [("ep-dry-1", self.now - timedelta(hours=1))]
        )

        with mock.patch("urllib.request.urlopen") as mock_open:
            exit_code = sync_mod.main(
                [
                    "--db-path",
                    str(self.db_path),
                    "--state-file",
                    str(self.state_path),
                    "--env-file",
                    str(self.env_path),  # does not even need to exist for --dry-run
                    "--dry-run",
                ],
                now=self.now,
            )

        self.assertEqual(exit_code, 0)
        mock_open.assert_not_called()
        self.assertFalse(self.state_path.exists())

    def test_permission_error_prints_full_disk_access_guidance_and_exits_nonzero(self) -> None:
        stderr_buf = io.StringIO()
        with (
            mock.patch.object(
                sync_mod,
                "extract_episodes",
                side_effect=PermissionError(1, "Operation not permitted"),
            ),
            mock.patch("sys.stderr", stderr_buf),
        ):
            exit_code = sync_mod.main(
                [
                    "--db-path",
                    str(self.db_path),
                    "--state-file",
                    str(self.state_path),
                    "--env-file",
                    str(self.env_path),
                    "--dry-run",
                ],
                now=self.now,
            )

        self.assertNotEqual(exit_code, 0)
        err_text = stderr_buf.getvalue()
        self.assertIn("Full Disk Access", err_text)
        self.assertIn("Accesso completo al disco", err_text)

    def test_completion_edge_cases_and_read_only_source_db(self) -> None:
        conn = _create_full_schema_db(self.db_path)
        conn.execute("INSERT INTO ZMTPODCAST (Z_PK, ZTITLE) VALUES (1, 'Edge Show')")
        # 1. Completed solely via ZHASBEENPLAYED == 1 (play_count=0, play_state=2, no last_played)
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZTITLE, ZPLAYHEAD, ZPLAYCOUNT,
                ZPLAYSTATE, ZHASBEENPLAYED, ZLASTDATEPLAYED
            ) VALUES (1, 1, 'has-been-played', 'HasBeenPlayed Ep', 0.0, 0, 2, 1, NULL)
            """
        )
        # 2. Unplayed default row (play_state=0, play_count=0, has_been_played=0, playhead=0, last_played=NULL) -> SKIP
        conn.execute(
            """
            INSERT INTO ZMTEPISODE (
                Z_PK, ZPODCAST, ZGUID, ZTITLE, ZPLAYHEAD, ZPLAYCOUNT,
                ZPLAYSTATE, ZHASBEENPLAYED, ZLASTDATEPLAYED
            ) VALUES (2, 1, 'zero-unplayed', 'Zero Default Unplayed', 0.0, 0, 0, 0, NULL)
            """
        )
        conn.commit()
        conn.close()

        # Make source DB strictly read-only to confirm zero writes/locks to source
        os.chmod(self.db_path, 0o444)
        try:
            episodes = sync_mod.extract_episodes(self.db_path)
        finally:
            os.chmod(self.db_path, 0o644)

        self.assertEqual(len(episodes), 1)
        self.assertEqual(episodes[0]["external_id"], "apple:has-been-played")
        self.assertTrue(episodes[0]["is_completed"])

    def test_incremental_watermark_persists_across_runs_and_respects_env_trigger_spotify(self) -> None:
        t1 = self.now - timedelta(hours=3)
        self._seed_episodes(
            [
                ("ep-older", t1 - timedelta(hours=2)),
                ("ep-recent-at-t1", t1 - timedelta(minutes=15)),
            ]
        )
        self.env_path.write_text(
            "ITERA_SYNC_URL=https://itera.example.com/api/v1/integrations/podcasts/apple/sync\n"
            "ITERA_PODCAST_WEBHOOK_TOKEN=tok-abc\n"
            "ITERA_TRIGGER_SPOTIFY=true\n",
            encoding="utf-8",
        )

        payloads: list[dict] = []

        def fake_urlopen(req, timeout=30):
            payloads.append(json.loads(req.data.decode("utf-8")))
            return FakeHTTPResponse(200)

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            rc1 = sync_mod.main(
                [
                    "--db-path",
                    str(self.db_path),
                    "--state-file",
                    str(self.state_path),
                    "--env-file",
                    str(self.env_path),
                ],
                now=t1,
            )
            self.assertEqual(rc1, 0)
            self.assertEqual(len(payloads), 1)
            self.assertEqual(len(payloads[0]["episodes"]), 2)
            self.assertTrue(payloads[0]["trigger_spotify_sync"])

            # Add a new episode played after t1 and run incremental sync at self.now
            conn = sqlite3.connect(str(self.db_path))
            conn.execute(
                """
                INSERT INTO ZMTEPISODE (
                    Z_PK, ZPODCAST, ZGUID, ZTITLE, ZDURATION, ZPLAYHEAD,
                    ZPLAYCOUNT, ZPLAYSTATE, ZLASTDATEPLAYED
                ) VALUES (99, 1, 'ep-new', 'New Ep', 1200.0, 1200.0, 1, 0, ?)
                """,
                (_to_core_data(self.now - timedelta(minutes=5)),),
            )
            conn.commit()
            conn.close()

            rc2 = sync_mod.main(
                [
                    "--db-path",
                    str(self.db_path),
                    "--state-file",
                    str(self.state_path),
                    "--env-file",
                    str(self.env_path),
                ],
                now=self.now,
            )
            self.assertEqual(rc2, 0)
            self.assertEqual(len(payloads), 2)
            # ep-older (< t1 - 1h) excluded; ep-recent-at-t1 (within 1h overlap) & ep-new included
            self.assertEqual(
                [e["external_id"] for e in payloads[1]["episodes"]],
                ["apple:ep-recent-at-t1", "apple:ep-new"],
            )

    def test_missing_credentials_and_invalid_batch_size(self) -> None:
        self._seed_episodes([("ep-1", self.now - timedelta(minutes=10))])
        stderr_buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, {}, clear=False),
            mock.patch("sys.stderr", stderr_buf),
            mock.patch("urllib.request.urlopen") as mock_open,
        ):
            # Ensure env doesn't leak credentials
            os.environ.pop("ITERA_SYNC_URL", None)
            os.environ.pop("ITERA_PODCAST_WEBHOOK_TOKEN", None)
            rc = sync_mod.main(
                [
                    "--db-path",
                    str(self.db_path),
                    "--state-file",
                    str(self.state_path),
                    "--env-file",
                    str(self.env_path),
                ],
                now=self.now,
            )
        self.assertNotEqual(rc, 0)
        mock_open.assert_not_called()

        # Batch size > 500 or < 1 rejected by argparse
        parser = sync_mod.build_arg_parser()
        with self.assertRaises(SystemExit), mock.patch("sys.stderr", io.StringIO()):
            parser.parse_args(["--batch-size", "501"])
        with self.assertRaises(SystemExit), mock.patch("sys.stderr", io.StringIO()):
            parser.parse_args(["--batch-size", "0"])

    def test_oversized_fields_clamped_and_disabled_server_preserves_watermark(self) -> None:
        # 1. Oversized GUID, title, show, creator, and enclosure URL stay within backend schema bounds
        conn = sqlite3.connect(self.db_path)
        conn.executescript(
            """
            CREATE TABLE ZMTPODCAST (
                Z_PK INTEGER PRIMARY KEY,
                ZTITLE TEXT,
                ZAUTHOR TEXT,
                ZWEBPAGEURL TEXT,
                ZIMAGEURL TEXT
            );
            CREATE TABLE ZMTEPISODE (
                Z_PK INTEGER PRIMARY KEY,
                ZPODCAST INTEGER,
                ZGUID TEXT,
                ZTITLE TEXT,
                ZAUTHOR TEXT,
                ZDURATION REAL,
                ZPLAYHEAD REAL,
                ZPLAYCOUNT INTEGER,
                ZPLAYSTATE INTEGER,
                ZLASTDATEPLAYED REAL,
                ZENCLOSUREURL TEXT
            );
            """
        )
        long_guid = "https://cdn.example.com/episode/" + ("x" * 300)
        long_enclosure = "https://dai.example.com/audio.mp3?sig=" + ("z" * 1200)
        conn.execute(
            "INSERT INTO ZMTPODCAST VALUES (1, ?, ?, ?, ?)",
            ("S" * 400, "A" * 300, "https://show.example.com", "https://img.example.com/a.jpg"),
        )
        conn.execute(
            "INSERT INTO ZMTEPISODE VALUES (1, 1, ?, ?, ?, 1800, 1800, 1, 0, ?, ?)",
            (long_guid, "E" * 600, "C" * 300, _to_core_data(self.now - timedelta(minutes=5)), long_enclosure),
        )
        conn.commit()
        conn.close()

        extracted = sync_mod.extract_episodes(self.db_path)
        self.assertEqual(len(extracted), 1)
        ep = extracted[0]
        self.assertLessEqual(len(ep["external_id"]), 255)
        self.assertTrue(ep["external_id"].startswith("apple:guidhash:"))
        self.assertLessEqual(len(ep["show_title"]), 300)
        self.assertLessEqual(len(ep["episode_title"]), 500)
        self.assertLessEqual(len(ep["creator"]), 250)
        # Oversized enclosure URL skipped, cleanly falling back to pod webpage URL
        self.assertEqual(ep["url"], "https://show.example.com")

        # 2. When backend returns accepted=false (disabled), do NOT write/advance watermark
        self.env_path.write_text(
            "ITERA_SYNC_URL=https://itera.example.com/api/v1/integrations/podcasts/apple/sync\n"
            "ITERA_PODCAST_WEBHOOK_TOKEN=tok-abc\n",
            encoding="utf-8",
        )
        disabled_resp = FakeHTTPResponse(
            200, {"accepted": False, "reason": "disabled", "created": 0}
        )
        stdout_buf = io.StringIO()
        with (
            mock.patch("urllib.request.urlopen", return_value=disabled_resp),
            mock.patch("sys.stdout", stdout_buf),
        ):
            rc = sync_mod.main(
                [
                    "--db-path",
                    str(self.db_path),
                    "--state-file",
                    str(self.state_path),
                    "--env-file",
                    str(self.env_path),
                ],
                now=self.now,
            )
        self.assertEqual(rc, 0)
        self.assertFalse(self.state_path.exists())
        self.assertIn("disabled", stdout_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
