"""Comandi pubblici per registrare il PBF, indicizzarlo e generare dati locali."""

import argparse
import json
from pathlib import Path
import re

from data_store.chunk_cache import GeneratedCache
from data_store.paths import CHUNK_CACHE, DATASETS, DOWNLOADS, DEFAULT_DATASET
from world_builder.geo import tile_at, neighbors, GeoFrame
from world_builder.osm.download import download
from world_builder.osm.importer import load_coverage
from world_builder.osm.index import build_index
from world_builder.sources.local_pbf import register_pbf, open_dataset
from world_builder.scene import compose_document
from world_builder.landmarks.catalog import default_catalog

REGIONS = {
    "italy": ("Italia", "europe/italy"),
    "sud": ("Sud Italia, inclusa Puglia", "europe/italy/sud"),
    "centro": ("Centro Italia", "europe/italy/centro"),
    "nord-est": ("Nord-Est Italia", "europe/italy/nord-est"),
    "nord-ovest": ("Nord-Ovest Italia", "europe/italy/nord-ovest"),
    "isole": ("Isole", "europe/italy/isole"),
}


def choose_region():
    """Mostra gli estratti disponibili quando non e stato indicato un nome."""
    keys = list(REGIONS)
    for number, key in enumerate(keys, 1):
        print(f"  {number}. {REGIONS[key][0]} ({key})")
    answer = input("Scegli nome o numero [italy]: ").strip() or "italy"
    if answer.isdigit() and 1 <= int(answer) <= len(keys):
        return keys[int(answer) - 1]
    if answer not in REGIONS:
        raise ValueError("Regione non riconosciuta")
    return answer


def prepare(args):
    """Riusa o scarica il PBF e registra la copertura, senza convertirlo tutto."""
    region = args.region or ("custom" if args.input else choose_region())
    output = (args.output or DATASETS / f"{region}.world.json").resolve()
    if output.suffix != ".json":
        raise ValueError("Il descrittore deve avere estensione .world.json")
    if output.exists() and not args.force and not args.refresh:
        dataset = open_dataset(output)
        print(f"[pronto] {dataset.metadata['name']}: {output}\nNessun download o registrazione ripetuta.")
        dataset.close()
        return
    if args.input:
        if not args.coverage:
            raise ValueError("Con --input serve --coverage, il GeoJSON della copertura reale")
        if args.refresh:
            raise ValueError("--input usa solo file locali; --refresh riguarda gli estratti scaricati")
        source, coverage = args.input, args.coverage
    else:
        import requests
        base = "https://download.geofabrik.de/" + REGIONS[region][1]
        source = DOWNLOADS / f"{region}.osm.pbf"
        if not source.is_file() or args.refresh:
            response = requests.get(base + "-latest.osm.pbf.md5", timeout=(15, 60))
            response.raise_for_status()
            checksum = response.text.split()[0]
            if not re.fullmatch(r"[0-9a-fA-F]{32}", checksum):
                raise ValueError("Checksum remoto non valido")
            download(base + "-latest.osm.pbf", source, refresh=args.refresh, checksum=checksum.lower())
        else:
            print(f"[locale] {source}")
        coverage = download(base + ".geojson", DOWNLOADS / f"{region}.geojson", refresh=args.refresh)
    load_coverage(coverage)
    register_pbf(source, coverage, output, name=REGIONS.get(region, (region,))[0])
    print(f"PBF locale pronto: {source}\nDescrittore: {output}\n"
          "Nessuna conversione nazionale. Usa index per costruire l'indice una volta.")


