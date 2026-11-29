# Pacchetti geografici preparati

## Uso

Dalla cartella principale del progetto:

```powershell
.\venv\Scripts\python.exe world-builder/prepare_area.py --name san-giovanni-rotondo-demo --lat 41.70643 --lon 15.72770 --radius-km 0.5 --diagnostics
```

Il raggio e metrico e seleziona un cerchio. Lo script prima riusa/scarica le
sorgenti, poi indicizza il PBF se necessario, prepara i DEM e i modelli comuni,
quindi elabora i chunk. Mostra progresso, tempo trascorso ed ETA stimata per la
fase corrente; nelle fasi senza un totale noto mostra attivita e tempo, senza
inventare una percentuale. Alla fine avvia il gioco sul pacchetto pubblicato.

Il PBF nazionale gia scaricato viene riutilizzato anche per una piccola area:
non si scarica di nuovo l'Italia e non la si elabora interamente. Se il PBF manca,
lo script scarica l'estratto Geofabrik scelto con checksum e ripresa del download.
`--region sud` sceglie un estratto piu piccolo; `--dataset FILE` usa un
altro descrittore PBF gia registrato. I DEM mancanti sono scaricati nella fase
esplicita di preparazione; i dati originali restano in `data/downloads` e
`data/elevation`. `--flat` esclude l'altimetria se si vuole una prova senza DEM.

Avvio diretto del risultato:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --package data/prepared/san-giovanni-rotondo-demo --diagnostics
```

Non servono `--terrain`, coordinate o percorsi ai sorgenti: partenza e quote sono
nel pacchetto. `--lat` e `--lon` sul client consentono un'altra partenza interna.
I tasti restano 1 piedi, 2 elicottero, 3 aereo, 4 barca, 5 linea, 6 razzo;
Spazio accelera. La discesa fuori dal pacchetto e rifiutata.

## Opzioni e ripresa

- `--no-play`: termina dopo la preparazione, senza aprire una finestra.
- `--no-download`: richiede sorgenti gia presenti e segnala quelle mancanti.
- `--plan`: conta i chunk senza elaborarli; con `--no-download` non scarica dati.
- `--output CARTELLA`: sceglie il percorso del pacchetto.
- `--bbox SUD OVEST NORD EST`: seleziona un rettangolo geografico.
- `--all`: seleziona tutta la copertura del dataset, inclusi i suoi margini costieri.
- `--force`: ricompila i chunk anche se gia presenti; permette una revisione con dati o ricette nuovi.

Esempio piu ampio, mantenendo la piccola demo:

```powershell
.\venv\Scripts\python.exe world-builder/prepare_area.py --name sgr-2km --lat 41.70643 --lon 15.72770 --radius-km 2 --no-play
```

Pianificare l'Italia prima di lanciare un lavoro nazionale:

```powershell
.\venv\Scripts\python.exe world-builder/prepare_area.py --name italia --all --plan --no-play --no-download
```

Il numero di chunk, il tempo e lo spazio dipendono dalla copertura. La fase
nazionale non e stata eseguita e non c'e ancora una misura nazionale affidabile.
Il prototipo conserva sia il formato neutrale sia il derivato Panda3D; il formato
di distribuzione definitivo verra scelto nella fase del nuovo renderer.

Ctrl+C conserva i chunk finalizzati. Ripetere lo stesso comando senza `--force`
li riusa e riparte dai mancanti. Una tile e registrata solo dopo la scrittura
completa dei suoi file. Anche una libreria condivisa interrotta viene completata.
Il manifest viene pubblicato solo al termine; un pacchetto completo precedente
resta referenziato fino al completamento di una revisione nuova.
Sorgenti, ricette o asset cambiati richiedono un nuovo nome oppure `--force`.
In caso di corruzione, `--force` permette di ricostruire anche file della stessa
lunghezza. I pacchetti sono permanenti e separati dalle cache eliminabili.

## Contenuto e portabilita

```text
NOME/
  manifest.json
  indexes/ID.sqlite
  assets/ID/
    shared_models.json.gz
    model-keys.json
    panda-models.bamz
    *.png
  tiles/ID/X/Y.npz
  tiles/ID/X/Y.bamz
  geography/
  .work/
