"""Piccole texture ripetibili, salvate come PNG sostituibili in assets/textures."""

from math import hypot
from pathlib import Path
from random import Random
from zlib import crc32

from panda3d.core import (
    GeomVertexData, GeomVertexFormat, GeomVertexReader, GeomVertexWriter,
    InternalName, PNMImage, StringStream, Texture,
)


ASSET_DIR = Path(__file__).resolve().parents[3] / "assets" / "textures"
TEXTURE_NAMES = (
    "ground", "asphalt", "paving", "grass", "water",
    "roof_tiles", "roof_flat", "facade", "vent", "gravel", "dirt", "stone", "concrete", "wood", "rail_track",
)


def generate_texture(name, size=64):
    """Motivi originali deterministici: nessun asset esterno o download."""
    if name not in TEXTURE_NAMES:
        raise ValueError(f"Texture sconosciuta: {name}")
    rng = Random(crc32(name.encode("utf-8")))
    image = PNMImage(size, size, 3)
    for y in range(size):
        for x in range(size):
            value = 0.90 + rng.choice((-0.06, -0.02, 0, 0.03, 0.06))
            if name=="rail_track":
                # Ballast e traversine, mentre le due rotaie sono geometria separata.
                value=rng.choice((.48,.56,.63,.70,.78))
                rgb=(value,value*.97,value*.90)
                if 6<=x<size-6 and y%size<max(2,size//4):
                    rgb=(.40,.30,.21)
                    if y%size in (0,1):rgb=(.29,.24,.18)
                image.setXel(x,y,*rgb)
                continue
            if name == "ground":
                if (x + y // 16 * 8) % 32 == 0 or y % 16 == 0:
                    value = 0.76
            elif name == "asphalt":
                value = rng.choice((0.75, 0.82, 0.88, 0.92, 0.97))
            elif name == "paving":
                if x % 8 == 0 or y % 8 == 0:
                    value = 0.66
                elif (x // 8 + y // 8) % 2:
                    value *= 0.94
            elif name == "grass":
                if (x * 7 + y * 13) % 23 < 3:
                    value = 0.68
            elif name == "water":
                value = 0.85
                if y % 12 == 0 and (x + y * 2) % 24 < 12:
                    value = 1.0
                elif y % 12 == 1 and (x + y * 2) % 24 < 12:
                    value = 0.74
            elif name == "roof_tiles":
                if y % 4 == 0:
                    value = 0.65
                elif (x + (y // 4 % 2) * 4) % 8 == 0:
                    value = 0.76
                elif y % 4 == 1:
                    value = 1.0
            elif name == "roof_flat":
                if x % 32 == 0 or y % 32 == 0:
                    value = 0.77
            elif name=="gravel":
                value=rng.choice((.67,.80,.88,.96,1.0))
            elif name=="dirt":
                value=.84+rng.choice((-.04,0,.04))
                if x%32 in (6,7,24,25):value*=.87
            elif name=="stone":
                value=.91+rng.choice((-.04,0,.04))
                if y%8==0 or (x+(y//8%2)*6)%12==0:value=.68
            elif name=="wood":
                value=.90+rng.choice((-.04,0,.04))
                if y%8==0:value=.64
                elif x%16==0:value*=.9
            elif name=="concrete":
                value=.92+rng.choice((-.02,0,.02))
                if x%32==0 or y%32==0:value=.80
            elif name == "facade":
                local_x, local_y = x % 16, y % 16
                if 4 <= local_x <= 11 and 4 <= local_y <= 12:
                    value = 0.27 if local_x not in (7, 8) else 0.54
                elif local_y == 14:
                    value = 0.71
            elif name == "vent":
                value = 0.92
                if 8 <= x <= 55 and 8 <= y <= 55:
                    value = 0.35 if y % 6 < 2 else 0.68
            image.setXel(x, y, value, value, value)
    return image


class TextureLibrary:
    def __init__(self, directory=ASSET_DIR):
        """Sceglie la cartella dei PNG sostituibili e inizializza la cache delle texture."""
        self.directory = Path(directory)
        self.textures = {}

    def get(self, name):
        """Riusa il PNG sostituibile o lo genera se manca, poi conserva la texture in RAM."""
        if name in self.textures:
            return self.textures[name]
        path = self.directory / f"{name}.png"
        if path.exists():
            image = PNMImage()
            if not image.read(StringStream(path.read_bytes()), path.name):
                raise ValueError(f"Texture PNG non valida: {path}")
        else:
            image = generate_texture(name)
            self.directory.mkdir(parents=True, exist_ok=True)
            stream = StringStream()
            if not image.write(stream, path.name):
                raise RuntimeError(f"Impossibile generare {path.name}")
            path.write_bytes(stream.getData())
        texture = Texture(name)
        texture.load(image)
        # I dettagli piu piccoli di un pixel devono essere prefiltrati:
        # nearest in minificazione produce moire e scintillio sui tetti.
        texture.generateRamMipmapImages()
        texture.setMinfilter(Texture.FTLinearMipmapLinear)
        texture.setMagfilter(Texture.FTNearest)
        texture.setAnisotropicDegree(4)
        texture.setWrapU(Texture.WMRepeat)
        texture.setWrapV(Texture.WMRepeat)
        self.textures[name] = texture
        return texture


def texture_mesh(visual, texture, tile_m=8.0, *, facade=False, anchor=None):
    """Aggiunge UV senza alterare posizioni, triangoli o colori dei vertici."""
    node = visual.node()
    for index in range(node.getNumGeoms()):
        geometry = node.modifyGeom(index)
        source = geometry.getVertexData()
        colored = source.getFormat().hasColumn(InternalName.getColor())
        target_format = (GeomVertexFormat.getV3c4t2() if colored
                         else GeomVertexFormat.getV3t2())
        data = source.convertTo(target_format)
        # convertTo restituisce dati condivisi: una copia ne permette la modifica.
        data = GeomVertexData(data)
        reader = GeomVertexReader(data, "vertex")
        positions = [reader.getData3() for _ in range(data.getNumRows())]
        uv = GeomVertexWriter(data, "texcoord")
        for row, point in enumerate(positions):
            if facade:
                first = row - row % 4
                a, b = positions[first], positions[first + 1]
                length = hypot(b.x - a.x, b.y - a.y)
                u = length / tile_m if row % 4 in (1, 2) else 0
                uv.addData2(u, point.z / tile_m)
            else:
                ax, ay = anchor or (0, 0)
                uv.addData2((point.x - ax) / tile_m, (point.y - ay) / tile_m)
        geometry.setVertexData(data)
    visual.setTexture(texture, 1)
