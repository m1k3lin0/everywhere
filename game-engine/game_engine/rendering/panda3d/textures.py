"""Piccole texture ripetibili, salvate come PNG sostituibili in assets/textures."""

from math import hypot
from pathlib import Path
from hashlib import sha256
from zlib import crc32

from panda3d.core import (
    GeomVertexData, GeomVertexFormat, GeomVertexReader, GeomVertexWriter,
    InternalName, PNMImage, StringStream, Texture,
)


ASSET_DIR = Path(__file__).resolve().parents[3] / "assets" / "textures"
TEXTURE_NAMES = (
    "ground", "asphalt", "paving", "grass", "water",
    "roof_tiles", "roof_flat", "facade", "vent", "gravel", "dirt", "stone", "concrete", "wood", "rail_track",
    "facade_house", "facade_plain", "facade_industrial", "steps", "foliage",
)


# Riconosce soltanto i PNG prodotti dalla vecchia ricetta. I PNG personalizzati
# restano intatti; quelli standard vengono aggiornati una sola volta al bisogno.
LEGACY_TEXTURE_HASHES = {
    'ground': 'd071123a876992fe3b82dd916189133dd69ee36618993caf1bff300d0124395c',
    'asphalt': 'ff8ef872c22af620fe967945f73b32e66db6c70048492acf2c6f555593cce903',
    'paving': 'e835db02442f47ee4c8e58d6cb6042402b6bd89f4f8f060eb68ba56f76ddf8ff',
    'grass': '9db29f458fa22c872dab6552b43de2b801ef1739635d21e7bda1e2bc0007088e',
    'water': '2017283aa9e9c007c785d4a15aa0fca5434dacd39e8ec08fe442264427fcdccd',
    'roof_tiles': '665cbb46f069e92bd0664214e0064c2d761f766c8edbf19b38139ae6cb53c15a',
    'roof_flat': '660b34b81e62d1ed7efb9fa1ad78aae3403c84bf02d3f54bd8ad8a555647b79f',
    'facade': '191113f7401ae250407ec080ee7d6a857bbb43fe3aadba92f8cc17de0800ab5a',
    'vent': '90b31cf44d8150afb6b358b4cfe2a8ce3cbb6740bcc4c604f255c53110f2be19',
    'gravel': '214bedd276f013869ff91365a58cfb95bc3fb49cf2f474be4553fdc2c12e450a',
    'dirt': 'a8010daf8432ecb7becda336df6637aef5822efb7d740ba4f8107d3a451abeb6',
    'stone': '7ae2f003b3403c41d3ad8848f64ef4c9182d0c090e9ad7803fef4b9333a97fd4',
    'concrete': '7f3d4e6ba8e676b9a36582fbe0c54724569c254e761c78652eb39da87b37b940',
    'wood': '91a123f702972f3323d5f2c54cf15c5942959723d6c7870fd7c2a99dc5b9842d',
    'rail_track': '81942802666c038b332ecaf06836543aecd2c8408e515eab09a5bbeaf37c424e',
}


# Ricette standard precedenti: i PNG personalizzati non vengono toccati.
PREVIOUS_TEXTURE_HASHES = {
    'ground': 'ca39352848d0574027af54c8b71ed9a2e5399a2bde3cdfa9dc409b3348c7dcda',
    'asphalt': 'ca39352848d0574027af54c8b71ed9a2e5399a2bde3cdfa9dc409b3348c7dcda',
    'paving': '78c6050bc99c16d7b87880d8a143062efd3b67658d107a42920cb1129a02f0e8',
    'grass': 'ea0b3291fec1b9fa97d4cb8906ab08884e8d779b2da882418b8a54f62a0eedaf',
    'water': '478c82fa45826dd6374675cf0cb38182bcbe50f41aab5613de05e8be7f5868a6',
    'roof_tiles': 'c353724beba854b3f94962697539cd636def11db4388232d12a86adb205122b7',
    'roof_flat': '02d6376c3364610d2d0e29414e9e05dc3e6f2c2247955aa4f961b4d713683429',
    'facade': 'd09278e7e8fc02ecae5489cf5f4ea6253f74d25736fa630ebc9e67dfff785001',
    'gravel': '2740f8e32ceb9ae9c663b69600224b2317db20660870cb4ebf80dc44d7022d60',
    'dirt': 'c1186367dfdabce319b2c5fb78d381528fefd7f8bd1a1370cdad96dd2c653949',
    'stone': '78c6050bc99c16d7b87880d8a143062efd3b67658d107a42920cb1129a02f0e8',
    'concrete': '02d6376c3364610d2d0e29414e9e05dc3e6f2c2247955aa4f961b4d713683429',
    'wood': 'fb8c668efb2f1f264d43f0d87cd8c3a594b591713fdf38d7f3ced6afaa314c3f',
    'facade_house': '55c88d7316e7880af3b1a1d202d71a558ad0149524347e1a446ef8321f13303e',
    'facade_plain': '6abeb2b299b4cc1dd5968f215d74e2eb366353a3bad8bfe6a0cffb8559475150',
    'facade_industrial': '41deb67ff8c0746d25e0b1d6359d532cfea44b0362c8cd6b8d70bd094a682396',
}


