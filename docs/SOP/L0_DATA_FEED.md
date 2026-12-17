# L0 DOMAIN & UPSTREAM CONTRACT SOP

- `app/L0_domain/*` MUST stay pure Python with zero I/O and zero imports from `L1_infra`, `L2_service`, or `L3_api`.
- `app/L1_infra/longbridge_client.py` + `longbridge_parser.py` pull `DATA_URL` on a `5s` aligned grid.
- HTTP `401` / `403` (or upstream auth error codes) MUST raise `UpstreamAuthError` and immediately enter `HALTED`.
- Timeouts, `429`, `5xx`, and snapshot-reset glitches MUST raise `UpstreamTransientError`, drop the current slot without forward-filling, mark `STALE` after `stale_after_failures`, and continue polling.
