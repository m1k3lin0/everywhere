"""Cache grafica binaria: roundtrip, corruzione, quota e isolamento dei percorsi."""
import unittest,tempfile,os,time
from pathlib import Path
from hashlib import sha256
from data_store.graphics_files import GraphicsFiles

class GraphicsFilesTests(unittest.TestCase):
    def test_disk_lru_reuses_payload_and_only_removes_derived_files(self):
        with tempfile.TemporaryDirectory() as folder:
            cache=GraphicsFiles(folder,max_bytes=450);keys=[sha256(str(i).encode()).hexdigest() for i in range(3)]
            payload=bytes(range(200));sentinel=Path(folder)/'source.pbf';sentinel.write_bytes(b'keep')
            cache.put(keys[0],payload);os.utime(cache.path(keys[0]),(time.time()-2000,)*2)
            cache.put(keys[1],payload);os.utime(cache.path(keys[1]),(time.time()-1000,)*2)
            self.assertEqual(cache.get(keys[0]),payload)
            cache.put(keys[2],payload)
            self.assertIsNone(cache.get(keys[1]));self.assertEqual(cache.get(keys[0]),payload)
            self.assertLessEqual(cache.prune(),450);self.assertEqual(sentinel.read_bytes(),b'keep')
            cache.path(keys[0]).write_bytes(b'corrupted');self.assertIsNone(cache.get(keys[0]))
            with self.assertRaises(ValueError):cache.path('../outside')
