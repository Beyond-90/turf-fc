#!/usr/bin/env python3
"""Full logical backup of the TURF FC database to timestamped JSON + CSV files (no pg_dump needed).

Uses the PUBLIC anon key (all tables are publicly readable by design) so nothing privileged is needed for data backups.
For the audit log or a byte-exact dump use `pg_dump` with the database password (see README).

    SUPABASE_URL=... SUPABASE_ANON_KEY=... python scripts/backup.py [output_dir]
"""
import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from supabase import create_client

TABLES = ["players", "sessions", "teams", "squads", "matches", "player_match_stats", "session_results", "app_settings"]


def main() -> None:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_ANON_KEY")
    if not (url and key):
        sys.exit("Set SUPABASE_URL and SUPABASE_ANON_KEY first.")
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "backups") / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    client = create_client(url, key)
    for t in TABLES:
        rows, start = [], 0
        while True:
            batch = client.table(t).select("*").order("key" if t == "app_settings" else ("session_id" if t == "session_results" else "id")).range(start, start + 999).execute().data
            rows += batch
            if len(batch) < 1000:
                break
            start += 1000
        (out / f"{t}.json").write_text(json.dumps(rows, indent=1, default=str))
        if rows:
            with open(out / f"{t}.csv", "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in r.items()} for r in rows)
        print(f"{t}: {len(rows)} rows")
    print(f"Backup written to {out}")


if __name__ == "__main__":
    main()
