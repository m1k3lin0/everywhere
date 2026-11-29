"""Quote ridotte, rilievo coerente e assenza esplicita di dati fuori copertura."""
import unittest,tempfile
from pathlib import Path
import numpy as np
from world_builder.terrain.overview import CoarseElevation

class RegionalReliefTests(unittest.TestCase):
    def test_bilinear_sampling_preserves_real_elevation_and_unknown_coverage(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'relief.npz'
            lon,lat=np.meshgrid(np.linspace(15,16,129),np.linspace(42,41,129))
            h=(1000*(lat-41)+500*(lon-15)).astype(np.int16)
            np.savez_compressed(path,names=np.array(['N41E015']),heights=h[None])
            source=CoarseElevation(path)
            result=source.sample(np.array([41.25,41.75,40.5]),np.array([15.25,15.75,15.5]))
            np.testing.assert_allclose(result[:2],[375,1125],atol=1)
            self.assertTrue(np.isnan(result[2]))
            xs,ys=np.meshgrid(np.linspace(15.1,15.9,32),np.linspace(41.1,41.9,32))
            rgb,known=source.colors(ys,xs)
            self.assertEqual(rgb.shape,(32,32,3));self.assertTrue(known.all())
            self.assertGreater(float(np.ptp(rgb.astype(float))),30)

    def test_missing_data_and_nodata_are_never_invented(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'missing.npz';source=CoarseElevation(path)
            lon,lat=np.meshgrid(np.linspace(15,15.9,4),np.linspace(41,41.9,4))
            self.assertTrue(np.isnan(source.sample(lat,lon)).all())
            rgb,known=source.colors(lat,lon);self.assertFalse(known.any())
            self.assertTrue(np.all(rgb==rgb[0,0]))
            np.savez_compressed(path,names=np.array(['N41E015']),heights=np.full((1,3,3),-32768,np.int16))
            source=CoarseElevation(path);self.assertTrue(np.isnan(source.sample(41.5,15.5)))

    def test_world_relief_wraps_and_local_dem_overrides_coarse_data(self):
        from world_builder.terrain.overview import GlobalElevation
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder);lon=np.linspace(-180,180,721);lat=np.linspace(-90,90,361)
            x,y=np.meshgrid(lon,lat);h=np.rint(500+3*y+200*np.cos(np.deg2rad(x))).astype(np.int16)
            np.savez_compressed(folder/'world.relief.npz',version=1,heights=h,lon=lon,lat=lat)
            source=GlobalElevation(folder/'world.relief.npz')
            self.assertAlmostEqual(float(source.sample(20,15)),753,delta=1)
            np.testing.assert_allclose(source.sample([20,20],[-180,180]),[360,360],atol=1)
            self.assertTrue(np.isfinite(source.sample([-90,90],[0,0])).all())
            local=folder/'italy.relief.npz'
            np.savez_compressed(local,names=np.array(['N41E015']),heights=np.full((1,3,3),1250,np.int16))
            mixed=CoarseElevation(local)
            self.assertEqual(float(mixed.sample(41.5,15.5)),1250)
            self.assertGreater(float(mixed.sample(27,86)),500)
