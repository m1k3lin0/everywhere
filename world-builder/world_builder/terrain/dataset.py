"""Descrittori altimetrici locali: copertura scelta, raster permanenti e download riprendibili."""

from math import floor,ceil
from pathlib import Path
import json
import os
from uuid import uuid4
from .hgt import tile_name,ATTRIBUTION


def coverage_tiles(path,margin_degrees=.05):
    """Seleziona i gradi che intersecano il GeoJSON, con margine per i chunk di confine."""
    from world_builder.osm.importer import load_coverage
    from shapely.geometry import box
    geometry=load_coverage(path).buffer(margin_degrees)
    west,south,east,north=geometry.bounds
    return [tile_name(y,x) for y in range(max(-89,floor(south)),min(89,ceil(north)))
            for x in range(max(-180,floor(west)),min(180,ceil(east)))
            if geometry.intersects(box(x,y,x+1,y+1))]


def write_manifest(path,folder,names,*,coverage=None):
    """Pubblica il catalogo senza richiedere che tutti i raster siano gia scaricati."""
    path,folder=Path(path).resolve(),Path(folder).resolve()
    path.parent.mkdir(parents=True,exist_ok=True)
    document={"format":"offline-elevation","version":1,"provider":"mapzen-skadi",
              "folder":os.path.relpath(folder,path.parent),"tiles":sorted(set(names)),
              "attribution":ATTRIBUTION}
    if coverage is not None:document["coverage"]=os.path.relpath(Path(coverage).resolve(),path.parent)
    temporary=path.with_name(path.name+"."+uuid4().hex+".tmp")
    try:
        temporary.write_text(json.dumps(document,indent=2),encoding="utf-8")
        temporary.replace(path)
    finally:temporary.unlink(missing_ok=True)


def dataset_info(path):
    """Conta disponibilita e spazio sul disco senza caricare i DEM in memoria."""
    from .hgt import HgtSource
    source=HgtSource(dataset=path)
    present=[]
    for name in sorted(source.allowed_tiles):
        try:present.append(source.path_for(name))
        except ValueError:pass
    return {"expected":len(source.allowed_tiles),"available":len(present),
            "bytes":sum(p.stat().st_size for p in present)}
