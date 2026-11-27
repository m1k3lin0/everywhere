"""Catalogo estensibile: identita verificate e archetipi per gli altri monumenti."""

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import unicodedata


@dataclass(frozen=True)
class LandmarkAppearance:
    """Ricetta neutrale e immutabile; il backend decide come disegnarla."""
    key: str
    model: str
    parameters: tuple[tuple[str, object], ...] = ()
    identity_source: str = "tags"
    evidence: tuple[str, ...] = ()
    confidence: str = "explicit"

    def parameter(self, name, default=None):
        """Legge un parametro senza esporre dizionari modificabili nello snapshot."""
        return dict(self.parameters).get(name, default)

    def document(self):
        """Serializza la ricetta come JSON utilizzabile anche da altri motori."""
        return {"version": 1, "key": self.key, "model": self.model,
                "parameters": dict(self.parameters), "identity_source": self.identity_source,
                "evidence": list(self.evidence), "confidence": self.confidence}


def normalized_name(value):
    """Normalizza accenti e spazi per confrontare nomi completi, mai sottostringhe."""
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", value or "").casefold()
                            if not unicodedata.combining(c)).split())


class LandmarkCatalog:
    """Associa identita a ricette; una voce nuova non richiede modifiche al parser."""

    def __init__(self, path=None, *, use_presets=True):
        """Carica e controlla il catalogo locale, senza richieste a Wikidata."""
        self.use_presets = use_presets
        self.entries = ()
        self.by_wikidata,self.by_name = {},{}
        if not use_presets:
            return  # Il riconoscimento automatico non richiede nemmeno il file del catalogo.
        path = Path(path or Path(__file__).with_name("catalog.json"))
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("version") != 1:
            raise ValueError("Versione del catalogo monumenti non supportata")
        self.entries = tuple(document["entries"])
        self.use_presets = use_presets
        self.by_wikidata, self.by_name = {}, {}
        seen = set()
        for entry in self.entries:
            if entry["key"] in seen or entry["height"] <= 0 or min(entry["width"], entry["depth"]) <= 0:
                raise ValueError("Voce del catalogo monumenti non valida o duplicata")
            seen.add(entry["key"])
            for identity in entry.get("wikidata", []):
                if identity in self.by_wikidata:
                    raise ValueError("Identificativo Wikidata duplicato nel catalogo")
                self.by_wikidata[identity] = entry
            for name in entry.get("names", []):
                self.by_name[normalized_name(name)] = entry

    def identify(self, feature):
        """Preferisce Wikidata; i nomi sono ammessi solo per edifici storici senza un altro ID."""
        if not self.use_presets:
            return None
        identity = feature.get("wikidata")
        if identity:
            return self.by_wikidata.get(identity)
        historical = feature.get("landmark") or feature.get("historic")
        if historical and (feature.get("type") or feature.get("is_building")):
            return self.by_name.get(normalized_name(feature.get("name")))
        return None

    def resolve(self, feature):
        """Sceglie un modello dedicato o un archetipo, senza inventare l'identita di un luogo."""
        from .inference import infer_style
        automatic = infer_style(feature)
        if feature.get("parts") and automatic:
            return LandmarkAppearance("auto."+automatic.model,automatic.model,automatic.parameters,
                                      "osm_tags",automatic.evidence,automatic.confidence)
        entry = self.identify(feature)
        if entry:
            source = "wikidata" if feature.get("wikidata") else "name"
            return LandmarkAppearance(entry["key"], entry["model"],
                                      tuple(sorted(entry.get("parameters", {}).items())), source)
        if automatic:
            source = "geometry" if automatic.confidence == "heuristic" else "osm_tags"
            return LandmarkAppearance("auto."+automatic.model,automatic.model,automatic.parameters,
                                      source,automatic.evidence,automatic.confidence)
        return None


@lru_cache(maxsize=2)
def default_catalog(use_presets=False):
    """Riusa il catalogo del processo; le modifiche al JSON si caricano al riavvio."""
    return LandmarkCatalog(use_presets=use_presets)
