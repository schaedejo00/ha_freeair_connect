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

    def __init__(self, directory, serial_no):
        self._directory = Path(directory) / serial_no
        self._serial_no = serial_no
        self._compressed_in = None
        self._failed = False
        self._lock = threading.Lock()

    def write(self, timestamp, version, data):
        """Add a packet. An error must not affect the sensors."""
        with self._lock:
            try:
                self._write(timestamp, version, data)
                month = (timestamp.year, timestamp.month)
                if self._compressed_in != month:
                    self._compress_old_files(month)
                    self._compressed_in = month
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

    def _compress_old_files(self, current_month):
        pattern = re.compile(
            rf"freeair_{re.escape(self._serial_no)}_(\d{{4}})-(\d{{2}})\.csv"
        )
        for path in list(self._directory.iterdir()):
            if match := pattern.fullmatch(path.name):
                year, month = int(match[1]), int(match[2])
                age = (current_month[0] - year) * 12 + current_month[1] - month
                # Never overwrite an archive, for example after the clock was wrong.
                if age >= COMPRESS_AFTER_MONTHS and not path.with_suffix(".zip").exists():
                    self._compress(path)

    def _compress(self, path):
        # The original is deleted only after the archive is complete.
        temporary = path.with_suffix(".tmp")
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(path, path.name)
        os.replace(temporary, path.with_suffix(".zip"))
        path.unlink()
