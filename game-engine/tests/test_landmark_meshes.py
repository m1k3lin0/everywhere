"""Mesh monumentali indipendenti dal renderer, limiti geometrici e sostituzione dei generatori."""

from dataclasses import replace
from math import cos,sin,tau,isfinite
import unittest
import tempfile
from panda3d.core import NodePath
from game_engine.core.landmarks.registry import LandmarkMeshLibrary
from game_engine.rendering.panda3d.landmarks import PandaLandmarkRenderer
from game_engine.core.landmarks.mesh import MeshPart,FootprintFrame
from world_builder.models import Building
from world_builder.models import WorldScene
from game_engine.rendering.panda3d.scene import SceneVisuals
from game_engine.rendering.panda3d.textures import TextureLibrary
from world_builder.landmarks.catalog import LandmarkAppearance


def building(model="amphitheatre", parameters=()):
    """Impronta ellittica di prova, con centro e assi non coincidenti con l'origine."""
    return Building("test",tuple((100+94*cos(tau*i/96),200+78*sin(tau*i/96)) for i in range(96)),
                    (tuple((100+36*cos(tau*i/64),200+23*sin(tau*i/64)) for i in range(64)),),48.5,
                    landmark=LandmarkAppearance("test",model,parameters))


class LandmarkMeshTests(unittest.TestCase):
    def test_amphitheatre_has_open_arena_arches_and_multiple_levels(self):
        parts=list(LandmarkMeshLibrary().build(building(parameters=(("bays",80),("ruined",True)))))
        self.assertTrue(any(p.name=="arcade-level-2" for p in parts))
        self.assertTrue(any(p.name.startswith("seating-") for p in parts))
        self.assertFalse(any("roof" in p.name for p in parts))
        # Nessun triangolo delle logge copre il centro dell'arena: non e un tetto piatto.
        arches=[face for p in parts if p.name.startswith("arcade-") for face in p.faces]
        self.assertTrue(arches)
        self.assertTrue(all(min((v[0]-100)**2+(v[1]-200)**2 for v in face)>40**2 for face in arches))

    def test_all_generators_produce_finite_meshes_inside_declared_height(self):
        library=LandmarkMeshLibrary()
        for model in library.builders:
            b=building(model)
            parts=list(library.build(b))
            vertices=[v for part in parts for face in part.faces for v in face]
            self.assertTrue(vertices,model)
            self.assertTrue(all(isfinite(n) for v in vertices for n in v),model)
            self.assertGreaterEqual(min(v[2] for v in vertices),0,model)
            self.assertLessEqual(max(v[2] for v in vertices),b.height+.001,model)

    def test_recenter_preserves_model_shape_and_world_anchoring(self):
        b=building("pyramid")
        shifted=replace(b,outer=tuple((x+1234,y-678) for x,y in b.outer),
                        holes=tuple(tuple((x+1234,y-678) for x,y in r) for r in b.holes))
        first=list(LandmarkMeshLibrary().build(b))
        second=list(LandmarkMeshLibrary().build(shifted))
        for a,c in zip(first,second):
            for face,translated in zip(a.faces,c.faces):
                for p,q in zip(face,translated):
                    self.assertAlmostEqual(q[0]-p[0],1234,places=6)
                    self.assertAlmostEqual(q[1]-p[1],-678,places=6)
                    self.assertAlmostEqual(q[2],p[2],places=6)

    def test_registry_can_replace_a_model_without_changing_the_scene(self):
        library=LandmarkMeshLibrary()
        part=MeshPart("replacement",(((0,0,0),(1,0,0),(0,1,1)),))
        library.register("amphitheatre",lambda b:iter((part,)))
        self.assertEqual(list(library.build(building())),[part])
        parent=NodePath("world")
        renderer=PandaLandmarkRenderer(library)
        list(renderer.build_iter(parent,building()))
        self.assertEqual(parent.find("**/replacement").node().getNumGeoms(),1)

    def test_unknown_model_uses_the_generic_fallback_contract(self):
        self.assertFalse(LandmarkMeshLibrary().supports(building("not-installed")))

    def test_circular_tower_orientation_is_stable_after_recenter(self):
        ring=tuple((20*cos(tau*i/64),20*sin(tau*i/64)) for i in range(64))
        first=FootprintFrame.fit(ring)
        second=FootprintFrame.fit(tuple((x+1234,y-890) for x,y in ring))
        self.assertAlmostEqual(first.angle,second.angle,places=8)

    def test_subdivided_square_follows_its_real_rotation(self):
        angle=.37
        corners=[(-20,-20),(20,-20),(20,20),(-20,20)]
        ring=[]
        for a,b in zip(corners,(*corners[1:],corners[0])):
            for i in range(8):
                x,y=a[0]+(b[0]-a[0])*i/8,a[1]+(b[1]-a[1])*i/8
                ring.append((x*cos(angle)-y*sin(angle),x*sin(angle)+y*cos(angle)))
        frame=FootprintFrame.fit(tuple(ring))
        self.assertAlmostEqual(frame.angle,angle,places=7)
        self.assertAlmostEqual(frame.a,20,places=7)

    def test_failed_model_removes_its_partial_nodes(self):
        library=LandmarkMeshLibrary()
        def fail(b):
            yield MeshPart("partial",(((0,0,0),(1,0,0),(0,1,1)),))
            raise ValueError("bad model")
        library.register("amphitheatre",fail)
        root=NodePath("root")
        with self.assertRaises(ValueError):
            list(PandaLandmarkRenderer(library).build_iter(root,building()))
        self.assertEqual(root.getNumChildren(),0)

    def test_scene_preserves_landmark_materials_and_omits_generic_roof_equipment(self):
        b=building()
        scene=WorldScene((16,0,0),(0,0),(0,0,400,400),(b,),"OSM")
        root=NodePath("root")
        with tempfile.TemporaryDirectory() as folder:
            visual=SceneVisuals(root,scene,TextureLibrary(folder))
            list(visual.build_iter())
            self.assertIn(b.id,visual.landmark_ids)
            self.assertEqual(visual.urban.detail_count,0)
            visual.close()
