"""Tile geografiche leggere: worker CPU, budget GPU di una tile/frame, LRU limitata."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from math import cos,radians,sqrt
from panda3d.core import OmniBoundingVolume,Vec3
from world_builder.overview import OverviewSource,DEFAULT_OVERVIEW,visible_tiles,world_point,WORLD_METERS
from .roads import create_mesh
from .geography_mesh import textured_mesh,rgba_texture,globe_shader
from game_engine.core.globe import globe_basis

class OverviewVisuals:
    """Vista geografica separata: non apre PBF, raster HGT o la cache urbana."""
    def __init__(self,render,capacity=128,source_factory=OverviewSource):
        """Crea solo il contenitore; lettura e triangolazione iniziano sul worker al primo volo."""
        self.root=render.attachNewNode('geographic-overview');self.root.hide()
        # Le tile visibili sono gia selezionate geograficamente. A milioni di
        # metri il frustum sferico float32 puo scartare perfino il centro: evita
        # quel secondo culling sulle poche decine di tile selezionate.
        self.root.node().setBounds(OmniBoundingVolume());self.root.node().setFinal(True)
        self.root.setLightOff();self.root.setTwoSided(True)
        # A scala continentale pochi metri sono meno della precisione Z: la
        # mappa piatta usa ordine esplicito, indipendente dal depth buffer.
        self.root.setDepthTest(False);self.root.setDepthWrite(False)
        self.capacity=capacity;self.cache=OrderedDict();self.source_factory=source_factory
        self.source=None;self.future=None;self.pending=None;self.error='';self.closed=False
        self.worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix='geographic-map')
        ocean_faces=(((-1,-1,0),(1,-1,0),(1,1,0)),((-1,-1,0),(1,1,0),(-1,1,0)))
        self.ocean=self.root.attachNewNode(create_mesh('overview-ocean',ocean_faces))
        self.ocean.setColor(.10,.50,.96,1);self.ocean.setBin("fixed",0)
        self.wanted=();self.ready=0;self.shown=set()

    def prepare(self,key):
        """Tutte le operazioni GEOS e file restano fuori dal thread del frame."""
        if self.source is None:self.source=self.source_factory()
        mode,tile=key
        if mode=='globe':return self.source.globe_texture()
        data=self.source.tile(tile,mode)
        return (*data,self.source.relief_tile(tile)) if not mode and hasattr(self.source,'relief_tile') else data

    def build(self,key,data):
        """Converte i dati neutrali in pochi batch statici, mai un nodo per edificio."""
        root=self.root.attachNewNode('overview-'+str(key));root.hide()
        continents,tile=key
        if continents=='globe':
            faces=(((0,0,0),(1,0,0),(1,1,0)),((0,0,0),(1,1,0),(0,1,0)))
            planet=root.attachNewNode(textured_mesh('earth-disc',faces))
            planet.setTexture(rgba_texture('earth-geography',data),1);planet.setShader(globe_shader())
            planet.setBin('fixed',10)
            # Il disco e centrato prima di scalare; la mappa e una proiezione
            # ortografica della sfera, non un rettangolo deformato.
            planet.setPos(-1,-1,0);planet.setScale(2,2,1)
            return root
        groups,cities=data[:2]
        relief=rgba_texture('regional-relief',data[2]) if len(data)>2 else None
        for tone,faces in groups:
            node=root.attachNewNode(textured_mesh('land',faces));node.setBin('fixed',10)
            if relief is not None:node.setTexture(relief,1)
            else:node.setColor(.32,.78,.17,1)
        if cities:
            faces=[]
            z,tx,ty=tile;n=2**z
            from world_builder.overview import latitude
            unit=WORLD_METERS*max(.09,cos(radians(latitude(1-(ty+.5)/n))))/n
            for x,y,pop in cities:
                # Simboli areali dei centri reali, con ingombro stimato dalla
                # popolazione: nessun quartiere viene spacciato per geometria OSM.
                size=max(250,min(4500,sqrt(pop)*7.5))/unit
                for ox,oy,sx,sy in ((0,0,.8,.6),(-.5,.1,.5,.4),(.5,-.1,.5,.4),(0,.5,.4,.4),(0,-.5,.4,.4)):
                    l,b,r,t=x+(ox-sx)*size,y+(oy-sy)*size,x+(ox+sx)*size,y+(oy+sy)*size
                    faces.extend((((l,b,0),(r,b,0),(r,t,0)),((l,b,0),(r,t,0),(l,t,0))))
            node=root.attachNewNode(create_mesh('city-marks',faces));node.setBin('fixed',11);node.setColor(.92,.82,.58,1)
            # Stradine sottopixel omesse: restano le sagome dei centri abitati.
        return root

    def update(self,lat,lon,width,position,continents=False,aspect=16/9):
        """Riposiziona tile condivise, anticipa il bordo e ammette un solo caricamento pendente."""
        tiles=visible_tiles(lat,lon,width,aspect) if not continents else ()
        wanted=(('globe',None),) if continents else tuple((False,tile) for tile in tiles)
        self.wanted=wanted
        if self.future is not None and self.future.done():
            try:self.cache[self.pending]=self.build(self.pending,self.future.result());self.error=''
            except Exception as error:self.error=str(error)
            self.future=None;self.pending=None
        for key in self.shown-set(wanted):
            if key in self.cache:self.cache[key].hide()
        self.shown=set(wanted)
        cx,cy=world_point(lat,lon);px,py=position
        self.ocean.setPos(px,py,-10);self.ocean.setScale(width,width/aspect,1)
        self.ocean.setColor(*((.015,.025,.055,1) if continents else (.10,.50,.96,1)))
        for key in wanted:
            node=self.cache.get(key)
            if node is None:continue
            self.cache.move_to_end(key)
            if key[0]=='globe':
                # Un solo quad e tre vettori aggiornati: la rotazione della Terra
                # e calcolata dalla GPU, senza nuove mesh o raster durante il volo.
                node.setPos(px,py,0);node.setScale(2850000,2850000,1)
                planet=node.find('**/earth-disc')
                for name,basis in zip(('east','north','up'),globe_basis(lat,lon)):
                    planet.setShaderInput(name,Vec3(*basis))
                node.show();continue
            z,x,y=key[1];n=2**z
            unit=WORLD_METERS*max(.09,cos(radians(lat)))/n
            delta=(x-cx*n+n/2)%n-n/2
            node.setPos(px+delta*unit,py+(n-1-y-cy*n)*unit,0)
            node.setScale(unit,unit,1);node.show()
        while len(self.cache)>self.capacity:
            victim=next((key for key in self.cache if key not in wanted),None)
            if victim is None:break
            self.cache.pop(victim).removeNode()
        self.ready=sum(key in self.cache for key in wanted)
        if self.future is None and not self.error:
            missing=next((key for key in wanted if key not in self.cache),None)
            if missing is not None:self.pending=missing;self.future=self.worker.submit(self.prepare,missing)

    def close(self):
        """Ferma la coda e libera le sole risorse geografiche possedute dal componente."""
        if self.closed:return
        self.closed=True;self.worker.shutdown(wait=False,cancel_futures=True)
        self.root.removeNode();self.cache.clear()
