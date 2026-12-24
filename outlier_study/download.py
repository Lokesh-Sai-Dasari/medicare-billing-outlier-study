"""Download the public source files at run time (nothing is committed).

Two routes are used:

* the full run streams the bulk CSV files to disk, and
* the smoke run pages one state through the CMS data API, asking only for the
  columns the SQL reads.

Every download gets a small `<file>.meta.json` sidecar with the source URL,
size, SHA-256 and the server's Last-Modified header, so a results file can say
exactly which version of the data it used.
"""

from __future__ import annotations

import csv
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

USER_AGENT = "medicare-billing-outlier-study/0.1 (public data research script)"
API_PAGE_SIZE = 5000
API_WORKERS = 4


def _session() -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    return session


def meta_path(dest: Path) -> Path:
    return dest.with_name(dest.name + ".meta.json")


def read_meta(dest: Path) -> dict:
    path = meta_path(dest)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def download_file(url: str, dest: Path, log=print) -> dict:
    """Stream `url` to `dest` unless it is already there. Returns its metadata."""
    dest = Path(dest)
    if dest.exists() and meta_path(dest).exists():
        log(f"  using cached {dest.name}")
        return read_meta(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    size = 0
    started = time.time()
    with _session().get(url, stream=True, timeout=120) as response:
        response.raise_for_status()
        last_modified = response.headers.get("Last-Modified")
        with open(part, "wb") as handle:
            for chunk in response.iter_content(chunk_size=1 << 20):
                handle.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    part.replace(dest)
    meta = {
        "url": url,
        "bytes": size,
        "sha256": digest.hexdigest(),
        "last_modified": last_modified,
        "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "seconds": round(time.time() - started, 1),
    }
    meta_path(dest).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    log(f"  downloaded {dest.name}: {size / 1e6:.1f} MB in {meta['seconds']} s")
    return meta


def page_offsets(total_rows: int, page_size: int) -> list[int]:
    """Offsets needed to read `total_rows` rows in pages of `page_size`."""
    if total_rows < 0 or page_size <= 0:
        raise ValueError("total_rows must be >= 0 and page_size > 0")
    return list(range(0, total_rows, page_size))


def fetch_state_via_api(
    api_url: str,
    state: str,
    columns: tuple[str, ...],
    dest: Path,
    unique_key: tuple[str, ...],
    log=print,
) -> dict:
    """Page every row of one state through the data API into a CSV file.

    The row count is checked against the API's own count and `unique_key` is
    checked for duplicates, because unsorted paging could repeat or skip rows.
    """
    dest = Path(dest)
    if dest.exists() and meta_path(dest).exists():
        log(f"  using cached {dest.name}")
        return read_meta(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    session = _session()
    state_filter = {"filter[Rndrng_Prvdr_State_Abrvtn]": state}
    started = time.time()
    stats = session.get(api_url + "/stats", params=state_filter, timeout=120)
    stats.raise_for_status()
    expected = int(stats.json()["found_rows"])

    def fetch(offset: int) -> list[dict]:
        params = dict(state_filter)
        params.update(
            {"size": API_PAGE_SIZE, "offset": offset, "column": ",".join(columns)}
        )
        for attempt in range(3):
            try:
                response = session.get(api_url, params=params, timeout=120)
                response.raise_for_status()
                return response.json()
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))
        return []

    with ThreadPoolExecutor(max_workers=API_WORKERS) as pool:
        pages = list(pool.map(fetch, page_offsets(expected, API_PAGE_SIZE)))
    rows = [row for page in pages for row in page]
    if len(rows) != expected:
        raise RuntimeError(
            f"API returned {len(rows)} rows for {state}, expected {expected}"
        )
    keys = {tuple(row[k] for k in unique_key) for row in rows}
    if len(keys) != len(rows):
        raise RuntimeError(f"API paging returned duplicate rows for {state}")

    digest = hashlib.sha256()
    with open(dest, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    digest.update(dest.read_bytes())
    meta = {
        "url": api_url,
        "state": state,
        "rows": len(rows),
        "bytes": dest.stat().st_size,
        "sha256": digest.hexdigest(),
        "last_modified": None,
        "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "seconds": round(time.time() - started, 1),
    }
    meta_path(dest).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    log(f"  fetched {dest.name}: {len(rows):,} rows in {meta['seconds']} s")
    return meta
