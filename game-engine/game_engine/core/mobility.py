"""Profili di mobilita riutilizzabili: nessuna tastiera, grafica o accesso ai file."""
from dataclasses import dataclass


@dataclass(frozen=True)
class MobilityMode:
    """Regole e preferenze visive; il renderer puo sostituire gli sprite."""
    key:str
    label:str
    speed:float
    radius:float
    clearance:float
    view_width:float
    detail_level:int
    sprite_world_height:float=0.
    overview:bool=False
    max_view_width:float=0.  # Zero usa il normale limite di zoom del mezzo.

    @property
    def airborne(self):
        """Solo i mezzi aerei ignorano ostacoli a terra."""
        return self.clearance>0


MODES=(MobilityMode('person','A piedi',44,.5,0,160,0),
       MobilityMode('helicopter','Elicottero',250,1.2,300,650,0),
       MobilityMode('plane','Aereo',600,2,1000,1800,0),
       MobilityMode('boat','Barca',80,3.5,0,260,0,6.5),
       MobilityMode('airliner','Aereo di linea',8000,2,5000,120000,2,overview=True),
       MobilityMode('rocket','Razzo',500000,2,200000,5500000,3,overview=True,max_view_width=6000000))
MODE_BY_KEY={mode.key:mode for mode in MODES}
