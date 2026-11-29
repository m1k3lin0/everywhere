"""Streaming senza rete: continuita, attese, ricentramento e copertura sicura."""

import sys
from collections import OrderedDict
from pathlib import Path
from threading import Event
import time
import unittest
from unittest.mock import patch


from world_builder.models import WorldScene
from game_engine.core.player import Player, can_stand
from game_engine.core.collision import CollisionWorld
from world_builder.settings import StreamSettings
from world_builder.geo import GeoFrame, neighbors, tile_at
from world_builder.scene import compose_snapshot
from world_builder.streaming import WorldStream


def empty_chunk(tile):
    frame = GeoFrame.for_tile(tile)
    return {
        "z": tile[0], "x": tile[1], "y": tile[2],
        "origin": {"lat": frame.lat, "lon": frame.lon},
        "projection": {"kx": frame.kx, "ky": frame.ky},
        "buildings": [],
    }


class FakeProvider:
    def __init__(self, *, blocked=False, fail=False):
        self.event = Event()
        if not blocked:
            self.event.set()
        self.fail = fail
        self.calls = []

    def seed(self, tile):
        return None

    def available(self, tile):
        return True

    def fetch(self, tile, protected):
        self.calls.append(tile)
        self.event.wait(5)
        if self.fail:
            raise RuntimeError("Rete temporaneamente assente")
        return {"chunk": empty_chunk(tile), "cache": {"bytes": 10, "removed": 0}}

    def close(self):
        self.event.set()


class StreamingTests(unittest.TestCase):


    def test_already_cached_neighbors_are_published_without_downloads(self):
        class CachedProvider(FakeProvider):
            def seed(self, tile):
                return empty_chunk(tile)

        provider = CachedProvider()
        stream = WorldStream(41.8992, 12.4731, StreamSettings(), provider)
        try:
            snapshot = None
            deadline = time.monotonic() + 2
            while snapshot is None and time.monotonic() < deadline:
                stream.update(41.8992, 12.4731)
                snapshot = stream.take_snapshot()
                time.sleep(.002)
            self.assertIsNotNone(snapshot)
            self.assertEqual(len(snapshot[1].tiles), 9)
            self.assertEqual(provider.calls, [])
        finally:
            stream.close()

    def test_background_fetch_does_not_block_updates(self):
        provider = FakeProvider(blocked=True)
        stream = WorldStream(41.8992, 12.4731, StreamSettings(), provider)
        try:
            started = time.monotonic()
            for _ in range(50):
                stream.update(41.8992, 12.4731)
            self.assertLess(time.monotonic() - started, 0.5)
            self.assertIsNotNone(stream.fetch_future)
            self.assertFalse(stream.fetch_future.done())
        finally:
            stream.close()

    def test_neighbors_arrive_and_snapshots_are_prepared(self):
        stream = WorldStream(41.8992, 12.4731, StreamSettings(), FakeProvider())
        try:
            deadline = time.monotonic() + 4
            snapshot = None
            while time.monotonic() < deadline:
                stream.update(41.8992, 12.4731)
                result = stream.take_snapshot()
                if result is not None:
                    snapshot = result
                if snapshot and len(snapshot[1].tiles) == 9:
                    break
                time.sleep(.002)
            self.assertIsNotNone(snapshot)
            self.assertEqual(len(snapshot[1].tiles), 9)
            self.assertEqual(len(stream.sources), 9)
        finally:
            stream.close()

    def test_batched_neighbors_are_loaded_without_serial_quarter_second_pauses(self):
        class BatchProvider(FakeProvider):
            def fetch_many(self,tiles,protected):
                self.calls.append(tuple(tiles[:8]))
                return [{'chunk':empty_chunk(t)} for t in tiles[:8]]
        provider=BatchProvider();stream=WorldStream(41.8992,12.4731,StreamSettings(),provider)
        try:
            deadline=time.monotonic()+2
            while len(stream.sources)<9 and time.monotonic()<deadline:
                stream.update(41.8992,12.4731);time.sleep(.002)
            self.assertEqual(len(stream.sources),9)
            self.assertEqual(len(provider.calls),2)
            self.assertEqual(provider.calls[0][0],stream.center)
        finally:stream.close()

    def test_failure_is_delayed_before_retry(self):
        provider = FakeProvider(fail=True)
        stream = WorldStream(41.8992, 12.4731, StreamSettings(), provider)
        try:
            stream.update(41.8992, 12.4731)
            tile = stream.downloading
            deadline = time.monotonic() + 2
            while tile not in stream.failures and time.monotonic() < deadline:
                stream.update(41.8992, 12.4731)
                time.sleep(.002)
            self.assertIn(tile, stream.failures)
            self.assertEqual(provider.calls.count(tile), 1)
            self.assertTrue(stream.last_error)
        finally:
            stream.close()

    def test_old_memory_chunks_are_evicted(self):
        provider = FakeProvider(blocked=True)
        stream = WorldStream(41.8992, 12.4731, StreamSettings(), provider)
        try:
            tile = tile_at(41.8992, 12.4731)
            keys = [(16, tile[1] + 10 + i, tile[2]) for i in range(30)]
            stream.sources.update((key, empty_chunk(key)) for key in keys)
            stream.update(41.8992, 12.4731)
            self.assertEqual(len(stream.sources), 16)
            self.assertNotIn(keys[0], stream.sources)
        finally:
            stream.close()

    def test_recenter_preserves_geographic_position(self):
        tile = tile_at(41.8992, 12.4731)
        old = GeoFrame.for_tile(tile)
        new = GeoFrame.for_tile((16, tile[1] + 5, tile[2] - 3))
        lat, lon = old.geographic(2400, 1600)
        new_position = new.project(lat, lon)
        recovered = new.geographic(*new_position)
        self.assertAlmostEqual(recovered[0], lat, places=10)
        self.assertAlmostEqual(recovered[1], lon, places=10)

    def test_dateline_wrap_is_continuous(self):
        west = GeoFrame.for_tile((16, 65535, 32768))
        point = west.project(0, -179.999)
        self.assertLess(abs(point[0]), 1000)
        self.assertEqual(tile_at(0, -179.999)[1], 0)
        east = GeoFrame.for_tile((16, 0, 32768))
        bounds = east.bounds_for((16, 65535, 32768))
        self.assertLess(bounds[0], 0)
        self.assertAlmostEqual(bounds[2], 0)
        self.assertEqual(len(neighbors((16, 0, 0))), 6)

    def test_snapshot_does_not_change_source_geometry(self):
        tile = tile_at(41.8992, 12.4731)
        chunk = empty_chunk(tile)
        ring = [[10, 10], [20, 10], [20, 20], [10, 20]]
        chunk["buildings"] = [{"id": "b", "outer": ring, "holes": [],
                               "height": 10, "owned": True}]
        # L'adattatore richiede solo i dati di rappresentazione, non i tag originali.
        snapshot = compose_snapshot((chunk,), GeoFrame.for_tile(tile))
        self.assertEqual(chunk["buildings"][0]["outer"], ring)
        self.assertIsNot(snapshot.buildings[0].outer, ring)


