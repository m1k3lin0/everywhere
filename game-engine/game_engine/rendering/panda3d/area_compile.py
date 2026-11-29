"""Compilazione offline: modelli condivisi, mesh neutrali e adattamento Panda3D."""
from pathlib import Path
import json,zlib,shutil
import numpy as np
from panda3d.core import NodePath,GeomVertexReader,InternalName,ColorAttrib,ColorScaleAttrib,TextureAttrib,TransparencyAttrib,GeomTriangles,GeomLines
from .scene import SceneVisuals
from .textures import TextureLibrary,TEXTURE_NAMES
from .building_prefabs import BuildingPrefabs
from . import archive  # BAM incorpora i piccoli materiali, senza percorsi assoluti.
from game_engine.core.model_assets import MODEL_PACK
from game_engine.core.standard_buildings import prototype_key
from game_engine.core.visual_chunks import terrain_window


def atomic_bytes(path,data):
    """Pubblica soltanto file completamente scritti, rendendo sicura la ripresa."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_bytes(data);temporary.replace(path)

class AreaCompiler:
    """Adattatore CPU: non apre finestre e non necessita di un contesto GPU."""
    def __init__(self,root,asset_prefix="assets"):
        self.root=Path(root);self.asset_prefix=asset_prefix;self.textures=TextureLibrary();self.prefabs=BuildingPrefabs(self.textures,capacity=128);self.textures.building_prefabs=self.prefabs
        import gzip
        self.keys=sorted(json.loads(gzip.decompress(MODEL_PACK.read_bytes()))['buildings'])+['vegetation/'+k for k in ('broadleaf','conifer','olive','stone_pine','shrub')]+['furniture/bench','furniture/street_lamp']
        self.model_ids={tuple([k.split('/')[0],k.split('/')[1],int(k.split('/')[2]),int(k.split('/')[3])]):i for i,k in enumerate(self.keys) if len(k.split('/'))==4}
        self.extra_ids={k:i for i,k in enumerate(self.keys) if len(k.split('/'))!=4}
        self.library=None
    def assets_ready(self):
        """La ripresa richiede tutti i file condivisi, non soltanto il modello binario."""
        folder=self.root/self.asset_prefix
        required=('panda-models.bamz','model-keys.json','shared_models.json.gz',*(name+'.png' for name in TEXTURE_NAMES))
        return all((folder/name).is_file() and (folder/name).stat().st_size>0 for name in required)

    def assets(self,progress):
        """Prepara una sola libreria di modelli e copia i PNG sostituibili nel pacchetto."""
        target=self.root/self.asset_prefix;target.mkdir(parents=True,exist_ok=True)
        for name in TEXTURE_NAMES:
            self.textures.get(name);shutil.copyfile(self.textures.directory/(name+'.png'),target/(name+'.png'))
        import gzip
        from dataclasses import asdict
        from game_engine.core.street_objects import furniture_model
        from game_engine.core.vegetation_models import tree_model
        from .landmarks import mesh_node
        from .textures import texture_mesh
        portable=json.loads(gzip.decompress(MODEL_PACK.read_bytes()))
        portable['furniture']={k:[asdict(p) for p in furniture_model(k)] for k in ('bench','street_lamp')}
        atomic_bytes(target/'shared_models.json.gz',gzip.compress(json.dumps(portable,separators=(',',':')).encode(),mtime=0))
        library=NodePath('prepared-model-library');library.setLightOff();library.setTwoSided(True)
        with progress.heartbeat('Libreria di modelli condivisi',len(self.keys)):
            for index,key in enumerate(self.keys):
                host=library.attachNewNode('model-'+str(index))
                if key in self.extra_ids:
                    group,kind=key.split('/')
                    parts=tree_model(kind) if group=='vegetation' else furniture_model(kind)
                    for part in parts:
                        visual=host.attachNewNode(mesh_node(part))
                        if part.name=='foliage':texture_mesh(visual,self.textures.get('foliage'),2.5)
                else:
                    kind,region,variant,levels=key.split('/')
                    self.prefabs.get((kind,region,int(variant),int(levels))).copyTo(host)
                progress.update(index+1)
        atomic_bytes(target/'panda-models.bamz',zlib.compress(library.encodeToBamStream(),1))
        atomic_bytes(target/'model-keys.json',json.dumps(self.keys).encode())
        self.library=library
    def compile(self,plan,relative,progress):
        """Prepara la geometria specifica e separa le case comuni in semplici istanze."""
        view=SceneVisuals(NodePath('area-compile'),plan.scene,self.textures,context=plan.context,
                          lighting_terrain=plan.lighting_terrain,profile_scene=plan.profile_scene,preserve_instances=True)
        clone=None
        try:
            for _ in view.build_iter():progress.report()
            rows=[];ids=[]
            for building in plan.scene.buildings:
                key=prototype_key(building)
                if key is None:continue
                p,a,_,b=building.outer
                rows.append((p[0],p[1],view.building_bases[building.id],a[0]-p[0],a[1]-p[1],b[0]-p[0],b[1]-p[1],building.height,view.relief.building_shade(building) if view.relief is not None else 1.))
                ids.append(self.model_ids[key])
            for node in view.root.findAllMatches('**/=prepared-model'):
                key=node.getTag('prepared-model')
                if key not in self.extra_ids:continue
                m=node.getMat(view.root);shade=1.
                rows.append((m.getCell(3,0),m.getCell(3,1),m.getCell(3,2),m.getCell(0,0),m.getCell(0,1),m.getCell(1,0),m.getCell(1,1),m.getCell(2,2),shade))
                ids.append(self.extra_ids[key])
            clone=view.root.copyTo(NodePath('portable-static'));clone.show()
            for node in clone.findAllMatches('**/=prepared-model'):node.removeNode()
            geometry,draws=export_geometry(clone,progress)
            geometry['instances']=np.asarray(rows,dtype=np.float32).reshape(-1,9)
            geometry['instance_models']=np.asarray(ids,dtype=np.uint16)
            terrain=terrain_window(plan.scene.terrain,plan.scene.bounds,40)
            if terrain is not None:
                geometry.update(terrain_xs=terrain.xs,terrain_ys=terrain.ys,terrain_heights=terrain.heights)
            geometry['draws_json']=np.array(json.dumps(draws,separators=(',',':')))
            geometry['clip_bounds']=np.asarray(plan.scene.bounds,dtype=np.float64)
            mesh=self.root/(relative+'.npz');mesh.parent.mkdir(parents=True,exist_ok=True)
            temporary=mesh.with_suffix('.npz.tmp')
            with temporary.open('wb') as output:np.savez_compressed(output,**geometry)
            temporary.replace(mesh)
            panda=self.root/(relative+'.bamz');atomic_bytes(panda,zlib.compress(clone.encodeToBamStream(),1))
            return {'mesh':mesh.relative_to(self.root).as_posix(),'panda':panda.relative_to(self.root).as_posix(),
                    'mesh_bytes':mesh.stat().st_size,'panda_bytes':panda.stat().st_size}
        finally:
            if clone is not None:clone.removeNode()
            view.close()
    def close(self):
        """Libera i modelli CPU dopo la preparazione, senza toccare il pacchetto."""
        if self.library is not None:self.library.removeNode()


def export_geometry(root,progress):
    """Esporta posizioni/colori/UV/indici: nessun oggetto Panda3D nel formato neutrale."""
    positions=[];colors=[];uvs=[];indices=[];draws=[];vertex_offset=0;index_offset=0
    for path in root.findAllMatches('**/+GeomNode'):
        node=path.node();matrix=path.getMat(root);state=path.getNetState()
        color_attrib=state.getAttrib(ColorAttrib);scale_attrib=state.getAttrib(ColorScaleAttrib)
        flat=tuple(color_attrib.getColor()) if color_attrib is not None and color_attrib.getColorType()==ColorAttrib.TFlat else None
        scale=tuple(scale_attrib.getScale()) if scale_attrib is not None else (1,1,1,1)
        tex=state.getAttrib(TextureAttrib);texture=tex.getOnTexture(tex.getOnStage(0)).getName() if tex is not None and tex.getNumOnStages() else ''
        alpha=state.getAttrib(TransparencyAttrib);blend=alpha is not None and alpha.getMode()!=TransparencyAttrib.MNone
        for gi in range(node.getNumGeoms()):
            geom=node.getGeom(gi);data=geom.getVertexData();count=data.getNumRows()
            vr=GeomVertexReader(data,'vertex');has_color=data.getFormat().hasColumn(InternalName.getColor());has_uv=data.getFormat().hasColumn(InternalName.getTexcoord())
            cr=GeomVertexReader(data,'color') if has_color else None;tr=GeomVertexReader(data,'texcoord') if has_uv else None
            for _ in range(count):
                positions.append(tuple(matrix.xformPoint(vr.getData3())))
                color=flat or (tuple(cr.getData4()) if cr else (1,1,1,1))
                colors.append(tuple(max(0,min(255,round(color[c]*scale[c]*255))) for c in range(4)))
                uvs.append(tuple(tr.getData2()) if tr else (0,0))
            for pi in range(geom.getNumPrimitives()):
                primitive=geom.getPrimitive(pi).decompose()
                if not isinstance(primitive,(GeomTriangles,GeomLines)):continue
                values=[primitive.getVertex(i)+vertex_offset for i in range(primitive.getNumVertices())]
                draws.append({'name':path.getName(),'start':index_offset,'count':len(values),
                              'kind':'triangles' if isinstance(primitive,GeomTriangles) else 'lines','texture':texture,'alpha_blend':blend})
                indices.extend(values);index_offset+=len(values)
            vertex_offset+=count
        progress.report()
    return {'positions':np.asarray(positions,dtype=np.float32).reshape(-1,3),'colors':np.asarray(colors,dtype=np.uint8).reshape(-1,4),
            'uvs':np.asarray(uvs,dtype=np.float32).reshape(-1,2),'indices':np.asarray(indices,dtype=np.uint32)},draws
