"""Materiali stradali scelti dai tag esistenti, senza texture o risorse esterne."""
from dataclasses import dataclass
from functools import lru_cache
from .visual_theme import ROAD_COLORS

@dataclass(frozen=True)
class RoadStyle:
    """Ricetta sostituibile: texture, tinta, marciapiede e segnaletica."""
    texture:str
    color:tuple
    sidewalk:bool=False
    markings:bool=False


@lru_cache(maxsize=256)
def road_material(surface,highway,tracktype,road_class,width):
    """La superficie esplicita prevale sulla classe: una strada locale non e per forza sterrata."""
    surface=surface.lower()
    if highway=="steps":
        color=ROAD_COLORS["metal"] if surface=="metal" else ROAD_COLORS["stone"]
        return RoadStyle("steps",color)
    if surface in ("dirt","earth","ground","sand","mud","grass"):
        return RoadStyle("dirt",ROAD_COLORS["dirt"])
    if surface in ("gravel","fine_gravel","pebblestone","compacted","unpaved"):
        return RoadStyle("gravel",ROAD_COLORS["gravel"])
    if surface in ("paving_stones","cobblestone","sett","unhewn_cobblestone","brick"):
        return RoadStyle("stone",ROAD_COLORS["stone"],road_class in ("street","pedestrian"))
    if surface=="wood":return RoadStyle("wood",ROAD_COLORS["wood"])
    if surface=="metal":return RoadStyle("concrete",ROAD_COLORS["metal"])
    if surface.startswith("concrete"):
        return RoadStyle("concrete",ROAD_COLORS["concrete"],road_class=="street")
    if not surface and highway in ("track","path","bridleway"):
        if tracktype=="grade1":return RoadStyle("gravel",ROAD_COLORS["gravel"])
        return RoadStyle("dirt",ROAD_COLORS["dirt"])
    if not surface and highway in ("pedestrian","living_street"):
        return RoadStyle("stone",ROAD_COLORS["stone"],True)
    if not surface and highway in ("footway","steps"):
        return RoadStyle("gravel",ROAD_COLORS["gravel"])
    major=highway.replace("_link","") in ("motorway","trunk","primary","secondary","tertiary")
    color=ROAD_COLORS["major"] if major else ROAD_COLORS["local"]
    return RoadStyle("asphalt",color,road_class=="street" and highway.replace("_link","") not in ("motorway","trunk"),major and width>=6)


def road_style(road):
    """Riusa un materiale standard per classe, indipendentemente da ID, posizione e traiettoria."""
    return road_material(road.surface.lower(),road.highway,road.tracktype,road.road_class,road.width)
