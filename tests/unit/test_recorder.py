"""Record the original data of a device."""

import base64
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import zipfile

import pytest

# The package itself needs Home Assistant, this module does not.
_PATH = (
    Path(__file__).parents[2] / "custom_components" / "freeair_connect" / "recorder.py"
)
_SPEC = importlib.util.spec_from_file_location("recorder", _PATH)
recorder = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(recorder)

DATA = bytes(range(48))


def _write_months(directory, count, generations, first_year=2024):
    client = recorder.PacketRecorder(directory, "99999", generations)
    for index in range(count):
        time = datetime(first_year + index // 12, index % 12 + 1, 5, tzinfo=timezone.utc)
        client.write(time, "2x14x0", DATA)
    return client


def _names(directory):
    return sorted(path.name for path in (directory / "99999").iterdir())


def test_content(tmp_path):
    """Every packet is one line, and the data can be restored."""
    client = recorder.PacketRecorder(tmp_path, "99999", 24)
    for minute in (4, 5):
        time = datetime(2026, 12, 29, 14, minute, 12, 345, tzinfo=timezone.utc)
        client.write(time, "2x14x0", DATA)
    path = tmp_path / "99999" / "freeair_99999_2026-12.csv"
    header, first, second = path.read_text().splitlines()
    assert header == "time;version;data"
    time, version, data = first.split(";")
    assert (time, version) == ("2026-12-29T14:04:12+00:00", "2x14x0")
    assert base64.b64decode(data) == DATA
    assert second.startswith("2026-12-29T14:05:12")


def test_compress_after_one_year(tmp_path):
    """The current file and the 11 before stay as they are."""
    _write_months(tmp_path, 14, generations=24)
    names = _names(tmp_path)
    assert names[:2] == ["freeair_99999_2024-01.zip", "freeair_99999_2024-02.zip"]
    assert names[2:] == [
        f"freeair_99999_{2024 + month // 12}-{month % 12 + 1:02}.csv"
        for month in range(2, 14)
    ]
    with zipfile.ZipFile(tmp_path / "99999" / names[0]) as archive:
        assert archive.namelist() == ["freeair_99999_2024-01.csv"]
        assert len(archive.read("freeair_99999_2024-01.csv").splitlines()) == 2


@pytest.mark.parametrize(("generations", "oldest"), [(24, "2024-07"), (3, "2026-04")])
def test_rotation(tmp_path, generations, oldest):
    """Compressed and uncompressed files count."""
    _write_months(tmp_path, 30, generations)
    names = _names(tmp_path)
    assert len(names) == generations
    assert names[0].startswith(f"freeair_99999_{oldest}")


def test_reduce_generations(tmp_path):
    """A lower number is used with the next packet after a restart."""
    _write_months(tmp_path, 6, generations=24)
    client = recorder.PacketRecorder(tmp_path, "99999", 2)
    client.write(datetime(2024, 6, 6, tzinfo=timezone.utc), "2x14x0", DATA)
    assert _names(tmp_path) == ["freeair_99999_2024-05.csv", "freeair_99999_2024-06.csv"]


def test_other_files_are_kept(tmp_path):
    """Only delete files that were created by the recorder."""
    directory = tmp_path / "99999"
    directory.mkdir()
    others = ["freeair_11111_2020-01.csv", "freeair_99999_2020-01 copy.csv", "notes.txt"]
    for name in others:
        (directory / name).write_text("test")
    _write_months(tmp_path, 3, generations=1)
    assert set(others) < set(_names(tmp_path))
    assert len(_names(tmp_path)) == 4


def test_interrupted_compression(tmp_path):
    """An incomplete archive is replaced, nothing gets lost."""
    _write_months(tmp_path, 12, generations=24)
    temporary = tmp_path / "99999" / "freeair_99999_2024-01.tmp"
    temporary.write_bytes(b"incomplete")
    client = recorder.PacketRecorder(tmp_path, "99999", 24)
    client.write(datetime(2025, 1, 5, tzinfo=timezone.utc), "2x14x0", DATA)
    assert not temporary.exists()
    with zipfile.ZipFile(temporary.with_suffix(".zip")) as archive:
        assert archive.testzip() is None


def test_error_is_logged_once(tmp_path, caplog):
    """An error does not raise an exception, and recording continues later."""
    blocker = tmp_path / "99999"
    blocker.write_text("not a directory")
    client = _write_months(tmp_path, 3, generations=24)
    assert caplog.text.count("Failed to record") == 1
    blocker.unlink()
    client.write(datetime(2024, 3, 6, tzinfo=timezone.utc), "2x14x0", DATA)
    assert _names(tmp_path) == ["freeair_99999_2024-03.csv"]
