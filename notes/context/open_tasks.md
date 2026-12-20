# Open Tasks
- [x] Enable `auth_enabled: true` in `config/server.yaml`, initialize local `config/auth.secret.json`, and update SOP/tests.
- [x] Transcribe full Tencent Cloud Redis AOF/RDB history into `data/archive/YYYY-MM-DD.json.gz` (`245` trading days verified; user to manually delete root `.aof`/`.rdb`).
- [x] Add replay-only dynamic playback bar (`play/pause/speed/scrubber`, hidden in live mode) and verify live/replay workflows.
- [ ] On GCP `e2-micro` host after clone/pull, run `python scripts/init_secrets.py auth` once before exposing port 80 and `scp` `data/archive/*.json.gz` if historical calendar replay is desired on cloud.
