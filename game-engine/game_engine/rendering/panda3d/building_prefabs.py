"""Prefab Panda3D condivisi; il mondo usa soltanto trasformazioni e istanze."""
from collections import OrderedDict
from panda3d.core import NodePath,Mat4,LineSegs
from game_engine.core.building_models import building_model
from game_engine.core.standard_buildings import prototype_key
from .landmarks import mesh_node
from .textures import texture_mesh

class BuildingPrefabs:
    """Cache piccola di ricette grafiche, separata da parser, scena e collisioni."""
    def __init__(self,textures,capacity=96):
        """Conserva al massimo 96 prefab; le istanze pubblicate sopravvivono all'espulsione."""
        self.textures=textures;self.capacity=capacity;self.models=OrderedDict();self.built=0;self.instances=0

    def get(self,key):
        """Genera ogni combinazione solo alla prima occorrenza, con materiali gia applicati."""
        if key in self.models:self.models.move_to_end(key);return self.models[key]
        root=NodePath('standard-'+key[0]);root.setTwoSided(True);root.setLightOff()
        for part in building_model(*key):
            visual=root.attachNewNode(mesh_node(part))
            if part.name in ('prefab-roof','prefab-masonry'):
                texture_mesh(visual,self.textures.get('roof_tiles' if part.name=='prefab-roof' and key[0] in ('house','small','church') else 'concrete'),.45)
        edge=LineSegs('prefab-black-edges');edge.setColor(0,0,0,1);edge.setThickness(1)
        top=.65 if key[0]=='church' else .84 if key[0] in ('house','small') and key[1]!='arid' else 1
        for z in (0,top):
            edge.moveTo(0,0,z)
            for x,y in ((1,0),(1,1),(0,1),(0,0)):edge.drawTo(x,y,z)
        for x,y in ((0,0),(1,0),(1,1),(0,1)):
            edge.moveTo(x,y,0);edge.drawTo(x,y,top)
        if key[0] in ('house','small','church') and key[1]!='arid':
            peak=.83 if key[0]=='church' else 1
            edge.moveTo(0,.5,peak);edge.drawTo(1,.5,peak)
        root.attachNewNode(edge.create());self.models[key]=root;self.built+=1
        while len(self.models)>self.capacity:self.models.popitem(last=False)
        return root

    def place(self,parent,building,base):
        """Adatta il prefab all'ingombro rettangolare usato anche dalle collisioni."""
        key=prototype_key(building)
        if key is None:return None
        p,a,_,b=building.outer;ax,ay=a[0]-p[0],a[1]-p[1];bx,by=b[0]-p[0],b[1]-p[1]
        pose=parent.attachNewNode('prefab-instance')
        pose.setMat(Mat4(ax,ay,0,0,bx,by,0,0,0,0,building.height,0,p[0],p[1],base,1))
        # copyTo copia i nodi, condividendo inizialmente i buffer delle mesh.
        # flattenStrong puo cosi trasformare la copia senza corrompere il prefab
        # in cache (instanceTo lascerebbe il medesimo grafo modificabile).
        self.get(key).copyTo(pose);self.instances+=1
        return pose


def prefabs_for(textures):
    """Riusa lo stesso catalogo per anteprime, chunk completi e cambi di scena."""
    if not hasattr(textures,'building_prefabs'):textures.building_prefabs=BuildingPrefabs(textures)
    return textures.building_prefabs
