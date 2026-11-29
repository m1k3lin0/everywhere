"""Preparazione riprendibile di aree: sorgenti originali -> pacchetto pronto al gioco."""
from pathlib import Path
from dataclasses import replace
from hashlib import sha256
from math import floor,ceil
import json,shutil,sqlite3
import numpy as np
from shapely.geometry import box,Point,mapping,Polygon,LineString
from shapely.affinity import affine_transform
from shapely import box as boxes,intersects,prepare as prepare_geometry
from data_store.paths import PROJECT_ROOT,DATA_ROOT,DATASETS,DOWNLOADS,ELEVATION_DATA
from data_store.area_package import PackageIndex,FORMAT,VERSION,inside
from .geo import tile_at,tile_bounds,neighbors,GeoFrame
from .progress import Progress
from .provider import DatasetProvider
from .settings import StreamSettings
from .scene import compose_snapshot
from .models import Surface
from .prepared import scene_document
from .landmarks.catalog import default_catalog
from .terrain.hgt import HgtSource,tile_name
from .terrain.surface import TerrainPatch


def source_dataset(region,path,allow_download,progress):
    """Riusa un descrittore esistente; scarica sorgenti e checksum solo se mancanti."""
    from .cli.prepare import REGIONS
    from .osm.download import download
    from .sources.local_pbf import register_pbf
    path=Path(path or DATASETS/(region+'.world.json')).resolve()
    previous=None
    if path.is_file():
        if path.suffix!='.json':return path
        previous=json.loads(path.read_text(encoding='utf-8'))
        if previous.get('format')!='local-pbf':return path
        original=(path.parent/previous['source']).resolve()
        if original.is_file():
            stat=original.stat()
            if (stat.st_size,stat.st_mtime_ns)==(previous['source_bytes'],previous['source_mtime_ns']):return path
            coverage=DOWNLOADS/(region+'-registered-coverage.geojson');coverage.parent.mkdir(parents=True,exist_ok=True)
            coverage.write_text(json.dumps(previous['coverage']),encoding='utf-8')
            register_pbf(original,coverage,path,name=previous['name']);return path
        if previous.get('name')!=REGIONS.get(region,('',))[0]:raise ValueError('PBF personalizzato assente: ripristina il file o indica la corretta --region')
    if not allow_download:raise ValueError(f'Dataset assente: {path}; togli --no-download oppure usa --dataset')
    if region not in REGIONS:raise ValueError('Regione sconosciuta')
    import requests,re
    name,remote=REGIONS[region];base='https://download.geofabrik.de/'+remote
    source=DOWNLOADS/(region+'.osm.pbf')
    with progress.heartbeat('Sorgente OSM: download/ripresa'):
        if not source.is_file():
            response=requests.get(base+'-latest.osm.pbf.md5',timeout=(15,60));response.raise_for_status();checksum=response.text.split()[0]
            if not re.fullmatch('[0-9a-fA-F]{32}',checksum):raise ValueError('Checksum sorgente non valido')
            download(base+'-latest.osm.pbf',source,checksum=checksum.lower(),progress=progress.update)
        coverage=download(base+'.geojson',DOWNLOADS/(region+'.geojson'))
    register_pbf(source,coverage,path,name=name)
    return path


def area_geometry(dataset,args):
    """Seleziona cerchio metrico, bounding box o copertura intera del dataset."""
    coverage=getattr(dataset,'coverage',None)
    if coverage is None:
        from .osm.importer import load_coverage
        doc=dataset.metadata.get('coverage')
        from shapely.geometry import shape
        coverage=shape(doc) if isinstance(doc,dict) else None
    if coverage is None:raise ValueError('Il dataset deve fornire una copertura geografica')
    lat=args.lat if args.lat is not None else 41.70643;lon=args.lon if args.lon is not None else 15.72770
    if args.all:geometry=coverage
    elif args.bbox:
        south,west,north,east=args.bbox
        tile_at(south,west);tile_at(north,east)
        if south>=north or west>=east:raise ValueError('BBox: usa sud ovest nord est, senza antimeridiano')
        geometry=box(west,south,east,north).intersection(coverage)
    else:
        if not np.isfinite(args.radius_km) or not 0<args.radius_km<=1000:raise ValueError('Raggio ammesso: 0..1000 km')
        frame=GeoFrame.for_tile(tile_at(lat,lon));geometry=affine_transform(Point(0,0).buffer(args.radius_km*1000,quad_segs=24),[1/frame.kx,0,0,1/frame.ky,lon,lat]).intersection(coverage)
    if geometry.is_empty or geometry.area<=0:raise ValueError('Area fuori dal dataset scelto')
    if not geometry.covers(Point(lon,lat)):
        if args.lat is not None or args.lon is not None:raise ValueError("La partenza specificata e fuori dall'area richiesta")
        p=geometry.representative_point();lat,lon=p.y,p.x
    return geometry,(lat,lon)


