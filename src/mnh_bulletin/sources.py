"""This module reads the five exports without ever changing them, and records exactly which bytes a run read.

The pipeline never writes to the input folder. That folder is the record of what
the HMIS team exported; every fix happens downstream, in code, where it's visible.

Each run records every file's SHA-256. For the sample I was given on
16 Dec 2026 I also know the expected hashes, so a run can say whether it's
reading those exact files. A different hash isn't an error: next quarter's export
will differ. It only means what I found in the sample (the numbers
tests/test_sample.py pins) may not hold for these files.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pandas as pd

DATA_DIR_ENV = "MNH_DATA_DIR"
DEFAULT_DATA_DIR = Path("data")

# These are the SHA-256 hashes of the sample's five files, as I downloaded them on Wed 16 Dec 2026.
SAMPLE_SHA256: dict[str, str] = {
    "clinical_neonatal": "5e616b6ed642fcfa48ac214700278173b73650db5ddb96925cebf7b40790a357",
    "facilities": "b43d20bd4eb011c0fd75d3b5700f58234ecee5eaba7fe4ebe2fb99ca26f31179",
    "governance": "1009902e940b4b2b98766b395aa8804bb796b32233541c8fce0d84a36a944eb3",
    "healthcare_workers": "94437b72879949af4650c32bb180aab94d6846cec1530cd974f30ba524a13742",
    "operations": "2799dfc368acbee25efbbc4b28dc8af01899c7a7f71705664ca6d94b6b39ff48",
}
TABLES: tuple[str, ...] = tuple(SAMPLE_SHA256)


class MissingFileError(FileNotFoundError):
    """One of the five exports isn't in the input folder."""


def data_dir(explicit: str | Path | None = None) -> Path:
    """Choose the folder to read: the one given, else $MNH_DATA_DIR, else ./data."""
    if explicit is not None:
        return Path(explicit)
    from_env = os.environ.get(DATA_DIR_ENV)
    return Path(from_env) if from_env else DEFAULT_DATA_DIR


def path_of(table: str, raw_dir: Path) -> Path:
    return raw_dir / f"{table}.csv"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(raw_dir: Path) -> dict[str, str]:
    """Return each table's SHA-256, and stop if any file is missing.

    I stop rather than warn: a bulletin built on four of the five files would be
    wrong without saying so, and a warning scrolls past where a stopped run gets read.
    """
    missing = [path_of(t, raw_dir).name for t in TABLES if not path_of(t, raw_dir).exists()]
    if missing:
        raise MissingFileError(f"Not in {raw_dir}: {', '.join(missing)}. See data/README.md.")
    return {table: sha256_of(path_of(table, raw_dir)) for table in TABLES}


def matches_sample(hashes: dict[str, str]) -> dict[str, bool]:
    """Say for each table whether its file is byte for byte the sample of 16 Dec 2026."""
    return {table: SAMPLE_SHA256.get(table) == digest for table, digest in hashes.items()}


def read_raw(table: str, raw_dir: Path) -> pd.DataFrame:
    """Read one file exactly as written: every cell as text, nothing guessed.

    I switch off pandas' missing-value guessing on purpose. With its defaults,
    pandas turns the word "None" into a missing value, and in
    healthcare_workers.csv "None" is a real answer (no night-shift cover) for
    63 facilities. I'd rather see the raw text and convert each column
    deliberately, in parse.py, than let a library decide for me.

    The index is the row's line number in the file (the header is line 1), so any flagged row can be
    found in Excel or a text editor. Assumption: no field holds a line break, so a line is always a
    row. That is true of the sample's files.
    """
    frame = pd.read_csv(
        path_of(table, raw_dir),
        dtype=str,
        keep_default_na=False,
        na_filter=False,
        encoding="utf-8",
    )
    frame.index = pd.RangeIndex(2, len(frame) + 2, name="line")
    return frame


def read_all(raw_dir: Path) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Fingerprint the five files, then read them all as text."""
    hashes = fingerprint(raw_dir)
    return {table: read_raw(table, raw_dir) for table in TABLES}, hashes
