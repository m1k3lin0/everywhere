"""Adattatore Panda3D per piani di chunk neutrali e cache di risorse condivise."""
from time import perf_counter,sleep
from threading import Lock
from panda3d.core import NodePath,Plane,PlaneNode,Vec3,Point3
from game_engine.core.road_levels import RoadLevels
from .scene import SceneVisuals


def geometry_bytes(root):
    """Stima i buffer dei vertici/indici, senza spacciare la stima per VRAM allocata."""
    total=0
    seen=set()
    for path in root.findAllMatches('**/+GeomNode'):
        node=path.node()
        for i in range(node.getNumGeoms()):
            geom=node.getGeom(i)
            data=geom.getVertexData()
            for j in range(data.getNumArrays()):
                array=data.getArray(j)
                key=int(array.this)
                if key not in seen:seen.add(key);total+=array.getDataSizeBytes()
            for j in range(geom.getNumPrimitives()):
                primitive=geom.getPrimitive(j)
                if primitive.isIndexed():
                    array=primitive.getVertices()
                    key=int(array.this)
                    if key not in seen:seen.add(key);total+=array.getDataSizeBytes()
    return total


class ChunkMaterials:
    """Mantiene il comando T uniforme fra chunk nuovi, riusati e istanze condivise."""
    def __init__(self):
        """Le risorse vengono registrate solo quando la costruzione e completa."""
        self.enabled=True
        self.views=[]

    def add(self,view):
        """Allinea i materiali prima che il chunk diventi visibile."""
        self.views.append(view)
        if view.urban.enabled!=self.enabled:view.urban.toggle()

    def toggle(self):
        """Cambia ogni risorsa una sola volta, anche quando compare in due snapshot."""
        self.enabled=not self.enabled
        for view in self.views:
            if view.urban.enabled!=self.enabled:view.urban.toggle()


