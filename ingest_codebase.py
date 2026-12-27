"""
Ingest the Condensates codebase into memory via the bulk episodic API.
Usage: python ingest_codebase.py --api-key sk-... --project-id <uuid>
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Iterator, List, Tuple

import requests

# File extensions to include
INCLUDE_EXTS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".md",
    ".yml",
    ".yaml",
    ".json",
    ".sh",
    ".txt",
    ".html",
    ".css",
    ".toml",
    ".cfg",
    ".ini",
    ".sql",
    ".env.example",
}

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    ".venv",
    "venv",
    "env",
    ".mypy_cache",
    "sdks",
    "scratch",
    "project_website",
}

MAX_FILE_SIZE = 64 * 1024
BATCH_SIZE = int(os.getenv("INGEST_BATCH_SIZE", "25"))
TIMEOUT = 300
MAX_RETRIES = 3

ROOT = os.path.dirname(os.path.abspath(__file__))


def should_include(path: str) -> bool:
    _, ext = os.path.splitext(path)
    return ext.lower() in INCLUDE_EXTS


def collect_files() -> List[str]:
    files: List[str] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            fpath = os.path.join(dirpath, fname)
            if should_include(fpath):
                size = os.path.getsize(fpath)
                if 0 < size <= MAX_FILE_SIZE:
                    files.append(fpath)
    return files


def episodic_bulk_url(api_base: str) -> str:
    base = api_base.rstrip("/")
    if base.endswith("/mcp/tools/call"):
        base = base[: -len("/mcp/tools/call")]
    if not base.endswith("/api/v1"):
        if base.endswith("/api"):
            base = f"{base}/v1"
        else:
            base = f"{base}/api/v1"
    return f"{base}/episodic/bulk"


def file_to_episode(fpath: str) -> Tuple[str, dict] | None:
    rel_path = os.path.relpath(fpath, ROOT)
    try:
        with open(fpath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read().strip()
        if not content:
            return None
        text = f"FILE: {rel_path}\n\n{content}"
        episode = {
            "project_id": None,
            "text": text,
            "source": "codebase",
            "metadata": {
                "file_path": rel_path,
                "source": "codebase_ingest",
            },
        }
        return rel_path, episode
    except OSError as e:
        print(f"  EXCEPTION reading {rel_path}: {e}")
        return None


def chunk_batches(files: List[str], size: int) -> Iterator[List[str]]:
    for i in range(0, len(files), size):
        yield files[i : i + size]


def post_bulk(
    url: str,
    headers: dict,
    project_id: str,
    episodes: List[dict],
    wait: bool,
) -> bool:
    payload = {
        "project_id": project_id,
        "episodes": episodes,
        "wait": wait,
    }
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=TIMEOUT)
            if resp.status_code == 200:
                return True
            print(f"  ERROR {resp.status_code}: {resp.text[:300]}")
            return False
        except requests.exceptions.Timeout:
            wait_s = attempt * 5
            print(
                f"  TIMEOUT (attempt {attempt}/{MAX_RETRIES}), retrying in {wait_s}s..."
            )
            time.sleep(wait_s)
        except requests.exceptions.ConnectionError as e:
            print(f"  CONNECTION ERROR: {e}")
            return False
    print(f"  GAVE UP after {MAX_RETRIES} attempts")
    return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest the Condensates codebase via POST /api/v1/episodic/bulk."
    )
    parser.add_argument(
        "--api-key",
        "-k",
        default=os.getenv("CONDENSATE_API_KEY", os.getenv("API_KEY")),
        help="API key (for scoped bulk if required by deployment).",
    )
    parser.add_argument(
        "--project-id",
        "-p",
        default=os.getenv("CONDENSATE_PROJECT_ID"),
        help="Target project UUID.",
    )
    parser.add_argument(
        "--api-url",
        "-u",
        default=os.getenv(
            "CONDENSATE_API_URL",
            os.getenv("API_URL", "http://localhost:8000/api/v1"),
        ),
        help="API base URL (v1 root or legacy MCP URL).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help="Files per bulk request.",
    )
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Block until each bulk batch finishes condensation.",
    )
    args = parser.parse_args()

    if not args.project_id:
        print(
            "ERROR: --project-id or CONDENSATE_PROJECT_ID is required for bulk ingest."
        )
        sys.exit(1)

    headers = {"Content-Type": "application/json"}
    if args.api_key:
        headers["Authorization"] = f"Bearer {args.api_key}"

    bulk_url = episodic_bulk_url(args.api_url)
    files = collect_files()
    total = len(files)
    print(f"Collecting files from: {ROOT}")
    print(f"Found {total} files. Bulk URL: {bulk_url}\n")

    ok_batches = 0
    fail_batches = 0
    ok_files = 0
    fail_files = 0

    for batch_paths in chunk_batches(files, args.batch_size):
        episodes: List[dict] = []
        rels: List[str] = []
        for fpath in batch_paths:
            parsed = file_to_episode(fpath)
            if not parsed:
                continue
            rel, ep = parsed
            ep["project_id"] = args.project_id
            episodes.append(ep)
            rels.append(rel)

        if not episodes:
            continue

        success = post_bulk(
            bulk_url, headers, args.project_id, episodes, wait=args.wait
        )
        if success:
            ok_batches += 1
            ok_files += len(episodes)
            print(f"OK batch ({len(episodes)} files): {rels[0]} … {rels[-1]}")
        else:
            fail_batches += 1
            fail_files += len(episodes)
            print(f"FAIL batch ({len(episodes)} files)")

    print(f"\n{'=' * 50}")
    print(
        f"Done. Files OK: {ok_files} | Files failed: {fail_files} | "
        f"Batches OK: {ok_batches} | Batches failed: {fail_batches}"
    )
    if fail_batches and ok_batches == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()