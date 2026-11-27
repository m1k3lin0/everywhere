"""Ponti e portali stilizzati a poche facce, senza scavi booleani della montagna."""
from math import cos,sin,pi,ceil,hypot
from game_engine.core.landmarks.mesh import Mesh,beam
from .landmarks import mesh_node


def build_structures(parent,levels):
    """Aggiunge parapetti, piloni e imbocchi; deduplica le catene OSM suddivise in piu ways."""
    root=parent.attachNewNode("road-structures")
    seen=set()
    for profile in levels.profiles.values():
        key=(profile.road.tunnel,profile.road.layer,profile.line.wkb)
        if key in seen:continue
        seen.add(key)
        if profile.road.tunnel:
            if profile.road.tunnel_kind in ("building_passage","avalanche_protector","covered"):continue
            for end_index,(x,y) in enumerate(profile.ends):
                near=profile.line.interpolate(1 if end_index==0 else max(0,profile.length-1))
                dx,dy=near.x-x,near.y-y
                length=max(.001,hypot(dx,dy)); nx,ny=-dy/length,dx/length
                z=profile.height_at(x,y)+.12
                width=profile.road.width/2+.35
                frame=Mesh("tunnel-portal",(.65,.62,.55,1))
                dark=Mesh("tunnel-opening",(.25,.27,.27,1))
                def p(u,h):return x+nx*u,y+ny*u,z+h
                dark.quad(p(-width,0),p(width,0),p(width,3.2),p(-width,3.2))
                for side in (-1,1):
                    a,b=side*width,side*(width+.8)
                    frame.quad(p(a,0),p(b,0),p(b,3.2),p(a,3.2))
                for i in range(8):
                    a,b=i*pi/8,(i+1)*pi/8
                    frame.quad(p(cos(a)*width,3.2+sin(a)*1.6),p(cos(b)*width,3.2+sin(b)*1.6),
                               p(cos(b)*(width+.8),3.2+sin(b)*2.3),p(cos(a)*(width+.8),3.2+sin(a)*2.3))
                root.attachNewNode(mesh_node(dark.finish()))
                root.attachNewNode(mesh_node(frame.finish()))
        else:
            rails=Mesh("bridge-parapets",(.63,.64,.61,1))
            count=max(2,min(128,ceil(profile.length/10)))
            for k in range(count):
                a,b=profile.line.interpolate(profile.length*k/count),profile.line.interpolate(profile.length*(k+1)/count)
                dx,dy=b.x-a.x,b.y-a.y; length=max(.001,hypot(dx,dy))
                nx,ny=-dy/length,dx/length
                for side in (-1,1):
                    offset=side*(profile.road.width/2-.1)
                    p=(a.x+nx*offset,a.y+ny*offset,profile.height_at(a.x,a.y)+.7)
                    q=(b.x+nx*offset,b.y+ny*offset,profile.height_at(b.x,b.y)+.7)
                    beam(rails,p,q,.30)
            piers=Mesh("bridge-piers",(.53,.54,.51,1))
            for k in range(1,min(16,max(2,ceil(profile.length/45)))):
                point=profile.line.interpolate(profile.length*k/min(16,max(2,ceil(profile.length/45))))
                ground=profile.ground(point.x,point.y); top=profile.height_at(point.x,point.y)-.2
                if top-ground>3:
                    r=.65
                    piers.prism([(point.x-r,point.y-r),(point.x+r,point.y-r),(point.x+r,point.y+r),(point.x-r,point.y+r)],ground,top)
            for mesh in (rails,piers):
                if mesh.faces:root.attachNewNode(mesh_node(mesh.finish()))
        yield
    root.setLightOff();root.setTwoSided(True)
    root.flattenStrong()
