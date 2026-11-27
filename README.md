# Mondo OSM e gioco dall'alto

Il progetto costruisce un mondo esplorabile dai dati OpenStreetMap scaricati sul
disco. Il client attuale usa Panda3D, una visuale verticale pixelata e un puntino
che si muove rispettando le collisioni degli edifici.

Il mondo usa solo il dataset locale: nessuna richiesta Overpass durante il gioco.
Una partenza fuori dalla copertura del dataset viene rifiutata prima di aprire la
finestra. La mappa avanza caricando i chunk vicini e ricentrando le coordinate.

## Struttura

```text
everywhere/
├── world-builder/
│   ├── manage.py                  Comandi pubblici per i dati del mondo
│   ├── worker.py                  Processo annullabile per generare un settore
│   ├── world_builder/
│   │   ├── models.py              Edifici, strade, superfici e scena immutabile
│   │   ├── geo.py                 Lat/lon, tile e riferimento metrico comune
│   │   ├── projection.py          Proiezione delle geometrie OSM
│   │   ├── scene.py               Allineamento e deduplicazione dei chunk
│   │   ├── coverage.py            Copertura e bordi esterni caricati
│   │   ├── provider.py            Sorgente + cache, dietro un'interfaccia comune
│   │   ├── streaming.py           Prefetch, worker e preparazione degli snapshot
│   │   ├── settings.py            Raggio di caricamento e intervallo di riprova
│   │   ├── contracts.py           Contratti di sorgenti e provider sostituibili
│   │   ├── landmarks/             Catalogo e riconoscimento dei monumenti
│   │   ├── osm/
│   │   │   ├── download.py        Download esplicito, checksum e ripresa
│   │   │   ├── blocks.py          Lettura dei blocchi PBF
│   │   │   ├── index.py           Indice persistente e accesso diretto ai blocchi
│   │   │   ├── parser.py          Livelli OSM, archetipi e altezze di default
│   │   │   ├── importer.py        Conversione del solo estratto locale
│   │   │   └── sector.py          Estrazione e generazione di un settore
│   │   ├── sources/               Adattatori PBF locale e settore elaborato
│   │   └── cli/prepare.py         Implementazione dei comandi di manage.py
│   └── tests/                     Test del mondo e piccoli fixture OSM
├── game-engine/
│   ├── play.py                    Avvio del gioco
│   ├── game_engine/
│   │   ├── cli.py                 Composizione del provider e del frontend
│   │   ├── core/
│   │   │   ├── player.py          Giocatore, occupazione e spawn sicuro
│   │   │   ├── collision.py       Collisioni continue e scorrimento lungo i muri
│   │   │   ├── session.py         Simulazione indipendente dalla finestra
│   │   │   ├── contracts.py       Interfacce di fisica e frontend
│   │   │   └── landmarks/         Mesh dei monumenti indipendenti da Panda3D
│   │   └── rendering/panda3d/     Tutte le dipendenze dal motore grafico attuale
│   ├── assets/textures/           PNG sostituibili per tetti, strade e superfici
│   └── tests/                     Test di simulazione, camera e geometrie
├── data/
│   ├── data_store/
│   │   ├── paths.py               Unico punto per i percorsi dei dati
│   │   ├── settings.py            Quote di disco e memoria
│   │   ├── chunk_cache.py         Cache compressa, scadenza e pulizia
│   │   ├── memory.py              LRU riusabile per chunk, blocchi e attributi
│   │   ├── codec.py               Codifica binaria compressa delle geometrie
│   │   └── contracts.py           Interfaccia per sostituire la cache
│   ├── downloads/                 PBF, GeoJSON e indice persistente
│   ├── datasets/                  Descrittori .world.json
│   ├── cache/chunks/              Chunk derivati compressi
│   ├── cache/sectors/             Soli settori visitati gia convertiti
│   ├── exports/                   Eventuali scene JSON esportate
│   └── tests/                     Test della gestione della memoria
├── bootstrap.py                   Import dei tre pacchetti senza installazione
├── run_tests.py                   Unico comando per i test
└── requirements.txt               Dipendenze del progetto
```

