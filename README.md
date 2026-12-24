# Encore – concert ticketing
- `backend/` Flask API (`app.py`, `auth.py`), TiDB/MySQL through `db.py`. Config: `backend/.env.example`.
- `frontend/encore-vscode-quiz/` static site served by Flask.
- `database/` `schema_cloud.sql` (TiDB), `schema.sql` (local MySQL), `migrate.py` (upgrade existing data).
- Deployment and Gmail OTP setup: `docs/DEPLOY_GMAIL.md`.

Run locally: `pip install -r backend/requirements.txt && python backend/app.py`
