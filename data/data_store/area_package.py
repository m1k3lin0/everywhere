"""Indice permanente dei pacchetti geografici preparati; non e una cache LRU."""
from pathlib import Path
import sqlite3,json,zlib

FORMAT='prepared-world'
VERSION=1

class PackageIndex:
    """Una riga indicizzata per tile; nessuna lista nazionale deve restare in RAM."""
    def __init__(self,path,*,writable=False):
        self.path=Path(path).resolve();self.writable=writable
        if writable:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            self.connection=sqlite3.connect(self.path,check_same_thread=False)
            self.connection.executescript('CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT);CREATE TABLE IF NOT EXISTS tiles(z INTEGER,x INTEGER,y INTEGER,scene BLOB,mesh TEXT,panda TEXT,mesh_bytes INTEGER,panda_bytes INTEGER,PRIMARY KEY(z,x,y));')
        else:self.connection=sqlite3.connect(self.path.as_uri()+'?mode=ro&immutable=1',uri=True,check_same_thread=False)
    def metadata(self):
        """Legge il piccolo descrittore; i blob delle tile restano sul disco."""
        return {k:json.loads(v) for k,v in self.connection.execute('SELECT key,value FROM metadata')}
    def set_metadata(self,document):
        """Pubblica i parametri di una preparazione riprendibile."""
        self.connection.executemany('INSERT OR REPLACE INTO metadata VALUES (?,?)',[(k,json.dumps(v,ensure_ascii=False)) for k,v in document.items()]);self.connection.commit()
    def has(self,tile):
        """Verifica presenza senza decomprimere una scena."""
        return self.connection.execute('SELECT 1 FROM tiles WHERE z=? AND x=? AND y=?',tuple(tile)).fetchone() is not None
    def entry(self,tile):
        """Legge i riferimenti ai due adattamenti, senza aprire geometrie o PBF."""
        row=self.connection.execute('SELECT mesh,panda,mesh_bytes,panda_bytes FROM tiles WHERE z=? AND x=? AND y=?',tuple(tile)).fetchone()
        return dict(zip(('mesh','panda','mesh_bytes','panda_bytes'),row)) if row else None
    def scene(self,tile):
        """Decodifica i soli dati fisici della tile richiesta."""
        row=self.connection.execute('SELECT scene FROM tiles WHERE z=? AND x=? AND y=?',tuple(tile)).fetchone()
        return json.loads(zlib.decompress(row[0])) if row else None
    def put(self,tile,scene,entry):
        """Una tile e completa solo dopo che tutti i suoi file sono stati scritti."""
        blob=zlib.compress(json.dumps(scene,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
        self.connection.execute('INSERT OR REPLACE INTO tiles VALUES (?,?,?,?,?,?,?,?)',(*tile,blob,entry['mesh'],entry['panda'],entry['mesh_bytes'],entry['panda_bytes']))
        self.connection.commit()
    def count(self):
        """Conta le tile finalizzate, utile anche dopo una interruzione."""
        return self.connection.execute('SELECT count(*) FROM tiles').fetchone()[0]
    def close(self):
        """Rilascia il database e rende pubblicabile il file SQLite."""
        self.connection.close()

def inside(root,relative):
    """Risolve riferimenti portabili, rifiutando percorsi esterni al pacchetto."""
    root=Path(root).resolve();path=(root/relative).resolve()
    if not path.is_relative_to(root):raise ValueError('Percorso esterno al pacchetto')
    return path
