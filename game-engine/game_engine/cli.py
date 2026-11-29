"""Punto di composizione: sceglie sorgente dati e backend grafico."""
import argparse
from pathlib import Path
from world_builder.provider import DatasetProvider
from data_store.paths import DEFAULT_DATASET
from world_builder.settings import StreamSettings
from world_builder.models import WorldScene
from world_builder.geo import tile_at, GeoFrame
from world_builder.scene import compose_snapshot
from world_builder.landmarks.catalog import default_catalog

def initial_scene(provider, lat, lon, *, offline=True,catalog=None):
    """Usa dati gia presenti oppure prepara una finestra di caricamento."""
    tile = tile_at(lat, lon)
    frame = GeoFrame.for_tile(tile)
    chunk = provider.seed(tile)
    if chunk is not None:
        return compose_snapshot((chunk,), frame,catalog=catalog), None
    if offline and not provider.available(tile):
        raise ValueError("La posizione non e coperta dal dataset locale")
    bounds = frame.bounds_for(tile)
    placeholder = WorldScene(
        reference_tile=tile, origin_latlon=(frame.lat, frame.lon), bounds=bounds,
        buildings=(), attribution="Â© OpenStreetMap contributors, ODbL",
        loaded_bounds=(bounds,), tiles=(),
    )
    return placeholder, tile

def main(argv=None, *, renderer_factory=None, provider_factory=None):
    """Valida coordinate e dati, poi avvia il backend e il provider scelti."""
    parser = argparse.ArgumentParser(description="Esplorazione offline: chunk generati dal PBF locale")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--lat", type=float, default=41.70643)
    parser.add_argument("--lon", type=float, default=15.72770)
    parser.add_argument("--cache-mb", type=int, default=256)
    parser.add_argument("--cache-days", type=float, default=30)
    parser.add_argument("--sector-cache-mb", type=int, default=512)
    parser.add_argument("--terrain",action="store_true",help="Appoggia la scena sui DEM locali; nessun download")
    parser.add_argument("--dem-folder",type=Path,default=None)
    parser.add_argument("--elevation-dataset",type=Path,default=None,help="Dataset altimetrico locale")
    parser.add_argument("--landmarks",choices=("auto","enhanced"),default="enhanced",
                        help="auto usa solo OSM; enhanced abilita anche le rifiniture del catalogo locale")
    parser.add_argument("--diagnostics",action="store_true",help="Mostra subito il pannello GPU e prestazioni (F3)")
    args = parser.parse_args(argv)
    provider = None
    try:
        settings = StreamSettings(radius=2,max_memory_chunks=128,complete_neighborhood=True,
                                  landmark_presets=args.landmarks=="enhanced",
                                  terrain_enabled=args.terrain,dem_folder=str(args.dem_folder) if args.dem_folder else None,
                                  elevation_dataset=str(args.elevation_dataset) if args.elevation_dataset else None,
                                  max_disk_bytes=args.cache_mb * 1024 ** 2,
                                  max_sector_bytes=args.sector_cache_mb * 1024 ** 2,
                                  max_age_days=args.cache_days)
        provider = (provider_factory or DatasetProvider)(args.dataset, settings)
        # Verifica puntuale della copertura, prima di aprire qualsiasi finestra.
        if not provider.contains(args.lat, args.lon):
            raise ValueError(
                f"Coordinate {args.lat}, {args.lon} fuori dal dataset '{provider.name}'. "
                "Prepara un estratto che includa questa zona. Nessun download automatico."
            )
        print(f"Dataset offline: {provider.name} | {provider.dataset.path}")
        scene, bootstrap_tile = initial_scene(provider, args.lat, args.lon, offline=True,
                                              catalog=default_catalog(settings.landmark_presets))
        if args.terrain:
            from world_builder.terrain.local import attach_terrain,open_elevation
            source=open_elevation(folder=args.dem_folder,dataset=args.elevation_dataset)
            source.height_at(args.lat,args.lon)  # Dati mancanti segnalati prima della finestra.
            scene=attach_terrain(scene,source=source)
        if renderer_factory is None:
            from game_engine.rendering.panda3d.app import GameApplication
            renderer_factory = GameApplication
        app = renderer_factory(scene, settings, provider=provider, bootstrap_tile=bootstrap_tile)
        if args.diagnostics and hasattr(app,"diagnostics"):app.diagnostics.toggle()
        app.set_start_position(args.lat, args.lon)
        app.run()
    except (OSError, ValueError, RuntimeError) as error:
        if provider is not None:
            provider.close()
        parser.exit(1, f"Errore: {error}\n")
    finally:
        if provider is not None:
            provider.close()
