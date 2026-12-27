"""Skip the tests that need Home Assistant if it is not installed."""

from importlib.util import find_spec

if find_spec("homeassistant") is None:
    collect_ignore = ["integration"]
