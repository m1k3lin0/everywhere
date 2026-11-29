"""Barra terminale leggera con tempo trascorso, ETA e heartbeat nelle operazioni lunghe."""
from contextlib import contextmanager
from threading import Event,Thread,Lock
from time import monotonic
import sys

class Progress:
    """Mostra percentuali solo quando il totale e noto; l'ETA e sempre una stima."""
    def __init__(self,stream=None):
        self.stream=stream or sys.stdout;self.lock=Lock();self.label='';self.done=0;self.total=0;self.started=monotonic();self.last=0
    def start(self,label,total=0):
        """Inizia una nuova fase; totale zero indica avanzamento indeterminato."""
        with self.lock:self.label=label;self.done=0;self.total=total;self.started=monotonic();self.last=0
        self.report(force=True)
    def update(self,done,total=None):
        """Aggiorna contatori byte, blocchi o chunk senza stampare a ogni chiamata."""
        with self.lock:
            self.done=done
            if total is not None:self.total=total
        self.report()
    def report(self,force=False):
        """Stampa al massimo una volta al secondo, anche su terminali senza TTY."""
        with self.lock:
            now=monotonic()
            if not force and now-self.last<1:return
            self.last=now;elapsed=now-self.started
            if self.total:
                fraction=min(1,self.done/self.total);count=round(fraction*24)
                eta=f'{elapsed*(self.total-self.done)/self.done:.0f}s' if self.done else 'in stima'
                line=f'[{"#"*count}{"-"*(24-count)}] {fraction*100:5.1f}% {self.label} | {self.done}/{self.total} | {elapsed:.0f}s | ETA {eta}'
            else:line=f'[........ preparazione ........] {self.label} | {elapsed:.0f}s | ETA non disponibile'
            self.stream.write(line+'\n');self.stream.flush()
    @contextmanager
    def heartbeat(self,label,total=0):
        """Mantiene visibile l'attivita durante parsing, GEOS e conversioni native."""
        self.start(label,total);stop=Event()
        def pulse():
            while not stop.wait(1):self.report()
        worker=Thread(target=pulse,daemon=True);worker.start()
        try:yield self
        finally:stop.set();worker.join();self.report(force=True)
