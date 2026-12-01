"""HTTP service: Telegram webhook, click redirects, Distill ingest. Run locally with
`uv run uvicorn api.main:app --reload`. Routes beyond /healthz arrive in build steps 4 and 6."""

from fastapi import FastAPI

app = FastAPI(title="sneakerping")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}
