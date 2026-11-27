"""La gestione della RAM mantiene i chunk attivi ed espelle quelli vecchi."""

import unittest
from data_store.memory import MemoryCache
from data_store.settings import CacheSettings


class MemoryTests(unittest.TestCase):
    def test_lookup_refreshes_recency_before_eviction(self):
        cache = MemoryCache(2)
        cache.update(a=1, b=2)
        self.assertEqual(cache.get("a"), 1)
        cache["c"] = 3
        cache.trim()
        self.assertEqual(set(cache), {"a", "c"})

    def test_recent_chunk_and_active_neighborhood_are_preserved(self):
        cache = MemoryCache(2)
        cache.update(a=1, b=2, c=3)
        cache.move_to_end("a")
        cache.trim(protected=("b",))
        self.assertEqual(dict(cache), {"b": 2, "a": 1})

    def test_protected_chunks_are_never_dropped_to_force_a_quota(self):
        cache = MemoryCache(1)
        cache.update(a=1, b=2)
        cache.trim(protected=("a", "b"))
        self.assertEqual(len(cache), 2)

    def test_invalid_cache_limits_are_rejected(self):
        for options in ({"max_disk_bytes": 0}, {"max_memory_chunks": 0},
                        {"max_sector_bytes": -1}, {"max_age_days": float("nan")}):
            with self.assertRaises(ValueError):
                CacheSettings(**options)

