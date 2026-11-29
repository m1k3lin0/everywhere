"""Misure leggere di frame e fasi CPU, senza dipendere da GPU o backend."""
from collections import deque
from math import isfinite,ceil


class FrameMetrics:
    """Finestra mobile: conserva anche i frame lenti invece di troncarli alla fisica."""
    def __init__(self,limit=120):
        """Limita memoria e costo di ordinamento della diagnostica."""
        self.samples=deque(maxlen=limit)

    def record(self,seconds):
        """Scarta solo campioni invalidi, non i picchi causati dal caricamento."""
        if isfinite(seconds) and seconds>0:self.samples.append(seconds)

    def values(self):
        """Restituisce FPS medio, durata media e percentile 95 in millisecondi."""
        if not self.samples:return 0.,0.,0.
        ordered=sorted(self.samples)
        mean=sum(ordered)/len(ordered)
        return 1/mean,mean*1000,ordered[min(len(ordered)-1,ceil(len(ordered)*.95)-1)]*1000
