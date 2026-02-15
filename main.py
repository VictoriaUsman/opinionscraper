import os
import re
import sqlite3
from datetime import datetime, date

import boto3
import requests
from juriscraper.lib.importer import get_module_by_name

S3_BUCKET = os.environ.get("S3_BUCKET", "")
COURTS = [c.strip() for c in os.environ.get("COURTS", "scotus_slip").split(",") if c.strip()]


def slugify(text):
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    return re.sub(r"-+", "-", text).strip("-")


def download_and_upload_pdf(url, s3_key, s3_client):
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    s3_client.put_object(Bucket=S3_BUCKET, Key=s3_key, Body=resp.content, ContentType="application/pdf")


def init_db():
    conn = sqlite3.connect("court_data.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            court TEXT,
            case_name TEXT,
            date_filed DATE,
            case_url TEXT UNIQUE,
            status TEXT,
            pdf_s3_key TEXT,
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # Migrations for existing DBs
    for col in ("pdf_s3_key TEXT", "court TEXT"):
        try:
            cursor.execute(f"ALTER TABLE cases ADD COLUMN {col}")
        except sqlite3.OperationalError:
            pass  # column already exists

    conn.commit()
    return conn


def scrape_court(court_id, conn, s3_client):
    print(f"\nScraping court: {court_id}")
    site = get_module_by_name(court_id)
    site.parse()

    cases = list(site)
    if not cases:
        print(f"  No cases found for {court_id}.")
        return 0

    print(f"  Found {len(cases)} cases.")
    cursor = conn.cursor()
    new_records = 0

    for case in cases:
        try:
            name = case.get("case_names", "Unknown Case").strip().title()

            raw_date = case.get("case_dates")
            if isinstance(raw_date, (datetime, date)):
                date_str = raw_date.strftime("%Y-%m-%d")
            else:
                date_str = str(raw_date)

            url = case.get("download_urls", "")
            status = case.get("precedential_statuses", "Published")

            if not url:
                continue

            cursor.execute("""
                INSERT OR IGNORE INTO cases (court, case_name, date_filed, case_url, status)
                VALUES (?, ?, ?, ?, ?)
            """, (court_id, name, date_str, url, status))

            if cursor.rowcount > 0:
                new_records += 1
                needs_pdf = True
            else:
                cursor.execute("SELECT pdf_s3_key FROM cases WHERE case_url = ?", (url,))
                row = cursor.fetchone()
                needs_pdf = row is not None and not row[0]

            if needs_pdf:
                s3_key = f"{court_id}/{date_str}/{slugify(name)}.pdf"
                print(f"  Downloading PDF: {name}")
                try:
                    download_and_upload_pdf(url, s3_key, s3_client)
                    cursor.execute("UPDATE cases SET pdf_s3_key = ? WHERE case_url = ?", (s3_key, url))
                    print(f"  Uploaded to s3://{S3_BUCKET}/{s3_key}")
                except Exception as e:
                    print(f"  Failed to upload PDF for {name}: {e}")

        except Exception as e:
            print(f"  Error transforming a case: {e}")

    conn.commit()
    return new_records


def run_etl():
    print(f"Starting ETL for courts: {', '.join(COURTS)}")
    conn = init_db()
    s3_client = boto3.client("s3")
    total_new = 0

    for court_id in COURTS:
        try:
            total_new += scrape_court(court_id, conn, s3_client)
        except Exception as e:
            print(f"  Error scraping {court_id}: {e}")

    conn.close()
    print(f"\nETL Complete! Added {total_new} new cases across {len(COURTS)} court(s).")


if __name__ == "__main__":
    run_etl()