I nomi delle tre cartelle principali hanno il trattino; i pacchetti Python al loro
interno usano l'underscore. `bootstrap.py` configura gli import solo nei punti di
avvio. I moduli del mondo e della simulazione non importano Panda3D.

## Avvio rapido

Esegui dalla cartella `everywhere`, usando il virtualenv esistente:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe game-engine/play.py --lat 41.70643 --lon 15.72770
```

Le coordinate predefinite sono San Giovanni Rotondo. Il PBF Italia, il suo indice
e le cache gia pronte sono stati trasferiti sotto `data`: non serve riscaricare o
reindicizzare i file esistenti. Gli script risolvono i percorsi dal progetto,
indipendentemente dalla cartella di lavoro impostata nell'IDE.
Nell'IDE seleziona `game-engine/play.py` come script e il Python del virtualenv.

Comandi: WASD/frecce per muoversi, Shift per il turbo, rotella o PagSu/PagGiu per
lo zoom, R per ripristinarlo, P per alternare la pixelatura, T per materiali e
dettagli, V per controllare che la posizione sia libera, Esc per uscire.

## Preparare un dataset

```powershell
.\venv\Scripts\python.exe world-builder/manage.py list
.\venv\Scripts\python.exe world-builder/manage.py prepare italy
.\venv\Scripts\python.exe world-builder/manage.py index
```

`prepare` scarica il PBF e il GeoJSON di Geofabrik se mancanti, verifica il checksum
del nuovo download e registra `data/datasets/italy.world.json`. Non converte il
paese. Senza argomenti `manage.py` mostra un menu di scelta.

`index` legge il PBF una volta per costruire il sidecar `.windex.sqlite`. Ripetere
il comando riusa l'indice. Il PBF resta necessario: l'indice contiene posizioni di
blocchi e riferimenti, senza duplicare tutte le geometrie.

Per il PBF gia scaricato, senza usare la rete:

```powershell
.\venv\Scripts\python.exe world-builder/manage.py prepare italy --input data/downloads/italy.osm.pbf --coverage data/downloads/italy.geojson
```

Per un altro estratto, ad esempio il Sud:

```powershell
.\venv\Scripts\python.exe world-builder/manage.py prepare sud
.\venv\Scripts\python.exe world-builder/manage.py index --dataset data/datasets/sud.world.json
.\venv\Scripts\python.exe game-engine/play.py --dataset data/datasets/sud.world.json
```

`--force` aggiorna il descrittore con i file locali. `--refresh` richiede un nuovo
download esplicito; dopo un aggiornamento del PBF ricrea l'indice con `index
--force`. Le firme del sorgente impediscono di usare un indice obsoleto. Chiudi il
gioco prima di aggiornare i dati. I PBF storici e le compressioni diverse da
raw/zlib non sono supportati dall'indice corrente.

## Caricamento e spazio

```text
Posizione → vicinato di chunk → RAM / cache dei chunk
                              → settore gia pronto?
                                → si: legge il settore locale
                                → no: indice → blocchi PBF → converte il settore
                              → scena comune → simulazione + renderer
