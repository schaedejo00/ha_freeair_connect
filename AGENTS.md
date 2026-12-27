# Notes for AI agents and new contributors

Home Assistant integration for bluMartin freeAir devices, using the cloud or a local server.

- Read [docs/protocol.md](docs/protocol.md) and [docs/decisions.md](docs/decisions.md) before changing the behavior.
- Keep changes small. Do not change unique IDs, entity names, the domain or the stored configuration.
- `FreeAir/` must not import Home Assistant.
- Do not add real serial numbers, passwords or recorded data to the repository.

## Structure of `custom_components/freeair_connect`

| File | Content |
|---|---|
| `FreeAir/` | cloud requests, decryption, decoding, state of commands |
| `server.py` | local server, shared by all devices |
| `coordinator.py` | connects both with Home Assistant |
| `entity.py`, `sensor.py`, … | entities |

## Tests

```
pip install -r tests/requirements.txt
pytest
```

- `tests/unit` also runs on Windows and only needs `pytest`, `requests` and `cryptography`. `tests/integration` needs Linux or WSL.
- `tests/simulator` contains a simulated device with its own encoder. Do not reuse code of the integration there.
- Try a Home Assistant test instance with a simulated device: `python -m tests.simulator --url http://localhost:80`