HANDHELD_PREVIOUS_HASHES = {'ground': '76a567de0d713ea927d860bfae623a8f70707843e498f8a7130bc7c18bebd6b8', 'asphalt': 'c94b1fee6a8b47aa0429d950542dd226b2eb26cde8da227bb95d24d5a44b3d8e', 'paving': '6be0526a77bb62f69f56f872ac7c5d290f3dd20434e2c641edb7d51308bc4b66', 'grass': '673e2887ea369a18f0abd290b4a39a634519fa0b0d29010fdcb231a039a1d219', 'water': '12c34fde32938c7b2f1a2578ae7ebfe6c5856688cd48d72ad8dd00d5a9781050', 'roof_tiles': 'db9d06ccd2661afc833a854e690e9c1fdba620c74dac6752b982103c3a13801a', 'roof_flat': '6adc1201343159759ce4f946a10316a8e754f68574c3c04bb4b2e16f161c0b34', 'facade': '7e53f6d68acb2890f56df32f8b2a97673d04e0707584ab227f685f97bae204ca', 'vent': 'dcb2dd294d39c20293e1b99de0be008a6628ff941470db53181250dd9f9de77a', 'gravel': '0be92e9c6a5701d541744ab41a37fcbd66c327167ef817517e617d031ff13294', 'dirt': 'a021b7e4580dabb0d6c9b83e4594f852a3121d9c65b4c2d794ad5e5fe08fbcf2', 'stone': '1b68f328647ee2ea350bdfac8968c18bdd2a6ccfcae6965b1be78fb64c7681a8', 'concrete': '3fe0305b2ab19b815a7c489789d10ee7bd0ae05dd8e9fe2564e079a3dddbedb9', 'wood': '75e867aa658324aa9c728f37b5a65aac7a85e31ad075a27a6de892ee54d4502a', 'rail_track': 'a37d8cea879a6664efeb5344948b84ee7330487254e28e01f137a60548148a22', 'facade_house': '9fc6bc65daca0f781e5806621f455714a04c9aadab7f68ebce359d4984a5d7c8', 'facade_plain': 'db7427bb033d7cbb1e7d756cf59eda0636922698ea2a60e7f05c93924ffae8be', 'facade_industrial': '2772f15ee8b220e275c9368847a2a4e53c822e8162a2bca9c5e19ca189dfed78', 'steps': 'f983b5dfb90b4e802229942bb7d9e6c6c7ec9c229c52a2d45d4d8529f342a39a', 'foliage': '01d7fcda1d26cfd4e0b1442f3b080d106c3c924b2ff9aa92837e787b355706f2'}

WAVE_PREVIOUS_HASHES = {'water': 'ac7d9c91620db87e0deddf851f3ae05c894b84750dc0ed219b8d3887b8c2314a'}

def material_tone(name,u,v,value):
    """Piccole isole di tono e lumeggiature coordinate, mai rumore indipendente per pixel."""
    if value<.81 or name in ('steps','vent','rail_track','water'):return value
    seed=crc32(f'{name}/{u//16}/{v//16}'.encode())
    x,y=u%16,v%16
    if seed%3==0 and 4<=x<=12 and 8<=y<=12:value-=.08
    if seed%4==1 and 5<=x<=11 and y in (4,5):value+=.045
    if name=='wood' and y in (9,10) and 2<=x<=9:value-=.025
    return min(1,max(0,round(value*64)/64))


