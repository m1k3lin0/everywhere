"""Binari sul terreno, passaggi a livello e stabilita della texture."""
from dataclasses import replace
import unittest
from shapely.geometry import Polygon
from shapely.ops import unary_union
from world_builder.models import Railway,Road,WorldScene
from game_engine.core.railways import RailwayLayout,track_uv


def area(faces):
    """Ricompone una superficie da triangoli in modo indipendente dal renderer."""
    return unary_union([Polygon([(x,y) for x,y,z in face]) for face in faces])

class RailwayLayoutTests(unittest.TestCase):
    def test_level_crossing_keeps_rails_but_removes_ballast_from_asphalt(self):
        track=Railway("rail",((0,50),(100,50)))
        road=Road("road",((50,0),(50,100)),8)
        world=WorldScene((16,0,0),(0,0),(0,0,100,100),(),"test",roads=(road,),railways=(track,))
        layout=RailwayLayout(world)
        crossing=Polygon(((46,45),(54,45),(54,55),(46,55)))
        self.assertAlmostEqual(area(layout.bed(track)).intersection(crossing).area,0,places=6)
        self.assertGreater(area(layout.rails(track)).intersection(crossing).area,0)
        self.assertEqual(len(layout.levels.profiles),0)

    def test_uv_is_stable_after_rebase_and_preserves_sleeper_spacing(self):
        track=Railway("rail",((0,0),(100,0)))
        first=track_uv(track,((0,0,0),(13,0,0)))
        moved=replace(track,points=tuple((x+900,y-300) for x,y in track.points))
        second=track_uv(moved,((900,-300,0),(913,-300,0)))
        self.assertEqual(first,second)
        self.assertAlmostEqual(first[1][1]-first[0][1],20)

    def test_railway_bridge_uses_same_level_profile_as_roads(self):
        track=Railway("bridge",((0,50),(100,50)),bridge=True,layer=1)
        world=WorldScene((16,0,0),(0,0),(0,0,100,100),(),"test",railways=(track,))
        layout=RailwayLayout(world)
        self.assertGreater(layout.levels.profiles[track.as_road().id].height_at(50,50),0)
