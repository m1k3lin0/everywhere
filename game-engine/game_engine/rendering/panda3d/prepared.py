"""Frontend Panda3D di pacchetti pronti; legge mesh e posa modelli gia compilati."""
from time import perf_counter
import json,zlib,numpy as np
from panda3d.core import NodePath,Mat4,PandaSystem
from data_store.area_package import inside
from .chunks import ChunkSceneVisuals
from .archive import SavedVisuals

class PreparedModels:
    """Libreria condivisa preparata offline: non chiama generatori di mesh o texture."""
    def __init__(self,provider):
        self.provider=provider
        if provider.metadata['panda_version']!=PandaSystem.getVersionString():raise ValueError("Versione Panda3D diversa: riprepara l'adattamento grafico del pacchetto")
        self.root=NodePath.decodeFromBamStream(zlib.decompress(inside(provider.root,provider.metadata['assets']+'/panda-models.bamz').read_bytes()))
        if self.root is None or self.root.isEmpty():raise ValueError('Libreria grafica del pacchetto non valida')
        names=json.loads(inside(provider.root,provider.metadata['assets']+'/model-keys.json').read_text(encoding='utf-8'))
        self.models={i:self.root.find('**/model-'+str(i)) for i in range(len(names))}
        self.kinds={i:'vegetation' if k.startswith('vegetation/') else 'street-furniture' if k.startswith('furniture/') else 'buildings' for i,k in enumerate(names)}
    def close(self):
        """Rilascia la libreria solo dopo la chiusura dei chunk che la istanziano."""
        self.root.removeNode();self.models.clear()

class PreparedChunkVisuals(ChunkSceneVisuals):
    """Riusa la cache RAM esistente; la risorsa mancante e letta, mai generata."""
    def __init__(self,*args,provider,models,**kwargs):
        self.provider=provider;self.models=models
        super().__init__(*args,progressive=False,**kwargs)
    def build_full(self,plan):
        """Decodifica la geometria statica e applica trasformazioni a modelli condivisi."""
        start=perf_counter();provider=self.provider
        try:root=NodePath.decodeFromBamStream(zlib.decompress(inside(provider.root,plan.entry['panda']).read_bytes()))
        except (OSError,zlib.error) as error:raise ValueError(f'Grafica preparata danneggiata {plan.tile}: ripeti prepare_area.py con --force') from error
        if root is None or root.isEmpty():raise ValueError(f'Grafica preparata non valida {plan.tile}: ripeti prepare_area.py con --force')
        try:
            with np.load(inside(provider.root,plan.entry['mesh']),allow_pickle=False) as data:
                poses=data['instances'] if 'instances' in data else data['building_instances'];ids=data['instance_models'] if 'instance_models' in data else data['building_models']
            for row,model_id in zip(poses,ids):
                x,y,z,ax,ay,bx,by,height,shade=map(float,row)
                kind=self.models.kinds[int(model_id)]
                group=root.find('**/'+kind)
                if group.isEmpty():group=root.attachNewNode(kind)
                pose=group.attachNewNode('prepared-instance');pose.setColorScale(shade,shade,shade,1)
                if kind!='buildings':pose.setClipPlaneOff()
                pose.setMat(Mat4(ax,ay,0,0,bx,by,0,0,0,0,height,0,x,y,z,1))
                self.models.models[int(model_id)].instanceTo(pose)
            root.show();view=SavedVisuals(root,plan.local_scene);view.preparation_seconds=perf_counter()-start
            self.disk_reused+=1;return view
        except Exception as error:
            root.removeNode();raise ValueError(f'Dati grafici danneggiati {plan.tile}: ripeti prepare_area.py con --force') from error
        except BaseException:root.removeNode();raise
