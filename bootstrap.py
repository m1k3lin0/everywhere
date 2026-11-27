"""Rende importabili i tre componenti quando avvii uno script del progetto."""

from pathlib import Path
import sys


def configure_imports():
    """Aggiunge le radici dei pacchetti, indipendentemente dalla cartella di avvio."""
    root = Path(__file__).resolve().parent
    for name in ("world-builder", "game-engine", "data"):
        path = str(root / name)
        if path not in sys.path:
            sys.path.insert(0, path)