def area_tiles(geometry):
    """Visita una riga vettoriale alla volta: memoria limitata anche per un paese."""
    west,south,east,north=geometry.bounds
    z,_,y0=tile_at(north,west);_,_,y1=tile_at(south,east)
    x0=max(0,min(65535,floor((west+180)/360*65536)))
    x1=max(0,min(65535,floor((np.nextafter(east,-np.inf)+180)/360*65536)))
    if east-west>=180:raise ValueError("Prepara separatamente aree che attraversano l'antimeridiano")
    prepare_geometry(geometry)
    xs=np.arange(x0,x1+1)
    left=xs/65536*360-180;right=(xs+1)/65536*360-180
    for y in range(y0,y1+1):
        bottom,_,top,_=tile_bounds((16,x0,y))
        shapes=boxes(left,bottom,right,top)
        for x in xs[intersects(geometry,shapes)]:yield (16,int(x),y)


def global_terrain(scene,source,margin=1000):
    """Campiona una griglia geografica fissa: le tile adiacenti condividono celle e bordi."""
    frame=GeoFrame.for_tile(scene.reference_tile);l,b,r,t=scene.bounds
    west=frame.lon+(l-margin)/frame.kx;east=frame.lon+(r+margin)/frame.kx
    south=frame.lat+(b-margin)/frame.ky;north=frame.lat+(t+margin)/frame.ky
    lon=np.arange(floor(west*3600),ceil(east*3600)+1)/3600
    lat=np.arange(floor(south*3600),ceil(north*3600)+1)/3600
    if len(lon)*len(lat)>4_000_000:raise ValueError('Contesto DEM troppo grande per una tile')
    xx,yy=np.meshgrid(lon,lat);heights=np.asarray(source.sample(yy,xx),dtype=np.float32)
    terrain=TerrainPatch(frame,(lon-frame.lon)*frame.kx,(lat-frame.lat)*frame.ky,heights,source.attribution)
    return replace(scene,terrain=terrain)


def physics_scene(plan,geometry):
    """Conserva collisori pronti e ritaglia le barriere al confine della tile."""
    from .geo import GeoFrame
    from game_engine.core.visual_chunks import terrain_window
    from game_engine.core.barriers import lines
    from .models import PreparedRoadProfile
    from game_engine.core.road_levels import RoadLevels
    frame=GeoFrame.for_tile(plan.tile);l,b,r,t=plan.scene.bounds
    coverage=affine_transform(geometry,[frame.kx,0,0,frame.ky,-frame.lon*frame.kx,-frame.lat*frame.ky]).intersection(box(l,b,r,t))
    parts=[coverage] if coverage.geom_type=='Polygon' else list(getattr(coverage,'geoms',()))
    domains=tuple(Surface(f'coverage:{plan.tile}:{i}','coverage',tuple(p.exterior.coords),tuple(tuple(q.coords) for q in p.interiors)) for i,p in enumerate(parts) if p.geom_type=='Polygon' and p.area>1e-7)
    runs=[]
    for run in plan.scene.barrier_runs:
        for i,line in enumerate(lines(LineString(run.points).intersection(box(l,b,r,t)))):
            runs.append(replace(run,id=f'{run.id}@{plan.tile[1]}/{plan.tile[2]}/{i}',points=tuple(line.coords)))
    levels=RoadLevels(plan.profile_scene)
    profiles=tuple(PreparedRoadProfile(r.id,tuple(levels.profiles[r.id].line.coords),levels.profiles[r.id].end_heights) for r in plan.scene.roads if r.id in levels.profiles)
    return replace(plan.scene,road_profiles=profiles,terrain=terrain_window(plan.scene.terrain,plan.scene.bounds,40),playable_polygons=domains,
                   barrier_runs=tuple(runs),barrier_network=None,visual_chunks=())


