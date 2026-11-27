"""Avvio dei comandi del world builder da qualsiasi cartella."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
from world_builder.cli.prepare import main

if __name__ == "__main__":
    raise SystemExit(main())

