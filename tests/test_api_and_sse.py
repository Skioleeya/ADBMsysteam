from __future__ import annotations

import asyncio
import json
import secrets
import shutil
from pathlib import Path

import httpx

from app.L0_domain.tick import RawTick
from app.L1_infra.archive_writer import write_day_archive_gz
from app.L1_infra.secrets_store import AuthSecrets, hash_password, save_auth_secrets
from app.L3_api.main import create_app

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OPEN_TS = 1797517800  # 2026-12-17 09:30:00 EST


def _prepare_workspace(tmp_path: Path, *, auth_enabled: bool = False) -> Path:
    cfg_dst = tmp_path / "config"
    shutil.copytree(PROJECT_ROOT / "config", cfg_dst)
    (cfg_dst / "storage.yaml").write_text(
        f"sqlite_path: {(tmp_path / 'data' / 'us_breadth.db').as_posix()!r}\n"
        f"archive_dir: {(tmp_path / 'data' / 'archive').as_posix()!r}\n"
        "busy_timeout_ms: 3000\n"
        "retain_hot_days: 7\n",
        encoding="utf-8",
    )
    (cfg_dst / "server.yaml").write_text(
        "host: '127.0.0.1'\n"
        "port: 8000\n"
        "max_sse_clients: 4\n"
        "subscriber_queue_size: 16\n"
        f"auth_enabled: {'true' if auth_enabled else 'false'}\n"
        f"auth_secrets_path: {(cfg_dst / 'auth.secret.json').as_posix()!r}\n",
        encoding="utf-8",
    )
    if auth_enabled:
        save_auth_secrets(
            cfg_dst / "auth.secret.json",
            AuthSecrets(
                username="admin",
                password_hash=hash_password("secret-pass-123", iterations=10_000),
                session_secret=secrets.token_hex(32),
                session_ttl_sec=3600,
            ),
        )
    shutil.copytree(PROJECT_ROOT / "static", tmp_path / "static")
    return cfg_dst


def _seed_tick(slot_ts: int, *, up0_3: int = 1800, trade_date: str = "2026-12-17") -> RawTick:
    return RawTick(
        slot_ts=slot_ts,
        fetched_at_ms=slot_ts * 1000 + 50,
        trade_date=trade_date,
        is_close_final=False,
        up5=120,
        up3_5=180,
        up0_3=up0_3,
        down0_3=1200,
        down3_5=90,
        down5=80,
        flat=0,
        latency_ms=50,
    )


