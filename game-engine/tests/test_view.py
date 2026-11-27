"""Controlli senza finestra per camera e collisioni alle velocita di prova."""

import sys
import unittest
from pathlib import Path


from panda3d.core import Camera, NodePath, Vec3

from world_builder.models import Building, WorldScene
from game_engine.core.player import Player, can_stand
from game_engine.core.collision import CollisionWorld
from game_engine.rendering.panda3d.camera import TopDownCamera
from game_engine.rendering.panda3d.settings import VIEW


class CameraTests(unittest.TestCase):
    def setUp(self):
        self.root = NodePath("world")
        self.camera = self.root.attachNewNode(Camera("camera"))
        self.view = TopDownCamera(self.camera, self.camera.node(), 16 / 9, VIEW, 30)

    def test_vertical_north_up_and_continuous_follow(self):
        self.view.follow(100.13, 200.12, 320)
        direction = self.camera.getQuat(self.root).getForward()
        self.assertAlmostEqual(direction.x, 0, places=6)
        self.assertAlmostEqual(direction.y, 0, places=6)
        self.assertAlmostEqual(direction.z, -1, places=6)
        north_in_camera = self.camera.getRelativeVector(self.root, Vec3(0, 1, 0))
        self.assertGreater(north_in_camera.z, 0.99)
        self.assertAlmostEqual(self.camera.getX(), 100.13, places=4)
        self.assertAlmostEqual(self.camera.getY(), 200.12, places=4)

    def test_zoom_limits_reset_and_roof_clearance(self):
        self.view.zoom(0.0001)
        self.assertEqual(self.view.width, self.view.minimum_width)
        self.view.follow(0, 0)
        self.assertGreater(self.camera.getZ(), 30 + 24.99)
        self.view.zoom(100000)
        self.assertEqual(self.view.width, self.view.maximum_width)
        self.view.reset()
        self.assertEqual(self.view.width, VIEW.view_width)

    def test_tall_buildings_raise_minimum_altitude(self):
        view = TopDownCamera(self.camera, self.camera.node(), 16 / 9, VIEW, 300)
        view.zoom(0.001)
        view.follow(0, 0)
        self.assertGreaterEqual(self.camera.getZ(), 324.99)


class FastMovementTests(unittest.TestCase):
    def scene(self, building):
        return WorldScene(
            reference_tile=(16, 0, 0), origin_latlon=(0, 0),
            bounds=(0, 0, 100, 100), buildings=(building,), attribution="OSM",
        )

    def test_large_displacement_cannot_skip_thin_wall(self):
        building = Building(
            "wall", ((20, 0), (20.1, 0), (20.1, 50), (20, 50)), (), 10,
        )
        scene = self.scene(building)
        player = Player(10, 25, speed=VIEW.player_speed * VIEW.boost_multiplier)
        world = CollisionWorld(scene)
        for _ in range(5):
            world.move(player, player.speed * 0.5, 0)
            self.assertTrue(can_stand(scene, player.x, player.y, player.radius))
            self.assertLess(player.x, 19.5)
        self.assertGreater(player.x, 19.4)

    def test_courtyard_remains_free_but_its_walls_block_movement(self):
        building = Building(
            "courtyard", ((20, 20), (80, 20), (80, 80), (20, 80)),
            (((30, 30), (70, 30), (70, 70), (30, 70)),), 10,
        )
        scene = self.scene(building)
        player = Player(50, 50)
        CollisionWorld(scene).move(player, 45, 0)
        self.assertTrue(can_stand(scene, player.x, player.y, player.radius))
        self.assertLess(player.x, 69.5)
        self.assertGreater(player.x, 69.4)


if __name__ == "__main__":
    unittest.main()
