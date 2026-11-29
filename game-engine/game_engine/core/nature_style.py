"""Materiali naturali standard: colori condivisi e varianti stabili per il corpo d'acqua."""
from zlib import crc32
SEA=(.10,.50,.96,1)
LAKES=((.10,.62,.92,1),(.08,.69,.79,1),(.19,.55,.91,1))
RIVER=(.17,.66,.98,1)

def water_color(surface):
    """Le varianti dei laghi sono stilistiche; identico ID mantiene identica tinta tra chunk."""
    kind=(surface.kind or '').lower();tags=dict(surface.tags)
    if kind in ('sea','ocean','coastline'):return SEA
    if kind in ('river','stream','canal') or tags.get('water')=='river':return RIVER
    return LAKES[crc32(surface.id.encode())%len(LAKES)]
