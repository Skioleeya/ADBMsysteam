# L3 API & SSE ASSEMBLY SOP

- `app/L3_api/main.py` is the sole composition root enforcing cross-config constraints (`tier % base_interval_sec == 0`, `delta_window_sec % base_interval_sec == 0`).
- `GET /api/stream?tier=5|30|60` emits `snapshot`, `tick`, `status`, and `: ping` heartbeats, supporting `Last-Event-ID` same-day resume.
- When `auth_enabled: true`, all REST, SSE, and admin hot-update endpoints fail closed with `401` unless a valid HMAC-SHA256 `HttpOnly; SameSite=Strict` cookie is presented.
- Uvicorn MUST run with `--workers 1` so `DayBuffer` and `Broadcaster` share one process.
