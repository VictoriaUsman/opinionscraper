import sqlite3
import threading
from pathlib import Path

import boto3
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from main import init_db, scrape_court

app = FastAPI()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

# Background scrape state
_scrape_lock = threading.Lock()
_scrape_status: dict = {"state": "idle", "courts": [], "added": 0, "error": None}


def _run_scrape(court_ids: list[str]):
    global _scrape_status
    conn = init_db()
    s3_client = boto3.client("s3")
    total = 0
    try:
        for court_id in court_ids:
            try:
                total += scrape_court(court_id, conn, s3_client)
            except Exception as e:
                print(f"Error scraping {court_id}: {e}")
        with _scrape_lock:
            _scrape_status = {"state": "done", "courts": court_ids, "added": total, "error": None}
    except Exception as e:
        with _scrape_lock:
            _scrape_status = {"state": "error", "courts": court_ids, "added": total, "error": str(e)}
    finally:
        conn.close()


def _get_cases(court: str | None = None, limit: int = 100) -> list[dict]:
    conn = sqlite3.connect("court_data.db")
    conn.row_factory = sqlite3.Row
    if court:
        rows = conn.execute(
            "SELECT court, case_name, date_filed, status, pdf_s3_key FROM cases WHERE court = ? ORDER BY scraped_at DESC LIMIT ?",
            (court, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT court, case_name, date_filed, status, pdf_s3_key FROM cases ORDER BY scraped_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


COMMON_COURTS = [
    "scotus_slip",
    "ca1",
    "ca2",
    "ca3",
    "ca4",
    "ca5",
    "ca6",
    "ca7",
    "ca8",
    "ca9",
    "ca10",
    "ca11",
    "cadc",
    "cafc",
]


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    init_db()
    cases = _get_cases()
    return templates.TemplateResponse("index.html", {
        "request": request,
        "courts": COMMON_COURTS,
        "cases": cases,
        "status": _scrape_status,
    })


@app.post("/scrape", response_class=HTMLResponse)
async def scrape(request: Request, courts: list[str] = Form(default=[]), custom: str = Form(default="")):
    global _scrape_status

    court_ids = list(courts)
    if custom.strip():
        court_ids.extend(c.strip() for c in custom.split(",") if c.strip())

    if not court_ids:
        return HTMLResponse('<div id="status" class="error">No courts selected.</div>')

    with _scrape_lock:
        if _scrape_status["state"] == "running":
            return HTMLResponse('<div id="status" class="warning">A scrape is already running.</div>')
        _scrape_status = {"state": "running", "courts": court_ids, "added": 0, "error": None}

    thread = threading.Thread(target=_run_scrape, args=(court_ids,), daemon=True)
    thread.start()

    return HTMLResponse(
        '<div id="status" class="running" hx-get="/status" hx-trigger="every 2s" hx-swap="outerHTML">'
        f'Scraping {", ".join(court_ids)}... <span class="spinner"></span>'
        '</div>'
    )


@app.get("/status", response_class=HTMLResponse)
async def status():
    with _scrape_lock:
        s = dict(_scrape_status)

    if s["state"] == "running":
        return HTMLResponse(
            '<div id="status" class="running" hx-get="/status" hx-trigger="every 2s" hx-swap="outerHTML">'
            f'Scraping {", ".join(s["courts"])}... <span class="spinner"></span>'
            '</div>'
        )
    elif s["state"] == "done":
        return HTMLResponse(
            f'<div id="status" class="done">Done! Added {s["added"]} new case(s).</div>'
        )
    elif s["state"] == "error":
        return HTMLResponse(
            f'<div id="status" class="error">Error: {s["error"]}</div>'
        )
    return HTMLResponse('<div id="status"></div>')


@app.get("/cases", response_class=HTMLResponse)
async def cases(request: Request, court: str | None = None):
    rows = _get_cases(court)
    return templates.TemplateResponse("_cases.html", {"request": request, "cases": rows})
