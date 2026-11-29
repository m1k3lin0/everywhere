"""Aspetto economico degli edifici: dati OSM e dimensioni, senza cambiare le collisioni."""
from dataclasses import dataclass
from zlib import crc32
from .visual_theme import TILE_ROOF_COLORS,FLAT_ROOF_COLOR


@dataclass(frozen=True)
class BuildingStyle:
    """Una ricetta di materiali esportabile a un altro frontend."""
    kind: str
    facade: str
    wall_color: tuple
    bay_width: float
    storey_height: float
    roof: str
    roof_color: tuple
    equipment: bool


def footprint_area(building):
    """Area del perimetro esterno: sufficiente per distinguere piccoli volumi da isolati."""
    ring=building.outer
    return abs(sum(p[0]*q[1]-q[0]*p[1] for p,q in zip(ring,(*ring[1:],ring[0]))))*.5


def building_style(building):
    """Preferisce l'archetipo e i piani espliciti; usa altezza e area solo come indizi visivi."""
    seed=crc32(building.id.encode())
    tags=dict(building.tags)
    try:levels=float(tags.get('building:levels',0))
    except (ValueError,TypeError):levels=0
    area=footprint_area(building)
    industrial=building.archetype=='industrial'
    small=not industrial and building.archetype!='highrise' and levels<4 and (
        building.archetype in ('house','small') or building.height<=10 and area<=400
        or building.height<=12 and area<=140)
    plain=small and (building.height<=4.5 or area<25)
    kind='industrial' if industrial else 'small' if plain else 'house' if small else 'block'
    facade='facade_industrial' if industrial else 'facade_plain' if plain else 'facade_house' if small else 'facade'
    colors=((.98,.90,.73,1),(.95,.83,.67,1),(.93,.92,.83,1),(.89,.82,.74,1))
    # Una casetta non riceve un tetto piatto o impianti da condominio per puro caso.
    flat=industrial or building.archetype=='highrise' or (not small and seed%4==0)
    return BuildingStyle(kind,facade,colors[seed%len(colors)],12 if industrial else 7 if small else 4.8,
        max(2,building.height) if small or industrial else 3.2,
        'roof_flat' if flat else 'roof_tiles',FLAT_ROOF_COLOR if flat else TILE_ROOF_COLORS[seed%3],
        not small and area>=160)