def generate_texture(name, size=64):
    """Motivi leggibili a pochi pixel: campiture e gruppi, mai rumore per texel."""
    if name not in TEXTURE_NAMES:raise ValueError(f"Texture sconosciuta: {name}")
    image=PNMImage(size,size,3)
    for y in range(size):
        for x in range(size):
            # La ricetta e definita in 64 texel e si scala anche per anteprime.
            u,v=(int(x*64/size)//4)*4,(int(y*64/size)//4)*4
            cell=crc32(f"{name}/{u//8}/{v//8}".encode())
            value=.96
            if name=="steps":
                # Una pedata per ripetizione: bordo scuro, labbro chiaro e piano uniforme.
                value=.42 if v<7 else 1. if v<14 else .94
                if u<4 or u>59:value*=.88
            elif name in ("ground","asphalt","roof_flat","concrete"):
                value=.97
                if name in ("roof_flat","concrete") and (u%32==0 or v%32==0):value=.88
            elif name in ("grass","gravel","dirt","foliage"):
                value=.96
                # Pochi accenti raggruppati; niente puntinatura su ogni pixel.
                if name in ("grass","foliage") and ((12<=u<=16 and 18<=v<=20) or (46<=u<=49 and 50<=v<=51)):value=.87
                if name=="gravel" and cell%4==0 and u%8 in (3,4) and v%8 in (3,4):value=.87
                if name=="dirt" and u in (14,15,48,49):value=.88
            elif name in ("paving","stone","wood"):
                step=32 if name!="wood" else 16
                value=.97
                if v%step==0 or (name!="wood" and (u+(v//step%2)*16)%step==0):value=.86
            elif name=="water":
                value=.96
                if v in (12,13,44) and 10<=(u+(v//32)*16)%64<=24:value=1.
                elif v==28 and 36<=u<=56:value=.91
            elif name=="roof_tiles":
                value=.97 if v%16<8 else .92
                if v%16==0:value=.80
                elif (u+(v//16%2)*8)%16==0:value=.87
            elif name in ("facade","facade_house"):
                value=.98
                if name=="facade":
                    # Una finestra per modulo/piano: densita in metri decisa dal client.
                    if 20<=u<=43 and 18<=v<=43:
                        rgb=(.34,.48,.55) if u not in (30,31) else (.70,.78,.78)
                        image.setXel(x,y,*rgb);continue
                    if 17<=u<=46 and v in (44,45):value=.78
                else:
                    # Modulo alto quanto la casa: due finestre e una porta discreta.
                    if (12<=u<=25 or 39<=u<=52) and 12<=v<=27:
                        image.setXel(x,y,.40,.56,.64);continue
                    if 26<=u<=37 and 43<=v<=63:value=.48
                if v>=61:value=.87
            elif name in ("facade_plain","facade_industrial"):
                value=.97
                if name=="facade_industrial" and u in (0,1):value=.86
                if 20<=u<=44 and 42<=v<=63:value=.70
            elif name=="vent":
                value=.92
                if 12<=u<=51 and 12<=v<=51:value=.53 if v%12<3 else .76
            elif name=="rail_track":
                value=.72 if (u//8+v//8)%2 else .77
                rgb=(value,value*.98,value*.94)
                if 6<=u<=57 and v<16:rgb=(.47,.34,.23) if v>2 else (.38,.29,.21)
                image.setXel(x,y,*rgb);continue
            value=material_tone(name,u,v,value)
            image.setXel(x,y,value,value,value)
    return image


def png_bytes(image,name):
    """Codifica tramite stream anche su Windows, senza interpretare i separatori del percorso."""
    stream=StringStream()
    if not image.write(stream,name+'.png'):raise RuntimeError(f"Impossibile generare {name}")
    return stream.getData()


class TextureLibrary:
    def __init__(self, directory=ASSET_DIR):
        """Sceglie la cartella dei PNG sostituibili e inizializza la cache delle texture."""
        self.directory = Path(directory)
        self.textures = {}

    def get(self, name):
        """Carica i PNG personalizzati; genera/aggiorna solo gli standard e li conserva in RAM."""
        if name in self.textures:
            return self.textures[name]
        path = self.directory / f"{name}.png"
        raw=path.read_bytes() if path.exists() else None
        legacy=raw is not None and sha256(raw).hexdigest() in (LEGACY_TEXTURE_HASHES.get(name),PREVIOUS_TEXTURE_HASHES.get(name),HANDHELD_PREVIOUS_HASHES.get(name),WAVE_PREVIOUS_HASHES.get(name))
        if raw is not None and not legacy:
            image = PNMImage()
            if not image.read(StringStream(raw), path.name):
                raise ValueError(f"Texture PNG non valida: {path}")
        else:
            image = generate_texture(name)
            self.directory.mkdir(parents=True, exist_ok=True)
            path.write_bytes(png_bytes(image,name))
        texture = Texture(name)
        texture.load(image)
        # I dettagli piu piccoli di un pixel devono essere prefiltrati:
        # nearest in minificazione produce moire e scintillio sui tetti.
        texture.generateRamMipmapImages()
        texture.setMinfilter(Texture.FTNearestMipmapLinear)
        texture.setMagfilter(Texture.FTNearest)
        texture.setAnisotropicDegree(1)
        texture.setWrapU(Texture.WMRepeat)
        texture.setWrapV(Texture.WMRepeat)
        self.textures[name] = texture
        return texture


def texture_mesh(visual, texture, tile_m=8.0, *, facade=False, anchor=None, storey_m=None):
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
                uv.addData2(u, point.z / (storey_m or tile_m))
            else:
                ax, ay = anchor or (0, 0)
                uv.addData2((point.x - ax) / tile_m, (point.y - ay) / tile_m)
        geometry.setVertexData(data)
    visual.setTexture(texture, 1)
