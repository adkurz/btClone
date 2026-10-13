# Source boundaries

The runnable Phase 1–3 package is described in [architecture](../../docs/ARCHITECTURE.md).
The composition root is `main.py`; `python -m rclone_manager` starts real adapters.
Domain/services remain independent of wx; only the GUI thread touches controls.
No later-phase production mocks or future-feature tabs are included.
