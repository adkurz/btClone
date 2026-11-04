# Source boundaries

The application through accepted Phase 10 is described in
[architecture](../../docs/ARCHITECTURE.md). Current work is bug fixing and
preparation for the first beta test; see [phase status](../../docs/PHASE_STATUS.md).
The composition root is `main.py`; `python -m btclone` starts real adapters.
Domain/services remain independent of wx; only the GUI thread touches controls.
No later-phase production mocks or future-feature tabs are included.
