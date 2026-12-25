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
    "clinical_neonatal": "5634c5f084d4b017e2c6485f802504bc0ef099125c052f0e05dd341802112be5",
    "facilities": "14e2d90ab1316317f93031139e9fea240c3abeaf0944c3ec82ad0e7ab4d76431",
    "governance": "1390f2ddf28db4b1725235ff136697472c6c96e300443cdc3c78ddca0ad327e7",
    "healthcare_workers": "88687f4de2867667dd0d424fbb7406c026bf6e21f6e08a7ab66cfbb77d92ce07",
    "operations": "4ca09474a2f0ab0aa46ef6caa71136fd6a83cbe167da0699ebb15b6e300cf8df",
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
