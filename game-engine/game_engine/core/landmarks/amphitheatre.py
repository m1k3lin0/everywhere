"""Anfiteatro aperto con gradinate, arcate reali e profilo di rovina configurabile."""

from math import cos, sin, sqrt, tau
from functools import lru_cache
from .mesh import Mesh, FootprintFrame, ray_scale, beam, STONE, DARK


def wall_segment(mesh, point, a, b, low_a, low_b, top, thickness=.035):
    """Crea un tratto spesso, anche con bordo inferiore arcuato e altezze troncate."""
    if min(low_a, low_b) >= top:
        return
    low_a, low_b = min(low_a, top), min(low_b, top)
    oa, ob = point(a, 1, low_a), point(b, 1, low_b)
    ia, ib = point(a, 1-thickness, low_a), point(b, 1-thickness, low_b)
    ot_a, ot_b = point(a, 1, top), point(b, 1, top)
    it_a, it_b = point(a, 1-thickness, top), point(b, 1-thickness, top)
    for quad in ((oa,ob,ot_b,ot_a),(ib,ia,it_a,it_b),(ot_a,ot_b,it_b,it_a),
                 (ia,ib,ob,oa),(ia,oa,ot_a,it_a),(ob,ib,it_b,ot_b)):
        mesh.quad(*quad)


def arcades(mesh, point, bays, bottom, row_height, cap):
    """Costruisce pilastri e pennacchi: gli archi sono vuoti geometrici, non rettangoli dipinti."""
    for i in range(bays):
        start, end = tau*i/bays, tau*(i+1)/bays
        top = min(bottom+row_height, cap((start+end)/2))
        gap_a, gap_b = start+(end-start)*.18, end-(end-start)*.18
        wall_segment(mesh, point, start, gap_a, bottom, bottom, top)
        wall_segment(mesh, point, gap_b, end, bottom, bottom, top)
        for step in range(4):
            u, v = -1+step/2, -1+(step+1)/2
            low_a = bottom+row_height*(.5+.34*sqrt(max(0, 1-u*u)))
            low_b = bottom+row_height*(.5+.34*sqrt(max(0, 1-v*v)))
            a, b = gap_a+(gap_b-gap_a)*step/4, gap_a+(gap_b-gap_a)*(step+1)/4
            wall_segment(mesh, point, a, b, low_a, low_b, top)


def build_amphitheatre(building):
    """Adatta arena, cavea e facciata all'impronta OSM; il catalogo seleziona il Colosseo."""
    frame = FootprintFrame.fit(building.outer)
    height = building.height
    params = dict(building.landmark.parameters)
    bays = max(12, min(96, int(params.get("bays", 48))))
    levels = max(1, min(4, int(params.get("levels", 3))))
    hole = max(building.holes, key=lambda ring: abs(sum(a[0]*b[1]-a[1]*b[0]
                    for a,b in zip(ring, (*ring[1:],ring[0])))), default=None)

    @lru_cache(maxsize=2048)
    def boundary(angle):
        """Riusa le intersezioni radiali tra gradinate e livelli della facciata."""
        return ray_scale(frame, building.outer, angle)

    def point(angle, factor, z):
        """Segue il bordo esterno reale, mantenendo l'orientamento dell'edificio."""
        scale = boundary(angle)
        return frame.point(cos(angle)*factor*scale, sin(angle)*factor*scale, z)

    @lru_cache(maxsize=2048)
    def arena_scale(angle):
        """Usa il foro OSM principale; il rapporto del catalogo serve solo se manca."""
        outer = boundary(angle)
        return max(.12, min(.8, ray_scale(frame, hole, angle, .43)/outer)) if hole else float(params.get("arena_ratio", .43))

    def cap(angle):
        """Alterna facciata conservata e parte crollata: e un profilo artistico semplificato."""
        if not params.get("ruined"):
            return height
        phase = angle % tau
        if .15*tau < phase < .70*tau:
            return height
        return height*(.54+.035*(int(phase*13)%3))

    base = Mesh("travertine-base", STONE)
    for i in range(bays):
        wall_segment(base,point,tau*i/bays,tau*(i+1)/bays,0,0,height*.04)
    yield base.finish()

    arena = Mesh("arena-hypogeum", (.52,.43,.29,1))
    center = frame.point(0, 0, .065)
    for i in range(96):
        a, b = tau*i/96, tau*(i+1)/96
        arena.triangle(center, point(a, arena_scale(a), .065), point(b, arena_scale(b), .065))
    yield arena.finish()
    # Il reticolo scuro richiama gli ipogei esposti; resta una decorazione del suolo.
    hypogeum = Mesh("hypogeum", DARK)
    for u in (-.22,-.11,0,.11,.22):
        a, b = frame.point(u,-.22,.10), frame.point(u,.22,.10)
        beam(hypogeum, a, b, max(.5, frame.b*.015))
    for v in (-.18,0,.18):
        beam(hypogeum, frame.point(-.28,v,.10), frame.point(.28,v,.10), max(.5,frame.b*.015))
    yield hypogeum.finish()
    for step in range(9):
        stands = Mesh(f"seating-{step}", (.66+step*.009,.57+step*.009,.43+step*.009,1))
        for i in range(96):
            a, b = tau*i/96, tau*(i+1)/96
            ia, ib = arena_scale(a), arena_scale(b)
            ra, rb = ia+(.93-ia)*step/9, ib+(.93-ib)*step/9
            sa, sb = ia+(.93-ia)*(step+1)/9, ib+(.93-ib)*(step+1)/9
            z, upper = height*(.06+step*.055), height*(.06+(step+1)*.055)
            stands.quad(point(a,ra,z), point(b,rb,z), point(b,sb,z), point(a,sa,z))
            stands.quad(point(a,sa,z), point(b,sb,z), point(b,sb,upper), point(a,sa,upper))
        yield stands.finish()
    for level in range(levels):
        mesh = Mesh(f"arcade-level-{level}", STONE)
        arcades(mesh, point, bays, height*(.04+.75*level/levels), height*.75/levels, cap)
        yield mesh.finish()
        cornice = Mesh(f"cornice-{level}", (.83,.76,.63,1))
        for i in range(bays):
            a, b = tau*i/bays, tau*(i+1)/bays
            z = height*(.04+.75*(level+1)/levels)
            wall_segment(cornice, point, a, b, z-.6, z-.6, min(z+.035, cap((a+b)/2)), .055)
        yield cornice.finish()
    attic = Mesh("remaining-attic", (.73,.65,.51,1))
    for i in range(bays):
        a, b = tau*i/bays, tau*(i+1)/bays
        wall_segment(attic, point, a, b, height*.79, height*.79, cap((a+b)/2), .04)
    yield attic.finish()
