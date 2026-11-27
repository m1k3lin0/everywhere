"""Unico punto in cui sono definiti i percorsi persistenti del progetto."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"
DOWNLOADS = DATA_ROOT / "downloads"
DATASETS = DATA_ROOT / "datasets"
CHUNK_CACHE = DATA_ROOT / "cache" / "chunks"
SECTOR_CACHE = DATA_ROOT / "cache" / "sectors"
DEFAULT_DATASET = DATASETS / "italy.world.json"
WORLD_WORKER = PROJECT_ROOT / "world-builder" / "worker.py"
ELEVATION_DATA = DATA_ROOT / "elevation"
TERRAIN_CACHE = DATA_ROOT / "cache" / "terrain"
DEFAULT_ELEVATION_DATASET=DATASETS/"italy.elevation.json"

