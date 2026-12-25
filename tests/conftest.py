"""These are the shared fixtures: the made-up exports every run can use, and the sample when it's present.

The sample's tests pin the numbers the bulletin and my write-up quote. They
run only where the five sample files are available (in data/, or in the
folder $MNH_SAMPLE_DIR names) and are byte for byte the files of 16 Dec 2026.
CI doesn't have them, so CI skips those tests and says so.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from mnh_bulletin import sources
from mnh_bulletin.parse import Data, build
from tests import made_up

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def made_up_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return made_up.write(tmp_path_factory.mktemp("made_up"))


@pytest.fixture(scope="session")
def sample_dir() -> Path:
    folder = Path(os.environ.get("MNH_SAMPLE_DIR", ROOT / "data"))
    try:
        hashes = sources.fingerprint(folder)
    except sources.MissingFileError:
        pytest.skip(f"the sample's five files aren't in {folder}")
    if not all(sources.matches_sample(hashes).values()):
        pytest.skip(f"the files in {folder} aren't the sample of 16 Dec 2026")
    return folder


@pytest.fixture(scope="session")
def sample_data(sample_dir: Path) -> Data:
    raw, _ = sources.read_all(sample_dir)
    return build(raw)


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.environ.get("MNH_TEST_DATABASE_URL")
    if not url:
        pytest.skip("MNH_TEST_DATABASE_URL isn't set, so there's no PostgreSQL to test against")
    return url
