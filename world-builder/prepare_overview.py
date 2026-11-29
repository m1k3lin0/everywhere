"""Preparazione esplicita della cartografia mondiale; il gioco non accede alla rete."""
from pathlib import Path
import sys,json,gzip,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
from data_store.paths import DATA_ROOT,DOWNLOADS

LAYERS=('ne_50m_admin_0_countries','ne_110m_land','ne_50m_populated_places_simple')
BASE='https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/'

def prepare(download=False):
    """Riduce attributi superflui e comprime i soli dati usati dalla vista geografica."""
    import requests
    from shapely.geometry import shape,mapping
    folder=DOWNLOADS/'natural-earth';folder.mkdir(parents=True,exist_ok=True)
    result={'version':1,'source':'Natural Earth, public domain','layers':{}}
    for name in LAYERS:
        path=folder/(name+'.geojson')
        if not path.exists():
            if not download:raise FileNotFoundError(str(path)+'; usa --download per scaricare esplicitamente')
            response=requests.get(BASE+name+'.geojson',timeout=90);response.raise_for_status()
            path.write_bytes(response.content)
        features=json.loads(path.read_text(encoding='utf-8'))['features'];rows=[]
        for feature in features:
            props={k.lower():v for k,v in feature['properties'].items()}
            if 'places' in name:
                population=int(props.get('pop_max') or 0)
                if population>=100000:rows.append([props.get('name',''),feature['geometry']['coordinates'][:2],population])
            else:
                geometry=shape(feature['geometry']).simplify(.004 if '50m' in name else .04,preserve_topology=True)
                rows.append([props.get('name',''),mapping(geometry)])
        key='cities' if 'places' in name else 'countries' if '50m' in name else 'continents'
        result['layers'][key]=rows
    target=DATA_ROOT/'geography'/'natural-earth.json.gz';target.parent.mkdir(parents=True,exist_ok=True)
    payload=gzip.compress(json.dumps(result,separators=(',',':'),ensure_ascii=False).encode('utf-8'),mtime=0)
    temporary=target.with_suffix('.tmp');temporary.write_bytes(payload);temporary.replace(target)
    print(f'Cartografia offline: {target} ({len(payload)/1024:.0f} KiB)')
    return target

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--download',action='store_true')
    prepare(parser.parse_args().download)
