"""Build the paste-into-Supabase files:
  database/upgrade_existing_database.sql  all migrations + owner bootstrap, NO sample data. Idempotent. Use this on a database that already has data.
  database/setup_everything.sql           the same + sample data (players, draft squads) that loads ONLY into a database with no sessions. For a new project.
  database/run_this_for_december.sql      setup_everything + December Tournament reset/create (DESTRUCTIVE reset; see header)"""
from pathlib import Path
root = Path(__file__).resolve().parents[1] / "database"
migrations = sorted((root / "migrations").glob("*.sql")) + [root / "bootstrap_owner.sql"]
upgrade = "\n".join(f"-- ===== {f.name} =====\n{f.read_text()}" for f in migrations)
(root / "upgrade_existing_database.sql").write_text(upgrade)

seed = (root / "seed.sql").read_text()
assert "$seed$" not in seed
guarded = ("-- ===== seed.sql (only runs when the database has no sessions yet) =====\n"
           "do $seed$ begin\n  if not exists (select 1 from sessions) then\n    execute $seed_sql$\n" + seed + "\n    $seed_sql$;\n  end if;\nend $seed$;\n")
setup = upgrade + "\n" + guarded
(root / "setup_everything.sql").write_text(setup)
dec = root / "december_tournament.sql"
if dec.exists():
    (root / "run_this_for_december.sql").write_text(setup + "\n-- ===== december_tournament.sql =====\n" + dec.read_text())
print("wrote upgrade_existing_database.sql, setup_everything.sql" + (" and run_this_for_december.sql" if dec.exists() else ""))
