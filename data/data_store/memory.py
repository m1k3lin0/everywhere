"""Memoria LRU per chunk, blocchi PBF e dati riutilizzabili, senza dipendenze grafiche."""

from collections import OrderedDict


class MemoryCache(OrderedDict):
    """Dizionario ordinato: gli accessi recenti vengono protetti dall'espulsione."""

    def __init__(self, capacity=16):
        """Imposta il numero massimo di chunk; i dati restano soltanto in RAM."""
        if capacity < 1:
            raise ValueError("La capacita della cache deve essere positiva")
        super().__init__()
        self.capacity = capacity

    def __getitem__(self, key):
        """Legge un elemento e lo porta tra i piu recenti prima della prossima espulsione."""
        value = super().__getitem__(key)
        self.move_to_end(key)
        return value

    def get(self, key, default=None):
        """Legge e aggiorna la recenza oppure restituisce il valore predefinito."""
        return self[key] if key in self else default

    def trim(self, protected=()):
        """Espelle prima i meno recenti, mantenendo i chunk del vicinato attivo."""
        protected = set(protected)
        while len(self) > self.capacity:
            victim = next((key for key in self if key not in protected), None)
            if victim is None:
                break
            del self[victim]

