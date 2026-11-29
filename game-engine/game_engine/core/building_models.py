"""Piccolo catalogo di mesh edilizie originali normalizzate, precomputato e riutilizzabile."""
from functools import lru_cache
from .landmarks.mesh import Mesh


def box(mesh,x0,y0,x1,y1,z0,z1):
    """Aggiunge un parallelepipedo nel volume unitario del prefab."""
    mesh.prism(((x0,y0),(x1,y0),(x1,y1),(x0,y1)),z0,z1)


@lru_cache(maxsize=216)
def building_model(kind,region,variant,levels):
    """Una ricetta emette poche parti: l'istanza aggiunge posa, larghezza e altezza reale."""
    from .model_assets import mesh_parts
    saved=mesh_parts('buildings','/'.join(map(str,(kind,region,variant,levels))))
    if saved is not None:return saved
    walls=Mesh('prefab-masonry',((1.,.88,.61,1),(.98,.78,.49,1),(.92,.94,.78,1))[variant])
    if region=='temperate':walls.color=((.95,.70,.48,1),(.89,.87,.76,1),(.88,.72,.57,1))[variant]
    if region=='arid':walls.color=((.99,.85,.55,1),(.94,.73,.42,1),(1.,.91,.70,1))[variant]
    pitched=kind in ('house','small','church') and region!='arid'
    top=.65 if kind=='church' else .84 if pitched else .98
    box(walls,0,0,1,1,0,top)
    roof=Mesh('prefab-roof',((1.,.37,.15,1),(.95,.48,.17,1),(.89,.28,.15,1))[variant])
    peak=.83 if kind=='church' else 1
    if pitched:
        roof.quad((0,0,top),(1,0,top),(1,.5,peak),(0,.5,peak))
        roof.quad((0,.5,peak),(1,.5,peak),(1,1,top),(0,1,top))
        roof.triangle((0,0,top),(0,.5,peak),(0,1,top));roof.triangle((1,1,top),(1,.5,peak),(1,0,top))
    else:
        roof.color=(.54,.77,.85,1) if kind=='highrise' else (.81,.85,.71,1)
        box(roof,0,0,1,1,top,1)
    window=Mesh('prefab-windows',(.18,.52,.69,1));frames=Mesh('prefab-frames',(0,0,0,1))
    rows=1 if kind in ('house','small','industrial','church') else levels
    columns=2 if kind in ('small','house','church') else 4
    # I moduli delle finestre sono parte del prefab, non geometrie ricreate per casa.
    for row in range(rows):
        z0=.14+row*(top-.2)/rows;z1=min(top-.04,z0+(.34 if rows==1 else .48/rows))
        for col in range(columns):
            x=(col+.5)/columns;w=.085 if columns==2 else .052
            for y,d in ((-.001,-1),(1.001,1)):
                frames.quad((x-w,y,z0),(x+w,y,z0),(x+w,y,z1),(x-w,y,z1))
                yy=y+d*.001
                inset=(z1-z0)*.15
                window.quad((x-w*.72,yy,z0+inset),(x+w*.72,yy,z0+inset),(x+w*.72,yy,z1-inset),(x-w*.72,yy,z1-inset))
    doors=Mesh('prefab-door',(.19,.12,.075,1));doors.quad((.44,-.004,0),(.56,-.004,0),(.56,-.004,.27),(.44,-.004,.27))
    if kind=='church':
        # Campanile e croce distinguono la chiesa comune dalle case, senza inventare un monumento.
        box(walls,.04,.30,.26,.70,top,.94)
        box(roof,.025,.28,.275,.72,.94,.98)
        box(frames,.145,.49,.155,.51,.96,1);box(frames,.12,.49,.18,.51,.985,.99)
    if kind=='industrial':box(roof,.12,.2,.25,.8,.98,1)
    return tuple(part.finish() for part in (walls,roof,frames,window,doors) if part.faces)
