"""Esegue i test dei tre componenti senza scaricare dati o aprire finestre."""
from pathlib import Path
import unittest
from bootstrap import configure_imports


def main():
    """Raccoglie le suite mantenute e restituisce un codice utile anche in CI."""
    configure_imports()
    root = Path(__file__).resolve().parent
    suite = unittest.TestSuite()
    for component in ("world-builder", "game-engine", "data"):
        folder = root / component / "tests"
        if folder.exists():
            suite.addTests(unittest.TestLoader().discover(str(folder)))
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
