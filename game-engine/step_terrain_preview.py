"""Primo passo del terreno: visualizza quote e ombreggiatura dei soli dati gia sul disco."""

from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
import argparse
from data_store.paths import ELEVATION_DATA
from world_builder.terrain.local import load_patch,open_elevation


def main(argv=None):
    """Valida e carica il terreno prima di aprire la finestra; non avvia il gioco."""
    parser=argparse.ArgumentParser(description="Anteprima offline del terreno - San Giovanni Rotondo")
    parser.add_argument("--lat",type=float,default=41.70643)
    parser.add_argument("--lon",type=float,default=15.72770)
    parser.add_argument("--width-km",type=float,default=8)
    parser.add_argument("--spacing",type=float,default=60)
    parser.add_argument("--dem-folder",type=Path,default=None)
    parser.add_argument("--elevation-dataset",type=Path,default=None)
    args=parser.parse_args(argv)
    try:
        patch=load_patch(args.lat,args.lon,args.width_km*1000,args.spacing,
                         source=open_elevation(folder=args.dem_folder,dataset=args.elevation_dataset))
        print(f"Quote: {patch.heights.min():.1f} - {patch.heights.max():.1f} m s.l.m.")
        from game_engine.rendering.panda3d.terrain_preview import TerrainPreview
        app=TerrainPreview(patch)
        app.run()
    except (OSError,ValueError,RuntimeError,EOFError) as error:
        parser.exit(1,f"Anteprima terreno: {error}\n")


if __name__=="__main__":
    main()
