"""La simulazione funziona senza finestra e accetta una fisica sostitutiva."""

import unittest
from math import hypot
from pathlib import Path
from types import SimpleNamespace
from game_engine.cli import main
from game_engine.core.session import GameSession
from world_builder.models import WorldScene


class SessionTests(unittest.TestCase):
    def test_cli_accepts_a_frontend_without_panda_methods(self):
        calls = []
        class AlternativeFrontend:
            def __init__(self, scene, settings, **kwargs):
                calls.append(("scene", len(scene.buildings)))

            def set_start_position(self, lat, lon):
                calls.append(("start", lat, lon))

            def run(self):
                calls.append(("run",))
        class Provider:
            name = "Test"
            dataset = SimpleNamespace(path=Path("test.world.json"))

            def contains(self, lat, lon):
                return True

            def seed(self, tile):
                return None

            def available(self, tile):
                return True

            def close(self):
                calls.append(("closed",))
        main(["--lat", "41.70643", "--lon", "15.72770"],
             renderer_factory=AlternativeFrontend, provider_factory=lambda *args: Provider())
        self.assertIn(("start", 41.70643, 15.72770), calls)
        self.assertIn(("run",), calls)
        self.assertEqual(calls[-1], ("closed",))

    def test_diagonal_speed_is_normalized_with_replaceable_collision_component(self):
        calls = []
        class AlternativeCollision:
            def __init__(self, scene):
                self.scene = scene

            def move(self, player, dx, dy):
                calls.append((dx, dy))
                player.x += dx
                player.y += dy
        scene = WorldScene((16, 0, 0), (0, 0), (0, 0, 100, 100), (), "OSM")
        session = GameSession(scene, collision_factory=AlternativeCollision)
        session.player.speed = 20
        session.move(1, 1, .05)
        self.assertAlmostEqual(hypot(*calls[0]), 1)
        self.assertAlmostEqual(calls[0][0], calls[0][1])

    def test_new_scene_preserves_player_and_replaces_the_collision_component(self):
        first = WorldScene((16, 0, 0), (0, 0), (0, 0, 100, 100), (), "OSM")
        session = GameSession(first)
        player = session.player
        replacement = object()
        session.set_scene(first, replacement)
        self.assertIs(session.player, player)
        self.assertIs(session.world, replacement)

