"""Curve di quota discrete per leggere il terreno dalla camera verticale."""
from panda3d.core import LineSegs,TransparencyAttrib
from dataclasses import replace
import numpy as np
from world_builder.terrain.surface import contour_segments


def build_contours(parent,terrain,bounds=None):
    """Due soli nodi statici e un limite di segmenti, con profondita rispettata dalle strade."""
    root=parent.attachNewNode("terrain-contours")
    if terrain is None:return
    if bounds is not None:
        left,bottom,right,top=bounds
        i0=max(0,int(np.searchsorted(terrain.xs,left))-1)
        i1=min(len(terrain.xs),int(np.searchsorted(terrain.xs,right))+2)
        j0=max(0,int(np.searchsorted(terrain.ys,bottom))-1)
        j1=min(len(terrain.ys),int(np.searchsorted(terrain.ys,top))+2)
        terrain=replace(terrain,xs=terrain.xs[i0:i1],ys=terrain.ys[j0:j1],heights=terrain.heights[j0:j1,i0:i1])
        if len(terrain.xs)<2 or len(terrain.ys)<2:return
    minor,major=LineSegs("contours-minor"),LineSegs("contours-major")
    minor.setColor(.28,.34,.25,.13);major.setColor(.25,.31,.23,.23)
    minor.setThickness(1);major.setThickness(1)
    for a,b,important in contour_segments(terrain):
        lines=major if important else minor
        # Sotto asfalto e massicciata, sopra il terreno e il verde.
        lines.moveTo(a[0],a[1],a[2]+.005)
        lines.drawTo(b[0],b[1],b[2]+.005)
    for lines in (minor,major):root.attachNewNode(lines.create())
    root.setLightOff();root.setTransparency(TransparencyAttrib.MAlpha)
    root.setDepthWrite(False)
