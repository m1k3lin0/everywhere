"""Classi edilizie e ingombri stilizzati condivisi fra grafica e collisioni, senza motore."""
from dataclasses import replace
from functools import lru_cache
from zlib import crc32
from shapely.geometry import Polygon


def is_distinctive(building):
    """Preserva identita storiche, cortili, parti OSM e strutture con passaggi sospesi."""
    tags=dict(building.tags);appearance=building.landmark
    return bool(building.parts or building.holes or building.min_height>0 or building.wikidata
                or tags.get('historic') not in (None,'','no') or tags.get('heritage')
                or tags.get('building') in ('cathedral','basilica')
                or building.id.startswith('poi:')
                or appearance and (not appearance.key.startswith('auto.') or appearance.model not in ('osm_building','church')))


def model_class(building):
    """Seleziona poche famiglie; la quota reale rimane sempre un parametro dell'istanza."""
    tags=dict(building.tags)
    if tags.get('building') in ('church','chapel') or building.archetype=='religious':return 'church'
    if building.archetype=='industrial' or tags.get('building') in ('warehouse','industrial','hangar'):return 'industrial'
    if building.height>=40 or building.archetype=='highrise':return 'highrise'
    area=Polygon(building.outer).area
    if building.archetype=='small' or building.height<=5 and area<100:return 'small'
    if building.height<=14 and area<700:return 'house'
    return 'block'


def regional_style(lat,lon):
    """Ripiego geografico stilistico, non una classificazione architettonica reale."""
    if 15<abs(lat)<34 and -25<lon<75:return 'arid'
    if 30<lat<45 and -15<lon<50:return 'mediterranean'
    return 'temperate'


@lru_cache(maxsize=4096)
def fitted_rectangle(outer):
    """Trova un rettangolo dentro l'impronta: i modelli standard non invadono le strade."""
    polygon=Polygon(outer)
    if not polygon.is_valid or polygon.area<2:return None
    rectangle=polygon.minimum_rotated_rectangle
    if rectangle.geom_type!='Polygon':return None
    corners=tuple(rectangle.exterior.coords)[:4];center=rectangle.centroid
    for anchor in (center,polygon.representative_point()):
        for scale in (.96,.9,.8,.7,.6,.5,.4):
            ring=tuple((anchor.x+(x-center.x)*scale,anchor.y+(y-center.y)*scale) for x,y in corners)
            candidate=Polygon(ring)
            if candidate.area>=polygon.area*.32 and polygon.covers(candidate):return ring
    return None


def stylize_scene(scene):
    """Generalizza solo edifici ordinari; dataset e scena originale restano immutati."""
    from world_builder.geo import GeoFrame
    frame=GeoFrame.for_tile(scene.reference_tile);buildings=[];changed=False
    for building in scene.buildings:
        if dict(building.tags).get('game:prototype') or is_distinctive(building):buildings.append(building);continue
        ring=fitted_rectangle(building.outer)
        if ring is None:buildings.append(building);continue
        x=sum(p[0] for p in ring)/4;y=sum(p[1] for p in ring)/4
        region=regional_style(*frame.geographic(x,y))
        tags={**dict(building.tags),'game:prototype':model_class(building),'game:region':region}
        buildings.append(replace(building,outer=ring,tags=tuple(sorted(tags.items()))));changed=True
    return replace(scene,buildings=tuple(buildings),barrier_network=None,barrier_runs=()) if changed else scene


def prototype_key(building):
    """Chiave piccola e indipendente da coordinate e ID; le varianti non crescono col mondo."""
    tags=dict(building.tags);kind=tags.get('game:prototype')
    if not kind:return None
    levels=1 if kind in ("small","house","industrial","church") else 2 if building.height<10 else 4 if building.height<20 else 8 if building.height<45 else 12
    return kind,tags.get('game:region','temperate'),crc32(building.id.encode())%3,levels
