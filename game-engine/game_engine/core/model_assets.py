"""Catalogo di mesh precalcolate portabile: soltanto numeri, colori e triangoli."""
from pathlib import Path
from functools import lru_cache
import gzip,json
from .landmarks.mesh import MeshPart
from .visual_theme import PALETTE_VERSION

MODEL_PACK=Path(__file__).resolve().parents[2]/'assets'/'models'/'shared_models.json.gz'
IGNORE_PACK=False

@lru_cache(maxsize=1)
def model_tables():
    """Apre una volta il piccolo pacchetto; ricette obsolete ricadono sui generatori inclusi."""
    if IGNORE_PACK or not MODEL_PACK.is_file():return {}
    try:
        data=json.loads(gzip.decompress(MODEL_PACK.read_bytes()))
        return data if data.get('version')==1 and data.get('palette')==PALETTE_VERSION else {}
    except (OSError,ValueError):return {}

@lru_cache(maxsize=256)
def mesh_parts(group,key):
    """Congela i dati dell'asset per poterli condividere senza copie fra tutte le istanze."""
    if IGNORE_PACK:return None
    parts=model_tables().get(group,{}).get(key)
    if parts is None:return None
    return tuple(MeshPart(p['name'],tuple(tuple(tuple(v) for v in f) for f in p['faces']),tuple(p['color'])) for p in parts)
