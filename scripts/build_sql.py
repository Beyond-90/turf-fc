"""Build database/setup_everything.sql = all migrations + owner bootstrap + seed (idempotent; paste into Supabase SQL editor)."""
from pathlib import Path
root = Path(__file__).resolve().parents[1] / "database"
files = sorted((root / "migrations").glob("*.sql")) + [root / "bootstrap_owner.sql", root / "seed.sql"]
(root / "setup_everything.sql").write_text("\n".join(f"-- ===== {f.name} =====\n{f.read_text()}" for f in files))
print("wrote database/setup_everything.sql")
