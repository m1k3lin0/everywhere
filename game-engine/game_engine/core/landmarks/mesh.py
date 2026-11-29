"""Primitive e riferimento locale per modelli adattati all'impronta reale."""

from dataclasses import dataclass
from math import atan2, cos, sin, hypot, tau, sqrt
from bisect import bisect_right

from game_engine.core.visual_theme import LANDMARK_STONE as STONE,LANDMARK_PALE as PALE,LANDMARK_DARK as DARK


@dataclass(frozen=True)
class MeshPart:
    """Gruppo di triangoli e materiale base, traducibile in qualsiasi motore 3D."""
    name: str
    faces: tuple
    color: tuple = STONE


class Mesh:
    """Accumulatore di triangoli, usato soltanto durante la generazione del modello."""

    def __init__(self, name, color=STONE):
        """Inizializza un gruppo con nome, colore e una lista temporanea di facce."""
        self.name, self.color, self.faces = name, color, []

    def triangle(self, a, b, c):
        """Aggiunge un triangolo con coordinate in metri della scena."""
        self.faces.append((a, b, c))

    def quad(self, a, b, c, d):
        """Suddivide un quadrilatero in due triangoli con orientamento coerente."""
        self.faces.extend(((a, b, c), (a, c, d)))

    def prism(self, ring, bottom, top, cap=True):
        """Estrude un piccolo poligono convesso; i cappelli usano un ventaglio di triangoli."""
        for a, b in zip(ring, (*ring[1:], ring[0])):
            self.quad((*a, bottom), (*b, bottom), (*b, top), (*a, top))
        if cap:
            for i in range(1, len(ring) - 1):
                self.triangle((*ring[0], top), (*ring[i], top), (*ring[i + 1], top))

    def finish(self):
        """Congela le facce del gruppo per passarle all'adattatore grafico."""
        return MeshPart(self.name, tuple(self.faces), self.color)


def sample_ring(ring, count=128):
    """Campiona il perimetro uniformemente, evitando assi distorti da vertici OSM irregolari."""
    edges = list(zip(ring, (*ring[1:], ring[0])))
    distances = [0]
    for a, b in edges:
        distances.append(distances[-1] + hypot(b[0]-a[0], b[1]-a[1]))
    if distances[-1] <= 0:
        raise ValueError("Impronta del monumento degenerata")
    result = []
    for i in range(count):
        distance = i * distances[-1] / count
        j = min(len(edges)-1, bisect_right(distances, distance)-1)
        a, b = edges[j]
        t = (distance-distances[j]) / max(1e-9, distances[j+1]-distances[j])
        result.append((a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t))
    return result


@dataclass(frozen=True)
class FootprintFrame:
    """Assi principali e dimensioni dell'impronta; il modello segue rotazione e ricentramento."""
    cx: float
    cy: float
    angle: float
    a: float
    b: float

    @classmethod
    def fit(cls, ring):
        """Stima gli assi con PCA del perimetro, poi misura gli ingombri lungo gli assi."""
        points = sample_ring(ring)
        mx, my = (sum(p[i] for p in points)/len(points) for i in (0, 1))
        xx = sum((x-mx)**2 for x, y in points)
        yy = sum((y-my)**2 for x, y in points)
        xy = sum((x-mx)*(y-my) for x, y in points)
        if abs(xy) < 1e-9*max(1,xx+yy):
            xy = 0.0
        angle = .5*atan2(2*xy, xx-yy)
        if hypot(xx-yy,2*xy) < .03*max(1,xx+yy):
            # Un cerchio non ha un asse preferito: non deve ruotare per gli errori
            # numerici del ricentramento. Per i quadrati segue invece un lato reale.
            from shapely.geometry import Polygon
            poly = Polygon(ring)
            rectangle = poly.minimum_rotated_rectangle
            if poly.area/max(1e-9,rectangle.area) > .9:
                corners = list(rectangle.exterior.coords)[:-1]
                a,b = max(zip(corners,(*corners[1:],corners[0])),key=lambda pair:hypot(pair[1][0]-pair[0][0],pair[1][1]-pair[0][1]))
                angle = atan2(b[1]-a[1],b[0]-a[0]) % (tau/4)
                if min(angle, abs(angle-tau/4)) < 1e-8:
                    angle = 0
            else:
                angle = 0
        c, s = cos(angle), sin(angle)
        xs = [(x-mx)*c+(y-my)*s for x, y in ring]
        ys = [-(x-mx)*s+(y-my)*c for x, y in ring]
        u, v = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
        return cls(mx+u*c-v*s, my+u*s+v*c, angle,
                   max(.1, (max(xs)-min(xs))/2), max(.1, (max(ys)-min(ys))/2))

    def point(self, u, v, z=0):
        """Trasforma coordinate normalizzate del modello in metri nel mondo."""
        c, s = cos(self.angle), sin(self.angle)
        return self.cx+u*self.a*c-v*self.b*s, self.cy+u*self.a*s+v*self.b*c, z

    def local(self, x, y):
        """Riporta un punto del mondo sugli assi normalizzati dell'impronta."""
        c, s = cos(self.angle), sin(self.angle)
        return ((x-self.cx)*c+(y-self.cy)*s)/self.a, (-(x-self.cx)*s+(y-self.cy)*c)/self.b


