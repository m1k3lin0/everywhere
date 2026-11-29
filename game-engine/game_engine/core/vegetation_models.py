"""Catalogo puro di cinque archetipi vegetali riutilizzabili da altri motori."""
from functools import lru_cache
from .visual_theme import TREE_COLORS
from .landmarks.mesh import Mesh,circle

@lru_cache(maxsize=5)
def tree_model(kind):
    """Costruisce una sola volta ciascun archetipo a basso numero di facce."""
    from .model_assets import mesh_parts
    saved=mesh_parts('vegetation',kind)
    if saved is not None:return saved
    trunk=Mesh("trunk",TREE_COLORS["trunk"])
    shrub=kind=="shrub"
    height=2 if shrub else 9 if kind=="conifer" else 7
    trunk.prism(circle(0,0,.22,5),0,height*.7)
    color=TREE_COLORS["conifer"] if kind=="conifer" else TREE_COLORS["olive"] if kind=="olive" else TREE_COLORS["foliage"]
    leaves=Mesh("foliage",color)
    if kind=="conifer":
        for z,r,peak in ((2,2.3,6),(4,1.8,8),(6,1.1,10)):
            ring=circle(0,0,r,7)
            for a,b in zip(ring,(*ring[1:],ring[0])):leaves.triangle((*a,z),(*b,z),(0,0,peak))
    else:
        radius=1.8 if shrub else 3.2 if kind=="stone_pine" else 2.5
        low=height*.45 if shrub else height*.65
        high=height if kind!="stone_pine" else height*.9
        ring=circle(0,0,radius,8)
        for a,b in zip(ring,(*ring[1:],ring[0])):
            leaves.triangle((*a,low),(*b,low),(0,0,high+1))
            leaves.triangle((*b,low),(*a,low),(0,0,low-.8))
    return trunk.finish(),leaves.finish()

