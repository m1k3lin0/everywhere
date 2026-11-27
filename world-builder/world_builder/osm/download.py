"""Download esplicito, riprendibile e verificato degli estratti Geofabrik."""
from hashlib import md5
import json
from pathlib import Path
import time

def download(url, destination, *, refresh=False, checksum=None):
    """Riuso locale, download streaming e ripresa solo con un validatore HTTP."""
    import requests
    destination = Path(destination)
    if destination.is_file() and not refresh:
        print(f"[locale] {destination}", flush=True)
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    metadata_path = partial.with_suffix(partial.suffix + ".json")
    metadata = {}
    if metadata_path.exists():
        try:
            metadata = json.loads(metadata_path.read_text())
        except ValueError:
            pass
    offset = partial.stat().st_size if partial.exists() and not refresh else 0
    headers = {"User-Agent": "pixel-world-builder/offline-dataset/1.0", "Accept-Encoding": "identity"}
    validator = metadata.get("validator") if metadata.get("url") == url else None
    if offset and validator:
        headers.update(Range=f"bytes={offset}-", **{"If-Range": validator})
    else:
        offset = 0
    print(f"[download] {url}", flush=True)
    with requests.get(url, headers=headers, stream=True, timeout=(15, 120)) as response:
        response.raise_for_status()
        if response.status_code != 206:
            offset = 0
        elif not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
            raise RuntimeError("Risposta HTTP Range incoerente; il file completo non e stato modificato")
        metadata_path.write_text(json.dumps({"url": url, "validator": response.headers.get("ETag")
                                            or response.headers.get("Last-Modified")}), encoding="utf-8")
        total = offset + int(response.headers.get("Content-Length", 0))
        received, last = offset, time.monotonic()
        with partial.open("ab" if offset else "wb") as output:
            for block in response.iter_content(1024 * 1024):
                if not block:
                    continue
                output.write(block)
                received += len(block)
                if time.monotonic() - last > 5:
                    print(f"  {received / 1024**2:.0f}/{total / 1024**2:.0f} MiB", flush=True)
                    last = time.monotonic()
    if total and received != total:
        raise RuntimeError("Download incompleto; ripeti il comando per riprendere")
    if checksum:
        digest = md5()
        with partial.open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != checksum:
            raise RuntimeError("Checksum MD5 errato: il file .part non e stato pubblicato; riprova con --refresh")
    partial.replace(destination)
    metadata_path.unlink(missing_ok=True)
    return destination
