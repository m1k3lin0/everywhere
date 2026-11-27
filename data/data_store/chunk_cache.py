"""Cache eliminabile dei chunk derivati; il dataset sorgente non viene toccato."""

import json
from pathlib import Path
import time
import zlib
import re


class GeneratedCache:
    def __init__(self, root, dataset_id, max_bytes=256 * 1024**2, max_days=30):
        """Imposta namespace, quota e scadenza della cache compressa, separata dai dati permanenti."""
        self.root = Path(root).resolve()
        self.dataset_id = dataset_id
        if not re.fullmatch(r"[0-9a-f]{32}", dataset_id):
            raise ValueError("Identificativo dataset non valido")
        self.max_bytes, self.max_days = max_bytes, max_days
        if max_bytes <= 0 or max_days <= 0:
            raise ValueError("Quota e scadenza devono essere positive")

    def path(self, tile):
        """Deriva il percorso del chunk dall'ID del dataset e dalla tile z/x/y."""
        z, x, y = tile
        return self.root / self.dataset_id / str(z) / str(x) / f"{y}.chunk"

    def get(self, tile):
        """Decomprime il chunk e aggiorna l'accesso; restituisce None se manca o e corrotto."""
        path = self.path(tile)
        if not path.is_file():
            return None
        try:
            chunk = json.loads(zlib.decompress(path.read_bytes()))
            if (chunk["z"], chunk["x"], chunk["y"]) != tuple(tile):
                return None
            path.touch()
            return chunk
        except (OSError, ValueError, KeyError, TypeError, zlib.error):
            return None

    def put(self, tile, chunk):
        """Scrive il chunk compresso con sostituzione atomica e poi applica la quota della cache."""
        path = self.path(tile)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(zlib.compress(json.dumps(
            chunk, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
        ).encode(), 9))
        temporary.replace(path)
        return self.prune()

    def prune(self):
        """Elimina dati derivati scaduti o meno recenti finche la cache rispetta la quota, senza toccare i sorgenti."""
        files = []
        for pattern in ("*/*/*/*.chunk", "*/*/*/*.tmp"):
            for path in self.root.glob(pattern):
                if not path.resolve().is_relative_to(self.root):
                    continue
                stat = path.stat()
                files.append((stat.st_mtime, path, stat.st_size))
        total = sum(size for _, _, size in files)
        removed = 0
        cutoff = time.time() - self.max_days * 86400
        for accessed, path, size in sorted(files):
            if total <= self.max_bytes and accessed >= cutoff and path.suffix != ".tmp":
                continue
            path.unlink(missing_ok=True)
            total -= size
            removed += 1
            parent = path.parent
            while parent != self.root and parent.is_relative_to(self.root):
                try:
                    parent.rmdir()
                except OSError:
                    break
                parent = parent.parent
        return {"bytes": max(0, total), "removed": removed, "limit_bytes": self.max_bytes}
