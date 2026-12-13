"""Build the paste-into-Supabase files:
  database/setup_everything.sql      all migrations + owner bootstrap + seed (idempotent, safe to re-run)
  database/run_this_for_december.sql setup_everything + December Tournament reset/create (DESTRUCTIVE reset; see header)"""
from pathlib import Path
root = Path(__file__).resolve().parents[1] / "database"
files = sorted((root / "migrations").glob("*.sql")) + [root / "bootstrap_owner.sql", root / "seed.sql"]
setup = "\n".join(f"-- ===== {f.name} =====\n{f.read_text()}" for f in files)
(root / "setup_everything.sql").write_text(setup)
dec = root / "december_tournament.sql"
if dec.exists():
    (root / "run_this_for_december.sql").write_text(setup + "\n-- ===== december_tournament.sql =====\n" + dec.read_text())
print("wrote setup_everything.sql" + (" and run_this_for_december.sql" if dec.exists() else ""))