```

Il manifest contiene versione, copertura geografica, partenza, ID della
preparazione, indice, libreria asset e versione Panda3D. I percorsi sono relativi:
la cartella puo essere spostata insieme al gioco. Non dipende da percorsi assoluti
di PBF, HGT o cache. I dati geografici leggeri gia disponibili sono copiati in
`geography`; non sono una seconda copia del PBF.

SQLite ha una riga per tile z/x/y e usa accessi indicizzati. I dati fisici sono
JSON compressi: impronte, altezze, strade, acqua, aperture, barriere gia ritagliate
e profili preparati degli imbocchi di ponti/gallerie. Non sono oggetti Python
serializzati con pickle. La preparazione tiene in RAM solo un contesto limitato,
anche quando l'area selezionata e grande.

Il catalogo `shared_models.json.gz` contiene mesh numeriche riutilizzabili per
case, piante e arredi. Non vengono duplicate per ogni oggetto del mondo.
La scelta della variante e stabile per edificio/posizione, cosi una ricarica non
cambia casualmente l'aspetto delle stesse case.

Ogni NPZ usa array Numpy senza pickle:

| Campo | Tipo | Significato |
| --- | --- | --- |
| positions | float32 N x 3 | Vertici statici locali in metri |
| colors | uint8 N x 4 | Colori RGBA dei vertici |
| uvs | float32 N x 2 | Coordinate delle texture |
| indices | uint32 | Indici di triangoli o linee |
| draws_json | stringa JSON | Gruppi, tipo primitiva, texture e trasparenza |
| clip_bounds | float64 x 4 | Ritaglio della tile: sinistra, basso, destra, alto |
| instances | float32 M x 9 | Posa, dimensioni e tinta delle istanze condivise |
| instance_models | uint16 M | Indice in model-keys.json |
| terrain_xs / terrain_ys | float64 | Assi della griglia altimetrica gia campionata |
| terrain_heights | float32 | Quote assolute, solo nei pacchetti con terreno |

Ogni istanza occupa 38 byte numerici prima della compressione: nove float32 e
un indice uint16. La riga e `x, y, z, ax, ay, bx, by, altezza, tinta`; i vettori
`a` e `b` descrivono orientamento e scala XY. Per le piante la scala verticale
moltiplica il modello; per le case il modello e normalizzato e diventa l'altezza
reale/default gia classificata. `tinta` e il moltiplicatore luminoso del terreno.
X cresce verso est, Y verso nord, Z e la quota in metri. Il riferimento WGS84
si ricava dalla tile del record fisico. Le tile confinanti condividono la stessa
griglia geografica DEM: le quote non vengono ricampionate al movimento.

I gruppi statici possono estendersi oltre il riquadro della tile: il frontend
applica `clip_bounds` per evitare copie visibili sui bordi. Alberi/arredi sono
assegnati a una sola tile e conservano la sagoma intera al bordo. Un importatore
Godot dovra preservare questa regola, i materiali e il sistema di coordinate.

I BAM compressi sono esclusivamente l'adattamento del frontend Panda3D: geometria
statica gia compilata e libreria comune gia pronta. Le case, piante e gli arredi
sono posizionati con trasformazioni; il runtime non genera le loro mesh. L'NPZ,
il catalogo e SQLite restano disponibili per un futuro importatore Godot.
Non e ancora incluso un importatore Godot in questa fase.

## Moduli e verifiche

- `world_builder/area_build.py`: orchestrazione e preparazione geografica.
- `world_builder/progress.py`: avanzamento terminale e heartbeat.
- `data_store/area_package.py`: indice permanente e percorsi relativi.
- `world_builder/prepared.py`: codec neutrale e provider in sola lettura.
- `game_engine/core/prepared_scene.py`: allineamento, copia delle quote e indici fisici.
- `rendering/panda3d/area_compile.py`: compilazione offline dell'adattamento attuale.
- `rendering/panda3d/prepared.py`: lettura dei file pronti e istanze condivise.

Durante il gioco restano letture dal disco, trasformazioni, ricostruzione degli
indici di ricerca per le collisioni e rendering. Parsing OSM, classificazione,
triangolazione, distribuzione della vegetazione e campionamento degli HGT sono
spostati alla preparazione. I controlli automatici verificano ripresa, asset
mancanti, portabilita, quote sui bordi e lettura senza richiamare i generatori.

## Prova eseguita

La demo `san-giovanni-rotondo-demo`, raggio 500 m, contiene otto chunk e 997
edifici unici nella scena caricata. I file specifici delle tile, compresi formato
neutrale e adattamento Panda3D, pesano circa 15.3 MiB; libreria e cartografia
condivisa sono aggiuntive. La ripetizione della preparazione ha riportato
`0 nuovi, 8 riusati`. Una prova fuori schermo ha caricato la demo con rete,
PBF, lettura HGT e generatori di mesh esplicitamente bloccati, verificando anche
collisioni e cambi di mezzo. Queste sono misure di una demo urbana, non una
stima delle dimensioni dell'Italia intera.