class ChunkSceneVisuals:
    """Una scena e un insieme di istanze: scambiarla non distrugge i chunk condivisi."""
    def __init__(self,render,scene,textures,cache,*,materials_enabled=True,aerial=False,refinement_worker=None,progressive=True,archive=None):
        """La cache resta esterna al backend della singola scena e sopravvive agli scambi."""
        self.archive=archive
        self.disk_reused=0
        self.aerial=aerial
        self.progressive=progressive
        self.refinement_worker=refinement_worker
        self.upgrades=[];self.refinement=None;self.refinement_plan=None;self.proxy_future=None
        self.holders={};self.resources={}
        self.refined=0;self.detail_level=0
        self.discard_lock=Lock();self.discarded=set()
        self.root=render.attachNewNode('chunk-world')
        self.root.hide()
        self.scene,self.textures,self.cache=scene,textures,cache
        self.road_levels=RoadLevels(scene)
        self.urban=ChunkMaterials()
        self.urban.enabled=materials_enabled
        self.keys=[]
        self.building=None
        self.closed=False
        self.reused=self.created=0
        self.build_seconds=0.

    def attach(self,view,plan):
        """Ritaglia in GPU la porzione della tile senza duplicare superfici ai bordi."""
        holder=self.root.attachNewNode('tile-'+ '/'.join(map(str,plan.tile)))
        view.root.instanceTo(holder)
        l,b,r,t=plan.scene.bounds
        for i,(normal,point) in enumerate((((1,0,0),(l,0,0)),((-1,0,0),(r,0,0)),
                                         ((0,1,0),(0,b,0)),((0,-1,0),(0,t,0)))):
            node=PlaneNode('tile-clip-'+str(i))
            node.setPlane(Plane(Vec3(*normal),Point3(*point)))
            holder.setClipPlane(holder.attachNewNode(node))
        self.urban.add(view)
        self.holders[plan.tile]=holder
        self.resources[plan.tile]=(self.keys[-1],view)

    def build_iter(self):
        """Costruisce solo i mancanti, cedendo il frame anche sui percorsi di cache hit."""
        for plan in self.scene.visual_chunks:
            started=perf_counter()
            key=('helicopter',plan.key) if self.aerial else plan.key
            view=self.cache.acquire(key)
            if view is None and self.aerial:
                # Il chunk completo gia in RAM e immediatamente riutilizzabile
                # in volo. Non ricostruire una seconda mesh soltanto per salire.
                ready=self.cache.acquire(plan.key)
                if ready is not None:view=ready;key=plan.key
            proxy=False
            if view is None and not self.aerial and self.refinement_worker is not None and self.progressive:
                # Rendi giocabile prima la zona: dettagli completi separati dalla
                # pubblicazione della scena fisica e dalla copertura disponibile.
                key=('helicopter',plan.key);view=self.cache.acquire(key);proxy=True
                self.upgrades.append(plan)
            if view is None:
                from .aerial import AerialSceneVisuals
                builder=AerialSceneVisuals if self.aerial or proxy else SceneVisuals
                if self.refinement_worker is not None:
                    self.proxy_future=self.refinement_worker.submit(self.build_proxy if self.aerial or proxy else self.build_full,plan)
                    self.proxy_future.add_done_callback(self.discard_abandoned)
                    while not self.proxy_future.done():
                        # Il costruttore iniziale consuma il generatore prima
                        # dell'event loop: evita un busy-wait che affama il worker.
                        sleep(.001)
                        yield
                    view=self.proxy_future.result();self.proxy_future=None
                    self.build_seconds+=view.preparation_seconds;started=perf_counter()
                    view.root.show();self.cache.insert(key,view,geometry_bytes(view.root))
                else:
                    self.building=builder(NodePath('cached-resource'),plan.scene,self.textures,
                        context=plan.context,lighting_terrain=plan.lighting_terrain,profile_scene=plan.profile_scene)
                    self.build_seconds+=perf_counter()-started
                    iterator=self.building.build_iter()
                    while True:
                        started=perf_counter()
                        try:next(iterator)
                        except StopIteration:
                            self.build_seconds+=perf_counter()-started
                            break
                        self.build_seconds+=perf_counter()-started
                        yield
                    started=perf_counter();view=self.building;view.root.show()
                    self.cache.insert(key,view,geometry_bytes(view.root));self.building=None
                self.created+=1
            else:self.reused+=1
            self.keys.append(key)
            self.attach(view,plan)
            self.build_seconds+=perf_counter()-started
            yield
        print(f'[grafica] riusati: {self.reused} | nuovi: {self.created-self.disk_reused} | '
              f'disco: {self.disk_reused} | costruzione CPU: {self.build_seconds*1000:.0f} ms | '
              f'cache: {len(self.cache.entries)} risorse, {self.cache.bytes/1024**2:.1f} MiB stimati',flush=True)

    def set_detail_level(self,level):
        """Applica la stessa qualita ai chunk condivisi senza creare varianti della cache."""
        self.detail_level=level
        for view in self.urban.views:view.set_detail_level(level)

    def build_proxy(self,plan):
        """Anche le mesh essenziali sono costruite staccate, senza bloccare il frame."""
        from .aerial import AerialSceneVisuals
        started=perf_counter()
        view=AerialSceneVisuals(NodePath('detached-preview'),plan.scene,self.textures)
        try:
            for _ in view.build_iter():pass
            view.preparation_seconds=perf_counter()-started
            return view
        except BaseException:
            view.close();raise

    def build_full(self,plan):
        """Costruisce un albero staccato sul solo worker grafico; nessuna finestra o upload GPU."""
        started=perf_counter()
        if self.archive is not None:
            saved=self.archive.load(plan)
            if saved is not None:
                self.disk_reused+=1;saved.preparation_seconds=perf_counter()-started
                return saved
        view=SceneVisuals(NodePath('detached-detail'),plan.scene,self.textures,
                         context=plan.context,lighting_terrain=plan.lighting_terrain,profile_scene=plan.profile_scene)
        try:
            for _ in view.build_iter():pass
            view.root.show()
            if self.archive is not None:
                try:self.archive.save(plan,view)
                except OSError as error:print(f'[cache grafica disco] {error}; continuo in RAM',flush=True)
            view.preparation_seconds=perf_counter()-started
            return view
        except BaseException:
            view.close();raise

    def discard_abandoned(self,future):
        """Libera un risultato arrivato dopo la chiusura senza toccare la scena attiva."""
        if self.closed and not future.cancelled():
            # set_result rende visibile done prima dei callback: chiusura del
            # mondo e callback possono arrivare insieme. Una sola parte libera il nodo.
            with self.discard_lock:
                key=id(future)
                if key in self.discarded:return
                self.discarded.add(key)
            try:future.result().close()
            except Exception:pass

    def replace_proxy(self,plan,view):
        """Scambia solo la tile pronta sul thread principale, conservando collisioni e vicini."""
        old_key,old_view=self.resources[plan.tile]
        self.holders[plan.tile].removeNode();self.urban.views.remove(old_view)
        self.keys.remove(old_key);self.cache.release(old_key)
        self.keys.append(plan.key);self.attach(view,plan)
        view.set_detail_level(self.detail_level);self.refined+=1

    def refine(self):
        """Pubblica al massimo un dettaglio completo per frame; una sola costruzione pendente."""
        if self.closed or self.aerial or self.refinement_worker is None:return False
        changed=False
        if self.refinement is not None:
            if not self.refinement.done():return False
            future=self.refinement;plan=self.refinement_plan
            self.refinement=self.refinement_plan=None
            try:
                view=future.result();self.build_seconds+=view.preparation_seconds
                self.cache.insert(plan.key,view,geometry_bytes(view.root))
                self.replace_proxy(plan,view);changed=True
            except Exception as error:print(f'[dettagli chunk] {error}; resta la grafica essenziale',flush=True)
        if self.upgrades:
            plan=self.upgrades.pop(0);view=self.cache.acquire(plan.key)
            if view is not None:self.replace_proxy(plan,view);return True
            self.refinement_plan=plan;self.refinement=self.refinement_worker.submit(self.build_full,plan)
            self.refinement.add_done_callback(self.discard_abandoned)
        return changed

    @property
    def pending_details(self):
        """Numero di tile ancora semplificate, senza confonderle con dati o collisioni mancanti."""
        return len(self.upgrades)+(self.refinement is not None)

    def close(self):
        """Annulla l'incompleto e rilascia le istanze; gli altri snapshot restano validi."""
        if self.closed:return
        self.closed=True
        self.upgrades.clear()
        if self.proxy_future is not None:
            if self.proxy_future.done():self.discard_abandoned(self.proxy_future)
            else:self.proxy_future.cancel()
            self.proxy_future=None
        if self.refinement is not None:
            if self.refinement.done():self.discard_abandoned(self.refinement)
            else:self.refinement.cancel()
            self.refinement=None
        if self.building is not None:self.building.close();self.building=None
        self.root.removeNode()
        self.urban.views.clear()
        for key in self.keys:self.cache.release(key)
        self.keys.clear()