```

I chunk sono tile slippy a zoom 16. Per ammortizzare l'estrazione, un settore
contiene 16×16 chunk e viene convertito soltanto quando richiesto. L'indice evita
di scansionare l'intera Italia per ogni settore nuovo. La prima generazione
richiede comunque lettura, ricostruzione e classificazione; non e istantanea.

La selezione usa nodi dell'area con un margine di 0,02 gradi e completa i
riferimenti esterni e le relazioni annidate. Un poligono enorme che racchiude
l'intera zona senza nodi nel margine puo non essere incluso. La copertura dei
dati segue il GeoJSON, comprese rientranze e buchi. Finche i dati oltre il bordo
non sono pronti, il giocatore rimane nell'area disponibile.

Le quote predefinite sono 256 MiB per i chunk, 512 MiB per i settori, 30 giorni
dall'ultimo uso e 16 chunk in RAM. Il vicinato attivo contiene 9 chunk. I dati
vecchi vengono eliminati e possono essere rigenerati. PBF, GeoJSON, descrittori e
indice sono permanenti e non rientrano nelle quote; durante la generazione serve
anche spazio temporaneo. Usa una sola istanza del gioco per cartella cache.

```powershell
.\venv\Scripts\python.exe game-engine/play.py --cache-mb 256 --sector-cache-mb 512 --cache-days 30
```

## Componenti sostituibili

| Componente | Contratto e punto di sostituzione |
| --- | --- |
| Sorgente del mondo | `WorldSource` in `world_builder/contracts.py`; passa `source_factory` a `DatasetProvider`. |
| Cache persistente | `ChunkDiskCache` in `data_store/contracts.py`; passa `cache_factory` al provider. |
| Provider dei chunk | `ChunkProvider`; si passa a `WorldStream`, che gestisce il caricamento asincrono. |
| Preparazione della scena | `WorldStream` accetta `snapshot_builder`; il mondo produce scene neutrali, il gioco aggiunge le collisioni. |
| Collisioni | `CollisionService`; passa `collision_factory` a `GameSession`. |
| Frontend | `GameFrontend`; `game_engine.cli.main` accetta `renderer_factory`. Panda3D e soltanto l'implementazione attuale. |
| Grafica | I moduli in `rendering/panda3d` producono soltanto nodi grafici; i PNG in `assets/textures` sono sostituibili. |

Per un frontend Python alternativo, la factory riceve scena, impostazioni,
provider e tile in attesa; espone `set_start_position`, `run` e `destroy`.
Per Godot o un altro motore puoi usare una scena JSON neutrale come punto di
partenza, implementando l'adattatore grafico e il collegamento alla simulazione:

```powershell
.\venv\Scripts\python.exe world-builder/manage.py export --lat 41.70643 --lon 15.72770 --radius 0 --output data/exports/san-giovanni.json
```

Le geometrie sono in metri, X verso est e Y verso nord, con origine e tile di
riferimento esplicite. Anelli esterni e cortili rimangono separati. L'esportazione
allinea e deduplica i dati; non contiene oggetti o classi Panda3D. Il cambio di
motore richiede il relativo adattatore, senza riscrivere il parser OSM.

## Monumenti riconoscibili

La modalita predefinita `auto` usa esclusivamente dati OSM locali, senza leggere
il catalogo e senza interrogare Wikidata o altri servizi. Non occorre registrare
ogni monumento: le regole interpretano `building`, `historic`,
`archaeological_site`, `man_made`, `roof:shape` e la geometria dell'impronta.
Riconoscono famiglie come anfiteatri, archi, piramidi, torri, chiese, moschee,
castelli, rovine, obelischi, statue e fontane, anche senza nome o Wikidata.

Se presenti, le parti `building:part` hanno precedenza sugli archetipi: sono
associate geometricamente all'edificio e conservano impronte, cortili, altezza,
`min_height`, colori e coperture. Sono gestiti tetti piatti, a due falde, a
padiglione, piramidali, a cupola, a cipolla, conici, a falda unica e a botte.
Le regole seguono i tag [Simple 3D Buildings](https://wiki.openstreetmap.org/wiki/S3DB).
Le quote esplicite prevalgono sulle stime. I vuoti racchiusi dalle parti restano
aperti: l'impronta generale non deve coprire un'arena o un cortile.

Le collisioni seguono le parti a terra; volumi con `min_height >= 2 m` lasciano
passare il giocatore sotto. Gli archi stilizzati senza parti OSM non creano
automaticamente passaggi fisici. Un monumento mappato solo come punto riceve
un'impronta stimata che diventa anche il suo ostacolo.

La fedelta dipende dai dati: `historic=monument`, un nome o un codice Wikidata
da soli non descrivono un'architettura unica. In quel caso rimane il modello
generico; nessuna regola puo ricostruire dettagli assenti dal PBF. Le stime
geometriche sono segnalate nella ricetta con `confidence=heuristic`.
Per altri paesi serve un dataset che li comprenda.

I vecchi settori vengono aggiornati **una volta quando richiesti**, usando il PBF
e l'indice gia sul disco. L'aggiornamento puo richiedere tempo per un settore
denso; non converte l'Italia intera. I chunk precedenti vengono sostituiti quando
necessario, senza cancellare manualmente la cache. In caso di errore il vecchio
settore rimane integro. Nessun download automatico.

Per provare il Colosseo con il solo riconoscimento automatico, allarga la visuale
con la rotella (la modalita e gia quella predefinita):

```powershell
.\venv\Scripts\python.exe game-engine/play.py --lat 41.8908 --lon 12.4913 --landmarks auto
```

La modalita opzionale `--landmarks enhanced` aggiunge le rifiniture del catalogo
locale per Colosseo, Pantheon, Torre di Pisa, Torre Eiffel e Grande Piramide.
Anche questa funziona offline; le parti OSM restano prioritarie. L'opzione e
disponibile anche per `manage.py export`.

I tre mattoncini del sistema sono:

1. **Riconoscimento e ricetta**: `world_builder/landmarks/inference.py` interpreta
   i tag, `parts.py` compone le parti e `resolver.py` associa edifici e POI.
   `catalog.py` offre le rifiniture opzionali. Una nuova regola generale si aggiunge
   senza elencare i singoli luoghi. Il nome di un hotel o di una metro non basta
   a trasformarli nel monumento omonimo.
2. **Geometria neutrale**: `game_engine/core/landmarks/registry.py` seleziona un
   generatore di `MeshPart`, fatto di triangoli, colore e nome. Con
   `library.register("amphitheatre", mio_generatore)` puoi rimpiazzare un archetipo.
   I generatori seguono posizione e orientamento del footprint e non importano Panda3D.
3. **Adattatore grafico**: `rendering/panda3d/landmarks.py` converte le parti in
   nodi. `SceneVisuals(..., landmark_renderer=mio_adattatore)` permette anche un
   renderer con asset 3D dedicati. L'adattatore espone `supports(building)` e
   `build_iter(parent, building)`; se fallisce, viene usata l'estrusione generica.

`manage.py export` include `name`, `wikidata` e `render.landmark` con modello e
parametri. Un frontend Godot puo leggere la stessa ricetta o associare una propria
risorsa 3D all'identificativo. Texture generiche e impianti sui tetti non ricoprono
i monumenti dedicati.

## Verifiche e manutenzione

### Terreno, passo 1: quote e ombreggiatura a San Giovanni Rotondo

Questo passo ha un'anteprima dedicata del solo terreno: permette di verificare
rilievi e quote prima di appoggiarvi strade, edifici e giocatore. Avvio dalla
cartella principale:

```powershell
.\venv\Scripts\python.exe game-engine/step_terrain_preview.py
```

La prova copre 8 x 8 km intorno a 41.70643, 15.72770. Frecce: sposta il riferimento
rosso e leggi la sua quota; rotella: zoom; **V**: alterna vista verticale/inclinata;
**H**: confronta con/senza ombreggiatura; **R**: reset; **Esc**: chiudi.
Il rosso e un riferimento per ispezionare il terreno, non il personaggio del gioco.
L'HUD mostra quote assolute in metri sul livello del mare. La mesh ha scala
verticale 1:1; solo il contrasto della luce sui pendii e amplificato per la
leggibilita dall'alto. L'integrazione nel gioco si attiva separatamente, come descritto sotto.

I DEM si preparano esplicitamente, una volta, con questo comando (richiede rete
solo se manca il raster):

```powershell
.\venv\Scripts\python.exe world-builder/prepare_terrain.py
```

Per la prova e gia stato scaricato `data/elevation/N41E015.hgt.gz`, circa 8.2 MiB.
E una tessera di un grado dei [Mapzen Terrain Tiles / Skadi](https://github.com/tilezen/joerd/blob/master/docs/formats.md),
distribuiti dal [registro pubblico AWS](https://registry.opendata.aws/terrain-tiles/).
Le quote sono interpolate dal DEM: non costituiscono un rilievo di precisione
della strada o dell'ingresso di un edificio.

Per altre piccole aree, entrambi i comandi accettano `--lat`, `--lon` e
`--width-km`; l'anteprima accetta anche `--spacing` in metri e `--dem-folder`.
Se manca un DEM o la zona contiene campioni senza quota, l'anteprima segnala
l'errore prima di aprire la finestra. Non scarica e non inventa quote a zero.

I componenti sostituibili sono:

- `world_builder/terrain/hgt.py`: contratto `ElevationSource.sample` e lettore HGT,
  con interpolazione bilineare e al massimo due raster decodificati in RAM.
- `world_builder/terrain/surface.py`: griglia metrica `TerrainPatch` e hillshade,
  senza oggetti Panda3D. `local.py` collega sorgente locale e cache.
- `data_store/terrain_cache.py`: griglie NPZ compresse in `data/cache/terrain`,
  quota di 128 MiB, scrittura atomica e invalidazione quando cambiano i sorgenti.
- `game_engine/rendering/panda3d/terrain.py` e `terrain_preview.py`: adattatore
  indicizzato e finestra di verifica; nessuna dipendenza dal download o dalla fisica.

Crediti DEM: Europe terrain data produced using Copernicus data and information
funded by the European Union - EU-DEM layers. SRTM data courtesy of the U.S.
Geological Survey. Vedi i [crediti dei fornitori](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)
e il file JSON accanto al raster per provenienza, data e checksum.

### Terreno, passo 2: integrazione nel gioco

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.70643 --lon 15.72770
```

