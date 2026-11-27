"""Coordinate del formato dataset: griglia slippy e metri locali."""

from dataclasses import dataclass
from math import asinh, atan, cos, degrees, isfinite, pi, radians, sinh, tan

MAX_LATITUDE = degrees(atan(sinh(pi)))


def tile_at(lat, lon, z=16):
    """Converte coordinate WGS84 nella tile slippy, validando latitudine e longitudine."""
    if not isfinite(lat) or not -MAX_LATITUDE <= lat <= MAX_LATITUDE:
        raise ValueError(f"Latitudine supportata: +/-{MAX_LATITUDE:.5f} gradi")
    if not isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError("Longitudine supportata: -180..180")
    n = 2 ** z
    return z, int((lon + 180) / 360 * n) % n, min(n - 1, max(0, int((1 - asinh(tan(radians(lat))) / pi) / 2 * n)))


def tile_bounds(tile):
    """Restituisce i limiti sud, ovest, nord ed est di una tile in gradi."""
    z, x, y = tile
    n = 2 ** z
    return (degrees(atan(sinh(pi * (1 - 2 * (y + 1) / n)))), x / n * 360 - 180,
            degrees(atan(sinh(pi * (1 - 2 * y / n)))), (x + 1) / n * 360 - 180)


def neighbors(tile, radius=1):
    """Elenca il vicinato della tile, avvolgendo est e ovest all'antimeridiano."""
    z, x, y = tile
    n = 2 ** z
    return tuple((z, (x + dx) % n, y + dy)
                 for dy in range(-radius, radius + 1) if 0 <= y + dy < n
                 for dx in range(-radius, radius + 1))


@dataclass(frozen=True)
class GeoFrame:
    tile: tuple[int, int, int]
    lat: float
    lon: float
    kx: float
    ky: float = 111132.0

    @classmethod
    def for_tile(cls, tile):
        """Crea il riferimento locale della tile con origine a sud-ovest e scala in metri."""
        south, west, north, _ = tile_bounds(tile)
        return cls(tuple(tile), south, west, 111320 * cos(radians((south + north) / 2)))

    def project(self, lat, lon):
        """Converte latitudine e longitudine in metri est/nord rispetto a questa origine."""
        return ((lon - self.lon + 180) % 360 - 180) * self.kx, (lat - self.lat) * self.ky

    def geographic(self, x, y):
        """Converte i metri locali in latitudine e longitudine normalizzata."""
        return self.lat + y / self.ky, (self.lon + x / self.kx + 180) % 360 - 180

    def bounds_for(self, tile):
        """Esprime il rettangolo di una tile nel riferimento locale corrente."""
        south, west, north, east = tile_bounds(tile)
        return (*self.project(south, west), *self.project(north, east))
