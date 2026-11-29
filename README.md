# Mondo OSM e gioco dall'alto

Il progetto costruisce un mondo esplorabile dai dati OpenStreetMap scaricati sul
disco. Il client attuale usa Panda3D, una visuale verticale pixel art, un omino
animato e mezzi selezionabili. Gli spostamenti rispettano edifici e barriere
in base al mezzo utilizzato.

Il mondo usa solo il dataset locale: nessuna richiesta Overpass durante il gioco.
Una partenza fuori dalla copertura del dataset viene rifiutata prima di aprire la
finestra. La mappa avanza caricando i chunk vicini e ricentrando le coordinate.


## Generazione dinamica delle superfici: ottimizzazione

Il caricamento resta dinamico. La costruzione grafica ora riusa gli assi e i
buffer delle strade nel chunk, unisce i marciapiedi prima di triangolarli e
ritaglia le superfici al riquadro visibile (con un margine di un metro). Le
collisioni, i percorsi OSM e i profili di ponti/gallerie non sono modificati.

L'adattamento al terreno ritaglia una volta per fascia di celle e visita solo
le celle effettivamente attraversate; riusa anche i coefficienti di quota della
cella. Conserva le diagonali del DEM e interpola gli stessi offset verticali.
I buffer temporanei vengono liberati quando le mesh del chunk sono complete.
Non serve una preparazione nazionale o un nuovo dataset.

Confronto locale sul medesimo chunk di San Giovanni Rotondo, 172 edifici e
133 strade, tre costruzioni senza finestre/GPU: mediana circa 5.05 s prima e
2.88 s dopo; buffer geometrici stimati 5.18 e 4.51 MiB. Con profilazione attiva,
i ritagli passano da 109000 a circa 27000. Tempi indicativi, sensibili al carico
del PC: non misurano FPS, VRAM o il caricamento completo dei dati OSM.

Per la verifica usare il normale comando dinamico qui sotto, aprire F3 e
controllare il tempo CPU grafico durante l'ingresso in zone nuove. Il primo
avvio aggiorna automaticamente la cache grafica per le nuove ricette; non
cancellare i dati grezzi o gli indici. Controllare incroci, scale, ponti/gallerie
e bordi fra chunk, anche con Spazio. Il costo del primo caricamento dal PBF
rimane separato dalla costruzione delle superfici.

