"""Geometrie E7 con differenze, interi varint e compressione zlib."""

import zlib

SCALE = 10_000_000


def _write(buffer, value):
    """Aggiunge un intero non negativo al buffer usando la codifica varint."""
    if value < 0:
        raise ValueError("Varint negativo")
    while value >= 128:
        buffer.append((value & 127) | 128)
        value >>= 7
    buffer.append(value)


def _read(iterator):
    """Legge un varint e segnala dati troncati o interi troppo lunghi."""
    value = shift = 0
    for byte in iterator:
        value |= (byte & 127) << shift
        if byte < 128:
            return value
        shift += 7
        if shift > 63:
            raise ValueError("Geometria varint non valida")
    raise ValueError("Geometria troncata")


def encode_paths(paths):
    """Quantizza i percorsi geografici in E7 e comprime differenze varint e numero di punti."""
    buffer = bytearray()
    _write(buffer, len(paths))
    for path in paths:
        _write(buffer, len(path))
        previous = [0, 0]
        for point in path:
            for axis in range(2):
                value = round(point[axis] * SCALE)
                delta = value - previous[axis]
                _write(buffer, 2 * delta if delta >= 0 else -2 * delta - 1)
                previous[axis] = value
    return zlib.compress(bytes(buffer), 9)


def decode_paths(data):
    """Ricostruisce percorsi e coordinate geografiche dalla codifica binaria compressa."""
    iterator = iter(zlib.decompress(data))
    paths = []
    for _ in range(_read(iterator)):
        path, previous = [], [0, 0]
        for _ in range(_read(iterator)):
            point = []
            for axis in range(2):
                value = _read(iterator)
                previous[axis] += value // 2 if value % 2 == 0 else -(value // 2) - 1
                point.append(previous[axis] / SCALE)
            path.append(tuple(point))
        paths.append(path)
    return paths


def in_ring(point, ring):
    """Verifica se il punto e nell'anello, considerando incluso anche il suo bordo."""
    x, y = point
    inside = False
    for a, b in zip(ring, (*ring[1:], ring[0])):
        cross = (x - a[0]) * (b[1] - a[1]) - (y - a[1]) * (b[0] - a[0])
        if (abs(cross) < 1e-12 and min(a[0], b[0]) - 1e-12 <= x <= max(a[0], b[0]) + 1e-12
                and min(a[1], b[1]) - 1e-12 <= y <= max(a[1], b[1]) + 1e-12):
            return True
        if (a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]:
            inside = not inside
    return inside


def in_polygon(point, paths):
    """Verifica il punto nell'anello esterno ed esclude tutti gli anelli interni."""
    return bool(paths) and in_ring(point, paths[0]) and not any(in_ring(point, r) for r in paths[1:])
