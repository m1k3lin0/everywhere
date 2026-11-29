"""Due modelli di arredo condivisi, dati di posa e selezione stabile per tile."""
from functools import lru_cache
from math import isfinite
from .landmarks.mesh import Mesh,beam,circle
from .visual_theme import FURNITURE_COLORS


def heading(value):
    """Converte direzioni OSM cardinali o numeriche; il ripiego rimane stabile a nord."""
    directions={'N':0,'NE':45,'E':90,'SE':135,'S':180,'SW':225,'W':270,'NW':315}
    text=str(value or 'N').upper().strip()
    try:number=directions[text] if text in directions else float(text)
    except ValueError:return 0.
    return number%360 if isfinite(number) else 0.


def furniture_instances(scene,limit=128):
    """Il centro appartiene a una sola tile; il limite non cambia con la camera."""
    l,b,r,t=scene.bounds
    cx,cy=(l+r)/2,(b+t)/2
    items=(o for o in scene.street_objects if l<=o.point[0]<r and b<=o.point[1]<t)
    return tuple(sorted(items,key=lambda o:((o.point[0]-cx)**2+(o.point[1]-cy)**2,o.id))[:limit])


@lru_cache(maxsize=2)
def furniture_model(kind):
    """Una panchina e un lampione a poche facce; niente luci dinamiche o texture dedicate."""
    metal=Mesh('furniture-metal',FURNITURE_COLORS['metal'])
    if kind=='bench':
        wood=Mesh('bench-wood',FURNITURE_COLORS['wood'])
        wood.prism(((-1,-.3),(1,-.3),(1,.3),(-1,.3)),.42,.52)
        wood.prism(((-1,.23),(1,.23),(1,.34),(-1,.34)),.52,.95)
        for x in (-.72,.72):
            metal.prism(((x-.07,-.23),(x+.07,-.23),(x+.07,.23),(x-.07,.23)),0,.43)
        return metal.finish(),wood.finish()
    if kind!='street_lamp':raise ValueError('Arredo non supportato: '+kind)
    metal.prism(circle(0,0,.12,5),0,5.)
    beam(metal,(0,0,5.),(0,.8,5.3),.12)
    head=Mesh('lamp-head',FURNITURE_COLORS['lamp'])
    head.prism(((-.22,.55),(.22,.55),(.22,1.1),(-.22,1.1)),5.2,5.5)
    return metal.finish(),head.finish()