def recipe_id(dataset,geometry,flat,terrain_names=()):
    """Firma dati, ricette e asset; evita di rileggere il grande PBF per calcolare un hash."""
    from panda3d.core import PandaSystem
    from game_engine.core.model_assets import MODEL_PACK
    from game_engine.rendering.panda3d.textures import TextureLibrary,TEXTURE_NAMES
    digest=sha256(json.dumps({'version':1,'source':dataset.id,'area':mapping(geometry),'flat':flat,'panda':PandaSystem.getVersionString()},sort_keys=True).encode())
    folders=(PROJECT_ROOT/'world-builder/world_builder',PROJECT_ROOT/'game-engine/game_engine/core',PROJECT_ROOT/'game-engine/game_engine/rendering/panda3d')
    for folder in folders:
        for file in sorted(folder.rglob('*.py')):digest.update(file.read_bytes())
    digest.update(MODEL_PACK.read_bytes());textures=TextureLibrary()
    for name in TEXTURE_NAMES:textures.get(name);digest.update((textures.directory/(name+'.png')).read_bytes())
    if not flat:
        # Tutte le quote usate provengono da file gia scaricati in questa fase.
        for name in sorted(terrain_names):
            file=next((ELEVATION_DATA/(name+suffix) for suffix in ('.hgt.gz','.hgt') if (ELEVATION_DATA/(name+suffix)).is_file()),None)
            if file is not None:
                stat=file.stat();digest.update(f'{file.name}:{stat.st_size}:{stat.st_mtime_ns}'.encode())
    return digest.hexdigest()[:32]


