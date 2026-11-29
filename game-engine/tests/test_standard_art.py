"""Prefab, impronte coerenti, cache monumentali e palette senza dipendenze dai dati personali."""
from dataclasses import replace
from tempfile import TemporaryDirectory
import unittest
from math import cos,sin,tau
from panda3d.core import NodePath
from shapely.geometry import Polygon
from world_builder.geo import GeoFrame,tile_at
from world_builder.models import Building,WorldScene,Road,Surface,Barrier
from world_builder.landmarks.catalog import LandmarkAppearance
from game_engine.core.standard_buildings import stylize_scene,prototype_key
from game_engine.core.building_models import building_model
from game_engine.core.nature_style import water_color
from game_engine.core.collision import CollisionWorld
from game_engine.rendering.panda3d.building_prefabs import BuildingPrefabs
from game_engine.rendering.panda3d.textures import TextureLibrary,generate_texture
from game_engine.rendering.panda3d.landmarks import PandaLandmarkRenderer
from game_engine.core.landmarks.registry import LandmarkMeshLibrary

class StandardArtTests(unittest.TestCase):
    def scene(self,buildings=(),roads=(),barriers=()):
        """Una piccola scena nel riferimento metrico di Roma."""
        tile=tile_at(41.9,12.5);frame=GeoFrame.for_tile(tile)
        return WorldScene(tile,(frame.lat,frame.lon),(0,0,400,300),buildings,'test',roads=roads,barriers=barriers)

    def test_common_footprint_fits_inside_osm_and_collision_matches_its_rendered_box(self):
        house=Building('house',((20,20),(60,20),(60,35),(40,35),(40,60),(20,60)),(),8)
        road=Road('street',((0,10),(100,10)),6)
        original=self.scene((house,),(road,));stylized=stylize_scene(original);built=stylized.buildings[0]
        self.assertNotEqual(built.outer,house.outer);self.assertEqual(len(built.outer),4)
        self.assertTrue(Polygon(house.outer).covers(Polygon(built.outer)))
        self.assertEqual(built.height,8);self.assertIs(stylized.roads,original.roads)
        self.assertIs(stylize_scene(stylized),stylized)
        center=Polygon(built.outer).centroid
        self.assertFalse(CollisionWorld(stylized).path_is_free((center.x,center.y),(center.x,center.y),.5))
        self.assertEqual(original.buildings[0],house)

    def test_historical_and_courtyard_buildings_are_not_replaced_by_generic_houses(self):
        historic=Building('historic',((10,10),(40,10),(40,40),(10,40)),(),20,wikidata='Q10285')
        courtyard=replace(historic,id='court',wikidata=None,holes=(((20,20),(30,20),(30,30),(20,30)),))
        scene=stylize_scene(self.scene((historic,courtyard)))
        self.assertIs(scene.buildings[0],historic);self.assertIs(scene.buildings[1],courtyard)

    def test_model_is_shared_and_instances_keep_individual_real_height(self):
        building=stylize_scene(self.scene((Building('house',((10,10),(20,10),(20,20),(10,20)),(),8),))).buildings[0]
        key=prototype_key(building);self.assertIs(building_model(*key),building_model(*key))
        with TemporaryDirectory() as folder:
            library=BuildingPrefabs(TextureLibrary(folder));parent=NodePath('world')
            first=library.place(parent,building,7);second=library.place(parent,replace(building,height=9),7)
            self.assertEqual(library.built,1);self.assertEqual(library.instances,2)
            self.assertNotEqual(first.find('**/standard-house').node(),second.find('**/standard-house').node())
            a=first.find('**/prefab-roof').node().getGeom(0).getVertexData()
            b=second.find('**/prefab-roof').node().getGeom(0).getVertexData()
            self.assertEqual(a.this,b.this)  # buffer condivisi, nodi modificabili indipendenti
            self.assertAlmostEqual(first.getTightBounds(parent)[1].z,15,places=4)
            self.assertAlmostEqual(second.getTightBounds(parent)[1].z,16,places=4)

    def test_monument_model_is_cached_across_translations(self):
        class Counting(LandmarkMeshLibrary):
            def __init__(self):super().__init__();self.calls=0
            def build(self,building):self.calls+=1;yield from super().build(building)
        ring=tuple((50+30*cos(tau*i/32),50+20*sin(tau*i/32)) for i in range(32))
        monument=Building('arena',ring,(),20,landmark=LandmarkAppearance('colosseum','amphitheatre',(('bays',16),('levels',2))))
        library=Counting();renderer=PandaLandmarkRenderer(library);parent=NodePath('world')
        list(renderer.build_iter(parent,monument))
        shifted=replace(monument,outer=tuple((x+1000,y+500) for x,y in ring))
        list(renderer.build_iter(parent,shifted))
        self.assertEqual(library.calls,1);self.assertEqual(len(renderer.models),1)
        self.assertEqual(parent.getNumChildren(),2)

    def test_texture_texels_form_larger_uniform_clusters_and_lake_tints_are_stable(self):
        image=generate_texture('grass')
        for y in range(0,64,4):
            for x in range(0,64,4):
                color=image.getXel(x,y)
                for yy in range(y,y+4):
                    for xx in range(x,x+4):self.assertEqual(image.getXel(xx,yy),color)
        lake=Surface('lake-1','water',((0,0),(10,0),(10,10)),kind='lake')
        self.assertEqual(water_color(lake),water_color(replace(lake,outer=((30,30),(40,30),(40,40)))))
        sea=replace(lake,id='sea',kind='sea');self.assertNotEqual(water_color(lake),water_color(sea))

    def test_rural_guardrail_has_openings_but_motorway_does_not_open_for_a_footpath(self):
        road=Road('rural',((0,50),(350,50)),8,highway='secondary')
        collision=CollisionWorld(self.scene(roads=(road,)))
        self.assertFalse(collision.path_is_free((50,50),(50,80),.5))
        self.assertTrue(collision.path_is_free((117,50),(117,80),.5))
        motorway=replace(road,id='motorway',highway='motorway')
        footpath=Road('walk',((50,50),(50,80)),2,highway='footway')
        collision=CollisionWorld(self.scene(roads=(motorway,footpath)))
        self.assertFalse(collision.path_is_free((50,50),(50,80),.5))

    def test_street_material_and_caps_are_shared_but_paths_are_not_changed(self):
        from game_engine.core.road_styles import road_style
        from game_engine.rendering.panda3d.roads import road_cap,road_faces
        a=Road('a',((10,20),(30,20)),8);b=replace(a,id='b',points=((50,90),(60,110)))
        self.assertIs(road_style(a),road_style(b));self.assertIs(road_cap(4),road_cap(4))
        original=a.points;faces=road_faces(a)
        self.assertEqual(a.points,original)
        self.assertTrue(any(any(abs(x-10)<1e-6 for x,y,z in face) for face in faces))

    def test_mapped_city_barriers_and_heights_survive_stylization(self):
        wall=Barrier('cliff',((10,20),(80,20)),'retaining_wall',4)
        house=Building('house',((20,30),(40,30),(40,50),(20,50)),(),8)
        before=self.scene((house,),barriers=(wall,));after=stylize_scene(before)
        self.assertIs(after.barriers,before.barriers)
        self.assertEqual(after.barriers[0].height,4)
        self.assertFalse(CollisionWorld(after).path_is_free((15,10),(15,30),.5))

    def test_dedicated_identity_wins_over_generic_parts_and_navona_is_offline(self):
        from world_builder.landmarks.catalog import LandmarkCatalog
        catalog=LandmarkCatalog()
        colosseum=catalog.resolve({'wikidata':'Q10285','parts':[{'height':10}],'outer':((0,0),(10,0),(10,10),(0,10))})
        self.assertEqual(colosseum.model,'amphitheatre')
        navona=catalog.resolve({'wikidata':'Q655470'})
        self.assertEqual(navona.model,'four_rivers')
        fountain=Building('fountain',((0,0),(20,0),(20,20),(0,20)),(),30,landmark=navona)
        parts=list(LandmarkMeshLibrary().build(fountain))
        self.assertEqual(len(parts),5)
        self.assertIn('navona-four-rivers',{p.name for p in parts})
        self.assertEqual(max(z for p in parts for face in p.faces for x,y,z in face),30)

    def test_precalculated_catalog_and_terrain_topology_are_reused(self):
        import numpy as np
        from game_engine.core.model_assets import model_tables,mesh_parts
        from game_engine.rendering.panda3d.terrain import grid_indices,terrain_node
        from world_builder.terrain.surface import TerrainPatch
        data=model_tables();self.assertEqual(len(data['buildings']),108);self.assertEqual(len(data['vegetation']),5)
        self.assertIs(mesh_parts('vegetation','olive'),mesh_parts('vegetation','olive'))
        self.assertIs(grid_indices(3,4),grid_indices(3,4))
        scene=self.scene();frame=GeoFrame.for_tile(scene.reference_tile)
        patch=TerrainPatch(frame,np.array([0.,1.,2.,3.]),np.array([0.,1.,2.]),np.arange(12,dtype=float).reshape(3,4),'test')
        node=terrain_node(patch,datum=0,colors=np.broadcast_to(np.array([.9,.6,.2]),(3,4,3)))
        geometry=node.getGeom(0);self.assertEqual(geometry.getVertexData().getNumRows(),12)
        self.assertEqual(geometry.getPrimitive(0).getNumPrimitives(),12)
        from panda3d.core import GeomVertexReader
        reader=GeomVertexReader(geometry.getVertexData(),'vertex');reader.setRow(11)
        p=reader.getData3();self.assertAlmostEqual(p.x,3);self.assertAlmostEqual(p.y,2);self.assertAlmostEqual(p.z,11)
        color=GeomVertexReader(geometry.getVertexData(),"color").getData4()
        self.assertAlmostEqual(color.x,229/255,places=5);self.assertAlmostEqual(color.z,51/255,places=5)

    def test_partial_mapped_motorway_rail_is_completed_and_not_cut_by_a_local_road(self):
        motorway=Road('m',((10,50),(350,50)),12,highway='motorway')
        mapped=Barrier('mapped',((10,56.4),(250,56.4)),'guard_rail',.85)
        local=Road('local',((100,50),(100,90)),4)
        collision=CollisionWorld(self.scene(roads=(motorway,local),barriers=(mapped,)))
        self.assertFalse(collision.path_is_free((300,50),(300,90),.5))
        self.assertFalse(collision.path_is_free((100,50),(100,90),.5))

    def test_road_crossing_has_one_surface_per_point_with_full_path_coverage(self):
        from game_engine.core.streets import StreetLayout
        from shapely.geometry import LineString
        from shapely.ops import unary_union
        roads=(Road('main',((0,50),(100,50)),10,highway='primary'),
               Road('dirt',((50,0),(50,100)),4,highway='track',surface='dirt'),
               Road('duplicate',((0,50),(100,50)),10,highway='primary'))
        batches=list(StreetLayout(()).surface_batches(roads,.02))
        polygons=[Polygon([(x,y) for x,y,z in face]) for _,faces in batches for face in faces]
        total=sum(p.area for p in polygons);coverage=unary_union(polygons)
        expected=unary_union([LineString(r.points).buffer(r.width/2,quad_segs=3) for r in roads])
        self.assertAlmostEqual(total,coverage.area,places=6)
        self.assertLess(coverage.symmetric_difference(expected).area,1e-6)

    def test_batching_multiple_chunks_does_not_bake_transforms_into_cached_models(self):
        building=stylize_scene(self.scene((Building('house',((10,10),(20,10),(20,20),(10,20)),(),8),))).buildings[0]
        with TemporaryDirectory() as folder:
            library=BuildingPrefabs(TextureLibrary(folder));key=prototype_key(building)
            original=library.get(key).getTightBounds()
            for index in range(4):
                root=NodePath('chunk')
                shifted=replace(building,outer=tuple((x+index*400,y) for x,y in building.outer))
                library.place(root,shifted,7);root.flattenStrong()
                self.assertEqual(library.get(key).getTightBounds(),original)
                low,high=root.getTightBounds()
                self.assertLess(high.x-low.x,11);self.assertAlmostEqual(high.z,15,places=4)
                root.removeNode()
