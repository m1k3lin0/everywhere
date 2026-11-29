"""Arredi istanziati e barriere statiche: nessuna elaborazione nel ciclo di movimento."""
from math import ceil,hypot
from shapely.geometry import Point,LineString,box
from panda3d.core import LineSegs
from game_engine.core.street_objects import furniture_model,furniture_instances,heading
from game_engine.core.barriers import lines
from game_engine.core.landmarks.mesh import Mesh,beam
from game_engine.core.visual_theme import BARRIER_COLORS
from .landmarks import mesh_node


def surface_height(view,x,y,layer):
    """Appoggia gli oggetti sul livello stradale mappato oppure sul DEM locale."""
    if layer:
        point=Point(x,y)
        profiles=[p for p in view.road_levels.profiles.values() if p.road.layer==layer
                  and p.line.distance(point)<=p.road.width/2+2]
        if profiles:return min(profiles,key=lambda p:p.line.distance(point)).height_at(x,y)
    return float(view.terrain.height_at(x,y)) if view.terrain is not None else 0.


def build_furniture(view):
    """Condivide due prototipi per tile e raggruppa le istanze in pochi nodi statici."""
    root=view.root.attachNewNode('street-furniture')
    root.setClipPlaneOff()  # Centri univoci: conserva interi gli oggetti al bordo.
    templates={};groups={}
    for obj in furniture_instances(view.scene):
        if len(view.street_layout.tree.query(Point(obj.point),predicate='intersects')):continue
        if obj.kind not in templates:
            group=root.attachNewNode(obj.kind);template=group.attachNewNode('template')
            for part in furniture_model(obj.kind):
                visual=template.attachNewNode(mesh_node(part))
                # Campiture piatte e leggibili: pochi stati condivisi per materiale.
                visual.setColor(*part.color)
            template.detachNode();templates[obj.kind]=template;groups[obj.kind]=group
        pose=groups[obj.kind].attachNewNode(obj.id)
        templates[obj.kind].copyTo(pose)
        x,y=obj.point
        pose.setPos(x,y,surface_height(view,x,y,obj.layer)+.025)
        pose.setH(-heading(obj.direction))
        pose.setSz(obj.height/(.95 if obj.kind=='bench' else 5.5))
        yield
    for group in groups.values():group.flattenStrong();yield
    root.setLightOff();root.setTwoSided(True)


def barrier_beam(mesh,a,b,width):
    """Riusa la primitiva locale senza schiacciare strutture poste sotto il livello del mare."""
    shift=max(0,width-min(a[2],b[2]))
    start=len(mesh.faces)
    beam(mesh,(a[0],a[1],a[2]+shift),(b[0],b[1],b[2]+shift),width)
    if shift:
        mesh.faces[start:]=[tuple((x,y,z-shift) for x,y,z in face) for face in mesh.faces[start:]]


def build_barriers(view):
    """Disegna le stesse linee con varchi usate dalle collisioni, soltanto dentro la tile."""
    root=view.root.attachNewNode('physical-barriers')
    bounds=box(*view.scene.bounds).buffer(.3,quad_segs=1)
    groups={}
    outlines=LineSegs('barrier-outline')
    outlines.setThickness(1)
    outlines.setColor(0,0,0,1)
    for run in view.scene.barrier_runs:
        kind='guard_rail' if run.kind=='guard_rail' else 'fence' if run.kind=='fence' else 'wall'
        mesh=Mesh(kind,BARRIER_COLORS[kind])
        height=min(4.,run.height)
        original=LineString(run.points)
        for part in lines(original.intersection(bounds)):
            coords=list(part.coords)
            for a,b in zip(coords,coords[1:]):
                length=hypot(b[0]-a[0],b[1]-a[1])
                count=max(1,ceil(length/10))
                for k in range(count):
                    p=tuple(a[i]+(b[i]-a[i])*k/count for i in (0,1))
                    q=tuple(a[i]+(b[i]-a[i])*(k+1)/count for i in (0,1))
                    za=surface_height(view,*p,run.layer)+.03
                    zb=surface_height(view,*q,run.layer)+.03
                    cap=height*.75+.10 if kind in ('guard_rail','fence') else height+.015
                    outlines.moveTo(*p,za+cap);outlines.drawTo(*q,zb+cap)
                    if kind in ('guard_rail','fence'):
                        barrier_beam(mesh,(*p,za+height*.75),(*q,zb+height*.75),.18)
                        if kind=='fence':barrier_beam(mesh,(*p,za+.3),(*q,zb+.3),.08)
                    else:
                        # Una faccia in pietra e un cappello sottile rendono leggibile
                        # il salto delimitato dal muro, senza modificare il DEM.
                        dx,dy=(q[0]-p[0])/max(length/count,1e-9),(q[1]-p[1])/max(length/count,1e-9)
                        nx,ny=-dy*.09,dx*.09
                        mesh.quad((p[0]+nx,p[1]+ny,za),(q[0]+nx,q[1]+ny,zb),
                                  (q[0]+nx,q[1]+ny,zb+height),(p[0]+nx,p[1]+ny,za+height))
                        mesh.quad((p[0]-nx,p[1]-ny,za),(q[0]-nx,q[1]-ny,zb),
                                  (q[0]-nx,q[1]-ny,zb+height),(p[0]-nx,p[1]-ny,za+height))
                        mesh.quad((p[0]+nx,p[1]+ny,za+height),(q[0]+nx,q[1]+ny,zb+height),
                                  (q[0]-nx,q[1]-ny,zb+height),(p[0]-nx,p[1]-ny,za+height))
                if kind in ('guard_rail','fence'):
                    start=original.project(Point(a));end=original.project(Point(b))
                    for distance in range(ceil(start/6),int(end/6)+1):
                        point=original.interpolate(distance*6)
                        z=surface_height(view,point.x,point.y,run.layer)+.03
                        barrier_beam(mesh,(point.x,point.y,z),(point.x,point.y,z+height),.12)
            yield
        if mesh.faces:
            if kind not in groups:groups[kind]=root.attachNewNode(kind)
            visual=groups[kind].attachNewNode(mesh_node(mesh.finish()))
            visual.setColor(*BARRIER_COLORS[kind])
        yield
    root.attachNewNode(outlines.create())
    for group in groups.values():group.flattenStrong();yield
    root.setLightOff();root.setTwoSided(True)
