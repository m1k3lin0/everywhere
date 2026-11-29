"""Base ortonormale del globo, riutilizzabile da renderer diversi e senza Panda3D."""
from math import sin,cos,radians

def globe_basis(lat,lon):
    """Restituisce est, nord e verticale ECEF per centrare la sfera sul viaggiatore."""
    a,b=radians(lat),radians(lon)
    east=(-sin(b),cos(b),0.)
    north=(-sin(a)*cos(b),-sin(a)*sin(b),cos(a))
    up=(cos(a)*cos(b),cos(a)*sin(b),sin(a))
    return east,north,up
