"""Record the original data of a device, for example for later analysis."""

import base64
import logging
import os
import re
import threading
import zipfile
from pathlib import Path

_LOGGER = logging.getLogger(__name__)

# The current file and those of the previous 11 months are not compressed.
COMPRESS_AFTER_MONTHS = 12


class PacketRecorder:
    """Write all data packets of one device to one file per month."""

    def __init__(self, directory, serial_no, generations):
        self._directory = Path(directory) / serial_no
        self._serial_no = serial_no
        self._generations = generations
        self._cleaned_up_in = None
        self._failed = False
        self._lock = threading.Lock()

    def write(self, timestamp, version, data):
        """Add a packet. An error must not affect the sensors."""
        with self._lock:
            try:
                self._write(timestamp, version, data)
                month = (timestamp.year, timestamp.month)
                if self._cleaned_up_in != month:
                    self._clean_up(month)
                    self._cleaned_up_in = month
            except OSError as error:
                if not self._failed:
                    _LOGGER.error(
                        "Failed to record the data of device %s: %s",
                        self._serial_no,
                        error,
                    )
                self._failed = True
            else:
                self._failed = False

    def _write(self, timestamp, version, data):
        self._directory.mkdir(parents=True, exist_ok=True)
        path = self._directory / f"freeair_{self._serial_no}_{timestamp:%Y-%m}.csv"
        with path.open("a", encoding="ascii", newline="\n") as file:
            if file.tell() == 0:
                file.write("time;version;data\n")
            time = timestamp.isoformat(timespec="seconds")
            file.write(f"{time};{version};{base64.b64encode(data).decode()}\n")

    def _clean_up(self, current_month):
        """Delete the oldest files and compress those that are older than a year."""
        pattern = re.compile(
            rf"freeair_{re.escape(self._serial_no)}_(\d{{4}})-(\d{{2}})\.(?:csv|zip)"
        )
        files = {}
        for path in self._directory.iterdir():
            if match := pattern.fullmatch(path.name):
                month = (int(match[1]), int(match[2]))
                files.setdefault(month, []).append(path)

        months = sorted(files, reverse=True)
        for month in months[self._generations :]:
            for path in files[month]:
                path.unlink()
        for month in months[: self._generations]:
            age = (current_month[0] - month[0]) * 12 + current_month[1] - month[1]
            if age >= COMPRESS_AFTER_MONTHS:
                for path in files[month]:
                    if path.suffix == ".csv":
                        self._compress(path)

    def _compress(self, path):
        # The original is deleted only after the archive is complete.
        temporary = path.with_suffix(".tmp")
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(path, path.name)
        os.replace(temporary, path.with_suffix(".zip"))
        path.unlink()