def ray_scale(frame, ring, angle, default=1):
    """Trova il bordo reale lungo un raggio: le arcate non usano un ovale scollegato da OSM."""
    x, y, _ = frame.point(cos(angle), sin(angle))
    dx, dy = x-frame.cx, y-frame.cy
    scales = []
    for a, b in zip(ring, (*ring[1:], ring[0])):
        ex, ey = b[0]-a[0], b[1]-a[1]
        cross = dx*ey-dy*ex
        if abs(cross) < 1e-9:
            continue
        ax, ay = a[0]-frame.cx, a[1]-frame.cy
        t, u = (ax*ey-ay*ex)/cross, (ax*dy-ay*dx)/cross
        if t > 0 and -1e-8 <= u <= 1+1e-8:
            scales.append(t)
    return min(scales, default=default)


def circle(cx, cy, radius, count=24):
    """Crea un anello circolare per colonne, torri e basamenti."""
    return [(cx+cos(tau*i/count)*radius, cy+sin(tau*i/count)*radius) for i in range(count)]


def footprint_roof(mesh, building, height):
    """Triangola il tetto reale senza riempire cortili o parti esterne all'impronta."""
    from shapely.geometry import Polygon
    from shapely.ops import triangulate
    poly = Polygon(building.outer, building.holes)
    for tri in triangulate(poly):
        if poly.covers(tri):
            points = list(tri.exterior.coords)[:3]
            mesh.triangle(*( (x, y, height(x, y) if callable(height) else height) for x, y in points))


def footprint_walls(mesh, building, height):
    """Estrude i bordi OSM mantenendo aperti i cortili; non cambia le collisioni."""
    for ring in (building.outer, *building.holes):
        mesh.prism(list(ring), 0, height, cap=False)


def dome(mesh, cx, cy, radius, bottom, height, *, oculus=False, sides=32):
    """Genera una cupola a fasce, lasciando l'apertura sommitale se richiesta."""
    maximum = 1.43 if oculus else tau/4
    for row in range(8):
        p, q = maximum*row/8, maximum*(row+1)/8
        for i in range(sides):
            a, b = tau*i/sides, tau*(i+1)/sides
            mesh.quad((cx+radius*cos(p)*cos(a), cy+radius*cos(p)*sin(a), bottom+height*sin(p)),
                      (cx+radius*cos(p)*cos(b), cy+radius*cos(p)*sin(b), bottom+height*sin(p)),
                      (cx+radius*cos(q)*cos(b), cy+radius*cos(q)*sin(b), bottom+height*sin(q)),
                      (cx+radius*cos(q)*cos(a), cy+radius*cos(q)*sin(a), bottom+height*sin(q)))


def beam(mesh, a, b, width):
    """Crea una trave tridimensionale fra due punti per le strutture a traliccio."""
    dx, dy, dz = (b[i]-a[i] for i in range(3))
    length = sqrt(dx*dx+dy*dy+dz*dz)
    if length < 1e-8:
        return
    side = hypot(dx, dy)
    u = (-dy/side, dx/side, 0) if side > 1e-8 else (1, 0, 0)
    v = (dy*u[2]-dz*u[1], dz*u[0]-dx*u[2], dx*u[1]-dy*u[0])
    v = tuple(x/length for x in v)
    rings = [[tuple(p[i]+(u[i]*x+v[i]*y)*width/2 for i in range(3))
              for x, y in ((-1,-1),(1,-1),(1,1),(-1,1))] for p in (a, b)]
    rings = [[(x,y,max(0,z)) for x,y,z in ring] for ring in rings]
    for i in range(4):
        j = (i+1)%4
        mesh.quad(rings[0][i], rings[0][j], rings[1][j], rings[1][i])
    mesh.quad(*rings[1])
