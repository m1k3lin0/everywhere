"""Materiali stradali scelti dai tag esistenti, senza texture o risorse esterne."""
from dataclasses import dataclass

@dataclass(frozen=True)
class RoadStyle:
    """Ricetta sostituibile: texture, tinta, marciapiede e segnaletica."""
    texture:str
    color:tuple
    sidewalk:bool=False
    markings:bool=False


def road_style(road):
    """La superficie esplicita prevale sulla classe: una strada locale non e per forza sterrata."""
    surface=road.surface.lower()
    if surface in ("dirt","earth","ground","sand","mud","grass"):
        return RoadStyle("dirt",(.65,.52,.35,1))
    if surface in ("gravel","fine_gravel","pebblestone","compacted","unpaved"):
        return RoadStyle("gravel",(.69,.65,.54,1))
    if surface in ("paving_stones","cobblestone","sett","unhewn_cobblestone","brick"):
        return RoadStyle("stone",(.73,.69,.60,1),road.road_class in ("street","pedestrian"))
    if surface=="wood":return RoadStyle("wood",(.60,.46,.30,1))
    if surface=="metal":return RoadStyle("concrete",(.52,.55,.55,1))
    if surface.startswith("concrete"):
        return RoadStyle("concrete",(.68,.68,.63,1),road.road_class=="street")
    if not surface and road.highway in ("track","path","bridleway"):
        if road.tracktype=="grade1":return RoadStyle("gravel",(.64,.62,.54,1))
        return RoadStyle("dirt",(.64,.52,.34,1))
    if not surface and road.highway in ("pedestrian","living_street"):
        return RoadStyle("stone",(.73,.68,.58,1),True)
    if not surface and road.highway in ("footway","steps"):
        return RoadStyle("gravel",(.68,.63,.51,1))
    major=road.highway.replace("_link","") in ("motorway","trunk","primary","secondary","tertiary")
    color=(.34,.35,.37,1) if major else (.46,.45,.42,1)
    return RoadStyle("asphalt",color,road.road_class=="street",major and road.width>=6)
