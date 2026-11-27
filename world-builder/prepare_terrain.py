"""Scarica esplicitamente i DEM dell'area di prova; non elabora il PBF OSM."""

from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
import argparse
from world_builder.terrain.download import required_tiles,download_tile
from data_store.paths import ELEVATION_DATA,DOWNLOADS,DEFAULT_ELEVATION_DATASET
from world_builder.terrain.dataset import coverage_tiles,write_manifest,dataset_info


def main(argv=None):
    """Prepara San Giovanni Rotondo o un'altra piccola area scelta da coordinate."""
    parser=argparse.ArgumentParser(description="Preparazione DEM esplicita, separata dal gioco offline")
    parser.add_argument("--lat",type=float,default=41.70643)
    parser.add_argument("--lon",type=float,default=15.72770)
    parser.add_argument("--width-km",type=float,default=8)
    parser.add_argument("--folder",type=Path,default=ELEVATION_DATA)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--italy",action="store_true",help="Usa la copertura del PBF Italia gia scaricato")
    group.add_argument("--coverage",type=Path,help="Copertura GeoJSON di un'altra regione/paese")
    group.add_argument("--info",type=Path,help="Stato di un dataset altimetrico locale")
    parser.add_argument("--output",type=Path,help="Descrittore del dataset altimetrico")
    parser.add_argument("--plan",action="store_true",help="Elenca le tessere senza scaricare")
    args=parser.parse_args(argv)
    try:
        if args.info:
            info=dataset_info(args.info)
            print(f"DEM disponibili: {info['available']}/{info['expected']}; {info['bytes']/1024**2:.1f} MiB compressi")
            return
        coverage=DOWNLOADS/"italy.geojson" if args.italy else args.coverage
        names=coverage_tiles(coverage) if coverage else required_tiles(args.lat,args.lon,args.width_km*1000)
        print(f"DEM richiesti: {len(names)}; i raster gia presenti vengono riutilizzati",flush=True)
        if args.plan:
            print(" ".join(names))
            return
        output=args.output or (DEFAULT_ELEVATION_DATASET if args.italy else None)
        if args.coverage and output is None:
            raise ValueError("Con --coverage indica anche --output per il descrittore")
        if output:write_manifest(output,args.folder,names,coverage=coverage)
        failures=[]
        for i,name in enumerate(names,1):
            print(f"[DEM {i}/{len(names)}]",flush=True)
            try:download_tile(name,args.folder)
            except Exception as error:
                failures.append(name)
                print(f"[DEM non disponibile] {name}: {error}",flush=True)
        if failures:
            parser.exit(1,"DEM mancanti: "+", ".join(failures)+". Ripeti lo stesso comando per riprendere.\n")
        if output:
            info=dataset_info(output)
            print(f"Dataset pronto: {output} | {info['available']} DEM, {info['bytes']/1024**2:.1f} MiB")
    except Exception as error:
        parser.exit(1,f"Preparazione DEM fallita: {error}\n")


if __name__=="__main__":
    main()