`--terrain` abilita i DEM locali gia preparati. Senza l'opzione resta disponibile
la versione piatta. La griglia del terreno viene generata in background con la
scena dei chunk e conservata nella stessa cache NPZ del primo passo.
Il catalogo `data/datasets/italy.elevation.json` e selezionato automaticamente se
presente: il dataset Italia e gia stato preparato con 110 raster, circa 738 MiB
compressi. La prima tessera N41E015 non era limitata al comune di San Giovanni
Rotondo, ma copriva il grado geografico 41-42 N, 15-16 E.
`--dem-folder` permette di sostituire la cartella dei raster. Se mancano quote,
il gioco segnala l'errore: non scarica dati e non passa silenziosamente a quota zero.

Per verificare lo stato del dataset o riprendere una preparazione interrotta:

```powershell
.\venv\Scripts\python.exe world-builder/prepare_terrain.py --info data/datasets/italy.elevation.json
.\venv\Scripts\python.exe world-builder/prepare_terrain.py --italy
```

La selezione segue `data/downloads/italy.geojson`, con un margine ai confini. Il
download riusa i raster validi, riprepara quelli corrotti e continua dopo un errore
elencando le tessere mancanti. `--italy --plan` elenca la selezione senza download.
Per un altro paese o una regione: `--coverage percorso.geojson --output data/datasets/area.elevation.json`;
poi `play.py --terrain --elevation-dataset data/datasets/area.elevation.json`.
E possibile usare anche un dataset parzialmente scaricato: vengono lette solo le
tessere necessarie, al massimo due decodificate in RAM per lettore. La cache delle
griglie derivate rimane limitata a 128 MiB e non cancella i raster sorgente.

