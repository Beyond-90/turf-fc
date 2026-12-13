"""DEV ONLY: `streamlit run scripts/dev_preview.py` — the real app on a local throw-away Postgres with [TEST] data.
Admin login: dev-admin@example.test / dev-only-password"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import devdb  # noqa: E402

devdb.patch_database_module()
exec(compile((ROOT / "app.py").read_text(), str(ROOT / "app.py"), "exec"))
