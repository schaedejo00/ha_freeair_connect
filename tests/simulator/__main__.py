"""Run a simulated device against a Home Assistant test instance.

python -m tests.simulator --url http://localhost:80 --serial 99999 --password secret
"""

import argparse
import time

from .device import FakeDevice


def main():
    """Push measurements once a minute and ask for commands every 20 seconds."""
    parser = argparse.ArgumentParser(description="Simulated freeAir device")
    parser.add_argument("--url", default="http://localhost:80")
    parser.add_argument("--serial", default="99999")
    parser.add_argument("--password", default="secret")
    args = parser.parse_args()

    device = FakeDevice(serial_no=args.serial, password=args.password)
    while True:
        print("data   ->", repr(device.push(args.url)))
        for _ in range(3):
            print("control ->", repr(device.poll(args.url)))
            time.sleep(20)


if __name__ == "__main__":
    main()