Terreno, parchi, piazze, strade, marciapiedi, segnaletica e ombre seguono gli
stessi triangoli altimetrici. Gli edifici conservano piani orizzontali e hanno
basamenti raccordati al pendio. Puntino e camera seguono la quota del suolo;
la velocita e le collisioni continuano a essere calcolate esclusivamente in XY,
anche in turbo. L'HUD riporta la quota in metri. La rotella puo allontanare la
vista fino a 1600 m per leggere meglio i rilievi della zona caricata.

Per verificare: percorri una strada in salita/discesa, controlla che la quota
cambi senza cambiare la velocita, premi **V** vicino ai muri per verificare la
posizione libera e attraversa un bordo di chunk. Controlla raccordi e quota
anche dopo il messaggio `[stream] scena aggiornata`. **T** e **P** mantengono i
comandi per texture e pixel. Non serve cancellare la cache OSM.

`WorldScene.terrain` contiene la griglia neutrale nel riferimento metrico della
scena. `world_builder.terrain.local.attach_terrain` la associa senza modificare
gli oggetti OSM; `game_engine.core.terrain` raccorda superfici e fondazioni senza
Panda3D. Gli adattatori grafici restano sostituibili. I DEM rappresentano il suolo
a risoluzione limitata: ponti, rampe e passaggi a piu livelli richiedono una
gestione dedicata successiva.

