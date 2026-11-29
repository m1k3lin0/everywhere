"""Prepara il piccolo rilievo globale; nessuna dipendenza HDF5 durante il gioco."""
from pathlib import Path
import sys,argparse,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
from data_store.paths import DATA_ROOT,DOWNLOADS

URL='https://static.generic-mapping-tools.org/server/earth/earth_relief/earth_relief_15m_g.grd'

def prepare(source=None,download=False):
    """Converte quote GMT gridline in int16/NPZ; conserva fonte e checksum."""
    import numpy as np
    path=Path(source) if source else DOWNLOADS/'earth_relief_15m_g.grd'
    if not path.is_file():
        if not download:raise FileNotFoundError(f'{path}: usa --download per il download esplicito')
        import requests
        response=requests.get(URL,timeout=60);response.raise_for_status()
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(response.content)
    try:import h5py
    except ImportError as error:raise RuntimeError('Preparazione: serve h5py, solo per convertire il file sorgente') from error
    with h5py.File(path,'r') as data:
        lon=np.asarray(data['lon']);lat=np.asarray(data['lat']);z=data['z']
        heights=np.rint(np.asarray(z,dtype=float)*float(np.asarray(z.attrs.get('scale_factor',1)).ravel()[0])+float(np.asarray(z.attrs.get('add_offset',0)).ravel()[0])).astype(np.int16)
    if heights.shape!=(len(lat),len(lon)) or not np.all(np.diff(lat)>0) or not np.all(np.diff(lon)>0):
        raise ValueError('Griglia globale non supportata')
    target=DATA_ROOT/'geography'/'world.relief.npz';target.parent.mkdir(parents=True,exist_ok=True)
    temporary=target.with_suffix('.tmp')
    with temporary.open('wb') as output:
        np.savez_compressed(output,heights=heights,lon=lon,lat=lat,version=1,source=URL,
                            checksum=hashlib.sha256(path.read_bytes()).hexdigest())
    temporary.replace(target)
    print(f'Rilievo mondiale offline: {target} ({target.stat().st_size/1024**2:.2f} MiB)')
    return target

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download',action='store_true');parser.add_argument('--source',type=Path)
    parser.add_argument('--reader-folder',type=Path,help='Cartella opzionale del lettore HDF5 usato solo in preparazione')
    args=parser.parse_args()
    if args.reader_folder:sys.path.insert(0,str(args.reader_folder))
    prepare(args.source,args.download)
