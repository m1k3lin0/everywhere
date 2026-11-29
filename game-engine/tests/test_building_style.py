"""Ricette visive e UV: case e palazzi distinti, geometria e dati invariati."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from hashlib import sha256
from panda3d.core import NodePath,GeomVertexReader,PNMImage
from world_builder.models import Building
from game_engine.core.building_style import building_style
from game_engine.rendering.panda3d.geometry import create_walls
from game_engine.rendering.panda3d.textures import TextureLibrary,texture_mesh,png_bytes,LEGACY_TEXTURE_HASHES


class BuildingStyleTests(unittest.TestCase):
    def test_small_footprint_does_not_imply_apartment_details_but_explicit_levels_win(self):
        house=Building('house',((0,0),(10,0),(10,10),(0,10)),(),9)
        style=building_style(house)
        self.assertEqual(style.kind,'house')
        self.assertFalse(style.equipment)
        self.assertEqual(style.roof,'roof_tiles')
        taller=replace(house,height=15,tags=(('building:levels','5'),))
        self.assertEqual(building_style(taller).kind,'block')
        shed=replace(house,archetype='small',height=3)
        self.assertEqual(building_style(shed).facade,'facade_plain')
        industrial=replace(house,archetype='industrial')
        self.assertEqual(building_style(industrial).facade,'facade_industrial')
        self.assertEqual(house.height,9)

    def test_facade_uv_uses_real_storey_spacing_without_moving_vertices(self):
        building=Building('block',((0,0),(20,0),(20,20),(0,20)),(),16)
        visual=NodePath(create_walls(building))
        before=visual.node().getGeom(0).getVertexData()
        reader=GeomVertexReader(before,'vertex')
        vertices=[tuple(reader.getData3()) for _ in range(before.getNumRows())]
        style=building_style(building)
        with TemporaryDirectory() as folder:
            texture_mesh(visual,TextureLibrary(folder).get(style.facade),style.bay_width,
                         facade=True,storey_m=style.storey_height)
        data=visual.node().getGeom(0).getVertexData()
        uv=GeomVertexReader(data,'texcoord');positions=GeomVertexReader(data,'vertex')
        actual=[tuple(positions.getData3()) for _ in range(data.getNumRows())]
        coords=[tuple(uv.getData2()) for _ in range(data.getNumRows())]
        self.assertEqual(actual,vertices)
        self.assertAlmostEqual(max(v for u,v in coords),16/3.2)

    def test_builtin_texture_is_migrated_once_without_touching_custom_png(self):
        # Ricostruisce un piccolo asset della vecchia versione senza conservarne
        # una copia binaria nella repository.
        old=PNMImage(64,64,3)
        for y in range(64):
            for x in range(64):
                value=1. if y%12==0 and (x+y*2)%24<12 else .74 if y%12==1 and (x+y*2)%24<12 else .85
                old.setXel(x,y,value,value,value)
        raw=png_bytes(old,'water')
        self.assertEqual(sha256(raw).hexdigest(),LEGACY_TEXTURE_HASHES['water'])
        with TemporaryDirectory() as folder:
            path=Path(folder)/'water.png';path.write_bytes(raw)
            TextureLibrary(folder).get('water')
            updated=path.read_bytes()
            self.assertNotEqual(updated,raw)
            TextureLibrary(folder).get('water')
            self.assertEqual(path.read_bytes(),updated)
            custom=PNMImage(8,8,3);custom.fill(.1,.8,.2)
            raw=png_bytes(custom,'facade_house')
            path=Path(folder)/'facade_house.png';path.write_bytes(raw)
            TextureLibrary(folder).get('facade_house')
            self.assertEqual(path.read_bytes(),raw)
