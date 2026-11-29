"""Cache BAM del solo adattatore Panda3D: nessun formato del motore entra nel core."""
from hashlib import sha256
from pathlib import Path
from panda3d.core import NodePath,PandaSystem,loadPrcFileData
from data_store.graphics_files import GraphicsFiles
from data_store.paths import DATA_ROOT
from .scene import SceneVisuals
from .textures import TEXTURE_NAMES

loadPrcFileData('', 'bam-texture-mode rawdata')

class SavedMaterials:
    """Ripristina T e i gruppi LOD senza ricalcolare un singolo materiale."""
    def __init__(self,view):
        """Ritrova i nodi persistiti; texture e mesh sono gia incluse nel BAM."""
        self.view=view;self.enabled=True;self.root=view.root.find('**/urban-details')
        self.street_root=view.root.find('**/street-details');self.roof_root=view.root.find('**/roof-details')
    def toggle(self):
        """Alterna soltanto visibilita e stato texture della copia attiva."""
        self.enabled=not self.enabled
        if self.enabled:self.view.root.clearTexture();self.root.show()
        else:self.view.root.setTextureOff(100);self.root.hide()

class SavedVisuals:
    """Risorsa pronta con la stessa facciata dei chunk generati."""
    def __init__(self,root,scene):
        """La scena fisica resta quella corrente: il BAM contiene solo la grafica."""
        self.root=root;self.scene=scene;self.urban=SavedMaterials(self);self.from_disk=True
    set_detail_level=SceneVisuals.set_detail_level
    def close(self):
        """Rimuove la risorsa quando non e piu referenziata dalla cache RAM."""
        self.root.removeNode()
        if self.urban is not None:self.urban.view=None;self.urban=None

class GraphicsArchive:
    """Salva e riapre chunk completi: edifici, terreno, pavimenti, strade e dettagli."""
    def __init__(self,textures,root=None):
        """Firma asset e ricette una volta; cambi reali invalidano solo i derivati."""
        digest=sha256(PandaSystem.getVersionString().encode())
        package=Path(__file__).resolve().parents[2]
        for path in sorted(package.rglob('*.py')):digest.update(path.read_bytes())
        model=package.parent/'assets'/'models'/'shared_models.json.gz'
        if model.is_file():digest.update(model.read_bytes())
        for name in TEXTURE_NAMES:
            textures.get(name)  # Genera/migra gli standard una sola volta, preservando i PNG custom.
            digest.update((textures.directory/(name+'.png')).read_bytes())
        self.signature=digest.hexdigest();self.files=GraphicsFiles(root or DATA_ROOT/'cache'/'graphics')
        self.hits=0;self.writes=0
    def key(self,plan):
        """Combina versione del frontend e firma delle geometrie/quote del chunk."""
        return sha256((self.signature+plan.key).encode()).hexdigest()
    def load(self,plan):
        """Decodifica un grafo gia finalizzato; un file mancante/corrotto e un cache miss."""
        data=self.files.get(self.key(plan))
        if data is None:return None
        try:
            root=NodePath.decodeFromBamStream(data)
            if root is None or root.isEmpty():return None
            view=SavedVisuals(root,plan.scene)
            if view.urban.root.isEmpty():root.removeNode();return None
            self.hits+=1;return view
        except Exception:return None
    def save(self,plan,view):
        """Serializza prima di applicare LOD o preferenze dell'utente."""
        self.files.put(self.key(plan),view.root.encodeToBamStream());self.writes+=1
