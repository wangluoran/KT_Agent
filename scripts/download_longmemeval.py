"""Resumable downloader for the public LongMemEval cleaned-S file."""
from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

import requests

URL = (
    "https://hf-mirror.com/datasets/agentscope-ai/"
    "ReMe_longmemeval_clean_s_v2/resolve/main/longmemeval_s_reme_cleaned.json"
)
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "data" / "benchmarks" / "longmemeval" / "longmemeval_s_reme_cleaned.json"


def download(url: str, output: Path, retries: int = 12) -> int:
    output.parent.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    last_error: Exception | None = None
    reported_total = 0
    for attempt in range(retries):
        offset = output.stat().st_size if output.exists() else 0
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        try:
            with session.get(url, headers=headers, stream=True, timeout=(20, 90)) as response:
                if response.status_code == 416:
                    match = re.fullmatch(r"bytes \*/(\d+)", response.headers.get("Content-Range", ""))
                    if match and offset == int(match.group(1)):
                        reported_total = offset
                        break
                    raise RuntimeError(f"Unexpected HTTP 416 at byte {offset}")
                response.raise_for_status()
                content_range = response.headers.get("Content-Range", "")
                match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
                if offset and (response.status_code != 206 or not match or int(match.group(1)) != offset):
                    # Server ignored the range; restart cleanly rather than append a full response.
                    output.unlink(missing_ok=True)
                    raise RuntimeError("Server did not honor the resume range; restarting from byte zero")
                if match:
                    reported_total = int(match.group(3))
                elif response.headers.get("Content-Length"):
                    reported_total = int(response.headers["Content-Length"])
                mode = "ab" if offset and response.status_code == 206 else "wb"
                written = offset if mode == "ab" else 0
                next_report = written + 16 * 1024 * 1024
                with output.open(mode) as stream:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if not chunk:
                            continue
                        stream.write(chunk)
                        written += len(chunk)
                        if written >= next_report:
                            pct = (100 * written / reported_total) if reported_total else 0
                            print(f"Downloaded {written:,}/{reported_total:,} bytes ({pct:.1f}%)", flush=True)
                            next_report = written + 16 * 1024 * 1024
                actual = output.stat().st_size
                if reported_total and actual != reported_total:
                    raise RuntimeError(f"Incomplete file: {actual} of {reported_total} bytes")
                return actual
        except (requests.RequestException, OSError, RuntimeError) as exc:
            last_error = exc
            print(f"Download attempt {attempt + 1}/{retries} stopped: {type(exc).__name__}", flush=True)
            if attempt + 1 < retries:
                time.sleep(min(2 + attempt, 10))
    raise RuntimeError(f"Download did not complete; partial file kept at {output}") from last_error


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=URL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    size = download(args.url, args.output)
    print(f"Download complete: {args.output} ({size:,} bytes)")


if __name__ == "__main__":
    main()
