"""Avvio isolato del generatore di settori: annullabile alla chiusura del gioco."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
from world_builder.osm.sector import main

if __name__ == "__main__":
    main()
