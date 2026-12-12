# Qt-free core modules behind Qt adapters

A pet's life on screen (`pet_life.py`), the catalogue on disk (`catalogue.py`) and the shop's roster and preferences (`shop.py`) are plain Python modules that never import PySide6. `pets.py` keeps everything Qt: windows, painting, mouse events, QSettings, the tray, and the adapters that connect the two (the pet window feeding cursor, screens and time into `PetLife`; `QtStage` opening and closing pet windows for the `Shop`; the Trash callable for the `Catalogue`). Tests under `tests/` never import PySide6, so they run headless and without a display.

We chose this because every behaviour used to read `QCursor`, `QGuiApplication` and QSettings directly, which made nothing testable short of running the app and watching. The alternatives were testing the widgets through pytest-qt (needs a display, tests past the interface) or keeping one file and only extracting pure helpers (bugs stay in how they are called). Moving logic back into widgets, or importing Qt into the core modules, undoes this decision.

The modules are flat files in `src/`, next to `pets.py`, not a package: running `src/pets.py` puts `src/` on the import path, so PyInstaller and the launchers need nothing more than that script path.
