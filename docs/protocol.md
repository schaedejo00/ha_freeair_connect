# Protocol of the local server mode

This describes what is known about the communication of freeAir devices. bluMartin has not published a specification. Everything here comes from the existing decoder, recorded requests and reports of users, so other firmware versions may behave differently.

## Requests of the device

The device sends unencrypted HTTP requests to port 80.

| Request | Interval | Answer |
|---|---|---|
| `GET /apps/data/blucontrol/?s=…&b=…` | about 1 minute | `OK` |
| `GET /apps/data/blucontrol/control/?s=…&b=333` | about 15 to 20 seconds | a command or `OK` |

- `s` has the form `1x1x<serial number>y<version>`, for example `1x1x99999y2x14x0` for version 2.14.0.
- `b` contains the encrypted data as URL-safe Base64 with `;` instead of `=`.

## Commands

`heart__beat11<level><mode>` followed by a line break, for example `heart__beat1131` for level 3 in comfort mode.

- A command always contains both values.
- Some devices beep with every command, even if nothing changes. Send a command only once and answer `OK` otherwise.

| Mode | Meaning | Ends by itself after |
|---|---|---|
| 0, 1 | Comfort | |
| 2 | Sleep | 90 minutes |
| 3 | Turbo | 30 minutes |
| 4 | Turbo cool | 3 hours |
| 5, 6, 7 | Service, test, manufacturer (never send these) | |

## Encryption

The data has 48 bytes and is encrypted with AES in CBC mode. The key is the password of the device, filled up with the character `0`.

| | Key | Initialization vector | RSSI |
|---|---|---|---|
| Local server mode, and cloud with firmware up to 2.13, 2.20 and 2.21 | 16 bytes | `00 01 02 … 0f` | byte 47 |
| Cloud with other firmware versions | 32 bytes | the characters `0123456789012345` | byte 43 |

There is no checksum. A wrong password results in random values and can only be detected because many of them are impossible.

The position of each value is defined in the class `Data` in [FreeAir/\_\_init\_\_.py](../custom_components/freeair_connect/FreeAir/__init__.py).

## Cloud

- The cloud only returns the last data that the device has sent. It can be much older than in local server mode, and the interval can change at any time. New data can be recognized by its timestamp.
- After a command, the cloud keeps returning the old values until the device sends new data.