def _parse_sse_frames(raw_chunk: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for block in raw_chunk.strip().split("\n\n"):
        if not block.strip() or block.startswith(":"):
            continue
        ev_id: str | None = None
        ev_type = "message"
        data_str = ""
        for line in block.splitlines():
            if line.startswith("id:"):
                ev_id = line[3:].strip()
            elif line.startswith("event:"):
                ev_type = line[6:].strip()
            elif line.startswith("data:"):
                data_str = line[5:].strip()
        events.append({"id": ev_id, "event": ev_type, "data": json.loads(data_str)})
    return events


def test_rest_health_archives_and_sse_stream_resume(tmp_path: Path) -> None:
    cfg_dir = _prepare_workspace(tmp_path)
    arch_dir = tmp_path / "data" / "archive"
    ticks = [_seed_tick(OPEN_TS + i * 5, up0_3=1800 + i) for i in range(12)]
    write_day_archive_gz(
        arch_dir,
        "2026-12-16",
        [RawTick(**{**t.__dict__, "trade_date": "2026-12-16"}) for t in ticks],
    )

    app_instance = create_app(
        project_root=tmp_path,
        config_dir=cfg_dir,
        start_background_loop=False,
        now_fn=lambda: float(OPEN_TS + 60),
    )

    async def _consume_sse(url: str, headers: dict[str, str] | None = None, min_events: int = 1) -> list[dict[str, object]]:
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": url.split("?")[0],
            "query_string": (url.split("?", 1)[1] if "?" in url else "").encode("utf-8"),
            "headers": [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()],
            "client": ("127.0.0.1", 50000),
            "server": ("test", 80),
        }
        gate = asyncio.Event()
        sent_messages: list[dict[str, object]] = []
        collected = ""

        async def receive() -> dict[str, object]:
            await gate.wait()
            return {"type": "http.disconnect"}

        async def send(msg: dict[str, object]) -> None:
            nonlocal collected
            sent_messages.append(msg)
            if msg.get("type") == "http.response.body":
                body = msg.get("body", b"")
                if isinstance(body, bytes):
                    collected += body.decode("utf-8")
                if len(_parse_sse_frames(collected)) >= min_events:
                    gate.set()

        task = asyncio.create_task(app_instance(scope, receive, send))
        await asyncio.wait_for(gate.wait(), timeout=3.0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert sent_messages[0]["status"] == 200
        return _parse_sse_frames(collected)

    async def _run() -> None:
        async with app_instance.router.lifespan_context(app_instance):
            rt = app_instance.state.runtime
            for t in ticks:
                rt.repo.upsert_tick(t)
                rt.day_buffer.append_tick(t)

            transport = httpx.ASGITransport(app=app_instance)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                r_index = await client.get("/")
                assert r_index.status_code == 200
                assert "美股广度监控系统 (Pro)" in r_index.text
                assert "archiveDateBtn" in r_index.text
                assert "archiveCalendarPopover" in r_index.text
                assert "replayControlBar" in r_index.text
                assert 'class="pro-panel replay-bar hidden"' in r_index.text
                assert "replayScrubber" in r_index.text
                assert 'href="/static/app.css?v=20261224c"' in r_index.text
                assert "calendar.css" in r_index.text
                assert "kpi-val-pair" in r_index.text
                assert "chart-stage-main" in r_index.text
                assert "alertBar" not in r_index.text
                assert "最近告警" not in r_index.text

                r_cal_js = await client.get("/static/js/archive_calendar.js")
                assert r_cal_js.status_code == 200
                assert "createArchiveCalendar" in r_cal_js.text

                r_replay_js = await client.get("/static/js/replay_player.js")
                assert r_replay_js.status_code == 200
                assert "export function createReplayPlayer(" in r_replay_js.text
                assert "SPEED_PRESETS" in r_replay_js.text

                r_kernel_js = await client.get("/static/js/chart_line_kernel.js")
                assert r_kernel_js.status_code == 200
                assert "export function initIncrementalLineChart(" in r_kernel_js.text
                assert '"xInside"' in r_kernel_js.text
                assert '"xSlider"' not in r_kernel_js.text
                assert "fontSize: 13.5" in r_kernel_js.text
                assert "fontWeight: 600" in r_kernel_js.text

                r_struct_js = await client.get("/static/js/chart_structure.js")
                assert r_struct_js.status_code == 200
                assert 'stack: "breadth"' in r_struct_js.text
                assert 'stack: "up"' not in r_struct_js.text
                assert 'stack: "down"' not in r_struct_js.text
                assert "fontSize: 13.5" in r_struct_js.text
                assert "GRID_TOP = 64" in r_struct_js.text

                r_css = await client.get("/static/app.css")
                assert r_css.status_code == 200
                assert "container-type: inline-size;" in r_css.text
                assert "repeat(8, minmax(0, 1fr))" in r_css.text
                assert "overflow-x: auto" not in r_css.text
                assert "min-width: 760px" in r_css.text
                assert "clamp(56px, 11.5cqi, 114px)" in r_css.text
                assert "@media (max-width: 759px)" in r_css.text
                assert ".brand-subtitle { display: none; }" in r_css.text
                assert "height: 100dvh;" in r_css.text
                assert "overflow-x: clip;" in r_css.text
                assert "@media (max-height: 620px)" in r_css.text
                assert "min-height: 170px;" in r_css.text
                assert "min-height: 125px;" in r_css.text
                assert "min-height: 120px;" in r_css.text
                assert "min-height: 80px;" in r_css.text
                assert ".chart-stage-main" in r_css.text
                assert "flex: 1.55 1 0px;" in r_css.text
                assert "grid-template-rows: minmax(0, 1fr);" in r_css.text
                assert "grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);" in r_css.text
                assert "1280px" not in r_css.text

                r_cal_css = await client.get("/static/calendar.css")
                assert r_cal_css.status_code == 200
                assert ".cal-popover" in r_cal_css.text

                r_kpi_js = await client.get("/static/js/kpi_panel.js")
                assert r_kpi_js.status_code == 200
                assert "kpi-tone-up" in r_kpi_js.text

                r_archives = await client.get("/api/archives")
                assert r_archives.status_code == 200
                assert r_archives.json() == {"dates": ["2026-12-16"]}

                r_health = await client.get("/api/health")
                assert r_health.status_code == 200
                assert r_health.json()["allowed_tiers"] == [5, 30, 60]

                r_30 = await client.get("/api/archive/2026-12-16?tier=30")
                assert r_30.status_code == 200
                assert r_30.json()["tick_count"] == 2
                assert (await client.get("/api/archive/2026-12-16?tier=15")).status_code == 422

            ev_snap = await _consume_sse("/api/stream?tier=30", min_events=1)
            assert ev_snap[0]["event"] == "snapshot"
            assert len(ev_snap[0]["data"]["ticks"]) == 2  # type: ignore[index]

            ev_resume = await _consume_sse(
                "/api/stream?tier=30",
                headers={"Last-Event-ID": str(OPEN_TS + 25)},
                min_events=2,
            )
            assert ev_resume[0]["event"] == "status"
            assert ev_resume[1]["event"] == "tick"
            assert ev_resume[1]["id"] == str(OPEN_TS + 55)

    asyncio.run(_run())


def test_auth_login_and_admin_hot_update_credentials(tmp_path: Path) -> None:
    cfg_dir = _prepare_workspace(tmp_path, auth_enabled=True)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("cookie") == "fresh-cookie":
            return httpx.Response(
                200,
                json={"up5": 80, "up3_5": 120, "up0_3": 900, "down0_3": 800, "down3_5": 90, "down5": 60},
            )
        return httpx.Response(401, text="expired")

    app_instance = create_app(
        project_root=tmp_path,
        config_dir=cfg_dir,
        start_background_loop=False,
        http_transport=httpx.MockTransport(handler),
        now_fn=lambda: float(OPEN_TS + 30),
    )

    async def _run() -> None:
        async with app_instance.router.lifespan_context(app_instance):
            rt = app_instance.state.runtime
            await rt.orchestrator.step_once()
            await rt.orchestrator.step_once()
            assert rt.orchestrator.get_health_snapshot().session_status == "HALTED"

            transport = httpx.ASGITransport(app=app_instance)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                assert (await client.get("/")).status_code == 401
                assert (await client.get("/api/health")).status_code == 401
                assert (
                    await client.post("/api/admin/credentials", json={"headers": {"cookie": "x"}})
                ).status_code == 401

                # Wrong password -> 401
                assert (
                    await client.post("/api/login", json={"username": "admin", "password": "wrong"})
                ).status_code == 401

                # Correct login -> sets HttpOnly session cookie
                r_login = await client.post(
                    "/api/login", json={"username": "admin", "password": "secret-pass-123"}
                )
                assert r_login.status_code == 200
                assert (await client.get("/api/health")).status_code == 200
                assert (await client.get("/")).status_code == 200

                # Hot-update rejects disallowed header key and expired upstream cookie
                assert (
                    await client.post(
                        "/api/admin/credentials",
                        json={"headers": {"x-evil-header": "1"}},
                    )
                ).status_code == 422
                assert (
                    await client.post(
                        "/api/admin/credentials",
                        json={"headers": {"cookie": "bad-cookie"}},
                    )
                ).status_code == 422

                # Valid hot-update recovers HALTED -> LIVE
                r_ok = await client.post(
                    "/api/admin/credentials",
                    json={"headers": {"cookie": "fresh-cookie"}},
                )
                assert r_ok.status_code == 200
                assert r_ok.json()["health"]["session_status"] == "LIVE"

    asyncio.run(_run())
