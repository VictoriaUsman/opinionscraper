# JuriScraper Web

A legal data pipeline that scrapes U.S. court opinions from public court websites, archives PDFs to S3, and provides a web UI for browsing results. Built for legal researchers, law firms, and legal tech teams who need to monitor new rulings across federal courts without manually checking dozens of websites.

**Live demo:** [scraper-698766833929.us-central1.run.app](https://scraper-698766833929.us-central1.run.app)

## Architecture

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Court Sites │────>│   Scraper    │────>│   Amazon S3  │
│  (public)    │     │  (Python)    │     │  (PDF store) │
└──────────────┘     └──────┬───────┘     └──────────────┘
                            │
                     ┌──────▼───────┐
                     │   SQLite DB  │
                     │  (metadata)  │
                     └──────┬───────┘
                            │
                     ┌──────▼───────┐
                     │  FastAPI +   │
                     │  HTMX Web UI │
                     └──────────────┘
```

**Pipeline flow:** Select courts → scrape opinions → download PDFs to S3 → store metadata in SQLite → browse and filter via web UI.

## Features

- **14 pre-configured federal courts** — SCOTUS, all circuit courts (1st–11th, D.C., Federal)
- **Custom court support** — enter any court ID supported by [Juriscraper](https://github.com/freelawproject/juriscraper)
- **Background scraping** — non-blocking UI with real-time status updates via HTMX polling
- **PDF archival** — opinions automatically uploaded to S3 with structured keys (`court/date/case-name.pdf`)
- **Filterable results** — search cases by court, view case name, filing date, status, and S3 location
- **Dual-mode** — use the web UI or run the CLI directly (`python main.py`)

## Tech Stack

| Layer     | Technology                  |
|-----------|-----------------------------|
| Scraping  | Juriscraper, Requests       |
| Storage   | SQLite (metadata), S3 (PDFs)|
| Backend   | FastAPI, Jinja2             |
| Frontend  | HTMX (no JS framework)     |
| Deploy    | Docker, Google Cloud Run    |

## Quick Start

### Prerequisites

- Python 3.13+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- AWS credentials configured (`aws configure`) with S3 write access

### Local Development

```bash
# Clone and install
git clone https://github.com/<your-username>/juriscaper-web.git
cd juriscaper-web
uv sync

# Set environment variables
export S3_BUCKET=your-bucket-name

# Run the web UI
uv run uvicorn app:app --reload --port 8080
# Open http://localhost:8080

# Or run the CLI scraper directly
export COURTS=scotus_slip,ca9
uv run python main.py
```

### Docker

```bash
docker build -t juriscaper .
docker run -p 8080:8080 \
  -e S3_BUCKET=your-bucket-name \
  -e AWS_ACCESS_KEY_ID=... \
  -e AWS_SECRET_ACCESS_KEY=... \
  juriscaper
```

### Deploy to Cloud Run

```bash
gcloud run deploy scraper \
  --source . \
  --port 8080 \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars S3_BUCKET=your-bucket-name
```

## Project Structure

```
.
├── main.py              # Core scraper — init_db(), scrape_court(), CLI entrypoint
├── app.py               # FastAPI web server — routes, background scraping, templates
├── templates/
│   ├── index.html       # Main page — court selector, status, results table
│   └── _cases.html      # HTMX partial — cases table (used for polling updates)
├── Dockerfile           # Production container for Cloud Run
├── pyproject.toml       # Dependencies and project metadata
└── .dockerignore        # Keeps .venv, .git, *.db out of the image
```

## Environment Variables

| Variable    | Required | Default        | Description                          |
|-------------|----------|----------------|--------------------------------------|
| `S3_BUCKET` | Yes      | —              | S3 bucket name for PDF storage       |
| `COURTS`    | No       | `scotus_slip`  | Comma-separated court IDs (CLI mode) |

## Known Limitations

- **Ephemeral storage on Cloud Run** — SQLite DB resets on each deploy or cold start. For persistent data, use a mounted volume or Cloud SQL.
- **No authentication** — the deployed app is publicly accessible. Add IAM or API keys for production use.
- **Sequential scraping** — courts are scraped one at a time. Could be parallelized for faster batch runs.

## License

MIT
