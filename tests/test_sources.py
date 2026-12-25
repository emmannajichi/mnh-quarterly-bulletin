"""These tests cover the input files: they are found or the run stops, they are fingerprinted, and they are read
without guessing."""

from pathlib import Path

import pytest

from mnh_bulletin import sources


def test_read_raw_keeps_the_word_none(tmp_path: Path):
    (tmp_path / "healthcare_workers.csv").write_text(
        "facility_id,night_shift_coverage\r\nGAS001,None\r\n", encoding="utf-8"
    )
    frame = sources.read_raw("healthcare_workers", tmp_path)
    assert frame.loc[2, "night_shift_coverage"] == "None"


def test_index_is_the_line_number(tmp_path: Path):
    (tmp_path / "operations.csv").write_text("facility_id\nA\nB\n", encoding="utf-8")
    assert list(sources.read_raw("operations", tmp_path).index) == [2, 3]


def test_a_missing_file_stops_the_run(tmp_path: Path):
    (tmp_path / "facilities.csv").write_text("facility_id\n", encoding="utf-8")
    with pytest.raises(sources.MissingFileError, match="clinical_neonatal.csv") as err:
        sources.fingerprint(tmp_path)
    assert "facilities.csv" not in str(err.value)


def test_another_export_is_fingerprinted_and_named_as_such(made_up_dir: Path):
    hashes = sources.fingerprint(made_up_dir)
    assert set(hashes) == set(sources.TABLES)
    assert all(len(h) == 64 for h in hashes.values())
    assert not any(sources.matches_sample(hashes).values())


def test_the_data_folder_comes_from_the_flag_then_the_environment_then_the_default(monkeypatch, tmp_path: Path):
    monkeypatch.delenv(sources.DATA_DIR_ENV, raising=False)
    assert sources.data_dir() == Path("data")
    monkeypatch.setenv(sources.DATA_DIR_ENV, str(tmp_path))
    assert sources.data_dir() == tmp_path
    assert sources.data_dir("elsewhere") == Path("elsewhere")


@pytest.mark.sample
def test_the_sample_files_are_the_ones_of_16_december(sample_dir: Path):
    assert all(sources.matches_sample(sources.fingerprint(sample_dir)).values())
