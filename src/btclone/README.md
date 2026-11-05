# Source boundaries

See [architecture](../../docs/ARCHITECTURE.md) and [verification](../../docs/TESTING.md).

The composition root is `main.py`; `python -m btclone` starts real adapters.
Domain/services remain independent of wx; only the GUI thread touches controls.
Enabled actions use working services and real adapters.