class CompleteNeighborhoodTests(unittest.TestCase):
    def test_preload_waits_for_all_twenty_five_tiles_and_builds_one_snapshot(self):
        provider=FakeProvider();calls=[]
        def builder(sources,frame):
            calls.append(len(sources));return frame,compose_snapshot(sources,frame)
        settings=StreamSettings(radius=2,max_memory_chunks=64,complete_neighborhood=True)
        stream=WorldStream(41.7,15.7,settings,provider,snapshot_builder=builder)
        try:
            deadline=time.monotonic()+5;snapshot=None
            while time.monotonic()<deadline:
                stream.next_schedule_check=0;stream.next_prepare_check=0
                stream.update(41.7,15.7)
                snapshot=stream.take_snapshot()
                if snapshot is not None:break
                time.sleep(.002)
            self.assertIsNotNone(snapshot);self.assertEqual(len(snapshot[1].tiles),25)
            self.assertEqual(calls,[25])
        finally:stream.close()


class CoverageTests(unittest.TestCase):
    def scene(self, rectangles):
        return WorldScene((16, 0, 0), (0, 0), (0, 0, 20, 20), (), "OSM",
                          loaded_bounds=rectangles)

    def test_loaded_neighbors_do_not_have_internal_walls(self):
        scene = self.scene(((0, 0, 10, 20), (10, 0, 20, 20)))
        player = Player(5, 5)
        CollisionWorld(scene).move(player, 10, 0)
        self.assertAlmostEqual(player.x, 15)
        self.assertTrue(can_stand(scene, 10, 5, .5))

    def test_missing_corner_cannot_be_crossed_even_with_loaded_endpoints(self):
        scene = self.scene(((0, 0, 10, 10), (10, 0, 20, 10), (0, 10, 10, 20)))
        world = CollisionWorld(scene)
        self.assertFalse(world.path_is_free((15, 5), (5, 15), .5))
        self.assertFalse(can_stand(scene, 15, 15, .5))
        self.assertTrue(world.path_is_free((15, 5), (5, 5), .5))
        self.assertTrue(world.path_is_free((5, 5), (5, 15), .5))


if __name__ == "__main__":
    unittest.main()
