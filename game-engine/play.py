"""Avvia il gioco con il backend grafico predefinito."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
from game_engine.cli import main

if __name__ == "__main__":
    main()