def generate_chunks(args):
    """Genera un vicinato dalla sorgente locale, riusando la cache compressa."""
    if not 0 <= args.radius <= 4:
        raise ValueError("Raggio ammesso: 0..4")
    dataset = open_dataset(args.dataset)
    try:
        if not dataset.contains(args.lat, args.lon):
            raise ValueError("Coordinate fuori dalla copertura del dataset")
        cache = GeneratedCache(CHUNK_CACHE, dataset.id)
        chunks = []
        for tile in neighbors(tile_at(args.lat, args.lon), args.radius):
            if not dataset.available(tile):
                continue
            chunk = cache.get(tile)
            if chunk is None or chunk.get("feature_schema",1) < getattr(dataset,"feature_schema",1):
                chunk = dataset.get_chunk(tile)
                cache.put(tile, chunk)
            chunks.append(chunk)
        if args.command == "export":
            document = compose_document(chunks, GeoFrame.for_tile(tile_at(args.lat, args.lon)),
                                         catalog=default_catalog(args.landmarks=="enhanced"))
            output = args.output.resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_suffix(".tmp")
            temporary.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            temporary.replace(output)
            print(f"Scena JSON neutrale: {output}")
        else:
            print(f"Disponibili {len(chunks)} chunk locali compressi")
    finally:
        close = getattr(dataset, "close", None)
        if close is not None:
            close()


def argument_parser():
    """Definisce i soli comandi mantenuti del flusso offline corrente."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("list", help="Elenca gli estratti scaricabili")
    build = sub.add_parser("prepare", help="Scarica o registra un PBF locale")
    build.add_argument("region", nargs="?", choices=REGIONS)
    build.add_argument("--input", type=Path, help="PBF gia scaricato: nessuna rete")
    build.add_argument("--coverage", type=Path, help="GeoJSON della copertura, obbligatorio con --input")
    build.add_argument("--output", type=Path)
    build.add_argument("--force", action="store_true", help="Aggiorna il descrittore usando la sorgente locale")
    build.add_argument("--refresh", action="store_true", help="Riscarica esplicitamente la sorgente")
    indexing = sub.add_parser("index", help="Crea una volta l'indice dei blocchi PBF")
    indexing.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    indexing.add_argument("--force", action="store_true", help="Ricrea un indice obsoleto")
    inspect = sub.add_parser("info", help="Mostra metadati e dimensione del descrittore o settore")
    inspect.add_argument("dataset", type=Path)
    for name in ("chunks", "export"):
        command = sub.add_parser(name, help="Genera un vicinato" if name == "chunks" else "Esporta una scena JSON indipendente dal renderer")
        command.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
        command.add_argument("--lat", type=float, required=True)
        command.add_argument("--lon", type=float, required=True)
        command.add_argument("--radius", type=int, default=1)
        if name == "export":
            command.add_argument("--output", type=Path, required=True)
            command.add_argument("--landmarks",choices=("auto","enhanced"),default="auto")
    return parser


def main(argv=None):
    """Esegue un comando esplicito e converte gli errori in messaggi leggibili."""
    parser = argument_parser()
    args = parser.parse_args(argv)
    try:
        if args.command is None:
            return main(["prepare", choose_region()])
        if args.command == "list":
            for key, (name, _) in REGIONS.items():
                print(f"{key}: {name}")
        elif args.command == "prepare":
            prepare(args)
        elif args.command == "index":
            document = json.loads(args.dataset.read_text(encoding="utf-8"))
            if document.get("format") != "local-pbf":
                raise ValueError("index richiede un descrittore .world.json del PBF locale")
            build_index((args.dataset.resolve().parent / document["source"]).resolve(), force=args.force)
        elif args.command == "info":
            dataset = open_dataset(args.dataset)
            try:
                print(json.dumps(dataset.metadata, ensure_ascii=False, indent=2))
                print(f"File: {dataset.path.stat().st_size / 1024**2:.1f} MiB")
            finally:
                close = getattr(dataset, "close", None)
                if close is not None:
                    close()
        else:
            generate_chunks(args)
        return 0
    except KeyboardInterrupt:
        parser.exit(130, "\nOperazione interrotta. PBF e dati completi conservati.\n")
    except Exception as error:
        parser.exit(1, f"Errore: {error}\n")
