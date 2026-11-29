"""Crea piccoli dati regionali riutilizzabili dai PBF e DEM gia presenti; nessuna rete."""
from pathlib import Path
import sys,json,gzip,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
from data_store.paths import DEFAULT_DATASET,DATA_ROOT,DEFAULT_ELEVATION_DATASET

def prepare_places(dataset=DEFAULT_DATASET,force=False):
    """Scansiona solo i blocchi dei nodi una volta, filtrando place in C++ prima di Python."""
    import osmium
    from world_builder.osm.index import PbfIndex
    path=Path(dataset);document=json.loads(path.read_text(encoding='utf-8'))
    source=(path.parent/document['source']).resolve();stat=source.stat()
    signature=[stat.st_size,stat.st_mtime_ns,1]
    target=DATA_ROOT/'geography'/'settlements.json.gz'
    if target.exists() and not force:
        old=json.loads(gzip.decompress(target.read_bytes()))
        if old.get('signature')==signature:
            print('[regionale] riuso catalogo dei centri abitati',flush=True);return target
    rows=[]
    with PbfIndex(source) as index:
        blocks={row[2] for row in index.ranges[0]};pool=osmium.io.ThreadPool(2)
        for node in index.objects(blocks,osmium.osm.NODE,pool,(osmium.filter.KeyFilter('place'),)):
            tags=dict(node.tags);kind=tags.get('place')
            if kind not in ('city','town','village') or not node.location.valid():continue
            try:population=int(tags.get('population','0').replace(' ','').replace(',',''))
            except ValueError:population=0
            population=population or {'city':60000,'town':10000,'village':1500}[kind]
            rows.append([tags.get('name',''),[node.lon,node.lat],population])
    target.parent.mkdir(parents=True,exist_ok=True)
    temporary=target.with_suffix('.tmp');temporary.write_bytes(gzip.compress(json.dumps({'version':1,'signature':signature,'cities':rows},ensure_ascii=False,separators=(',',':')).encode(),mtime=0));temporary.replace(target)
    print(f'Centri OSM: {len(rows)}, {target.stat().st_size/1024:.0f} KiB',flush=True)
    return target

def prepare_relief(dataset=DEFAULT_ELEVATION_DATASET,force=False):
    """Riduce ogni DEM a 129x129 campioni; conserva nodata e identita delle sorgenti."""
    import numpy as np
    from world_builder.terrain.hgt import HgtSource,read_hgt
    source=HgtSource(dataset=dataset);files=[]
    for name in sorted(source.allowed_tiles):
        try:files.append((name,source.path_for(name)))
        except ValueError:pass
    signature=json.dumps([[name,p.stat().st_size,p.stat().st_mtime_ns] for name,p in files])
    target=DATA_ROOT/'geography'/'italy.relief.npz'
    if target.exists() and not force:
        with np.load(target,allow_pickle=False) as old:
            if str(old['signature'])==signature:
                print('[regionale] riuso quote ridotte',flush=True);return target
    grids=[];names=[]
    for i,(name,path) in enumerate(files):
        raw=read_hgt(path);indices=np.rint(np.linspace(0,len(raw)-1,129)).astype(int)
        grids.append(raw[np.ix_(indices,indices)].astype(np.int16));names.append(name)
        if i%20==0:print(f'Rilievo ridotto: {i+1}/{len(files)}',flush=True)
    if not grids:raise ValueError('Nessun DEM locale disponibile')
    target.parent.mkdir(parents=True,exist_ok=True);temporary=target.with_suffix('.tmp.npz')
    np.savez_compressed(temporary,names=np.array(names),heights=np.array(grids),signature=np.array(signature));temporary.replace(target)
    print(f'Rilievo regionale: {len(names)} gradi, {target.stat().st_size/1024:.0f} KiB',flush=True)
    return target

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--dataset',type=Path,default=DEFAULT_DATASET);parser.add_argument('--elevation-dataset',type=Path,default=DEFAULT_ELEVATION_DATASET);parser.add_argument('--force',action='store_true')
    args=parser.parse_args();prepare_places(args.dataset,args.force);prepare_relief(args.elevation_dataset,args.force)
