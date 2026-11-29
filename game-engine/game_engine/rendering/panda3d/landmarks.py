"""Adattatore delle mesh monumentali; sostituibile con modelli o backend diversi."""

from math import sqrt
from dataclasses import replace
from collections import OrderedDict
from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData,
                         GeomVertexFormat, GeomVertexWriter,NodePath,GeomVertexArrayFormat,InternalName)
from game_engine.core.landmarks.registry import LandmarkMeshLibrary
from .settings import FACE_AMBIENT,ROOF_MIN_BRIGHTNESS


def mesh_node(part):
    """Converte triangoli neutrali in nodi Panda3D con ombreggiatura stabile per faccia."""
    # Colori float espliciti: evita lo scambio rosso/blu del formato packed
    # durante la conversione UV su alcuni percorsi OpenGL/driver.
    array=GeomVertexArrayFormat()
    array.addColumn(InternalName.getVertex(),3,Geom.NTFloat32,Geom.CPoint)
    array.addColumn(InternalName.getColor(),4,Geom.NTFloat32,Geom.CColor)
    fmt=GeomVertexFormat();fmt.addArray(array)
    data = GeomVertexData(part.name, GeomVertexFormat.registerFormat(fmt), Geom.UHStatic)
    data.setNumRows(len(part.faces)*3)
    positions, colors = GeomVertexWriter(data,"vertex"), GeomVertexWriter(data,"color")
    triangles = GeomTriangles(Geom.UHStatic)
    for i,(a,b,c) in enumerate(part.faces):
        u,v = [b[k]-a[k] for k in range(3)], [c[k]-a[k] for k in range(3)]
        normal = (u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        length = sqrt(sum(value*value for value in normal))
        shade = FACE_AMBIENT if length < 1e-8 else FACE_AMBIENT+(1-FACE_AMBIENT)*abs((normal[0]*.3-normal[1]*.4+normal[2]*.86)/length)
        rgb = tuple(value*shade for value in part.color[:3])
        if length>1e-8 and abs(normal[2])/length>.5:
            # Schiarisce solo le superfici superiori, conservando la tinta del materiale.
            brightness=max(rgb)
            if brightness<ROOF_MIN_BRIGHTNESS and any(part.color[:3]):
                rgb=tuple(value*ROOF_MIN_BRIGHTNESS/brightness for value in rgb) if brightness>0 else (ROOF_MIN_BRIGHTNESS,)*3
        color = rgb+(part.color[3],)
        for point in (a,b,c):
            positions.addData3(*point)
            colors.addData4(*color)
        triangles.addVertices(i*3,i*3+1,i*3+2)
    geometry = Geom(data)
    geometry.addPrimitive(triangles)
    node = GeomNode(part.name)
    node.addGeom(geometry)
    return node


class PandaLandmarkRenderer:
    """Piccolo ponte grafico: le ricette e le mesh non conoscono Panda3D."""

    def __init__(self, library=None,*,textures=None,capacity=32):
        """Accetta un registro alternativo di generatori oppure quelli inclusi nel gioco."""
        self.library = library or LandmarkMeshLibrary()
        self.textures=textures;self.capacity=capacity;self.models=OrderedDict()

    def supports(self, building):
        """Indica se il modello puo sostituire l'estrusione generica dell'edificio."""
        return self.library.supports(building)

    def adapted(self,building):
        """Normalizza posizione e parti una volta per chiavi stabili e istanze locali."""
        x0,y0=building.outer[0]
        def local(ring):
            """Ancora ogni coordinata al monumento, conservando la precisione al millimetro."""
            return tuple((round(x-x0,3),round(y-y0,3)) for x,y in ring)
        fitted=replace(building,outer=local(building.outer),holes=tuple(local(r) for r in building.holes),
                       parts=tuple(replace(p,outer=local(p.outer),holes=tuple(local(r) for r in p.holes)) for p in building.parts))
        return repr(fitted),x0,y0,fitted

    def cached(self,building):
        """Indica se l'anteprima puo mostrare subito il dettaglio senza generarne uno complesso."""
        return self.adapted(building)[0] in self.models

    def build_iter(self, parent, building):
        """Costruisce una parte per volta; elimina i nodi parziali in caso di errore."""
        key,x0,y0,fitted=self.adapted(building)
        root=parent.attachNewNode('landmark:'+building.landmark.key);root.setPos(x0,y0,0)
        if key in self.models:
            self.models.move_to_end(key);self.models[key].copyTo(root);yield;return
        template=NodePath('landmark-model:'+building.landmark.key);template.setLightOff();template.setTwoSided(True)
        try:
            count=0
            for part in self.library.build(fitted):
                if part.faces:
                    visual=template.attachNewNode(mesh_node(part))
                    if self.textures is not None:
                        from .textures import texture_mesh
                        texture_mesh(visual,self.textures.get('water' if 'water' in part.name else 'stone'),5)
                    count+=1
                yield
            if not count:raise ValueError('Il generatore del monumento non ha emesso geometrie')
            self.models[key]=template;template.copyTo(root)
            while len(self.models)>self.capacity:self.models.popitem(last=False)
        except Exception:
            root.removeNode();template.removeNode();raise


def landmarks_for(textures):
    """Un catalogo GPU per worker, condiviso fra anteprima e resa completa."""
    if not hasattr(textures,'landmark_models'):textures.landmark_models=PandaLandmarkRenderer(textures=textures)
    return textures.landmark_models
