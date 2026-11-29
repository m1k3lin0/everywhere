"""Terreno neutro urbano distinto dal paesaggio naturale, senza nuovi dataset."""
import numpy as np
from shapely import points,make_valid
from shapely.geometry import Polygon
from shapely.strtree import STRtree
from world_builder.terrain.surface import relief_colors,relief_shade

from .visual_theme import PAVEMENT_COLOR,TERRAIN_COLORS


def proximity_mask(polygons,queries,shape,inner,outer):
    """Sfuma una tinta vicino alle impronte usando una sola ricerca spaziale vettoriale."""
    weights=np.zeros(int(np.prod(shape)),dtype=np.float32)
    if not polygons:return weights.reshape(shape)
    indices,distances=STRtree(polygons).query_nearest(queries,max_distance=outer,
                                                   return_distance=True,all_matches=False)
    if len(distances):weights[indices[0]]=np.clip((outer-distances)/(outer-inner),0,1)
    return weights.reshape(shape)


def ground_colors(scene,lighting=None):
    """Pavimenta gli spazi fra edifici; conserva il colore naturale fuori dall'abitato."""
    terrain=scene.terrain
    natural=relief_colors(terrain,shaded=False,palette=TERRAIN_COLORS)
    polygons=[]
    for building in scene.buildings:
        polygon=make_valid(Polygon(building.outer,building.holes))
        if not polygon.is_empty and polygon.area>0:polygons.append(polygon)
    if polygons:
        index=STRtree(polygons)
        # Una casa isolata in montagna non deve pavimentare tutto il versante.
        # I nuclei di almeno tre edifici vicini e i grandi fabbricati definiscono
        # invece la pavimentazione urbana anche a quote elevate.
        pairs=index.query([p.centroid for p in polygons],predicate="dwithin",distance=85)
        counts=np.bincount(pairs[0],minlength=len(polygons))
        urban=[p for i,p in enumerate(polygons) if counts[i]>=3 or p.area>=300]
        xx,yy=np.meshgrid(terrain.xs,terrain.ys)
        queries=points(xx.ravel(),yy.ravel())
        apron=proximity_mask(polygons,queries,terrain.heights.shape,3,12)
        district=proximity_mask(urban,queries,terrain.heights.shape,35,65)
        weight=np.maximum(apron,district)[...,None]
        natural=natural*(1-weight)+np.asarray(PAVEMENT_COLOR[:3])*weight
    # Parchi, boschi, prati e altre aree OSM esplicite sono disegnati sopra il
    # terreno neutro, quindi conservano il proprio materiale e la vegetazione.
    shade=relief_shade(terrain) if lighting is None else lighting
    return np.clip(natural*shade[...,None],0,1).astype(np.float32)
