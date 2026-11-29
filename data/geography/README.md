# Cartografia e rilievo offline

- `natural-earth.json.gz`: coste, paesi e centri della cartografia mondiale.
- `settlements.json.gz`: integrazione dei centri abitati gia estratti da OSM.
- `italy.relief.npz`: quote ridotte italiane usate nelle viste alte.
- `world.relief.npz`: quote mondiali int16, 1441x721, griglia di 15 minuti d'arco,
  molto semplificate e filtrate. Circa 1.62 MiB su disco, 2 MB di quote in RAM.

Il globale e uno sfondo per la visualizzazione regionale/continentale; non ha
la precisione per strade, collisioni o terreno dettagliato a piedi. Le quote
italiane hanno priorita quando note. Solo Numpy serve al runtime. Il globo
colorato e preparato una volta sul worker e riusato dalla GPU durante il volo.

Fonte del globale: GMT IGPP Earth Relief / SRTM15+.
Documentazione: https://www.generic-mapping-tools.org/remote-datasets/earth-relief.html
Sorgente: https://static.generic-mapping-tools.org/server/earth/earth_relief/earth_relief_15m_g.grd
Il file originale scaricato e in `data/downloads/earth_relief_15m_g.grd`.
Il pacchetto NPZ registra URL e SHA-256 del sorgente.

Per rigenerare: `python world-builder/prepare_global_relief.py --download`.
Il comando di preparazione richiede h5py; il gioco non lo importa. Si puo anche
usare `--source FILE` senza rete. `--reader-folder` permette un lettore installato
in una cartella temporanea invece che nell'ambiente del gioco.
