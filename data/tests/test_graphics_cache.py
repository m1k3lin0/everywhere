"""Quote e protezione delle risorse condivise tra snapshot visibili e in preparazione."""
import unittest
from data_store.graphics_cache import GraphicsCache


class GraphicsCacheTests(unittest.TestCase):
    def test_shared_visible_resource_survives_release_of_previous_scene(self):
        disposed=[]
        cache=GraphicsCache(max_items=1,max_bytes=10,dispose=disposed.append)
        first=object();second=object()
        cache.insert('a',first,8)
        self.assertIs(cache.acquire('a'),first)
        cache.insert('b',second,8)
        cache.release('a')
        self.assertEqual(disposed,[])
        cache.release('a')
        self.assertEqual(disposed,[first])
        self.assertIs(cache.acquire('b'),second)
        cache.close()
        self.assertEqual(disposed,[first,second])

    def test_inactive_lru_respects_byte_quota_and_lookup_refreshes_recency(self):
        disposed=[]
        cache=GraphicsCache(max_items=3,max_bytes=16,dispose=disposed.append)
        cache.insert('a','A',8);cache.release('a')
        cache.insert('b','B',8);cache.release('b')
        cache.acquire('a');cache.release('a')
        cache.insert('c','C',8)
        self.assertEqual(disposed,['B'])
        self.assertEqual(cache.bytes,16)
        self.assertEqual(cache.evictions,1)
        self.assertIsNone(cache.acquire('b'))
        cache.close()

    def test_invalid_quotas_and_double_release_are_rejected(self):
        with self.assertRaises(ValueError):GraphicsCache(max_bytes=0)
        cache=GraphicsCache(dispose=lambda v:None)
        cache.insert('a',object(),1);cache.release('a')
        with self.assertRaises(ValueError):cache.release('a')
