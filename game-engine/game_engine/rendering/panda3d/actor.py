"""Adattatore sprite: un solo quad e atlanti piccoli con filtro nearest."""
from pathlib import Path
from hashlib import sha256
from panda3d.core import OmniBoundingVolume,PNMImage,StringStream,Texture,CardMaker,TransparencyAttrib,TextureStage
from game_engine.core.sprite_art import SPECS,sprite_frame,animation_frame
from game_engine.core.mobility import MODE_BY_KEY

SPRITE_DIR=Path(__file__).resolve().parents[3]/'assets'/'sprites'

PREVIOUS_DEFAULT_HASHES = {'person': '5e3aa4f536b698520d7dc0fe9e0b57b4ad48fc4b5d5a0c9e45caf93e7bc8b4ee', 'helicopter': 'f8ca946a385254f48742d495a5385a597861b6a59eb6f47c4afd38225b664d83', 'plane': 'c59ad09a8562fcc70e1d2accdc7d845b9975e7ae7b98f047cd991de18e320a9f', 'boat': '5c65065458218de2698fd9a358f3217142485ab6689f1fe1629859c782b01e7c', 'rocket': 'de36d127294a4c0b1e5ce48d03d5ed84c5f9e13336f344d4a30b08b7ba92d37a'}


class SpriteLibrary:
    """Gli atlanti PNG sono sostituibili e caricati una volta per mezzo."""
    def __init__(self,directory=SPRITE_DIR):
        """Sceglie il percorso degli asset senza dipendere dal ciclo del renderer."""
        self.directory=Path(directory);self.cache={}

    def get(self,kind):
        """Genera gli assenti e aggiorna solo standard riconosciuti; preserva i PNG personalizzati."""
        if kind in self.cache:return self.cache[kind]
        spec=SPECS[kind];path=self.directory/(kind+'.png');image=PNMImage()
        previous=path.is_file() and sha256(path.read_bytes()).hexdigest()==PREVIOUS_DEFAULT_HASHES.get(kind)
        if path.exists() and not previous:
            if not image.read(StringStream(path.read_bytes()),path.name):raise ValueError('Sprite PNG non valido: '+str(path))
        else:
            image=PNMImage(spec.width*spec.frames,spec.height,4);image.fill(0,0,0);image.alphaFill(0)
            for frame in range(spec.frames):
                for y,row in enumerate(sprite_frame(kind,frame)):
                    for x,(r,g,b,a) in enumerate(row):
                        image.setXel(frame*spec.width+x,y,r/255,g/255,b/255);image.setAlpha(frame*spec.width+x,y,a/255)
            self.directory.mkdir(parents=True,exist_ok=True)
            stream=StringStream()
            if not image.write(stream,path.name):raise RuntimeError('Impossibile generare '+str(path))
            path.write_bytes(stream.getData())
        if (image.getXSize(),image.getYSize())!=(spec.width*spec.frames,spec.height):
            raise ValueError(f'Sprite {kind}: attesi {spec.width*spec.frames}x{spec.height} pixel')
        texture=Texture('actor-'+kind);texture.load(image)
        texture.setMinfilter(Texture.FTNearest);texture.setMagfilter(Texture.FTNearest)
        texture.setWrapU(Texture.WMClamp);texture.setWrapV(Texture.WMClamp)
        self.cache[kind]=texture
        return texture


class ActorSprite:
    """Un quad XY ruotabile; dimensione costante in pixel interni del mondo."""
    def __init__(self,root,library=None):
        """La radice rimane un NodePath standard per camera, streaming e test."""
        self.root=root;self.library=library or SpriteLibrary();self.kind=None;self.frame=None
        # Un solo indicatore: deve restare leggibile anche nella vista continentale.
        root.node().setBounds(OmniBoundingVolume());root.node().setFinal(True)
        card=CardMaker('actor-sprite');card.setFrame(-.5,.5,-.5,.5)
        self.card=root.attachNewNode(card.generate());self.card.setP(-90)
        self.card.setTransparency(TransparencyAttrib.MAlpha);self.card.setLightOff();self.card.setTwoSided(True)
        self.card.setDepthTest(False);self.card.setDepthWrite(False);self.card.setBin('fixed',50)

    def update(self,kind,elapsed,moving,heading,meters_per_pixel):
        """Aggiorna solo posa, indice del fotogramma e scala; non crea geometria o immagini."""
        spec=SPECS[kind];frame=animation_frame(kind,elapsed,moving)
        if kind=="person":frame+=int((heading+45)%360//90)*3
        if kind!=self.kind:
            self.card.setTexture(self.library.get(kind),1)
            self.card.setTexScale(TextureStage.getDefault(),1/spec.frames,1)
            self.card.setSx(spec.width/spec.height)
            self.kind=kind;self.frame=None
        if frame!=self.frame:
            self.card.setTexOffset(TextureStage.getDefault(),frame/spec.frames,0);self.frame=frame
        self.root.setH(0 if kind=="person" else -round(heading/45)*45)
        # La barca ha uno scafo di 6.5 m, coerente con il suo ingombro fisico.
        # Gli altri mezzi sono indicatori di debug di dimensione leggibile sullo schermo.
        self.root.setScale(MODE_BY_KEY[kind].sprite_world_height or spec.height*meters_per_pixel*(.75 if kind=='helicopter' else .85 if kind=='plane' else 1))
