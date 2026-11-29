"""Cache LRU di risorse sostituibili: non importa alcun motore grafico."""
from collections import OrderedDict
from dataclasses import dataclass


@dataclass
class _Entry:
    value: object
    size: int
    pins: int = 1


class GraphicsCache:
    """Trattiene le risorse visibili e limita quelle inattive per numero e byte stimati."""
    def __init__(self, *, max_items=24, max_bytes=128*1024**2, dispose=None):
        """Il backend fornisce soltanto la funzione che libera una risorsa espulsa."""
        if min(max_items,max_bytes)<1:raise ValueError("Quote grafiche non positive")
        self.max_items,self.max_bytes=max_items,max_bytes
        self.dispose=dispose or (lambda value:value.close())
        self.entries=OrderedDict()
        self.hits=self.misses=self.evictions=0

    def acquire(self,key):
        """Blocca una risorsa pronta finche la scena che la usa non viene chiusa."""
        entry=self.entries.get(key)
        if entry is None:
            self.misses+=1
            return None
        entry.pins+=1
        self.entries.move_to_end(key)
        self.hits+=1
        return entry.value

    def insert(self,key,value,size):
        """Pubblica una risorsa completa; la prima scena ne possiede gia un riferimento."""
        if key in self.entries:raise ValueError("Risorsa grafica gia presente")
        self.entries[key]=_Entry(value,max(0,int(size)))
        self.trim()

    def release(self,key):
        """Sblocca la risorsa senza cancellarla se puo essere riutilizzata al ritorno."""
        entry=self.entries[key]
        if entry.pins<1:raise ValueError("Risorsa gia rilasciata")
        entry.pins-=1
        self.trim()

    @property
    def bytes(self):
        """Byte delle geometrie stimati dal backend; non e una misura della VRAM."""
        return sum(e.size for e in self.entries.values())

    def trim(self):
        """Espelle prima gli inattivi meno recenti; le scene visibili restano protette."""
        for key in tuple(self.entries):
            if len(self.entries)<=self.max_items and self.bytes<=self.max_bytes:break
            if self.entries[key].pins:continue
            self.dispose(self.entries.pop(key).value)
            self.evictions+=1

    def close(self):
        """Libera tutte le risorse alla chiusura del backend."""
        for entry in self.entries.values():self.dispose(entry.value)
        self.entries.clear()
