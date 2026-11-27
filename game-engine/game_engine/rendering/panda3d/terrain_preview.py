"""Anteprima isolata del terreno: quote vere e hillshade, senza simulazione o download."""

import numpy as np
from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import OrthographicLens,loadPrcFileData,TextNode
from .terrain import terrain_node
from .geometry import create_player_marker

RENDER_SCALE=.001  # Solo nel backend: chilometri per evitare matrici ortografiche quasi singolari.


class TerrainPreview(ShowBase):
    """I controlli esplorano il rilievo; il puntino centrale e un riferimento cartografico."""
    def __init__(self,patch):
        """Mostra una sola griglia gia preparata, con nord in alto e quote assolute nell'HUD."""
        loadPrcFileData('', 'window-title Terreno - San Giovanni Rotondo\nwin-size 1280 720\naudio-library-name null')
        super().__init__()
        self.disableMouse()
        self.setBackgroundColor(.18,.22,.24,1)
        self.patch=patch
        self.datum=float(np.median(patch.heights))
        self.x=float((patch.xs[0]+patch.xs[-1])/2)
        self.y=float((patch.ys[0]+patch.ys[-1])/2)
        self.width=float(patch.xs[-1]-patch.xs[0])*1.8
        self.initial_width=self.width
        self.shaded=True
        self.tilted=False
        self.node=None
        self.rebuild()
        lens=OrthographicLens()
        lens.setNearFar(.01,200)
        self.cam.node().setLens(lens)
        self.lens=lens
        self.marker=self.render.attachNewNode(create_player_marker())
        self.marker.setColor(1,.22,.12,1)
        self.marker.setRenderModeThickness(7)
        self.marker.setLightOff()
        self.marker.setDepthTest(False)
        self.marker.setDepthWrite(False)
        self.marker.setBin("fixed",50)
        self.hud=OnscreenText(text="",pos=(-1.72,.94),scale=.042,align=TextNode.ALeft,
                              fg=(1,1,1,1),shadow=(0,0,0,1),mayChange=True)
        OnscreenText(text="Frecce: esplora | Rotella: zoom | V: vista inclinata | H: ombreggiatura | R: reset | Esc: esci",
                     pos=(-1.72,-.88),scale=.036,align=TextNode.ALeft,fg=(1,1,1,1),shadow=(0,0,0,1))
        OnscreenText(text=patch.attribution,pos=(-1.72,-.96),scale=.026,
                     align=TextNode.ALeft,fg=(.9,.9,.9,1),shadow=(0,0,0,1))
        self.keys={k:False for k in ("arrow_up","arrow_down","arrow_left","arrow_right")}
        for key in self.keys:
            self.accept(key,self.set_key,[key,True])
            self.accept(key+"-up",self.set_key,[key,False])
        self.accept("wheel_up",self.zoom,[.85])
        self.accept("wheel_down",self.zoom,[1/.85])
        self.accept("v",self.toggle_view)
        self.accept("h",self.toggle_shading)
        self.accept("r",self.reset_view)
        self.accept("escape",self.userExit)
        self.update_camera()
        self.taskMgr.add(self.update,"terrain-explore")

    def rebuild(self):
        """Sostituisce solo la presentazione; le quote e la griglia rimangono immutate."""
        if self.node is not None:
            self.node.removeNode()
        self.node=self.render.attachNewNode(terrain_node(self.patch,shaded=self.shaded))
        self.node.setScale(RENDER_SCALE)
        self.node.setLightOff()
        self.node.setTwoSided(True)

    def set_key(self,key,pressed):
        """Memorizza i comandi continui della sola camera di verifica."""
        self.keys[key]=pressed

    def zoom(self,factor):
        """Mantiene lo zoom entro limiti leggibili per questa anteprima."""
        self.width=max(500,min(self.initial_width*1.5,self.width*factor))
        self.update_camera()

    def toggle_view(self):
        """Alterna la vista verticale a una vista inclinata per controllare il volume reale."""
        self.tilted=not self.tilted
        self.update_camera()

    def toggle_shading(self):
        """Permette di confrontare le stesse quote con e senza ombreggiatura del rilievo."""
        self.shaded=not self.shaded
        self.rebuild()
        self.update_camera()

    def reset_view(self):
        """Ripristina centro, zoom e vista dall'alto dell'area richiesta."""
        self.x=float((self.patch.xs[0]+self.patch.xs[-1])/2)
        self.y=float((self.patch.ys[0]+self.patch.ys[-1])/2)
        self.width=self.initial_width
        self.tilted=False
        self.update_camera()

    def height_at_cursor(self):
        """Interpola la quota al centro della camera usando la griglia gia in RAM."""
        p=self.patch
        x=np.clip((self.x-p.xs[0])/p.spacing,0,len(p.xs)-1)
        y=np.clip((self.y-p.ys[0])/p.spacing,0,len(p.ys)-1)
        i,j=min(int(x),len(p.xs)-2),min(int(y),len(p.ys)-2)
        dx,dy=x-i,y-j
        return float(p.heights[j,i]*(1-dx)*(1-dy)+p.heights[j,i+1]*dx*(1-dy)
                     +p.heights[j+1,i]*(1-dx)*dy+p.heights[j+1,i+1]*dx*dy)

    def update_camera(self):
        """Allinea indicatore, camera e HUD alla stessa quota senza introdurre fisica del pendio."""
        height=self.height_at_cursor()
        z=height-self.datum
        self.marker.setPos(self.x*RENDER_SCALE,self.y*RENDER_SCALE,(z+4)*RENDER_SCALE)
        self.lens.setFilmSize(self.width*RENDER_SCALE,self.width*RENDER_SCALE/(self.win.getXSize()/self.win.getYSize()))
        if self.tilted:
            self.camera.setPos(self.x*RENDER_SCALE,(self.y-self.width*.60)*RENDER_SCALE,(z+self.width*.9)*RENDER_SCALE)
            self.camera.lookAt(self.x*RENDER_SCALE,self.y*RENDER_SCALE,z*RENDER_SCALE)
        else:
            self.camera.setPos(self.x*RENDER_SCALE,self.y*RENDER_SCALE,(z+10000)*RENDER_SCALE)
            self.camera.setHpr(0,-90,0)
        lat,lon=self.patch.frame.geographic(self.x,self.y)
        self.hud.setText(f"Terreno offline | Nord in alto | {lat:.5f}, {lon:.5f}\n"
                         f"Quota al puntino: {height:.1f} m s.l.m. | Area: {self.patch.heights.min():.0f} - {self.patch.heights.max():.0f} m\n"
                         f"Passo griglia: {self.patch.spacing:.1f} m | Ombreggiatura: {'si' if self.shaded else 'no'} | Scala verticale: 1:1")

    def update(self,task):
        """Sposta il riferimento cartografico a velocita uniforme, indipendente dalla pendenza."""
        if self.win.getProperties().getForeground():
            from panda3d.core import ClockObject
            dt=min(.05,ClockObject.getGlobalClock().getDt())
            dx=int(self.keys["arrow_right"])-int(self.keys["arrow_left"])
            dy=int(self.keys["arrow_up"])-int(self.keys["arrow_down"])
            length=max(1,float(np.hypot(dx,dy)))
            speed=self.width*.3
            self.x=float(np.clip(self.x+dx/length*speed*dt,self.patch.xs[0],self.patch.xs[-1]))
            self.y=float(np.clip(self.y+dy/length*speed*dt,self.patch.ys[0],self.patch.ys[-1]))
            if dx or dy:
                self.update_camera()
        else:
            for key in self.keys:self.keys[key]=False
        return task.cont
