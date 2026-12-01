# sneakerping

Telegram alerts for sneaker price drops and restocks in your UK size, India.
What to build: `CLAUDE.md`. Why: `docs/research-brief.pdf`. Timeline: `docs/plan.md`.
The previous Node/Vercel prototype (KickPing) lives in `v1/`.

## Local setup

Everything runs locally for now: config from CSVs, data in a SQLite file, and no cloud accounts.
You need [uv](https://docs.astral.sh/uv/), which installs Python 3.12 itself.

```bash
uv sync                      # create .venv and install everything
cp .env.example .env
uv run python -m poller --dry-run      # print config, no fetching
uv run python -m poller                # one real pass: fetch active listings, record changes
uv run python -m poller --fetch <shopify product url> --brand Adidas   # inspect one page
uv run pytest
uv run uvicorn api.main:app --reload    # http://localhost:8000/healthz
```

- Config: `config/sample/*.csv`, one file per tab of the future Google Sheet.
- Data: `data/sneakerping.db`, which is gitignored. Delete it to start fresh.

## Layout

| Path | What |
| --- | --- |
| `sneakerping/` | Shared code: settings, config loader, models, SQLite store |
| `poller/` | Poller entry point (`python -m poller`) |
| `api/` | FastAPI service: webhook, redirects, ingest |
| `config/sample/` | One CSV per sheet tab |
| `tests/` | pytest |
