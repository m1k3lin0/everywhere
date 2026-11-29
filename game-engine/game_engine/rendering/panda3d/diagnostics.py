"""Diagnostica del backend reale; nessun sondaggio esterno o stima di utilizzo GPU."""
from time import perf_counter
import sys
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode
from game_engine.core.performance import FrameMetrics


class RenderDiagnostics:
    """Mostra dispositivo OpenGL, frame e fasi CPU; non confonde FPS e carico GPU."""
    def __init__(self,window):
        """Interroga il contesto realmente creato da Panda3D, anche su portatili con due GPU."""
        gsg=window.getGsg()
        self.renderer=gsg.getDriverRenderer() if gsg else 'Contesto grafico non disponibile'
        self.vendor=gsg.getDriverVendor() if gsg else '?'
        self.version=gsg.getDriverVersion() if gsg else '?'
        self.frames=FrameMetrics()
        self.updated=0.
        self.enabled=False
        self.label=OnscreenText(text='',pos=(-1.72,.73),scale=.029,
            fg=(.85,1,.95,1),shadow=(0,0,0,.9),align=TextNode.ALeft,mayChange=True)
        self.label.hide()
        print(f'[GPU] {self.renderer} | {self.vendor} | driver/OpenGL: {self.version}',flush=True)
        print(f'[GPU] Python: {sys.executable} | interprete base: {getattr(sys, "_base_executable", sys.executable)}',flush=True)
        print('[diagnostica] F3: GPU, frame e tempi CPU. Il tempo GPU e la VRAM non sono misurati.',flush=True)

    def toggle(self):
        """Alterna il pannello senza fermare le misure dei frame."""
        self.enabled=not self.enabled
        self.label.show() if self.enabled else self.label.hide()

    def update(self,seconds,app):
        """Aggiorna il testo al massimo quattro volte al secondo."""
        self.frames.record(seconds)
        now=perf_counter()
        if not self.enabled or now-self.updated<.25:return
        self.updated=now
        fps,mean,p95=self.frames.values()
        lines=[f'GPU: {self.renderer}',f'FPS: {fps:.1f} | Frame: {mean:.1f} ms | p95: {p95:.1f} ms']
        stream=getattr(app,'stream',None)
        if stream is not None:
            times=stream.timings
            lines.append(f"Ultima lettura dati/batch: {times.get('read',0)*1000:.0f} ms | Snapshot CPU: {times.get('prepare',0)*1000:.0f} ms")
        visual=getattr(app,'pending_visuals',None) or getattr(app,'active_visuals',None)
        if visual is not None and hasattr(visual,'reused'):
            lines.append(f'Grafica: {visual.reused} RAM | {getattr(visual,"disk_reused",0)} disco | {visual.created-getattr(visual,"disk_reused",0)} nuovi | CPU: {visual.build_seconds*1000:.0f} ms')
        if visual is not None and hasattr(visual,'pending_details'):
            lines.append(f'Dettagli: {visual.refined} completati | {visual.pending_details} tile in attesa sul worker')
        prefabs=getattr(getattr(app,'textures',None),'building_prefabs',None)
        if prefabs is not None:lines.append(f'Prefab: {len(prefabs.models)} modelli condivisi | {prefabs.instances} istanze posate')
        cache=getattr(app,'graphics_cache',None)
        if cache is not None:
            lines.append(f'Cache grafica RAM: {len(cache.entries)}/{cache.max_items} | Buffer stimati: {cache.bytes/1024**2:.1f} MiB | Espulsi: {cache.evictions}')
        lines.append('VSync attivo | F3: chiudi | Tempi GPU / utilizzo / VRAM: non misurati')
        self.label.setText('\n'.join(lines))

    def close(self):
        """Rimuove il solo pannello posseduto dalla diagnostica."""
        self.label.destroy()