def prepare_area(args,*,provider=None,progress=None):
    """Scarica se necessario, prepara ogni tile una volta e pubblica solo a completamento."""
    from game_engine.rendering.panda3d.area_compile import AreaCompiler,atomic_bytes
    from game_engine.core.standard_buildings import stylize_scene
    from game_engine.core.barriers import attach_infrastructure
    from game_engine.core.visual_chunks import VisualChunkPlanner
    from panda3d.core import PandaSystem
    progress=progress or Progress();owns=provider is None;compiler=None;index=None
    try:
        if provider is None:
            path=source_dataset(args.region,args.dataset,not args.no_download,progress)
            provider=DatasetProvider(path,StreamSettings(max_memory_chunks=128))
        dataset=provider.dataset
        geometry,start=area_geometry(dataset,args)
        output=Path(args.output or DATA_ROOT/'prepared'/args.name).resolve();output.mkdir(parents=True,exist_ok=True)
        manifest=output/'manifest.json'
        with progress.heartbeat('Selezione dei chunk geografici'):
            total=sum(1 for _ in area_tiles(geometry))
        if not total:raise ValueError('Nessun chunk selezionato: controlla area e copertura')
        print(f'Area: {args.name} | {total} chunk | output: {output}',flush=True)
        if args.plan:return output
        source=getattr(dataset,'source',None)
        if source is not None:
            from .osm.index import build_index
            with progress.heartbeat('Indice del PBF (una sola volta)'):
                try:build_index(source,progress=progress.update)
                except ValueError:build_index(source,force=True,progress=progress.update)
        elevation=None;names=()
        if not args.flat:
            from .terrain.download import download_tile
            expanded=geometry.buffer(.04);west,south,east,north=expanded.bounds
            names=[tile_name(y,x) for y in range(floor(south),floor(north)+1) for x in range(floor(west),floor(east)+1) if expanded.intersects(box(x,y,x+1,y+1))]
            with progress.heartbeat('Quote del terreno: raster locali/download',len(names)):
                for i,name in enumerate(names,1):
                    if args.no_download and not any((ELEVATION_DATA/(name+s)).is_file() for s in ('.hgt.gz','.hgt')):raise ValueError(f'DEM assente {name}; togli --no-download')
                    download_tile(name,ELEVATION_DATA);progress.update(i)
            elevation=HgtSource(ELEVATION_DATA,max_tiles=4)
        identity=recipe_id(dataset,geometry,args.flat,names)
        if manifest.is_file():
            old=json.loads(manifest.read_text(encoding='utf-8'))
            if old.get('id')!=identity and not args.force:raise ValueError('Area, dati o ricette diversi: scegli un altro --name oppure usa --force')
        work=output/'.work'/(identity+'.sqlite');final=output/'indexes'/(identity+'.sqlite')
        if not work.exists() and final.exists():work.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(final,work)
        index=PackageIndex(work,writable=True);index.set_metadata({'id':identity,'total':total})
        compiler=AreaCompiler(output,asset_prefix='assets/'+identity)
        assets=output/compiler.asset_prefix
        if not compiler.assets_ready():compiler.assets(progress)
        else:print('[riuso] libreria di modelli gia pronta',flush=True)
        cache={};reused=0;built=0;planner=VisualChunkPlanner()
        def raw(tile):
            if tile not in cache:cache[tile]=provider.fetch(tile)['chunk']
            if len(cache)>128:cache.pop(next(iter(cache)))
            return cache[tile]
        with progress.heartbeat('Preparazione chunk: dati e grafica',total):
            for i,tile in enumerate(area_tiles(geometry),1):
                progress.label=f'Chunk {i}/{total} {tile[0]}/{tile[1]}/{tile[2]}'
                entry=index.entry(tile)
                if not args.force and entry is not None and all(inside(output,entry[key]).is_file() and inside(output,entry[key]).stat().st_size==entry[key+'_bytes'] for key in ('mesh','panda')):
                    reused+=1;progress.update(i);continue
                frame=GeoFrame.for_tile(tile)
                sources=tuple(raw(t) for t in neighbors(tile,2) if provider.available(t))
                scene=stylize_scene(compose_snapshot(sources,frame,catalog=default_catalog(True)))
                if elevation is not None:scene=global_terrain(scene,elevation)
                scene=attach_infrastructure(scene)
                plan=planner.attach(replace(scene,tiles=(tile,))).visual_chunks[0]
                physics=physics_scene(plan,geometry)
                plan=replace(plan,scene=replace(plan.scene,playable_polygons=physics.playable_polygons))
                relative=f'tiles/{identity}/{tile[1]}/{tile[2]}'
                entry=compiler.compile(plan,relative,progress)
                index.put(tile,scene_document(physics),entry);built+=1;progress.update(i)
        if index.count()!=total:raise ValueError('Indice incompleto: ripeti lo stesso comando per riprendere')
        tile_bytes=index.connection.execute('SELECT coalesce(sum(mesh_bytes+panda_bytes+length(scene)),0) FROM tiles').fetchone()[0]
        index.close();index=None;final.parent.mkdir(parents=True,exist_ok=True);work.replace(final)
        geography=output/'geography';geography.mkdir(exist_ok=True)
        for name in ('natural-earth.json.gz','settlements.json.gz','italy.relief.npz','world.relief.npz'):
            source=DATA_ROOT/'geography'/name
            if source.is_file():atomic_bytes(geography/name,source.read_bytes())
        document={'format':FORMAT,'version':VERSION,'complete':True,'id':identity,'name':args.name,
                  'coverage':mapping(geometry),'start':{'lat':start[0],'lon':start[1]},'terrain':not args.flat,
                  'index':final.relative_to(output).as_posix(),'assets':compiler.asset_prefix,'tiles':total,
                  'source':{'name':provider.name,'id':dataset.id},'panda_version':PandaSystem.getVersionString(),
                  'attribution':'© OpenStreetMap contributors, ODbL','portable_mesh_version':1,'tile_bytes':tile_bytes,'shared_model_count':len(compiler.keys)}
        atomic_bytes(manifest,json.dumps(document,ensure_ascii=False,indent=2).encode('utf-8'))
        print(f'PACCHETTO PRONTO: {manifest} | {built} nuovi, {reused} riusati, {total} totali | tile: {tile_bytes/1024**2:.1f} MiB | {len(compiler.keys)} modelli condivisi',flush=True)
        return output
    finally:
        if index is not None:index.close()
        if compiler is not None:compiler.close()
        if owns and provider is not None:provider.close()
