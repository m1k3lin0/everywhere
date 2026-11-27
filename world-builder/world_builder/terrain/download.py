"""Preparazione esplicita dei soli DEM richiesti; il lettore del gioco resta offline."""

from datetime import datetime,timezone
from math import floor
from pathlib import Path
from uuid import uuid4
import hashlib
import json
from data_store.paths import ELEVATION_DATA
from world_builder.geo import GeoFrame,tile_at
from .hgt import tile_name,read_hgt,ATTRIBUTION

BASE_URL="https://elevation-tiles-prod.s3.amazonaws.com/skadi"


def required_tiles(lat,lon,width):
    """Elenca i gradi che coprono l'area metrica, compresi i bordi campionati."""
    if not 0<width<=50000:
        raise ValueError("L'area DEM deve essere compresa fra 0 e 50 km")
    frame=GeoFrame.for_tile(tile_at(lat,lon))
    half_lat,half_lon=width/(2*frame.ky),width/(2*frame.kx)
    if lon-half_lon < -180 or lon+half_lon >=180:
        raise ValueError("Per questa preparazione scegli un'area che non attraversi l'antimeridiano")
    names=[tile_name(y,x) for y in range(floor(lat-half_lat),floor(lat+half_lat)+1)
           for x in range(floor(lon-half_lon),floor(lon+half_lon)+1)]
    if len(names)>9:
        raise ValueError("Area troppo ampia a questa latitudine: riduci --width-km")
    return names


def download_tile(name,folder=ELEVATION_DATA):
    """Scarica una volta, valida e pubblica atomicamente; un errore non lascia raster visibili."""
    import requests
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    destination=folder/(name+".hgt.gz")
    if destination.exists():
        try:
            read_hgt(destination)
            print(f"[DEM locale] {destination}",flush=True)
            return destination
        except (OSError,ValueError,EOFError):
            print(f"[DEM corrotto] {name}: ripreparo il raster",flush=True)
    url=f"{BASE_URL}/{name[:3]}/{name}.hgt.gz"
    temporary=folder/("."+uuid4().hex+".hgt.gz")
    print(f"[download DEM] {name}: {url}",flush=True)
    checksum=hashlib.sha256()
    try:
        size=0
        with requests.get(url,stream=True,timeout=(10,60)) as response:
            response.raise_for_status()
            with temporary.open("wb") as stream:
                for block in response.iter_content(256*1024):
                    size+=len(block)
                    if size>64*1024**2:
                        raise ValueError("Risposta DEM troppo grande")
                    stream.write(block)
                    checksum.update(block)
        read_hgt(temporary)
        temporary.replace(destination)
        metadata={"source":url,"sha256":checksum.hexdigest(),"bytes":size,
                  "accessed_utc":datetime.now(timezone.utc).isoformat(),
                  "attribution":ATTRIBUTION,
                  "credits":"https://github.com/tilezen/joerd/blob/master/docs/attribution.md"}
        destination.with_suffix(".json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
        print(f"[DEM pronto] {size/1024**2:.1f} MiB compressi",flush=True)
        return destination
    finally:
        temporary.unlink(missing_ok=True)
