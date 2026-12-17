from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.L1_infra.config_loader import load_upstream_config
from app.L1_infra.longbridge_client import LongbridgeClient
from app.L1_infra.longbridge_parser import UpstreamAuthError, UpstreamTransientError
from app.L1_infra.secrets_store import load_longbridge_secrets


async def run_probe(rounds: int) -> int:
    cfg = load_upstream_config(PROJECT_ROOT / "config" / "upstream.yaml")
    secrets_path = PROJECT_ROOT / cfg.secrets_path
    auth_headers = load_longbridge_secrets(
        secrets_path, allowed_headers=cfg.allowed_auth_headers
    )
    client = LongbridgeClient(cfg, auth_headers=auth_headers)
    try:
        for idx in range(1, rounds + 1):
            try:
                res = await client.fetch_snapshot()
                c = res.counts
                print(
                    f"[OK] round={idx} latency={res.latency_ms}ms "
                    f"adv={c.adv} dec={c.dec} up5={c.up5} down5={c.down5}"
                )
            except UpstreamAuthError as exc:
                print(f"[HALTED] round={idx} auth_error={exc}", file=sys.stderr)
                return 2
            except UpstreamTransientError as exc:
                print(f"[WARN] round={idx} transient_error={exc}", file=sys.stderr)
                return 1
    finally:
        await client.aclose()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Probe Longbridge US breadth endpoint")
    parser.add_argument("--rounds", type=int, default=1, help="Number of sequential probe calls")
    args = parser.parse_args()
    if args.rounds < 1:
        raise SystemExit("--rounds must be >= 1")
    raise SystemExit(asyncio.run(run_probe(args.rounds)))


if __name__ == "__main__":
    main()
