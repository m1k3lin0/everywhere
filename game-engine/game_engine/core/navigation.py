"""Politiche di movimento su terra, acqua e aria, con la stessa copertura offline."""
from shapely.geometry import Point,LineString,Polygon,box
from shapely import make_valid
from shapely.ops import unary_union
from shapely.strtree import STRtree
from world_builder.coverage import inside_coverage
from .collision import segment_distance
from .movement import SlidingMovement
from .mobility import MODES
from .terrain import building_base


class NavigationWorld(SlidingMovement):
    """Prepara l'acqua e le quote una volta, senza rigenerarle a ogni frame o mezzo."""
    def __init__(self,scene,land_world):
        """Conserva la fisica pedonale e indicizza impronte e superfici navigabili."""
        self.scene,self.land_world=scene,land_world
        self.mode=MODES[0]
        self.water=unary_union([make_valid(Polygon(s.outer,s.holes)) for s in scene.surfaces if s.layer=='water'])
        # Chiude soltanto fessure numeriche millimetriche tra maschere di settori adiacenti.
        if not self.water.is_empty:self.water=self.water.buffer(.005,quad_segs=1,join_style=2)
        self.roofs=[make_valid(Polygon(b.outer,b.holes)) for b in scene.buildings]
        self.roof_index=STRtree(self.roofs)
        self.roof_heights=[building_base(b,scene.terrain)+max([b.height,*[p.height for p in b.parts]]) for b in scene.buildings]

    def coverage_free(self,start,end,radius):
        """Il volo ignora i palazzi, ma non attraversa dati mancanti o limiti del dataset."""
        world=self.land_world
        left,bottom,right,top=self.scene.bounds
        if min(start[0],end[0])-radius<left or max(start[0],end[0])+radius>right:return False
        if min(start[1],end[1])-radius<bottom or max(start[1],end[1])+radius>top:return False
        if not all(inside_coverage(p,world.rectangles,world.playable_polygons) for p in (start,end)):return False
        return not any(segment_distance(start,end,a,b)<=radius for a,b in world.coverage_edges)

    def path_is_free(self,start,end,radius):
        """Verifica l'intero percorso, anche per costa, isole e movimenti rapidi."""
        if self.mode.overview:
            # Il movimento geografico normalizza longitudine e limiti Mercatore;
            # per scendere sono invece obbligatori i chunk e le collisioni locali.
            return True
        if not self.coverage_free(start,end,radius):return False
        if self.mode.airborne:return True
        if not self.land_world.path_is_free(start,end,radius):return False
        path=Point(start) if start==end else LineString((start,end))
        # Il buffer completo, non i soli estremi, impedisce alla barca di tagliare la terra.
        footprint=path.buffer(radius,quad_segs=8)
        if self.mode.key=='boat':return not self.water.is_empty and self.water.covers(footprint)
        profile=self.land_world.active_profile
        if profile is not None and (profile.road.bridge or profile.road.tunnel):return True
        return self.water.is_empty or not self.water.intersects(footprint)

    def flight_height(self,x,y,clearance):
        """Resta sopra suolo e tetti vicini; nessuna scansione di tutti gli edifici per frame."""
        terrain=self.scene.terrain
        ground=float(terrain.height_at(x,y)) if terrain is not None else 0.
        indices=self.roof_index.query(box(x-30,y-30,x+30,y+30),predicate='intersects')
        peak=max((self.roof_heights[int(i)] for i in indices),default=ground)
        return max(ground,peak)+clearance


def navigation_for(scene,land_world):
    """Riusa la preparazione del worker anche durante la pubblicazione della scena."""
    navigation=getattr(land_world,'navigation',None)
    if navigation is None:
        navigation=NavigationWorld(scene,land_world)
        land_world.navigation=navigation
    return navigation
