#!/usr/bin/env python3
"""Official INRAE Dataset 4 Download and Cryptographic Verification Script.

Downloads the official research dataset from Recherche Data Gouv (French National
Research Data Repository) and verifies its SHA-256 checksum and exact file size.

Dataset citation:
  INRAE UMR Herbivores (2024). Data on cow activity in relation to health and welfare (Version 1.1).
  Recherche Data Gouv, DOI: 10.15454/52J8YS
  Dataverse Handle: doi:10.15454/52J8YS/M6YTNA
  License: Open Database License (ODbL) / CC BY 4.0
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys
import httpx

EXPECTED_SHA256 = "c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f"
EXPECTED_SIZE_BYTES = 168_135_595
DATASET_DOI = "10.15454/52J8YS"
PERSISTENT_ID = "doi:10.15454/52J8YS/M6YTNA"
DOWNLOAD_URL = (
    "https://entrepot.recherche.data.gouv.fr/api/access/datafile/:persistentId"
    f"?persistentId={PERSISTENT_ID}&format=original"
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TARGET = (
    REPO_ROOT / "datasets" / "inrae_52J8YS_v1.1" / "original" / "dataset4-1.csv"
)


def compute_file_sha256(path: Path) -> tuple[str, int]:
    """Compute SHA-256 checksum and total byte size of a file."""
    hasher = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            hasher.update(chunk)
            size += len(chunk)
    return hasher.hexdigest(), size


def verify_existing_file(path: Path) -> bool:
    """Verify whether an existing file matches expected cryptographic specs."""
    if not path.exists():
        return False
    print(f"Checking existing file: {path} ...", flush=True)
    digest, size = compute_file_sha256(path)
    if digest == EXPECTED_SHA256 and size == EXPECTED_SIZE_BYTES:
        print(f"VERIFIED: {path.name} is complete and cryptographically valid.")
        print(f"  Exact Size: {size:,} bytes")
        print(f"  SHA-256:    {digest}")
        return True
    print(f"MISMATCH in existing file {path}:")
    print(f"  Expected Size: {EXPECTED_SIZE_BYTES:,} bytes | Found: {size:,} bytes")
    print(f"  Expected SHA:  {EXPECTED_SHA256}")
    print(f"  Found SHA:     {digest}")
    return False


def download_dataset(target_path: Path, *, force: bool = False) -> None:
    """Download official dataset with streaming hash calculation and atomic rename."""
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_path.exists() and not force:
        if verify_existing_file(target_path):
            print("File is already in place with matching checksum. No download required.")
            return
        print(
            "Existing file failed checksum verification. "
            "Re-downloading to replace corrupted file...",
            flush=True,
        )

    part_path = target_path.with_suffix(target_path.suffix + ".part")
    if part_path.exists():
        part_path.unlink()

    print(f"Initiating download for INRAE Dataset 4 (DOI: {DATASET_DOI})")
    print(f"Source URL: {DOWNLOAD_URL}")
    print(f"Destination: {target_path}", flush=True)

    hasher = hashlib.sha256()
    downloaded_bytes = 0

    try:
        timeout = httpx.Timeout(connect=30.0, read=120.0, write=30.0, pool=30.0)
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            with client.stream("GET", DOWNLOAD_URL) as response:
                response.raise_for_status()
                content_length = int(response.headers.get("content-length", 0))
                print(f"Connected. Content-Length: {content_length:,} bytes. Streaming...", flush=True)

                with part_path.open("wb") as f:
                    for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                        if not chunk:
                            continue
                        f.write(chunk)
                        hasher.update(chunk)
                        downloaded_bytes += len(chunk)
                        if downloaded_bytes % (10 * 1024 * 1024) < len(chunk):
                            progress_mb = downloaded_bytes / (1024 * 1024)
                            total_mb = (content_length or EXPECTED_SIZE_BYTES) / (1024 * 1024)
                            print(f"  Downloaded {progress_mb:.1f} MB / {total_mb:.1f} MB ...", flush=True)

        actual_sha = hasher.hexdigest()
        print(f"Download stream finished. Bytes: {downloaded_bytes:,}. Verifying checksum...", flush=True)

        if downloaded_bytes != EXPECTED_SIZE_BYTES:
            raise ValueError(
                f"Byte size mismatch: expected {EXPECTED_SIZE_BYTES:,} bytes, "
                f"received {downloaded_bytes:,} bytes."
            )

        if actual_sha != EXPECTED_SHA256:
            raise ValueError(
                f"Cryptographic SHA-256 mismatch!\n"
                f"  Expected: {EXPECTED_SHA256}\n"
                f"  Computed: {actual_sha}"
            )

        part_path.replace(target_path)
        print(f"SUCCESS: Dataset saved and verified at {target_path}")
        print(f"  SHA-256: {actual_sha}")
        print(f"  Size:    {downloaded_bytes:,} bytes")

    except Exception as exc:
        if part_path.exists():
            part_path.unlink()
        print(f"ERROR: Download failed or verification rejected: {exc}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download and verify official INRAE Dataset 4 (dataset4-1.csv)."
    )
    parser.add_argument(
        "--target",
        type=Path,
        default=DEFAULT_TARGET,
        help=f"Target file path (default: {DEFAULT_TARGET})",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Only verify existing file without initiating a download.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-download even if an existing file matches.",
    )
    args = parser.parse_args()

    if args.check_only:
        valid = verify_existing_file(args.target)
        sys.exit(0 if valid else 1)

    download_dataset(args.target, force=args.force)


if __name__ == "__main__":
    main()
