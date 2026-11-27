"""Worker: estrae con l'indice PBF e converte soltanto il settore richiesto."""
import argparse
import json
from pathlib import Path
import tempfile
from shapely.geometry import box, mapping
from world_builder.geo import tile_bounds
from world_builder.osm.importer import build_dataset, load_coverage
from world_builder.osm.index import build_index, extract_indexed


def build_sector(manifest, output, x, y):
    """Genera un settore con margine e pubblica il suo archivio solo se completo."""
    document = json.loads(Path(manifest).read_text(encoding="utf-8"))
    source = (Path(manifest).resolve().parent / document["source"]).resolve()
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    south, west, north, east = tile_bounds((12, x, y))
    padding = .02
    print(f"[settore] 12/{x}/{y}: estrazione locale (nessun download)...", flush=True)
    with tempfile.TemporaryDirectory(prefix="sector-", dir=output.parent) as folder:
        folder = Path(folder).resolve()
        if not folder.is_relative_to(output.parent):
            raise ValueError("Percorso temporaneo non valido")
        extract = folder / "extract.osm.pbf"
        build_index(source)
        extract_indexed(source, extract, (south - padding, west - padding, north + padding, east + padding))
        country = folder / "country.geojson"
        country.write_text(json.dumps(document["coverage"]), encoding="utf-8")
        clipped = load_coverage(country).intersection(box(west, south, east, north))
        coverage = folder / "coverage.geojson"
        coverage.write_text(json.dumps(mapping(clipped)), encoding="utf-8")
        build_dataset(extract, coverage, output, name=document["name"], simplify=.15)


def main():
    """Legge i parametri ricevuti dal provider che ha avviato il worker."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--x", type=int, required=True)
    parser.add_argument("--y", type=int, required=True)
    args = parser.parse_args()
    build_sector(args.manifest, args.output, args.x, args.y)