Per le strade, `game_engine/core/streets.py` ritaglia asfalto, marciapiedi e
segnaletica sulle impronte a terra degli edifici. Le larghezze stimate da una
linea OSM possono infatti invadere le case nelle strade strette. Il ritaglio non
sposta gli edifici e preserva i passaggi sotto le parti sospese. La prospettiva puo
ancora far apparire un tetto proiettato sopra una strada: e un effetto della vista,
distinto dall'intersezione delle impronte.

Altre zone suggerite per le prove (DEM gia presenti, chunk OSM generati al bisogno):

| Zona | Latitudine | Longitudine |
| --- | --- | --- |
| Monte Sant'Angelo | 41.70000 | 15.96667 |
| Rocca Calascio | 42.32890 | 13.68890 |
| Ortisei | 46.57521 | 11.67214 |

Esempio: `play.py --terrain --lat 46.57521 --lon 11.67214`.
Per vedere un'area piu ampia del solo rilievo si possono usare le stesse coordinate
con `game-engine/step_terrain_preview.py`.

La percezione del rilievo usa luce da nord-ovest con contrasto dei pendii
accentuato e una palette continua fino alle alte quote alpine. La stessa luce
viene applicata a strade, marciapiedi, piazze e verde: questi materiali altrimenti
coprirebbero l'ombreggiatura del terreno. Gli edifici ricevono una modulazione piu
leggera per conservare la leggibilita dei tetti. `relief_shade` in
`world_builder/terrain/surface.py` definisce il campo di luce neutrale;
`rendering/panda3d/relief.py` lo trasferisce ai materiali una volta per scena.
La colorazione non cambia quote, mesh, collisioni o velocita e non richiede di
rigenerare i DEM o cancellare la cache. Per il confronto visivo allontana lo zoom
a Ortisei, oppure usa l'anteprima del terreno con il comando **H**.

### Test del progetto

```powershell
.\venv\Scripts\python.exe run_tests.py
.\venv\Scripts\python.exe world-builder/manage.py info data/datasets/italy.world.json
.\venv\Scripts\python.exe world-builder/manage.py chunks --lat 41.70643 --lon 15.72770 --radius 0
```

I test usano piccoli PBF reali e dati temporanei; non scaricano l'Italia. Coprono
indice, geometrie, cortili, cache, streaming, collisioni anche in turbo e
indipendenza del mondo dal backend grafico. Il funzionamento visivo si verifica
avviando `play.py` e provando movimento, zoom, P, T e V.

Impronte e ombre usano la triangolazione GEOS tramite Shapely >= 2.1: il
triangolatore nativo Panda3D puo bloccarsi su geometrie OSM complesse durante il
caricamento dei vicini. Il modulo neutrale `game_engine/core/triangulation.py`
gestisce anche anelli invalidi, senza riempire i cortili. I tetti piatti non
generano frontoni degeneri, per ridurre il lavoro di preparazione della scena.

