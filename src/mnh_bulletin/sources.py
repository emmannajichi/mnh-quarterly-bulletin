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
import io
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

# These are the hashes of the made-up files in data-example/. A page built from them has to say they are made up,
# or a reader could take six invented facilities for real ones.
EXAMPLE_SHA256: dict[str, str] = {
    "clinical_neonatal": "98e532884a6662478b8daa3b7a78352bbcc446ed5bdc61b93ddb90172db50b21",
    "facilities": "9cf04ba00cc686515b0ad36b026a820a94dfedc723f0e211852e59de0cf1e4ce",
    "governance": "382a3ccdd359ecda9ea0cd6b48755553b0b04d6c3508d2fa8b40331396c75b11",
    "healthcare_workers": "f210349f57ad25e0722d95cefb7c26cee608ca1907cc923caea94b83dd3db067",
    "operations": "85c78ee0586d940a46d7138ff9c29b7649ee8efa72c6feb08a5a6a515e54fb6c",
}


class MissingFileError(FileNotFoundError):
    """One of the five exports isn't in the input folder."""


def data_dir(explicit: str | Path | None = None) -> Path:
    """Choose the folder to read: the one given, else $MNH_DATA_DIR, else ./data."""
    if explicit is not None:
        return Path(explicit)
    from_env = os.environ.get(DATA_DIR_ENV)
    return Path(from_env) if from_env else DEFAULT_DATA_DIR


def path_of(table: str, raw_dir: Path) -> Path:
    """Return where one table's file should be."""
    return raw_dir / f"{table}.csv"


def sha256_of(path: Path) -> str:
    """Return a file's SHA-256, read in pieces so a large file doesn't fill the memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(raw_dir: Path) -> dict[str, str]:
    """Return each table's SHA-256, and stop if any file is missing.

    The bulletin's figures come from clinical_neonatal.csv, facilities.csv and one column of
    governance.csv. The other two files are only checked. I still stop when either of those is
    missing, because their checks would vanish without a trace, and a missing file usually means
    the export failed.
    """
    missing = [path_of(t, raw_dir).name for t in TABLES if not path_of(t, raw_dir).exists()]
    if missing:
        raise MissingFileError(f"Not in {raw_dir}: {', '.join(missing)}. See data/README.md.")
    return {table: sha256_of(path_of(table, raw_dir)) for table in TABLES}


def matches_sample(hashes: dict[str, str]) -> dict[str, bool]:
    """Say for each table whether its file is byte for byte the sample of 16 Dec 2026."""
    return {table: SAMPLE_SHA256.get(table) == digest for table, digest in hashes.items()}


def origin(hashes: dict[str, str]) -> str:
    """Say which files a run read: the "sample", the made-up "example" set, or other "exports"."""
    if hashes and all(matches_sample(hashes).values()):
        return "sample"
    if hashes and hashes == {t: EXAMPLE_SHA256[t] for t in hashes}:
        return "example"
    return "exports"


def decoded(path: Path) -> str:
    """Return a file's text, or stop and say what is wrong with the file and how to put it right.

    Assumption: an export is a CSV with commas, saved as UTF-8. Excel often saves something else, so
    each message names the file and the menu choice that fixes it."""
    data = path.read_bytes()
    if not data.strip():
        raise ValueError(f"{path.name} is empty. Export it again.")
    if data.startswith(b"PK"):
        raise ValueError(f'{path.name} is an Excel workbook, not a CSV. In Excel, save it as "CSV UTF-8".')
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        line = data.count(b"\n", 0, err.start) + 1
        raise ValueError(
            f'{path.name} has a character on line {line} that isn\'t UTF-8. In Excel, save it as "CSV UTF-8".'
        ) from err
    header = text.splitlines()[0]
    if ";" in header and "," not in header:
        raise ValueError(f"{path.name} has its columns split by semicolons. Save it with commas.")
    return text


def read_with_defaults(table: str, raw_dir: Path) -> pd.DataFrame:
    """Read one file the way pandas would if nobody told it anything, with the same line numbers as read_raw.
    Only check C09 uses it, to show what a careless read would lose."""
    frame = pd.read_csv(io.StringIO(decoded(path_of(table, raw_dir))), skip_blank_lines=False)
    frame.index = pd.RangeIndex(2, len(frame) + 2, name="line")
    return frame


def read_raw(table: str, raw_dir: Path) -> pd.DataFrame:
    """Read one file exactly as written: every cell as text, nothing guessed.

    I switch off pandas' missing-value guessing on purpose. With its defaults,
    pandas turns the word "None" into a missing value, and in
    healthcare_workers.csv "None" is a real answer (no night-shift cover) for
    63 facilities. I'd rather see the raw text and convert each column
    deliberately, in parse.py, than let a library decide for me.

    The index is the row's line number in the file (the header is line 1), so any flagged row can be
    found in Excel or a text editor. I count blank lines before I drop them, or every number after
    one would be wrong. Assumption: no field holds a line break, so a line is always a row. That is
    true of the sample's files.
    """
    path = path_of(table, raw_dir)
    try:
        frame = pd.read_csv(
            io.StringIO(decoded(path)), dtype=str, keep_default_na=False, na_filter=False, skip_blank_lines=False
        )
    except pd.errors.ParserError as err:
        raise ValueError(f"{path.name} can't be read as a table: {err}") from err
    frame.index = pd.RangeIndex(2, len(frame) + 2, name="line")
    frame = frame.fillna("")
    # Excel leaves rows of nothing but commas under a table, and they aren't reports.
    frame = frame[frame.apply(lambda cells: cells.str.strip().ne("")).any(axis=1)]
    if frame.empty:
        raise ValueError(f"{path.name} has a header and no rows. Export it again.")
    return frame


def read_all(raw_dir: Path) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Fingerprint the five files, then read them all as text."""
    hashes = fingerprint(raw_dir)
    return {table: read_raw(table, raw_dir) for table in TABLES}, hashes