## Avvio e controlli attuali

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.70643 --lon 15.72770 --diagnostics
```

| Tasto | Mezzo | Quota sopra terreno/ostacoli | Rappresentazione |
| --- | --- | --- | --- |
| 1 | A piedi | suolo | Chunk completi, pixel 2x |
| 2 | Elicottero | 300 m | Stessi chunk completi, pixel 2x |
| 3 | Aereo | 1000 m | Stessi chunk completi, pixel 2x |
| 4 | Barca | acqua | Chunk completi, pixel 2x |
| 5 | Aereo di linea | 5000 m | Vista regionale, pixel 3x, 8000 m/s |
| 6 | Razzo | 200 km | Globo, pixel 3x, 500000 m/s |

M cambia mezzo; **Spazio** attiva il turbo (Shift non accelera piu); rotella cambia zoom; R ripristina la
vista del mezzo; V verifica la posizione; F3 mostra la diagnostica.
Le quote dei mezzi locali sono distanze di sicurezza sopra terreno/ostacoli;
l'ampiezza della camera del debugger resta separata e regolabile con lo zoom.

Il client prepara **25 chunk a piedi/in barca, 49 in elicottero, 81 in aereo**,
con capienza geografica RAM di 128 chunk. Tutti i chunk locali sono costruiti completi sul worker prima della
pubblicazione della nuova scena: niente sostituzione visibile da sagome a dettagli.
Il contatore `Dettagli completi: X/N` mostra l'avanzamento del vicinato richiesto. Piedi, elicottero e
aereo condividono le medesime risorse, quote DEM e fondazioni. Il cambio fra
questi mezzi non ricostruisce la scena. Le viste macro sospendono i chunk locali.
Il renderer alternativo semplificato resta disponibile come modulo, ma il client
normale non lo usa. La cache grafica RAM ha un limite di 192 risorse e 256 MiB stimati;
le risorse inattive vengono espulse prima e quelle in uso restano protette.

Preparare piu area e tutti i dettagli aumenta l'attesa iniziale e il consumo
rispetto a nove sagome: serve ad anticipare il lavoro, non rende gratuite le
zone nuove. Le richieste vengono raggruppate per evitare snapshot intermedi del
vicinato ancora incompleto. Nessun nuovo download o cambio di motore.
Le sezioni Debug successive descrivono anche prove storiche: quote, risoluzioni
e politiche precedenti sono superate da questa sezione e dalla configurazione.

E stato corretto un difetto del batching: applicare `flattenStrong` a nodi
istanziati poteva trasformare anche il modello conservato in cache. Le copie
successive ricevevano trasformazioni gia applicate, generando edifici sospesi,
scale anomale e geometrie enormi. Ora ogni posa ha nodi indipendenti (`copyTo`)
con buffer inizialmente condivisi; il batching modifica solo la copia locale.
La stessa protezione vale per monumenti, alberi e arredi. I chunk completi,
gia finalizzati, continuano invece a essere istanziati fra gli snapshot.

Misura di controllo su 25 chunk di Manfredonia, 1646 edifici, dati gia locali,
rendering fuori schermo: caricamento completo circa 36 s dopo la correzione,
contro 54-58 s prima; buffer geometrici stimati circa 37 MiB contro 2.2 GiB.
Sono misure locali, non un benchmark della VRAM o una garanzia di FPS.
Il rendering usa ancora Panda3D; conversione del terreno, strade e preparazione
della scena continuano ad avere un costo. Non e stata avviata una migrazione
ad altro motore e non servono nuovi dataset.

### Ultima revisione del debugger

- Il mezzo usa una camera overlay dopo il filtro del mondo: contorni e linee
  della mappa non possono coprirlo. Il pedone viene nascosto quando il suo
  profilo attivo e una galleria; la traccia del tunnel resta disponibile.
- I contorni vengono attenuati in elicottero e aereo. Le viste regionali e del
  globo saltano il filtro dei bordi/profondita e la quantizzazione ripetuta.
  Le sole texture lontane hanno mipmap e filtro lineare; le stradine interne
  dei simboli urbani, troppo piccole per un pixel, sono omesse per evitare lampi.
- La vista regionale prepara una doppia corona di tile geografiche prima del
  bordo, con cache limitata a 128 tile leggere. Il razzo riusa un unico globo.
- `data/geography/world.relief.npz` aggiunge il rilievo mondiale semplificato
  GMT/SRTM15+ (1.62 MiB), gia preparato. Le quote italiane ridotte piu dettagliate
  prevalgono dove disponibili. Il gioco non apre HDF5 e non usa la rete.
  Questo sfondo serve per aereo di linea e razzo, non sostituisce i DEM dettagliati
  necessari al suolo. I dati OSM locali restano necessari per scendere.

I modelli edilizi e vegetali e i PNG standard continuano a essere riutilizzati,
con varianti deterministiche: il medesimo edificio non cambia aspetto a ogni
caricamento. Le geometrie reali di strade e terreno devono comunque essere
adattate alla zona la prima volta; non sono pavimenti casuali che alterano OSM.

Ora anche **l'intero chunk grafico finalizzato** e salvato in
`data/cache/graphics/*.graphic`: BAM compressi con mesh, materiali, texture,
fondazioni, dettagli e arredi. Al successivo avvio il worker legge il file e
non richiama il generatore di quelle mesh. F3 e il log distinguono riuso RAM,
riuso **disco** e costruzioni nuove. La cache su disco e eliminabile, limitata a
256 MiB/30 giorni; dataset e modelli sorgente sono separati. Dati, quote, PNG o
ricette cambiati invalidano i relativi derivati; file espulsi o corrotti vengono
ricostruiti quando servono. Il primo passaggio in una zona nuova resta piu lento.
Nella verifica su 25 chunk reali di Manfredonia (1646 edifici), il primo
caricamento con salvataggio ha richiesto circa 29 s; un nuovo processo sugli
stessi dati circa 5.3 s, con 26 letture dalla cache grafica (chunk iniziale e
vicinato) e zero nuove mesh. I file compressi occupavano circa 13.3 MiB.
Sono misure locali: il costo dei dati/collisioni e il primo caricamento di nuove
zone restano presenti, soprattutto ampliando il vicinato a 49 o 81 chunk.


Il formato BAM e confinato a `rendering/panda3d/archive.py`; quote, mappa,
modelli numerici, simulazione e gestione della cache restano moduli separati.
Un futuro frontend Godot puo sostituire l'adattatore senza dipendere da BAM.
Il piccolo contenitore binario con quote/LRU e in `data_store/graphics_files.py`.

Il rilievo globale e gia pronto; rigenerarlo richiede il solo lettore HDF5 di
preparazione (`h5py`, non una dipendenza del runtime). Script:
`world-builder/prepare_global_relief.py --download`. Fonte e limiti di risoluzione:
[GMT IGPP Earth Relief](https://www.generic-mapping-tools.org/remote-datasets/earth-relief.html).

Le strade a terra sono unite per materiale e gli incroci hanno una sola superficie:
i triangoli concorrenti non possono piu contendersi gli stessi pixel. I
marciapiedi sono anelli esterni all'asfalto, con segnaletica separata. La camera
ha un piano vicino proporzionato alla quota, migliorando la precisione del depth
buffer. Queste modifiche riguardano la grafica; collisioni, ponti, gallerie e
barriere conservano le proprie regole.

## Grafica pixel art e modelli condivisi

La finestra predefinita e 1296x732: il mondo locale viene disegnato a 648x366 e
 ingrandito esattamente 2 volte con filtro nearest; le viste macro usano 432x244 a 3x. Contorni neri, palette viva
 e campiture raggruppate danno pixel leggibili senza rumore casuale. Il filtro
 di contorno lavora sulla profondita; le ombre restano leggere. Le texture
 conservano mipmap per limitare lo scintillio durante il movimento.

Gli edifici comuni usano **108 combinazioni precalcolate** di sei famiglie:
casetta, casa, palazzo, grattacielo, capannone e chiesa. Il pacchetto occupa circa
112 KiB. Sono disponibili tre varianti e tre stili regionali indicativi.
Le mesh sono condivise fra i chunk, scalate all'altezza disponibile nei dati
OSM (oppure al default gia previsto dal builder). L'impronta comune viene
semplificata in un rettangolo contenuto nell'edificio originale: anche le
collisioni usano questo stesso rettangolo, evitando ostacoli invisibili.
Edifici con cortili, parti, geometrie speciali e monumenti conservano le forme
specifiche. Il dataset originale non viene modificato.

I monumenti identificati dal catalogo usano modelli dedicati, piu dettagliati:
Colosseo, Pantheon, Torre di Pisa, Torre Eiffel, Grande Piramide e Fontana dei
Quattro Fiumi. Il riconoscimento automatico degli altri siti usa tag e parti
OSM per scegliere una famiglia coerente; **non garantisce una replica unica e
riconoscibile di ogni monumento mondiale**. Servono modelli dedicati per
raggiungere quel livello di fedelta. Anche questi modelli vengono riutilizzati.
Piazze e percorsi mantengono la geometria OSM.

Cinque modelli vegetali condivisi (latifoglia, conifera, olivo, pino e arbusto)
sono distribuiti secondo le informazioni gia disponibili. Mare, fiumi e laghi
usano materiali comuni; i laghi hanno varianti cromatiche stabili fra chunk.
Sono tinte artistiche, non misure del colore reale dell'acqua. Montagne, colline
e vulcani continuano a seguire il DEM scaricato: non sono sostituiti con forme
inventate. Aereo di linea e razzo usano la palette vivace della mappa regionale/globale.

Le strade riusano sezioni e materiali standard seguendo il percorso OSM reale.
Le strade urbane hanno marciapiedi; materiali diversi distinguono asfalto,
pavimentazione, sterrato e ghiaia. I guardrail autostradali sono continui salvo
rampe e aperture esplicite. Dove mancano barriere mappate, il fallback delle
strade extraurbane lascia aperture di 6 m ogni 120 m: e una convenzione di
navigazione, non un rilievo delle aperture reali. Muri, cancelli, burroni e scale
mappati restano attivi; la presenza di una strada incrociata non apre da sola
un varco nel guardrail autostradale.

La cache grafica resta attiva; i chunk locali vengono pubblicati gia completi
e i modelli gia creati vengono condivisi. F3 mostra anche i
contatori dei prefab e delle istanze. Non occorre cancellare cache geografiche
ne scaricare nuovi dataset per aggiornare questa grafica. Una zona mai elaborata
puo comunque richiedere la conversione del relativo settore PBF.

### Modificare i mattoncini

- `game-engine/game_engine/core/building_models.py`: ricette normalizzate degli edifici.
- `game-engine/game_engine/core/standard_buildings.py`: classificazione e adattamento delle impronte.
- `game-engine/game_engine/core/vegetation_models.py`: modelli delle piante.
- `game-engine/game_engine/core/nature_style.py`: tinte dell'acqua.
- `game-engine/assets/textures/`: PNG sostituibili, senza sovrascrivere quelli personalizzati.
- `game-engine/assets/models/`: pacchetto numerico portabile, descritto nel suo README.
- `world-builder/world_builder/landmarks/`: riconoscimento e catalogo dei monumenti.
- `game-engine/game_engine/core/landmarks/`: geometrie dei monumenti.

Il pacchetto e gia pronto. Dopo aver modificato le ricette, rigenerarlo con:

```powershell
.\venv\Scripts\python.exe game-engine/prepare_art.py
```

Questo comando non legge il PBF e non usa la rete. Modelli numerici e regole
sono separati dall'adattatore Panda3D, per poterli riutilizzare in un altro motore.

La Fontana dei Quattro Fiumi e una rappresentazione stilizzata con vasca,
figure e obelisco; le dimensioni OSM sono preferite al fallback. Riferimenti:
[Turismo Roma](https://www.turismoroma.it/it/node/1285) e
[Sovrintendenza Capitolina](https://www.sovraintendenzaroma.it/i_luoghi/roma_medioevale_e_moderna/fontane/fontana_dei_quattro_fiumi_in_piazza_navona).

## Struttura

```text
everywhere/
â”œâ”€â”€ world-builder/
â”‚   â”œâ”€â”€ manage.py                  Comandi pubblici per i dati del mondo
â”‚   â”œâ”€â”€ worker.py                  Processo annullabile per generare un settore
â”‚   â”œâ”€â”€ world_builder/
â”‚   â”‚   â”œâ”€â”€ models.py              Edifici, strade, superfici e scena immutabile
â”‚   â”‚   â”œâ”€â”€ geo.py                 Lat/lon, tile e riferimento metrico comune
â”‚   â”‚   â”œâ”€â”€ projection.py          Proiezione delle geometrie OSM
â”‚   â”‚   â”œâ”€â”€ scene.py               Allineamento e deduplicazione dei chunk
â”‚   â”‚   â”œâ”€â”€ coverage.py            Copertura e bordi esterni caricati
â”‚   â”‚   â”œâ”€â”€ provider.py            Sorgente + cache, dietro un'interfaccia comune
â”‚   â”‚   â”œâ”€â”€ streaming.py           Prefetch, worker e preparazione degli snapshot
â”‚   â”‚   â”œâ”€â”€ settings.py            Raggio di caricamento e intervallo di riprova
â”‚   â”‚   â”œâ”€â”€ contracts.py           Contratti di sorgenti e provider sostituibili
â”‚   â”‚   â”œâ”€â”€ landmarks/             Catalogo e riconoscimento dei monumenti
â”‚   â”‚   â”œâ”€â”€ osm/
â”‚   â”‚   â”‚   â”œâ”€â”€ download.py        Download esplicito, checksum e ripresa
â”‚   â”‚   â”‚   â”œâ”€â”€ blocks.py          Lettura dei blocchi PBF
â”‚   â”‚   â”‚   â”œâ”€â”€ index.py           Indice persistente e accesso diretto ai blocchi
â”‚   â”‚   â”‚   â”œâ”€â”€ parser.py          Livelli OSM, archetipi e altezze di default
â”‚   â”‚   â”‚   â”œâ”€â”€ importer.py        Conversione del solo estratto locale
â”‚   â”‚   â”‚   â””â”€â”€ sector.py          Estrazione e generazione di un settore
â”‚   â”‚   â”œâ”€â”€ sources/               Adattatori PBF locale e settore elaborato
â”‚   â”‚   â””â”€â”€ cli/prepare.py         Implementazione dei comandi di manage.py
â”‚   â””â”€â”€ tests/                     Test del mondo e piccoli fixture OSM
â”œâ”€â”€ game-engine/
â”‚   â”œâ”€â”€ play.py                    Avvio del gioco
â”‚   â”œâ”€â”€ game_engine/
â”‚   â”‚   â”œâ”€â”€ cli.py                 Composizione del provider e del frontend
â”‚   â”‚   â”œâ”€â”€ core/
â”‚   â”‚   â”‚   â”œâ”€â”€ player.py          Giocatore, occupazione e spawn sicuro
â”‚   â”‚   â”‚   â”œâ”€â”€ collision.py       Collisioni continue e scorrimento lungo i muri
â”‚   â”‚   â”‚   â”œâ”€â”€ session.py         Simulazione indipendente dalla finestra
â”‚   â”‚   â”‚   â”œâ”€â”€ building_style.py  Materiali distinti per case, palazzi e capannoni
â”‚   â”‚   â”‚   â”œâ”€â”€ visual_theme.py    Palette sostituibile senza dipendenze dal motore
â”‚   â”‚   â”‚   â”œâ”€â”€ contracts.py       Interfacce di fisica e frontend
â”‚   â”‚   â”‚   â””â”€â”€ landmarks/         Mesh dei monumenti indipendenti da Panda3D
â”‚   â”‚   â””â”€â”€ rendering/panda3d/     Tutte le dipendenze dal motore grafico attuale
â”‚   â”œâ”€â”€ assets/textures/           PNG sostituibili per tetti, strade e superfici
â”‚   â””â”€â”€ tests/                     Test di simulazione, camera e geometrie
â”œâ”€â”€ data/
â”‚   â”œâ”€â”€ data_store/
â”‚   â”‚   â”œâ”€â”€ paths.py               Unico punto per i percorsi dei dati
â”‚   â”‚   â”œâ”€â”€ settings.py            Quote di disco e memoria
â”‚   â”‚   â”œâ”€â”€ chunk_cache.py         Cache compressa, scadenza e pulizia
â”‚   â”‚   â”œâ”€â”€ memory.py              LRU riusabile per chunk, blocchi e attributi
â”‚   â”‚   â”œâ”€â”€ codec.py               Codifica binaria compressa delle geometrie
â”‚   â”‚   â””â”€â”€ contracts.py           Interfaccia per sostituire la cache
â”‚   â”œâ”€â”€ downloads/                 PBF, GeoJSON e indice persistente
â”‚   â”œâ”€â”€ datasets/                  Descrittori .world.json
â”‚   â”œâ”€â”€ cache/chunks/              Chunk derivati compressi
â”‚   â”œâ”€â”€ cache/sectors/             Soli settori visitati gia convertiti
â”‚   â”œâ”€â”€ exports/                   Eventuali scene JSON esportate
â”‚   â””â”€â”€ tests/                     Test della gestione della memoria
â”œâ”€â”€ bootstrap.py                   Import dei tre pacchetti senza installazione
â”œâ”€â”€ run_tests.py                   Unico comando per i test
â””â”€â”€ requirements.txt               Dipendenze del progetto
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
Posizione â†’ vicinato di chunk â†’ RAM / cache dei chunk
                              â†’ settore gia pronto?
                                â†’ si: legge il settore locale
                                â†’ no: indice â†’ blocchi PBF â†’ converte il settore
                              â†’ scena comune â†’ simulazione + renderer
```

I chunk sono tile slippy a zoom 16. Per ammortizzare l'estrazione, un settore
contiene 16Ã—16 chunk e viene convertito soltanto quando richiesto. L'indice evita
di scansionare l'intera Italia per ogni settore nuovo. La prima generazione
richiede comunque lettura, ricostruzione e classificazione; non e istantanea.

La selezione usa nodi dell'area con un margine di 0,02 gradi e completa i
riferimenti esterni e le relazioni annidate. Un poligono enorme che racchiude
l'intera zona senza nodi nel margine puo non essere incluso. La copertura dei
dati segue il GeoJSON, comprese rientranze e buchi. Finche i dati oltre il bordo
non sono pronti, il giocatore rimane nell'area disponibile.

Le quote predefinite sono 256 MiB per i chunk, 512 MiB per i settori, 30 giorni
dall'ultimo uso; il client configura 128 chunk in RAM e un vicinato attivo di 25 chunk. I dati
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
anche dopo il messaggio `[stream] scena aggiornata`. **T** mantiene i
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

I dati OSM richiedono l'attribuzione **Â© OpenStreetMap contributors, ODbL**, gia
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


## Suolo neutro delle citta

Gli spazi non classificati fra gli edifici usano ora una tinta grigio-beige da
pavimentazione, anziche il verde del terreno generico. La selezione e calcolata
una volta per scena dalle impronte gia caricate: nuclei di edifici vicini e
fabbricati grandi generano un fondo urbano con transizione morbida al paesaggio.
Una casa isolata mantiene soltanto un piccolo spazio neutro attorno all'impronta.

Parchi, giardini, boschi e altre aree verdi esplicitamente mappate in OSM conservano
il proprio materiale; i versanti fuori dall'abitato mantengono palette naturale,
ombreggiatura e curve di quota. Nei mondi senza DEM il suolo neutro usa il materiale
pavimentato. La regola e in `game_engine/core/ground_palette.py`, senza nuovi dati,
conversioni del PBF o lavoro ripetuto ad ogni frame.

Per la prova, riavvia il gioco nella stessa zona e confronta gli spazi fra le case
con parchi e pendii esterni. La modifica non richiede di cancellare la cache.


## Prestazioni: diagnostica GPU e riuso dei chunk grafici (primo passo)

Avvio da `everywhere`, senza nuovi dataset o dipendenze:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.70643 --lon 15.72770 --diagnostics
```

**F3** apre/chiude il pannello. Il dispositivo riportato proviene dal contesto
OpenGL realmente usato da Panda3D: non viene dedotto dalla scheda installata.
Il terminale stampa anche vendor, versione OpenGL/driver e percorsi Python.
Il piccolo rendering di verifica fuori schermo su questo PC ha usato
`Intel(R) UHD Graphics`; la prova nella finestra deve confermare quale dispositivo
viene scelto per il gioco.

Se compare Intel anziche NVIDIA, in Windows aprire **Impostazioni > Sistema >
Schermo > Grafica**, aggiungere l'app desktop `venv\Scripts\python.exe` del
progetto e scegliere **Prestazioni elevate**, poi riavviare il gioco. Se la
scelta non cambia, usare anche il percorso dell'interprete base stampato nel
terminale. Il progetto non modifica le preferenze GPU globali di Windows.
Guida Microsoft: https://support.microsoft.com/en-au/windows/hardware/display-graphics/optimizations-for-windowed-games-in-windows-11

Le misure distinguono:

- FPS, durata media e percentile 95 degli ultimi 120 frame, includendo i picchi;
- durata dell'ultimo caricamento dati locale, compresa l'eventuale generazione;
- preparazione dello snapshot sul worker CPU, con DEM, firme e collisioni;
- tempo CPU di costruzione dei soli chunk grafici mancanti;
- chunk riusati/nuovi e occupazione **stimata dei buffer geometrici in RAM**.

Non sono misurati utilizzo GPU, tempo GPU o VRAM. Il VSync resta attivo: un FPS
limitato dalla sincronizzazione non dimostra che la scheda sia satura.

La scena grafica e ora una composizione di tile riutilizzabili. Aggiungere un
vicino non ricostruisce automaticamente quelle gia pronte. Le firme includono
un contesto ai bordi (strade, edifici, superfici e profili di ponti/gallerie),
cosi un nuovo dato vicino puo invalidare anche una tile esistente quando serve.
I bordi sono ritagliati in GPU per evitare superfici sovrapposte; il DEM usa una
griglia stabile nel riferimento comune. Le chiome hanno un solo centro proprietario
per tile e restano intere ai bordi.

La cache grafica vive **nella sessione**, separata dalle cache dati su disco:
limite di 24 risorse e 128 MiB di buffer stimati. I nodi visibili e quelli dello
snapshot in preparazione sono protetti; la quota puo essere superata mentre
sono tutti necessari, poi vengono espulsi gli inattivi meno recenti. La stima
non comprende texture, overhead Python/Panda o memoria duplicata dal driver.
Non vengono salvati nuovi archivi grafici su disco. Al riavvio la grafica si
ricostruisce; la cache dati esistente continua a funzionare.

Il ricentramento del riferimento dopo circa 2 km, oppure un cambio di risoluzione
DEM per geometrie molto estese, invalida la grafica: questo primo passo privilegia
coerenza di quote e texture. Anche ponti/gallerie modificati possono invalidare
piu tile. Il primo accesso a un settore ancora assente continua a richiedere
elaborazione locale dal PBF. Il budget di 4 ms cede il controllo fra operazioni:
una singola triangolazione o unione di nodi puo ancora superarlo.

Componenti sostituibili:

- `game_engine/core/visual_chunks.py`: piani, firme e finestre DEM, senza Panda3D;
- `data_store/graphics_cache.py`: cache LRU con risorse protette, senza backend;
- `rendering/panda3d/chunks.py`: costruzione e istanze dei nodi Panda3D;
- `core/performance.py` e `rendering/panda3d/diagnostics.py`: misure e pannello.

### Prova manuale di questo passo

1. Avviare il comando sopra; leggere la riga GPU e attendere il caricamento iniziale.
2. Muoversi con Shift attraverso uno o due bordi di chunk. Nel terminale compariranno
   righe `[grafica] riusati: ... | nuovi: ...`: dopo l'avvio devono comparire riusi
   quando parte della zona resta invariata. I conteggi non sono fissi.
3. Tornare nella stessa zona senza chiudere il gioco: i chunk ancora in RAM e con
   firma identica devono essere riusati. Confrontare soprattutto il tempo grafico,
   distinto dalla preparazione dati CPU.
4. Controllare tetti, strade e terreno ai bordi, provare T e H anche durante il
   caricamento e verificare con V che le collisioni rimangano corrette.

Non cancellare le cache o rigenerare l'indice Italia per questa prova.


## Grafica, passo 2: palette vivace

Il tema cromatico e raccolto in `game-engine/game_engine/core/visual_theme.py`:
sono tuple RGB/RGBA e dizionari di materiali, senza dipendenze da Panda3D.
Per cambiare stile modificare quel modulo e riavviare il gioco. La firma dei
chunk grafici include `PALETTE_VERSION`; i dati geografici su disco non dipendono
dalla palette e non devono essere rigenerati.

L'acqua usa un blu piu acceso; verde e chiome sono piu vivaci; tetti in tegole
usano terracotta/arancio e quelli piani una tinta chiara fredda. Pareti e pietra
sono piu luminose. I colori espliciti degli edifici forniti da OSM continuano
a prevalere sui ripieghi del tema. Strade principali, strade locali, sterrati
e pavimentazioni conservano materiali distinti.

Gli spazi cittadini restano grigio-beige e il paesaggio usa una scala altimetrica
piu satura. Il builder accetta una palette terreno opzionale senza importare
componenti del client. I PNG sostituibili non vengono sovrascritti: il tema
modula le texture gia presenti. Mipmap e ingrandimento nearest restano attivi,
cosi l'uscita rimane pixelata e i dettagli lontani non scintillano.

Si tratta di materiali applicati durante la costruzione: nessun nuovo effetto
a schermo intero, geometria, luce dinamica o elaborazione cromatica per frame.
Ombre trasparenti, simulazione e riuso dei chunk restano collegati agli stessi
componenti. Non occorre modificare la GPU o cancellare cache per questa prova.

### Prova manuale

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.70643 --lon 15.72770 --diagnostics
```

1. Confrontare tetti, pareti e fondo stradale nell'abitato di San Giovanni Rotondo.
2. Uscire verso le zone verdi: il paesaggio deve risultare piu vivace, conservando
   ombreggiatura e curve di quota. T alterna i dettagli; H le curve di quota.
3. Attraversare un bordo e tornare indietro. F3 e le righe `[grafica]` devono
   continuare a indicare il riuso dei chunk invariati. Verificare che i tetti
   restino stabili durante movimento e zoom.

Per vedere anche il blu dell'acqua, si puo usare l'area gia suggerita di Bolzano
(`--lat 46.49680 --lon 11.35810`) e raggiungere il fiume. Il primo accesso a un
settore ancora assente richiede sempre la normale preparazione locale dal PBF.

Verifica automatica: 144 test superati; rendering sintetico fuori schermo e
riuso della stessa risorsa grafica controllati. La resa nelle zone reali viene
confermata con la prova manuale.


## Grafica, passo 3: pixel puliti e facciate distinte

Il profilo predefinito usa **640x360 fissi**, ingranditi con nearest 2x nella
finestra 1280x720. Il buffer richiede esplicitamente colori a 8 bit per canale
e profondita a 24 bit. Il tasto P non alterna piu il rendering a piena risoluzione:
P cambiava la risoluzione, non caricava dati geografici piu dettagliati.

Rispetto al precedente 320x180, il buffer interno ha quattro volte i pixel:
e un piccolo aumento fisso di memoria e lavoro GPU per rendere piu leggibili
sagome e dettagli, senza supersampling o nuovi passaggi. Colore RGBA8 e depth
richiedono nell'ordine di 2 MiB per il solo buffer, prima di padding e overhead
del driver; non e una misura della memoria totale. Si puo ripristinare
`ViewSettings.pixel_scale=4` per un profilo piu economico mantenendo le nuove
texture. F3 permette di confrontare le prestazioni nel mondo reale.

Le texture standard usano campiture uniformi, pochi accenti del prato e tegole
piu larghe. Si evita la puntinatura casuale e la scacchiera fitta della vecchia
pavimentazione. Le mipmap restano attive per evitare moire e scintillio quando
si allontana lo zoom. I contorni dei tetti generici sono neri e sottili; le ombre
mantengono la stessa trasparenza leggera.

`core/building_style.py` distingue piccoli volumi, case, palazzi e capannoni.
Preferisce archetipo e piani OSM; altezza e area sono indizi visivi quando
mancano informazioni. Questa selezione non ricostruisce con certezza il tipo
reale di abitazione. Non cambia altezza, impronta, dettagli monumentali o collisioni.
Le case hanno poche aperture e non ricevono gli impianti casuali da condominio;
i palazzi usano moduli finestra distanziati in metri e i capannoni pannelli semplici.
Le facciate riusano gli stessi triangoli. Sono aggiunti soltanto tre piccoli PNG
64x64 sostituibili, senza nuovi dataset o oggetti per ogni finestra.

I vecchi asset standard sono aggiornati automaticamente solo quando il loro
hash corrisponde alla ricetta originale. I PNG personalizzati rimangono intatti.
Non occorre cancellare le cache dati o rigenerare l'Italia; riavviare il gioco
per caricare materiali e ricette nuovi. La firma grafica e versionata, e il
riuso dei chunk continua a funzionare.

### Prova manuale di questo passo

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.70643 --lon 15.72770 --diagnostics
```

1. Verificare nell'HUD la risoluzione **640x360**. P non deve piu cambiarla.
2. Avvicinarsi alle case: controllare contorni neri, facciate meno ripetitive e
   assenza di impianti da palazzo sui piccoli volumi. Le facciate si leggono
   soprattutto sui lati dello schermo o usando temporaneamente C.
3. Confrontare prato, piazze e tetti a due livelli di zoom e durante il movimento:
   la puntinatura deve diminuire e le texture devono restare ancorate al mondo.
4. Attraversare un bordo e tornare: F3 deve continuare a mostrare chunk riusati;
   V deve confermare che il puntino resta libero. Controllare anche FPS e p95,
   per valutare sul PC il piccolo aumento della risoluzione interna.

Verifiche: 147 test superati, compresi migrazione degli asset, UV metriche e
scelta dei materiali; rendering fuori schermo, buffer fisso e riuso controllati.


## Grafica, passo 4: scale OSM e bordure urbane leggere

Il dataset gia conserva le scale come strade con `highway=steps` (riferimento:
https://wiki.openstreetmap.org/wiki/Tag:highway%3Dsteps). Ora hanno una resa distinta,
con estremi diritti e gradini trasversali che seguono la polilinea originale,
anche in curva. `steps.png`, 64x64 e sostituibile, usa una pedata chiara e un
bordo scuro. La larghezza proviene dal modello OSM/default gia esistente.

I gradini sono **stilizzati**: la ripetizione ogni 0.65 m serve alla lettura
pixelata. Questo passo non recupera `step_count`, corrimano, scale indoor separate
o geometrie `area:highway=steps` che non siano gia nel modello lineare. Le quote
seguono il DEM, oppure i profili di ponti/gallerie esistenti; non si costruiscono
alzate fisiche per ogni gradino. Il puntino mantiene la stessa manovrabilita e
le stesse collisioni. Non si inventano scale sui pendii privi del tag OSM.

Sono aggiunte bordure sottili, interne alle superfici di piazze, parchi e giardini.
Vengono interrotte in corrispondenza di strade, binari a raso e impronte degli
edifici. Non sono ostacoli. Boschi e altri grandi usi naturali del suolo non
ricevono cordoli urbani. Sono esaminati al massimo 96 segmenti per tile,
in piccoli gruppi; frammenti troppo complessi vengono omessi. Il ritaglio avviene
prima di allargare le linee, per evitare di elaborare inutilmente interi assi
ferroviari fuori dalla tile.

I nuovi dettagli sono statici, raggruppati e conservati dalla cache grafica.
Non ci sono oggetti per singolo gradino, controlli aggiuntivi nel ciclo di
movimento o download. Non e cambiato lo schema dei chunk: non occorre rigenerare
settori, indice o Italia. Riavviare il gioco per caricare la nuova ricetta grafica.

Componenti sostituibili:

- `game_engine/core/pedestrian.py`: nastri delle scale, UV longitudinali e bordure,
  senza dipendenze da Panda3D;
- `rendering/panda3d/pedestrian.py`: applicazione delle UV alla mesh esistente;
- `rendering/panda3d/details.py`: pubblicazione dei gruppi statici di bordure;
- `assets/textures/steps.png`: motivo originale, generato al primo utilizzo.

### Prova manuale vicino a una scala verificata nella cache locale

Nel dataset gia presente, Via Camillo Benso Conte Cavour a San Giovanni Rotondo
contiene il tratto `w1375556382`, lungo circa 8.2 m. Il punto medio e stato
verificato libero nella scena locale con raggio di 0.5 m:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.7054957 --lon 15.725867 --diagnostics
```

1. Avvicinare lo zoom e cercare le righe trasversali della scala. Percorrerla in
   entrambe le direzioni: il puntino deve muoversi come prima. V verifica lo
   spazio libero. Il renderer puo scegliere uno spawn vicino se necessario.
2. Muoversi e cambiare zoom: i gradini devono restare ancorati al percorso e
   diventare piu discreti in lontananza. T permette il confronto dei materiali.
3. Cercare piazze e parchi: le bordure devono rimanere sottili e lasciare liberi
   gli accessi delle strade. Non compaiono sui boschi.
4. Attraversare un bordo di chunk e tornare indietro; F3 deve continuare a mostrare
   il riuso dei chunk invariati. Valutare FPS e p95 come nelle prove precedenti.

Altre scale gia trovate nella cache sono Via Antonio Placentino e Via San Donato.
Le coordinate e gli ID sopra provengono dai file locali, non da richieste Overpass.

Verifiche: 154 test superati, con controlli su parsing OSM, orientamento e fase dei
gradini, conservazione delle quote/triangoli, estremi diritti, accessi liberi,
limiti delle bordure e riuso di un chunk completo con scale sul DEM. Verificata
anche la resa fuori schermo di scale orizzontali, verticali e curve.


## Grafica e movimento, passo 5: arredi, guardrail e livelli pedonali

Il parser conserva ora tre livelli aggiuntivi, senza cambiare gli indici numerici
precedenti del formato: `street_objects`, `barriers`, `openings`. Le panchine
(`amenity=bench`) e i lampioni (`highway=street_lamp`) provengono da nodi OSM reali;
non vengono distribuiti casualmente dove la mappa non li descrive. Gli oggetti
marcati come interni vengono ignorati. I riferimenti ai tag sono:
https://wiki.openstreetmap.org/wiki/Tag:amenity%3Dbench e
https://wiki.openstreetmap.org/wiki/Tag:highway%3Dstreet_lamp.

### Costo degli arredi

Sono inclusi due modelli originali a poche facce, condivisi e raggruppati per
materiale. Al massimo 128 arredi vengono selezionati per tile con criterio stabile,
indipendente dalla camera. Un oggetto al bordo appartiene a una sola tile e non
viene tagliato a meta. I lampioni non aggiungono illuminazione dinamica, ombre
calcolate per frame o nuove texture. Gli arredi sono decorativi e non aggiungono
collisioni; restano visibili anche disattivando le texture con T.

### Barriere e collegamenti tra livelli

Sono recuperate le linee OSM `guard_rail`, `wall`, `retaining_wall`, `city_wall`,
`fence`, le scarpate `natural=cliff` e `man_made=embankment`. Grafica e collisioni
usano le stesse linee preparate con i varchi, evitando di mostrare passaggi che
la fisica considererebbe chiusi. Un indice spaziale dei segmenti limita le ricerche
al tratto vicino al giocatore. Il controllo riguarda l'intero spostamento, quindi
il turbo non permette di saltare una barriera sottile.

I varchi puntuali mappati vengono aperti se percorribili a piedi. Accessi vietati,
privati o chiusi a chiave non aprono la linea della barriera. Un cancello chiuso
isolato, senza una barriera lineare associata, non introduce un ostacolo da solo.
Le strade che attraversano davvero una barriera allo stesso livello e le scale
collegate ad essa creano aperture della larghezza del percorso. Un tracciato
parallelo non cancella il muro. Ponti e gallerie non aprono varchi nel muro
sottostante e le collisioni distinguono il `layer` stradale attivo. V e lo scambio
degli snapshot usano lo stesso controllo del movimento, anche quando il puntino
e fermo su un ponte o dentro una galleria.

Sulle autostrade a raso (`motorway` e `motorway_link`) vengono aggiunti guardrail
stilizzati ai lati dove una barriera mappata non copre gia il lato. Le connessioni
stradali consentono di entrare e uscire, mentre i tratti continui impediscono
l'attraversamento laterale. La posizione del ripiego dipende dalla larghezza
OSM/default della strada: non e una ricostruzione esatta dell'impianto reale.
Sulle altre strade vengono usati soltanto guardrail effettivamente mappati.
Ponti e gallerie conservano i propri profili e parapetti esistenti.

I muri e le scarpate delimitano quindi zone pedonali che si possono raggiungere
passando dai collegamenti presenti, comprese le scale. **Non viene ricostruita
una citta multilivello completa dai soli DEM**: questi raster non risolvono
necessariamente piccoli terrazzamenti o salti verticali urbani. La pendenza da
sola non crea muri invisibili. Quote e superficie del DEM rimangono quelle
esistenti; le facce dei muri sono stilizzate, alte al massimo 4 m nel renderer.
Le barriere non aggiungono salti, cadute o una simulazione fisica tridimensionale.
La completezza di livelli, muri e collegamenti dipende dai tag disponibili.

### Aggiornamento offline

`feature_schema=6` recupera dal PBF gia scaricato i dati che il vecchio parser
scartava. Il provider aggiorna una volta i soli settori richiesti e invalida i
chunk precedenti quando necessario. Non occorre cancellare manualmente la cache,
riscaricare l'Italia o ricostruire l'indice nazionale. La prima apertura di un
settore ancora alla versione precedente puo richiedere qualche secondo in piu.

E stato aggiornato il settore `12/2226/1524` di San Giovanni Rotondo: circa 22 s,
indice nazionale invariato. Il settore contiene 8 panchine, 114 barriere e 66
varchi, considerando tutte le geometrie dell'estratto con margine; non sono
conteggi del singolo chunk visibile. Non vi sono nodi lampione in questo settore.
Nel PBF locale sono stati invece trovati 406 nodi lampione nell'area di Bolzano
46.492â€“46.502 N, 11.350â€“11.365 E. Non sono state fatte richieste Overpass.

### Moduli sostituibili

- `world_builder/models.py`, `osm/parser.py`, `osm/importer.py`: dati e importazione;
- `game_engine/core/street_objects.py`: due modelli neutrali, orientamento e selezione;
- `game_engine/core/barriers.py`: linee solide, varchi e indice delle collisioni;
- `game_engine/rendering/panda3d/infrastructure.py`: istanze e geometrie statiche;
- `game_engine/core/visual_chunks.py`: firme locali e riuso anche dei nuovi dati.

Il modulo del mondo non importa Panda3D. La rete delle barriere viene preparata
prima di costruire le visuali, riusata dalla simulazione e inclusa nelle firme
grafiche. I vecchi snapshot restano protetti fino alla pubblicazione del nuovo.

### Prova manuale

Panchina verificata nel PBF locale, vicino al centro di San Giovanni Rotondo
(`n4995227635`). Il punto risulta libero nella scena:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.7068677 --lon 15.72628 --diagnostics
```

Fare qualche passo per spostare il puntino dalla seduta, poi avvicinare lo zoom.
La panchina deve rimanere ferma durante movimento e cambio di chunk.

Per un muro di contenimento realmente presente (`w1080298821`), il punto seguente
e stato verificato libero a circa 2 m dalla barriera, con spazio libero anche
dall'altro lato ma attraversamento diretto bloccato:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.70877009 --lon 15.71205546 --diagnostics
```

Provare ad attraversare il muro normalmente e con Shift: il puntino deve fermarsi.
Cercare l'estremita o un'apertura e passare da li. Le scale mappate che attraversano
un muro devono restare percorribili. V deve confermare una posizione libera.
Un semplice pendio privo di barriera non deve invece diventare un ostacolo.

Per i lampioni, usare questa posizione gia verificata nel PBF di Bolzano
(`n13531862099`); il settore verra aggiornato al primo accesso se necessario:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 46.4966397 --lon 11.3580682 --diagnostics
```

Avvicinare lo zoom e osservare il palo con braccio e testa chiara. La prova non
richiede una modalita notturna. Su un tratto autostradale, verificare che i lati
restino chiusi e che si possa uscire attraverso gli svincoli. F3 deve continuare
a mostrare il riuso dei chunk e permette di confrontare FPS e p95.

Verifiche completate: **166 test superati**, con importazione da un indice PBF
precedente, varchi aperti/chiusi, scale, livelli di ponti/gallerie, guardrail
continui e svincoli, contatti diagonali e turbo. Sono stati verificati fuori
schermo gli arredi, le campiture, lo scambio degli snapshot e il riuso grafico.


## Debug, passo 6: pixel art, omino e mezzi riutilizzabili

Le superfici hanno ora variazioni di tono a piccoli gruppi di pixel nella stessa
famiglia di colore. Pavimentazioni, tetti, terreno e chiome conservano la palette
vivace e i contorni neri, con accenti stabili anziche puntinatura casuale. Sono
aggiornati solo i PNG standard riconosciuti tramite hash. I file personalizzati
restano intatti. La scena usa ancora 640x360 fissi con ingrandimento nearest.

Il puntino e sostituito da sprite originali RGBA: omino con camminata e quattro
viste, elicottero con rotore, aereo con elica e barca con scia. L'omino non ruota
come un'icona durante gli spostamenti laterali. Gli atlanti sono piccoli, condivisi
e sostituibili in `game-engine/assets/sprites/`; ogni attore usa un solo quad.
L'animazione modifica solo fotogramma e posa, senza ricreare texture o geometrie.

### Comandi e regole

**M** cicla i mezzi. I tasti **1â€“5** permettono una scelta diretta e sono comodi
per i test. Un cambio rifiutato lascia attivo il mezzo precedente; il ciclo M
avanza comunque alla scelta successiva, senza rimanere bloccato sulla barca.

| Tasto | Modalita | Velocita debug | Vista iniziale | Regole |
| --- | --- | --- | --- | --- |
| 1 | A piedi | 44 m/s | 160 m | Edifici/barriere solidi; niente camminata sull'acqua, salvo ponti/gallerie percorribili |
| 2 | Elicottero | 250 m/s | 1 km | Quota di sicurezza 200 m; case, strade e terreno con LOD leggero |
| 3 | Aereo | 1000 m/s | 120 km | Quota debug 5 km; paesi, citta e ombreggiatura delle alture |
| 4 | Barca | 80 m/s | 260 m | Deve trovarsi interamente nell'acqua nota; non taglia rive o isole |
| 5 | Razzo | 150 km/s | 5500 km | Quota debug 200 km; soltanto terre emerse e oceano |

Sono velocita alte per esplorare il mondo nel debugger, non valori di una futura
simulazione realistica. Shift mantiene il turbo. WASD/frecce controllano il
movimento normalizzato; rotella e PageUp/PageDown regolano lo zoom. R torna alla
vista del mezzo attivo. V verifica la posizione usando la sua politica di
movimento, F3 mostra GPU, tempi, FPS e cache.

Si puo passare al volo dalla terra o dall'acqua. La barca non viene creata sulla
terra e il ritorno a piedi viene rifiutato sopra palazzi o acqua. Per provare la
barca, raggiungere acqua libera in elicottero e premere 4. Per tornare a piedi,
passare al volo, raggiungere terra libera e premere 1. Non vengono fatti
teletrasporti per forzare cambi non validi. Imbarco, sbarco, inerzia e manovre
realistiche sono futuri comportamenti di gameplay; le politiche sono gia separate.

Omino, barca ed elicottero richiedono la copertura del dataset e chunk locali
pronti. Aereo e razzo usano invece la cartografia mondiale offline: possono
sorvolare anche paesi senza PBF locale, ma in quelle zone non possono scendere.
Le velocita di aereo e razzo sono intenzionalmente alte per il debugger.

### Dettaglio in quota

L'elicottero usa un costruttore dedicato che genera direttamente terreno rado,
strade, acqua, tetti e pareti semplici. Non costruisce arredi, alberi, ombre,
scale minute o texture dei muri per poi nasconderli. I chunk di questo LOD sono
riusati nella stessa cache limitata delle risorse urbane, con chiavi separate.
Il vicinato passa da 9 a 25 chunk; dati e collisioni locali restano necessari.

Aereo e razzo usano un altro provider e tile geografiche molto piu grandi.
Non generano edifici o DEM per tutta la nazione; durante il volo lo streaming
urbano e sospeso. Il dettaglio completo viene preparato quando si richiede
la discesa. Un lavoro locale gia avviato puo comunque terminare in background.

### Mare dal PBF locale

`feature_schema=8` conserva le coste OSM e costruisce una maschera marina locale
quando si prepara il settore. La direzione segue la regola OSM: terra a sinistra,
acqua a destra (https://wiki.openstreetmap.org/wiki/Tag:natural%3Dcoastline).
I vertici condivisi delle coste sono conservati in E7 senza arrotondamenti metrici
separati; piccoli scarti tra estremi quasi coincidenti vengono ricongiunti.

La poligonizzazione mantiene le isole. Coste interrotte o ambigue non devono
riempire di mare l'intera citta. Il contesto costiero puo classificare anche un
settore interamente marino adiacente; se manca qualunque informazione sufficiente,
non viene inventato un oceano navigabile. Non e una maschera globale degli oceani:
barca e mondo restano limitati ai dati e alla copertura locali.

Le superfici marine diventano normali poligoni d'acqua compressi. Prima di
triangolarle e appoggiarle al DEM vengono ritagliate sulla tile grafica: un grande
settore marino non viene rielaborato per intero per ogni chunk. Il controllo della
barca riguarda tutto il tragitto, non solo gli estremi, e tiene conto dello scafo.
Sono usati anche gli altri poligoni d'acqua gia disponibili. Non vengono simulati
onde, maree o fondali; la resa delle superfici conserva il DEM esistente.

Il provider aggiorna una volta i settori precedenti dal PBF gia sul disco,
riusando l'indice nazionale. Non cancellare le cache e non riscaricare l'Italia.
Il primo accesso a un settore da aggiornare puo quindi richiedere piu tempo.

### Componenti riutilizzabili

- `core/mobility.py`: profili dei mezzi, velocita, ingombri, zoom e preferenze di dettaglio;
- `core/navigation.py`: politiche su terra, acqua e aria, copertura e quote di volo;
- `core/movement.py`: movimento continuo e scorrimento condivisi con le collisioni;
- `core/session.py`: cambio mezzo, stato e animazione della simulazione;
- `core/sprite_art.py`: griglie RGBA e sequenze indipendenti dal motore;
- `rendering/panda3d/actor.py`: atlanti e quad del backend attuale;
- `world_builder/osm/coast.py`: derivazione offline della maschera marina.

Le regole non importano Panda3D. Nel gameplay possono essere collegate ad altri
input, sprite o motori senza riscrivere le politiche di movimento e la cache.

### Prova manuale completa vicino al mare

E stato verificato un punto di terra libero a Manfredonia, vicino alla costa:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.62514011 --lon 15.91343075 --diagnostics
```

1. Muoversi a piedi: l'omino deve animarsi e guardare nella direzione del movimento.
   Osservare da vicino tetti e terreno; i piccoli accenti di tono devono restare
   ancorati durante spostamento e zoom.
2. Premere 2: sprite, velocita e vista cambiano. Sorvolare un edificio; il mezzo
   deve passare sopra. Provare 1 sopra il palazzo: il cambio deve essere rifiutato.
3. Premere 3: l'aereo e piu veloce e la mappa piu ampia, con meno dettagli minuti.
   Tornare su terra libera e premere 1: dettagli e collisioni pedonali ritornano.
4. Tornare in elicottero e dirigersi verso l'acqua blu a sud. Un punto d'acqua
   verificato e circa 41.62397865 N, 15.91323535 E. Premere 4 quando si e abbastanza
   lontani dalla riva da contenere lo scafo. La barca deve navigare nell'acqua e
   fermarsi contro la costa anche col turbo. Premere 4 sulla terra deve fallire.
5. Per tornare a piedi, premere 2, raggiungere terra libera e premere 1. Controllare
   con V la posizione e con F3 il riuso dei chunk durante i passaggi.

Il settore costiero e stato preparato e controllato sul PBF reale. Nelle tre tile
esaminate la maschera marina non copre gli edifici; sono stati verificati un punto
pedonale e un punto navigabile. Anche la prova fuori schermo con dati reali e DEM
ha completato omino, volo, barca e ritorno a terra.

Verifiche: **180 test superati**, incluse coste/isole, piccoli errori agli estremi,
importazione E7, scafo e attraversamenti continui, rifiuto dei cambi illegali,
quote dei volumi alti, animazioni, dettaglio reversibile e riuso dei chunk.

## Debug, passo 7: quote, nazioni e continenti

Questo passo sostituisce il vecchio volo limitato al vicinato urbano.
La camera rimane verticale; le quote sono profili del debugger, non una
simulazione aeronautica o orbitale. L'aereo usa una vista regionale in Mercatore; il razzo una proiezione
ortografica sferica con illuminazione e bordo del pianeta. La longitudine e
ciclica e il viaggiatore mantiene il limite di circa +/-85 gradi di latitudine.

### Dati mondiali, senza download durante il gioco

La cartografia Natural Earth autorizzata e gia presente. Il pacchetto runtime
`data/geography/natural-earth.json.gz` pesa circa **814 KiB** e contiene paesi
1:50m, terre emerse 1:110m e centri con almeno 100000 abitanti. Le citta sono
piccoli segni cartografici di centri reali, non strade o quartieri inventati.
Nel razzo non compaiono ne citta ne confini nazionali.

Le sorgenti sono in `data/downloads/natural-earth/`. Insieme al pacchetto occupano
circa 4.7 MiB. Natural Earth e in [pubblico dominio](https://www.naturalearthdata.com/about/terms-of-use/).
I GeoJSON provengono dal [repository del progetto Natural Earth](https://github.com/nvkelso/natural-earth-vector/tree/master/geojson).

Il gioco apre solo file locali. Per ricreare il pacchetto dai sorgenti gia salvati:

```powershell
.\venv\Scripts\python.exe world-builder/prepare_overview.py
```

Solo se mancano i sorgenti, lo stesso script con `--download` li scarica
esplicitamente. Non modifica l'Italia, l'indice PBF o il dataset delle altitudini.

### Componenti e prestazioni

- `world_builder/overview.py`: sorgente geografica neutrale, indice spaziale,
  selezione delle tile, ritaglio e triangolazione fuori dal frame.
- `rendering/panda3d/overview.py`: adattatore grafico geografico, un solo lavoro
  CPU pendente e al massimo una tile trasferita alla grafica per frame.
- `rendering/panda3d/aerial.py`: costruttore urbano economico dell'elicottero.
- `core/mobility.py`: velocita, quote, zoom e scelta della vista mondiale.
- `core/session.py`: movimento geografico normalizzato, riusabile senza Panda3D.
- `rendering/panda3d/app.py`: coordina sospensione dello streaming urbano e rientro.

Il LOD geografico dipende dall'ampiezza della vista, con una corona di anticipo
intorno allo schermo. Non si espande una griglia di migliaia di tile urbane z16.
La cache CPU conserva al massimo 96 tile, quella grafica 72; quelle vecchie
vengono rilasciate. Il pacchetto sorgente e permanente, senza file nuovi a ogni
spostamento. La cache grafica urbana limita le risorse inattive e riusa sia
chunk completi sia quelli semplificati dell'elicottero.

Nelle prove effettuate la vista iniziale dell'Italia richiede 20 tile geografiche,
quella continentale 24, compresa la corona di anticipo. Sono esempi misurati,
non limiti fissi per qualunque posizione e zoom. Su un chunk reale di Manfredonia,
con quote, costa, 131 edifici e 85 strade, il LOD dell'elicottero ha prodotto
10 mesh in circa 225 ms di costruzione CPU; non e una misura degli FPS.
Il primo accesso a un settore PBF non ancora pronto conserva i suoi tempi di
estrazione e conversione: questa modifica evita di farlo alla scala mondiale.

### Prova manuale

Dalla cartella del progetto, avvia come prima:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.62514011 --lon 15.91343075 --diagnostics
```

1. Premi **2**: vista larga circa 2.2 km, elicottero a 650 m sopra terreno/tetti,
   case leggibili e meno dettagli. La prima preparazione del vicinato 5x5 puo
   richiedere attesa, poi le risorse vengono riusate.
2. Premi **3** e **R**: vista regionale di 180 km, paesi e citta come piccole
   sagome urbane e rilievo ombreggiato. L'HUD indica "Chunk urbani sospesi".
3. Premi **5** e **R**: sprite del razzo e globo alla scala di 12000 km; coste,
   terre emerse e oceano, con curvatura e luce. Nessun edificio o segno di citta.
4. Muoviti con WASD/frecce e Shift; rotella cambia zoom, R ripristina quello del
   mezzo. Il vicinato geografico anticipa il bordo e le tile vengono riusate.
5. Sopra l'Italia premi **2**: se il vicinato locale manca, il movimento si ferma
   durante la preparazione della discesa. La vista resta in quota fino a quando
   la destinazione e pronta. **3** o **5** annullano la discesa e riprendono il volo.
6. Una volta in elicottero, cerca terra libera e premi **1**. Collisioni e dettagli
   completi devono tornare. **4** rimane la barca, con le stesse regole sull'acqua.
7. Fuori dal dataset italiano, **1**, **2** e **4** devono rifiutare la discesa
   con un messaggio, lasciando disponibile il viaggio geografico. Non viene
   inventato terreno giocabile dove mancano i dati locali.

Sono state controllate fuori schermo le immagini nazionali e continentali,
la sospensione delle richieste urbane, il rifiuto della discesa fuori dataset,
il caricamento asincrono di una destinazione diversa e il ritorno al dettaglio
pedonale. Il LOD dell'elicottero e stato provato anche con dati reali e DEM.

Verifica finale del passo 7: **188 test superati**.

## Debug, passo 8: vista regionale dell'aereo, paesi e rilievi

L'aereo e stato riportato a **180 km** di larghezza iniziale, quota debug di
**9000 m** e velocita di **700 m/s** (Shift mantiene il turbo). La rotella consente
circa 63-360 km; R torna a 180 km. Sono dimensioni adatte a una parte della Puglia,
non all'intera Italia. Si rimane su un LOD cartografico: nessuna conversione
massiva di edifici, strade o chunk urbani durante il viaggio.

### Centri abitati e quote gia disponibili

`data/geography/settlements.json.gz` contiene circa 15900 centri di tipo city,
town e village estratti dal PBF locale, compreso San Giovanni Rotondo. Il catalogo
pesa circa 284 KiB. Sono coordinate OSM reali; le sagome urbane e i piccoli tratti
interni sono simboli generalizzati, con ingombro stimato dalla popolazione o da
una dimensione nominale per tipo. Non sono impronte esatte degli abitati.
Natural Earth resta disponibile per i centri maggiori fuori dall'estratto locale.

`data/geography/italy.relief.npz` contiene 129x129 quote per ciascuno dei 110 DEM
locali disponibili, circa 2.4 MiB compressi. Il gioco campiona questi piccoli
array: non apre ne decomprime i raster HGT originali durante il volo.
Tinte altimetriche e luce da nord-ovest mettono in evidenza montagne, valli e
colline senza inclinare la camera o modificare le collisioni.

Le alture sono rappresentate nella copertura dei DEM preparati, attualmente
l'Italia e le fasce coperte dai file locali. Fuori copertura resta la tinta di
base cartografica: non e stato aggiunto un DEM mondiale. Nodata e quote mancanti
restano esplicitamente sconosciuti; il bordo del dataset non produce pareti false.

La preparazione e gia stata eseguita. Se in futuro cambi il PBF o aggiungi DEM,
puoi aggiornare soltanto questi piccoli pacchetti, senza scaricare nuovi dati:

```powershell
.\venv\Scripts\python.exe world-builder/prepare_regional.py
```

Lo script riusa i risultati se dimensione/data delle sorgenti sono invariate.
La prima creazione dei centri legge una volta i blocchi dei soli nodi indicizzati,
filtrando place in codice nativo. Non prepara geometrie urbane nazionali.
La prima creazione delle quote riduce i DEM gia presenti; `--force` rigenera
esplicitamente. Sono supportati `--dataset` ed `--elevation-dataset` per scegliere
le sorgenti. Il pacchetto regionale attivo e unico: una preparazione con sorgenti
diverse lo sostituisce. Nessun accesso HTTP in questo script o nel gioco.

### Curvatura nella vista del razzo

Il razzo conserva la scala iniziale di 12000 km e ora mostra una sfera con oceani,
continenti, illuminazione morbida e un leggero bordo atmosferico contro lo spazio.
La proiezione ortografica centra la Terra sulla posizione del viaggiatore e si
aggiorna durante il movimento. Alla scala regionale la curvatura non viene
esagerata artificialmente. La camera resta verticale.

Il globo usa **un solo quad**, una texture 2048x1024 RGBA (8 MiB non compressi,
non una misura della VRAM) e un piccolo shader GPU che ricava latitudine e
longitudine dalla superficie sferica. La texture viene preparata una volta sul
worker e riusata; per muoversi cambiano soltanto tre vettori dello shader.
Non vengono create mesh del pianeta o texture nuove per ogni frame.
I rilievi locali sono visibili anche nella texture del globo, nei limiti della
risoluzione; i centri abitati non vengono disegnati dal razzo.

### Moduli riutilizzabili e verifica

- `world_builder/terrain/overview.py`: campionamento delle quote ridotte e colori del rilievo;
- `world_builder/overview.py`: centri abitati, tile regionali e raster geografico del globo;
- `game_engine/core/globe.py`: base geografica est/nord/verticale senza dipendenze grafiche;
- `rendering/panda3d/geography_mesh.py`: mesh UV, texture e shader del backend attuale;
- `prepare_regional.py`: preparazione esplicita delle sorgenti locali.

La cache conserva i risultati regionali e il globo. I limiti delle cache e la
sospensione dello streaming urbano restano quelli del passo 7. L'HUD distingue
"Vista regionale offline" e "Globo offline". La luce e le quote sono statiche;
il movimento non ricalcola hillshade o geometrie urbane.

Per provare:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.62514011 --lon 15.91343075 --diagnostics
```

1. **3**, poi **R**: devono vedersi Gargano, Tavoliere, Appennini e le sagome dei
   centri abitati. La vista deve misurare 180000 m. Muovendosi i rilievi e i paesi
   devono restare fermi sul territorio, senza texture che scivolano.
2. Rotella per avvicinarsi e R per ripristinare la scala. Shift resta il turbo.
3. **5**, poi **R**: deve comparire il globo contro lo spazio. Muovendosi devono
   ruotare coste e continenti; le sagome delle citta devono sparire.
4. **3**: ritorno immediato alla scala regionale con tile riusate. **2** prepara
   il rientro locale come prima; **1** su terra libera ripristina il dettaglio pedonale.
5. I rilievi devono comparire anche nelle Alpi/Appennini coperti dai DEM; fuori
   dalla copertura altimetrica il globo rimane una cartografia senza montagne inventate.

Verificati fuori schermo la resa regionale con dati reali, la compilazione dello
shader sulla GPU disponibile, il globo, il riuso delle risorse e il ritorno a terra.
**192 test superati**, inclusi campionamento e nodata delle quote ridotte,
paesi senza doppioni, scala regionale, cache e base ortonormale della sfera.

## Debug, passo 9: viste piu vicine

I valori attuali sostituiscono le ampiezze iniziali dei passi precedenti:

| Mezzo | Ampiezza iniziale | Quota debug |
| --- | --- | --- |
| Elicottero (2) | 1.8 km | 500 m sopra terreno e tetti |
| Aereo (3) | 150 km | 7500 m |
| Razzo (5) | 6000 km | 250 km |

Il razzo conserva la proiezione sferica ma mostra una porzione ravvicinata della
Terra: il disco e tagliato sopra e sotto, con il bordo curvo ancora percepibile.
Il suo zoom massimo e 6500 km, cosi anche allontanandosi con la rotella non torna
visibile l'intero pianeta. Il limite e un parametro del profilo di mobilita,
separato dal renderer. Quote e ampiezze sono impostazioni visive del debugger,
non un modello fisico di ottica o di volo orbitale.

Avvia come prima e premi **2**, **3**, **5** per confrontare le viste; **R**
ripristina sempre la nuova ampiezza del mezzo. Con il razzo prova anche ad
allontanarti con la rotella: la Terra deve restare parzialmente fuori schermo.
Cache, dati regionali, rilievi, rotazione del globo e regole di discesa restano
quelli dei passi precedenti. Non servono preparazioni o download aggiuntivi.

## Debug, passo 10: quote richieste e caricamento giocabile progressivo

Questi valori sostituiscono quelli dei passi precedenti:

| Mezzo | Quota debug | Velocita | Vista iniziale |
| --- | --- | --- | --- |
| Omino | Terreno/livello stradale | 44 m/s | 160 m |
| Elicottero | 200 m sopra suolo e tetti | 250 m/s | 1 km |
| Aereo | 5000 m | 1000 m/s | 120 km |
| Barca | Acqua | 80 m/s | 260 m |
| Razzo | 200 km | 150 km/s | 5500 km |

Shift mantiene il turbo. Il razzo non puo superare 6000 km di ampiezza:
la Terra resta parzialmente fuori schermo e la curvatura rimane visibile.

### Cambiamenti che riducono l'attesa

- Il builder non copia piu ricorsivamente coordinate che deve subito riproiettare.
  I metadati mutabili delle sorgenti restano protetti; il documento assemblato e
  arricchito una volta sola, senza ripetere il riconoscimento dei monumenti.
- Lettura a batch: fino a otto tile gia in cache o nello stesso settore convertito
  del primo chunk. Il batch non avvia conversioni fredde di altri settori.
  Restano un worker I/O e i limiti delle cache; nessun download HTTP.
- Rimossa la pausa obbligatoria di 250 ms fra letture consecutive. Gli arrivi
  ravvicinati vengono raggruppati prima di preparare la scena, evitando una
  ricostruzione completa per ciascun vicino.
- Alla nuova scala l'elicottero usa il vicinato 3x3, anziche generare sempre 5x5.
  Salendo, i chunk completi gia in RAM sono riusati immediatamente con meno dettagli.
- Il riferimento metrico viene mantenuto fino a 20 km, anziche ribasare ogni 2 km
  invalidando insieme tutte le risorse grafiche. Il cambio conserva la posizione
  geografica ed evita un'invalidazione frequente della cache.
- Le firme dei chunk includono solo i ponti/gallerie locali e le loro catene
  connesse complete. Un ponte scollegato lontano non invalida piu l'intera scena;
  una continuazione del ponte locale continua invece a invalidare la tile.

### Prima la zona giocabile, poi i dettagli

`ChunkSceneVisuals` accetta un worker grafico opzionale. Nel gioco viene usato
un solo worker, che costruisce alberi Panda3D staccati dal mondo visibile.
Il thread principale pubblica soltanto risultati pronti. Nessuna chiamata alla
finestra o al renderer OpenGL viene eseguita dal worker.

Prima vengono costruiti terreno, acqua, strade, volumi edilizi e barriere
semplificati. La zona e pubblicata insieme alle **collisioni complete**, senza
aspettare alberi, materiali, ombre, arredi e dettagli dei monumenti.
I volumi con parti conservano cortili e quote inferiori; le barriere sono
visibili anche nell'anteprima. La fisica non viene sostituita da una versione
semplificata e non cambia quando arriva la grafica definitiva.

I dettagli completi sono preparati uno alla volta sullo stesso worker, poi
sostituiscono soltanto la tile interessata. La cache limita le risorse e conserva
quelle riutilizzabili. Cambiare zona o chiudere annulla le attivita ancora in
coda; un lavoro gia avviato termina staccato e viene liberato senza pubblicarlo.
Il supporto ai thread veri e stato verificato nella build Panda3D locale;
[documentazione Panda3D](https://docs.panda3d.org/1.10/python/programming/tasks-and-events/threading).

L'HUD mostra **"Zona giocabile: dettagli in arrivo"**. F3 distingue il lavoro
di lettura/batch, la preparazione CPU, le risorse riusate e le tile da rifinire.
Le velocita maggiori mantengono i controlli continui contro edifici e barriere.
Aereo e razzo continuano a usare cartografia regionale/globo, senza chunk urbani
in viaggio; la discesa mantiene le regole di copertura e caricamento locale.

### Misure e limiti pratici

Sul vicinato reale di nove chunk di Manfredonia con DEM e 756 edifici:

- preparazione della scena sotto lo stesso profiler: circa 4.17 -> 1.64 secondi;
- dati dal disco alla scena: circa 1 secondo, due batch e una preparazione finale;
- prima zona visibile nel test grafico: circa 0.72 secondi;
- nove chunk giocabili: circa 5.0 secondi, contro circa 17.7 prima della pubblicazione progressiva;
- picco osservato del ciclo aggiornamento/disegno fuori schermo: circa 55 ms,
  contro circa 478 ms nella prova precedente;
- tutti i dettagli completati in background in circa 19 secondi totali;
- salita in elicottero dopo il completamento: 9 risorse riusate, 0 ricostruite.

Sono misure locali fuori schermo su chunk gia presenti sul disco, non garanzie
di FPS o di tempo per qualunque zona. Un settore PBF mai elaborato richiede
ancora la prima estrazione/conversione locale; non viene nascosto con dati o
collisioni inventati. La modifica riduce invece il lavoro ripetuto e separa
la disponibilita del mondo dal completamento degli abbellimenti grafici.

### Come provare

Avvia lo stesso comando:

```powershell
.\venv\Scripts\python.exe game-engine/play.py --terrain --lat 41.62514011 --lon 15.91343075 --diagnostics
```

1. Muoviti appena compare il mondo: devono comparire inizialmente le forme
   essenziali. Prova a urtare un edificio prima e dopo l'arrivo dei dettagli:
   la collisione deve essere la stessa.
2. Attendi i dettagli mentre continui a muoverti. L'HUD distingue le tile
   giocabili da quelle ancora da rifinire; non serve aspettare tutti gli arredi.
3. Premi 2, 3 e 5: controlla rispettivamente 200 m, 5000 m e 200000 m nell'HUD.
   R ripristina lo zoom di ciascun mezzo; Shift aumenta ancora la velocita.
4. Attraversa un confine di chunk, poi torna indietro: F3 deve mostrare risorse
   riusate. Salendo in elicottero, la grafica disponibile non deve essere
   ricostruita soltanto per cambiare mezzo.
5. Torna a piedi con 1 su terra libera; V deve risultare libero anche col turbo.

Verifiche: **198 test superati**, piu prove fuori schermo con dati reali,
caricamento progressivo, rifinitura completa, annullamento delle costruzioni,
riuso durante il cambio mezzo e quote esatte. Nessuna preparazione o pulizia
manuale della cache e richiesta.