La palette e in `game_engine/rendering/panda3d/settings.py`: l'ultimo valore di
`SHADOW_COLOR` controlla l'opacita delle ombre (0.16 di default). Le ombre usano
trasparenza e non scrivono nel depth buffer, lasciando leggibili i materiali
sottostanti. `FACE_AMBIENT` e `ROOF_MIN_BRIGHTNESS` regolano la luminosita dei
modelli procedurali e delle loro superfici superiori.

Gli esercizi `stepX`, Overpass, i vecchi client e la conversione nazionale sono
stati rimossi. Il formato di settore e cache e descritto in [data/FORMAT.md](data/FORMAT.md).
`venv` e `.idea` restano strumenti locali dell'ambiente di sviluppo.

I dati OSM richiedono l'attribuzione **© OpenStreetMap contributors, ODbL**, gia
mostrata nel gioco e inclusa nelle scene esportate.


## Dettagli del mondo: strade a livelli, vegetazione e rilievo

Queste funzioni usano esclusivamente il PBF Italia e i DEM gia sul disco. I
settori precedenti vengono aggiornati localmente una volta quando richiesti per
conservare superficie, layer e vegetazione; non viene ricostruito l'indice nazionale.
In una zona non ancora aggiornata la prima elaborazione puo richiedere tempo.

- **Ponti e cavalcavia:** impalcati con profilo raccordato agli estremi DEM,
  parapetti e pochi piloni. Il puntino entra dal raccordo e conserva il livello
  attraversando un incrocio sovrapposto; i bordi impediscono l'uscita laterale.
- **Gallerie:** percorso sotto il terreno e portali stilizzati. Il terreno copre
  naturalmente il tratto interno; l'HUD indica `Galleria` e il puntino rimane
  visibile; una linea tratteggiata discreta aiuta a seguire le curve del solo
  tunnel attivo. I passaggi `tunnel=building_passage` restano alla quota del suolo.
  L'ingresso e l'uscita seguono il percorso OSM. Si usa una gestione 2.5D, senza
  scavi booleani o simulazione volumetrica della montagna. OSM `layer` esprime un
  ordine relativo, non metri: le separazioni mancanti sono stimate e le quote
  degli impalcati non sono misure ingegneristiche.
- **Materiali stradali:** `surface` prevale su `highway`; pietra, ghiaia, terra,
  calcestruzzo, legno e asfalto hanno texture procedurali distinte. In assenza del tag,
  la classe fornisce un ripiego conservativo. Le strade locali sono meno uniformi
  e senza segnaletica centrale inventata; i sentieri non diventano autostrade.
- **Vegetazione:** foreste, parchi, giardini, frutteti e macchia OSM ricevono alberi
  decorativi stabili su celle geografiche. Si escludono edifici e strade; prati,
  campi sportivi e colture generiche non vengono trasformati in boschi.
  Cinque modelli condivisi (conifera, latifoglia, pino a ombrello, olivo, arbusto),
  massimo 650 istanze per scena e batch statici. Foglie e colture esplicite hanno
  precedenza; quota e latitudine sono soltanto ripieghi stilistici. La posizione
  non pretende di riprodurre gli alberi reali; gli alberi non aggiungono collisioni.
- **Rilievo:** premi **C** per alternare vista verticale e camera inclinata di 25
  gradi dalla verticale, mantenendo nord in alto e gli stessi comandi. La vista
  inclinata rende visibili i volumi del terreno, non soltanto il colore dei pendii.

