"""Proiezione e arrotondamento delle geometrie OSM in metri locali."""
import math


class Projector:
    """lat/lon -> metri locali (approssimazione equirettangolare, ottima su ~500 m)."""

    def __init__(self, south, west, north, east):
        """Calcola origine, scala e dimensioni del riferimento metrico del chunk."""
        self.lat0, self.lon0 = south, west
        self.ky = 111132.0
        self.kx = 111320.0 * math.cos(math.radians((south + north) / 2))
        self.width = (east - west) * self.kx
        self.height = (north - south) * self.ky

    def __call__(self, lat, lon):
        """Proietta latitudine e longitudine in metri locali, arrotondando a dieci centimetri."""
        delta_lon = (lon - self.lon0 + 180.0) % 360.0 - 180.0
        return (round(delta_lon * self.kx, 1),
                round((lat - self.lat0) * self.ky, 1))

    def to_latlon(self, x, y):
        """Metri locali -> (latitudine, longitudine)."""
        lat = self.lat0 + y / self.ky
        lon = self.lon0 + x / self.kx
        return lat, lon
    
    def inside(self, pt):
        """Controlla se un punto in metri cade nel rettangolo del chunk di origine."""
        return 0 <= pt[0] <= self.width and 0 <= pt[1] <= self.height
