"""Scale orientate sui percorsi OSM e bordure leggere senza ostacolare gli accessi."""
from dataclasses import replace
from tempfile import TemporaryDirectory
import unittest
import numpy as np
from shapely.geometry import Polygon,box
from shapely.ops import unary_union
from panda3d.core import NodePath,GeomVertexReader
from world_builder.geo import tile_at,tile_bounds
from world_builder.osm.parser import parse_chunk
from world_builder.models import Road,Surface,Building,WorldScene,scene_from_document
from game_engine.core.road_styles import road_style
from game_engine.core.pedestrian import stair_uv,surface_edge_batches,stair_faces,STAIR_SPACING
from game_engine.rendering.panda3d.pedestrian import texture_stairs
from game_engine.rendering.panda3d.textures import TextureLibrary
from game_engine.rendering.panda3d.roads import create_mesh


def scene(**kwargs):
    """Un riquadro piccolo con una piazza, senza dataset o motore avviato."""
    square=Surface('square','squares',((10,10),(90,10),(90,90),(10,90)))
    return WorldScene((16,0,0),(0,0),(0,0,100,100),(),"test",surfaces=(square,),**kwargs)


def area(faces):
    """Unisce soltanto le impronte dei triangoli per verificare accessi e ritagli."""
    return unary_union([Polygon([(x,y) for x,y,z in f]) for f in faces])


class PedestrianTests(unittest.TestCase):
    def test_osm_steps_reach_model_and_receive_distinct_material_without_schema_change(self):
        tile=tile_at(41.70843,15.72733)
        raw={'elements':[{'type':'way','id':1,'tags':{'highway':'steps','surface':'paving_stones'},
                         'geometry':[{'lat':41.70843,'lon':15.72733},{'lat':41.70853,'lon':15.72733}]}]}
        layers=parse_chunk(raw,tile_bounds(tile))
        document={'reference_tile':tile,'origin':{'lat':41.7,'lon':15.7},'axes':{'x':'east','y':'north'},
                  'attribution':'test','chunks':[{'bounds_m':[0,0,500,500],'tile':tile,'layers':layers}]}
        world=scene_from_document(document)
        self.assertEqual(world.roads[0].highway,'steps')
        self.assertEqual(road_style(world.roads[0]).texture,'steps')
        self.assertFalse(road_style(world.roads[0]).markings)
        self.assertNotEqual(road_style(replace(world.roads[0],highway='footway')).texture,'steps')

    def test_treads_follow_curves_and_keep_phase_across_translation_and_clipping(self):
        road=Road('steps',((0,0),(10,0),(10,10)),2,highway='steps')
        positions=((2,1,0),(8,0,0),(10,5,3))
        uv=stair_uv(road,positions)
        self.assertAlmostEqual(uv[0][0],1.)
        self.assertAlmostEqual(uv[2][1],15/STAIR_SPACING)
        moved=replace(road,points=tuple((x+800,y-300) for x,y in road.points))
        np.testing.assert_allclose(uv,stair_uv(moved,[(x+800,y-300,z) for x,y,z in positions]))
        np.testing.assert_allclose(uv[1:],stair_uv(road,positions[1:]))

    def test_flights_have_square_ends_and_do_not_add_geometry_per_tread(self):
        short=Road('steps',((0,0),(10,0)),2,highway='steps')
        long=replace(short,points=((0,0),(1000,0)))
        first,second=stair_faces(short),stair_faces(long)
        self.assertEqual(len(first),2)
        self.assertEqual(len(second),2)
        self.assertAlmostEqual(area(first).symmetric_difference(box(0,-1,10,1)).area,0)

    def test_texture_changes_only_uv_and_keeps_dem_positions_and_triangles(self):
        road=Road('steps',((0,0),(20,0)),2,highway='steps')
        faces=[((0,-1,100),(20,-1,110),(20,1,110)),((0,-1,100),(20,1,110),(0,1,100))]
        visual=NodePath(create_mesh('stairs',faces))
        with TemporaryDirectory() as folder:texture_stairs(visual,road,TextureLibrary(folder).get('steps'))
        geometry=visual.node().getGeom(0);data=geometry.getVertexData()
        reader=GeomVertexReader(data,'vertex')
        self.assertEqual([tuple(reader.getData3()) for _ in range(data.getNumRows())],[p for f in faces for p in f])
        self.assertEqual(geometry.getPrimitive(0).getNumPrimitives(),2)

    def test_square_edges_stay_inside_and_leave_road_and_building_accesses_open(self):
        road=Road('access',((50,0),(50,100)),6)
        b=Building('obstacle',((20,7),(30,7),(30,13),(20,13)),(),6)
        world=replace(scene(roads=(road,)),buildings=(b,))
        batches=list(surface_edge_batches(world))
        shape=area([f for batch in batches for f in batch])
        self.assertFalse(shape.is_empty)
        self.assertAlmostEqual(shape.difference(box(10,10,90,90)).area,0)
        self.assertAlmostEqual(shape.intersection(box(47,0,53,100)).area,0)
        self.assertAlmostEqual(shape.intersection(Polygon(b.outer)).area,0)
        self.assertLess(shape.area,80)

    def test_complete_stair_chunk_builds_and_reuses_its_graphics(self):
        from world_builder.geo import GeoFrame
        from world_builder.terrain.surface import TerrainPatch
        from game_engine.core.visual_chunks import VisualChunkPlanner
        from game_engine.rendering.panda3d.chunks import ChunkSceneVisuals
        from data_store.graphics_cache import GraphicsCache
        frame=GeoFrame.for_tile(tile_at(41.70844,15.72735))
        terrain=TerrainPatch(frame,np.array((0.,30.,60.)),np.array((0.,30.,60.)),
                             np.array(((100.,110.,120.),)*3),'test')
        road=Road('stairs',((10,20),(25,20)),2,highway='steps')
        world=replace(scene(roads=(road,)),reference_tile=frame.tile,tiles=(frame.tile,),terrain=terrain)
        world=VisualChunkPlanner().attach(world)
        root=NodePath('test-world');cache=GraphicsCache()
        with TemporaryDirectory() as folder:
            textures=TextureLibrary(folder)
            first=ChunkSceneVisuals(root,world,textures,cache);second=None
            try:
                list(first.build_iter())
                self.assertIn('steps',textures.textures)
                second=ChunkSceneVisuals(root,world,textures,cache);list(second.build_iter())
                self.assertEqual((first.created,second.created,second.reused),(1,0,1))
                first.close()
                self.assertFalse(second.root.isEmpty())
            finally:
                first.close()
                if second is not None:second.close()
                cache.close()

    def test_border_work_is_bounded_and_forests_do_not_get_urban_edges(self):
        world=scene()
        limited=[f for batch in surface_edge_batches(world,max_segments=1,batch_size=1) for f in batch]
        all_faces=[f for batch in surface_edge_batches(world) for f in batch]
        self.assertLess(area(limited).area,area(all_faces).area)
        forest=replace(world.surfaces[0],layer='green',kind='forest')
        self.assertEqual(list(surface_edge_batches(replace(world,surfaces=(forest,)))),[])
        self.assertEqual(list(surface_edge_batches(world,max_segments=0)),[])
