"""Cache binaria eliminabile, indipendente da motore, mappe e modelli."""
from pathlib import Path
import re,time,os,zlib

class GraphicsFiles:
    """LRU su disco con quota totale; conserva solo derivati ricostruibili."""
    def __init__(self,root,max_bytes=256*1024**2,max_days=30):
        """Limita lo spazio fra tutte le versioni del renderer, senza toccare i dataset."""
        self.root=Path(root).resolve();self.max_bytes=max_bytes;self.max_days=max_days
        if max_bytes<=0 or max_days<=0:raise ValueError('Quote grafiche non positive')
        self.root.mkdir(parents=True,exist_ok=True);self.prune()

    def path(self,key):
        """Ammette solo digest, impedendo percorsi arbitrari fuori dalla cache."""
        if not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Chiave grafica non valida')
        return self.root/(key+'.graphic')

    def get(self,key):
        """Restituisce dati decompressi oppure un cache miss; aggiorna la recenza su accesso."""
        path=self.path(key)
        try:
            if path.stat().st_size>self.max_bytes:return None
            value=zlib.decompress(path.read_bytes());os.utime(path,None);return value
        except (OSError,zlib.error):return None

    def put(self,key,data):
        """Scrive atomicamente un derivato compresso e applica la quota LRU."""
        path=self.path(key);packed=zlib.compress(data,1)
        if len(packed)>self.max_bytes:return
        temporary=path.with_suffix('.tmp');temporary.write_bytes(packed);temporary.replace(path)
        self.prune()

    def prune(self):
        """Elimina soltanto file della cache verificati dentro la radice risolta."""
        files=[];total=0;now=time.time()
        for p in self.root.glob('*.graphic'):
            if not p.resolve().is_relative_to(self.root):continue
            try:stat=p.stat()
            except OSError:continue
            files.append((stat.st_mtime,stat.st_size,p));total+=stat.st_size
        for touched,size,path in sorted(files):
            if total<=self.max_bytes and now-touched<=self.max_days*86400:continue
            path.unlink(missing_ok=True);total-=size
        return total
