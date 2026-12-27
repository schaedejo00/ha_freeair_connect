# Design decisions

Reasons for behavior that may look unusual in the code.

| Decision | Reason |
|---|---|
| Send a local command once, without a retry | Some devices beep with every command. If the next two packets do not confirm the command, the real values are shown and a warning is logged. |
| Never send values that were received from the device back to it, except as the unchanged part of a command | This would revert changes made with the button at the device. |
| Refresh cloud data before a command | A command always contains level and mode. The unchanged value must be up to date. |
| Do not use the age of cloud data | The interval of the cloud is unknown and can change. Cloud devices are only unavailable if a request fails. |
| Local devices are unavailable after 15 minutes without data | They normally send data every minute. |
| Tolerate one impossible value | A sensor can be defective. See `Connect._check_password`. |
| No upper limit for operating hours | Devices can run for decades. |
| Wait for three bad packets or rejected logins before asking for a password | A single one can be a transmission error or a problem of the cloud. |
| No address filter for the local server | Devices may be in another subnet. |
| `FreeAir/` does not import Home Assistant | It can be used and tested without it, for example with `test.py`. |

## Not verified with a real device

- Whether the beeping stops. It was reported in issue 32 and discussion 29 of `mampfes/ha_freeair_connect`.
- Whether changing the level during turbo restarts the 30 minutes.
- What the damper positions 0 to 31 mean exactly.
