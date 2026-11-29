"""Adattatore ferroviario leggero: texture sostituibile e due rotaie geometriche."""
from panda3d.core import GeomVertexData,GeomVertexFormat,GeomVertexReader,GeomVertexWriter
from game_engine.core.railways import RailwayLayout,track_uv
from .roads import create_mesh
from .structures import build_structures


def apply_track_texture(visual,track,texture):
    """Aggiunge UV longitudinali senza cambiare posizioni o triangoli."""
    node=visual.node()
    for index in range(node.getNumGeoms()):
        geometry=node.modifyGeom(index)
        data=GeomVertexData(geometry.getVertexData().convertTo(GeomVertexFormat.getV3t2()))
        reader=GeomVertexReader(data,"vertex")
        positions=[tuple(reader.getData3()) for _ in range(data.getNumRows())]
        writer=GeomVertexWriter(data,"texcoord")
        for u,v in track_uv(track,positions):writer.addData2(u,v)
        geometry.setVertexData(data)
    visual.setTexture(texture,1)


def build_railways(parent,scene,textures,relief=None,*,profile_scene=None):
    """Unisce i nodi statici a fine costruzione; nessun treno o simulatore ferroviario aggiunto."""
    root=parent.attachNewNode("railways")
    if not scene.railways:return
    layout=RailwayLayout(scene,profile_scene=profile_scene)
    for track in scene.railways:
        bed=layout.bed(track)
        if bed:
            visual=root.attachNewNode(create_mesh("track-bed-"+track.id,bed))
            apply_track_texture(visual,track,textures.get("rail_track"))
            if relief is not None:relief.apply(visual,(1,1,1,1))
        rails=layout.rails(track)
        if rails:
            visual=root.attachNewNode(create_mesh("rails-"+track.id,rails))
            visual.setColor(.73,.75,.73,1)
        yield
    yield from build_structures(root,layout.levels)
    root.setLightOff();root.setTwoSided(True)
    root.flattenStrong()