### Prova consigliata a Ortisei

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 46.57521 --lon 11.67214
```

1. Allontana lo zoom e premi **C**: confronta la forma dei versanti e i boschi.
2. Avvicinati a sentieri, strade pedonali e viabilita principale per confrontare
   i materiali. Il tipo esplicito OSM prevale sull'idea che una strada di paese
   debba essere necessariamente sterrata.
3. Prova il cavalcavia nei pressi di **46.57558, 11.67248**, raggiungendolo da un
   imbocco. Confronta il passaggio sopra e quello sotto e osserva `Ponte` nell'HUD.
4. Prova l'imbocco nei pressi di **46.57366, 11.66747**. Nelle gallerie il puntino
   continua lungo il tracciato coperto; l'HUD indica
   `Galleria`. **V** controlla la posizione anche sul livello sotterraneo.
5. Attraversa un bordo di chunk: vegetazione, livello attivo e materiali devono
   rimanere coerenti dopo `[stream] scena aggiornata`.

I moduli neutrali sono `core/road_styles.py`, `core/road_levels.py`,
`core/vegetation.py` e `core/vegetation_models.py`. Gli adattatori Panda3D sono
`rendering/panda3d/structures.py` e `vegetation.py`. I cataloghi di modelli e
materiali si possono rimpiazzare senza modificare parser, DEM o collisioni base.


## Rilievo nella vista verticale e binari

La vista principale rimane verticale: **C** e una scelta opzionale per inclinare
la camera. Per leggere meglio il rilievo dall'alto si combinano ora la luce locale,
la forma delle dorsali e vallate a scala ampia e le ombre dei versanti precalcolate
sul DEM. Il campo e condiviso fra terreno e materiali del suolo e viene preparato
una volta per scena. Quote, edifici, camera e movimento non vengono deformati.

Le curve di quota sono discrete: passo 25 m, linee principali ogni 100 m,
trasparenza leggera e massimo 12000 segmenti statici nella zona caricata. **H**
le mostra/nasconde anche dopo un cambio di chunk. Restano sotto strade e binari;
non sono ostacoli e non aggiungono fisica. E possibile tenerle spente e usare
soltanto le nuove ombre ampie del terreno.

Le ferrovie gia presenti nel PBF ora arrivano a `WorldScene.railways`. Sono
rappresentate con massicciata e traversine in `rail_track.png`, generata localmente
se manca e sostituibile come le altre texture, piu due rotaie geometriche. Le UV
seguono la distanza lungo il tracciato OSM, cosi le traversine non scorrono con
la camera. Dove presente, `gauge` sceglie lo scartamento; altrimenti il ripiego e
1.435 m (1 m per `narrow_gauge`). Gli attraversamenti a raso mantengono visibile
l'asfalto fra le rotaie. Ponti e gallerie ferroviarie riusano i profili leggeri gia
usati dalle strade; non vengono aggiunti treni, collisioni o nuovi dataset.
Gli alberi evitano anche le fasce dei binari in superficie.

I componenti sono `world_builder/terrain/surface.py` per ombre e curve neutrali,
`rendering/panda3d/contours.py` per le linee, `core/railways.py` per geometrie e UV,
`rendering/panda3d/railways.py` per l'adattatore. Le informazioni ferroviarie
aggiuntive vengono recuperate dal PBF locale aggiornando i settori richiesti
(`feature_schema=5`); non viene rigenerata l'intera Italia.

### Come provare queste modifiche

Da `everywhere`:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 46.57521 --lon 11.67214
```

Allontana lo zoom lasciando la camera verticale e confronta i versanti. **H**
alterna le curve di quota; **C** rimane disponibile ma non e necessario per
attivare i nuovi effetti del rilievo. Muoviti e attraversa un bordo di chunk:
la scelta di **H** deve rimanere coerente.

Per i binari prova l'area della stazione di Bolzano:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 46.49680 --lon 11.35810
```

Avvicina lo zoom per distinguere traversine e due rotaie; muoviti e controlla
che la texture rimanga ancorata al tracciato. Agli attraversamenti stradali
l'asfalto deve rimanere visibile. La prima apertura puo richiedere la generazione
o l'aggiornamento del settore dal PBF gia sul disco.

Per questa modifica sono stati aggiunti test di regressione e verificata solo
la sintassi: la prova nel gioco e lasciata all'utente. I test, se desiderato,
si eseguono con `python run_tests.py` usando il virtualenv del progetto.
