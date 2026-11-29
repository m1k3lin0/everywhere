"""Precalcola i piccoli modelli condivisi; non legge mappe e non scarica dati."""
from pathlib import Path
import sys,json,gzip
from dataclasses import asdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
from game_engine.core import model_assets
from game_engine.core.visual_theme import PALETTE_VERSION


def prepare():
    """Esporta mesh normalizzate e moduli stradali come dati numerici riusabili da altri motori."""
    from math import cos,sin,tau
    model_assets.IGNORE_PACK=True
    from game_engine.core.building_models import building_model
    from game_engine.core.vegetation_models import tree_model
    building_model.cache_clear();tree_model.cache_clear()
    data={'version':1,'palette':PALETTE_VERSION,'buildings':{},'vegetation':{},'roads':{}}
    for kind in ('small','house','block','highrise','industrial','church'):
        levels=(2,4,8,12) if kind in ('block','highrise') else (1,)
        for region in ('mediterranean','temperate','arid'):
            for variant in range(3):
                for floors in levels:
                    key=(kind,region,variant,floors)
                    data['buildings']['/'.join(map(str,key))]=[asdict(p) for p in building_model(*key)]
    for kind in ('conifer','broadleaf','olive','stone_pine','shrub'):
        data['vegetation'][kind]=[asdict(p) for p in tree_model(kind)]
    data['roads']['cap12']=[(cos(tau*i/12),sin(tau*i/12)) for i in range(12)]
    data['roads']['strip']=[[(0,1,0),(0,-1,0),(1,-1,0)],[(0,1,0),(1,-1,0),(1,1,0)]]
    target=model_assets.MODEL_PACK;target.parent.mkdir(parents=True,exist_ok=True)
    payload=gzip.compress(json.dumps(data,separators=(',',':')).encode(),mtime=0)
    temporary=target.with_suffix('.tmp');temporary.write_bytes(payload);temporary.replace(target)
    print(f'Modelli precalcolati: {len(data["buildings"])} edifici, {len(data["vegetation"])} piante, moduli stradali; {len(payload)/1024:.0f} KiB')
    return target

if __name__=='__main__':prepare()
