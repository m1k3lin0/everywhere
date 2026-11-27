# Formati dei dati

Questa cartella contiene sia il codice di cache e memoria (`data_store`) sia i
file persistenti. Il codice di generazione rimane in `world-builder`.

## Dati permanenti

- `downloads/*.osm.pbf`: sorgenti OSM compresse, conservate per generare zone nuove.
- `downloads/*.geojson`: copertura effettiva degli estratti.
- `downloads/*.windex.sqlite`: indice dei blocchi del PBF, indipendente dalla cache.
- `datasets/*.world.json`: descrittori con percorso, dimensione, data di modifica,
  copertura e identita del dataset. La migrazione dei percorsi conserva l'identita
  dei dati esistenti, in modo da riusare le cache.

L'indice SQLite contiene `blocks` (offset e dimensione dei fileblock), `ranges`
(intervalli di ID per tipo), `cells` (celle zoom 12 e blocchi dei nodi), `refs`
(gruppi di 4096 ID referenziati e blocchi candidati), `header` e `metadata`.
Non duplica coordinate per nodo, tag o geometrie. Le ricerche conservative sono
seguite da filtri esatti; le relazioni annidate e i riferimenti esterni vengono
completati. Percorso, dimensione e data di modifica legano l'indice alla sorgente.

## Dati derivati

`cache/sectors/<dataset-id>/12-x-y.sqlite` contiene un settore gia convertito.
Lo zoom del settore e 12, mentre i chunk richiesti dal gioco sono a zoom 16.

- `metadata(key,value)`: versione, completamento, identita e conteggi JSON.
- `features(fid,layer,osm_id,sid,kind,geometry)`: geometrie canoniche per livello e ID.
- `styles(sid,payload)`: attributi condivisi e compressi.
- `spatial`: RTree con ingombri geografici per cercare gli oggetti di un chunk.
- `domain`: quadtree della copertura; le celle di bordo conservano i loro poligoni.

La geometria e codificata in coordinate E7: numero di percorsi, punti e differenze
di longitudine/latitudine come varint con zigzag, poi zlib. Il primo percorso di
un poligono e l'anello esterno, i successivi sono cortili. Gli attributi sono JSON
UTF-8 compresso. I livelli sono edifici, strade, ferrovie, piazze, acqua, corsi
d'acqua, verde, landmark e `building_parts` (aggiunto in coda per preservare gli
indici numerici dei livelli precedenti). `feature_schema=2` segnala la presenza
dei tag semantici OSM e delle parti. I vecchi settori vengono aggiornati dal PBF
locale quando richiesti; l'indice nazionale e l'identita del dataset restano validi.
Un vecchio indice senza `relation_schema=2` cerca conservativamente anche negli
altri blocchi delle relazioni, senza una ricostruzione globale. Si estraggono le
relazioni multipoligono; l'associazione delle parti agli edifici e geometrica.

`cache/chunks/<dataset-id>/<z>/<x>/<y>.chunk` contiene un chunk JSON compresso con
zlib: origine, fattori di proiezione, dimensioni, copertura e livelli in metri
locali. Non contiene oggetti Panda3D.

Le scritture sono atomiche: i file incompleti non sono pubblicati. Le quote
eliminano soltanto dati derivati. Gli ID dei dataset separano le diverse versioni.
RAM, scadenza e dimensioni sono configurabili in `data_store/settings.py`.

## Terreno offline (prima anteprima)

`elevation/N41E015.hgt.gz` e un raster HGT/Skadi compresso: 1201 o 3601 campioni
per lato, int16 big-endian, righe da nord a sud, copertura di un grado WGS84.
Le quote sono in metri sul geoide EGM96; -32768 significa quota assente.
Il JSON adiacente registra URL, checksum SHA-256, data di accesso e crediti.
Questi sorgenti sono permanenti e la pulizia della cache non li cancella.

`datasets/italy.elevation.json` e un catalogo `format=offline-elevation`,
`version=1`: indica provider, cartella dei raster relativa al descrittore, lista
`tiles`, copertura GeoJSON e attribuzione. La lista comprende anche i raster
previsti ma non ancora scaricati, per consentire la ripresa. La disponibilita
effettiva e determinata dai file locali; i raster vengono validati prima della
pubblicazione e di nuovo alla lettura. Il gioco non scarica le tessere mancanti.
Il comando `prepare_terrain.py --italy` prepara il catalogo e tutti i raster che
intersecano la copertura Italia con un margine di 0.05 gradi. `--coverage` permette
di preparare altri dataset con lo stesso contratto, senza modificare il renderer.

`cache/terrain/<sha256>.npz` contiene `xs`, `ys` e `heights`: griglia regolare in
metri nel riferimento GeoFrame, righe da sud a nord, quote assolute float32.
La chiave include versione, centro, estensione, passo e percorso/dimensione/mtime
dei raster e insieme delle tessere ammesse dal catalogo. La cache ha una quota
separata di 128 MiB. Questi dati si rigenerano
interamente offline. Il primo passo usa un'anteprima separata; il secondo associa
la griglia in memoria a `WorldScene.terrain` quando si avvia `play.py --terrain`.
Le coordinate della griglia vengono riportate nel riferimento della scena mentre
le quote restano assolute. Il campionamento locale segue le stesse diagonali della
mesh grafica; dati OSM su disco e collisioni XY restano indipendenti dal terreno.

## Esportazione per altri motori (scene OSM)

Il comando `manage.py export` produce JSON non compresso con asse X verso est e
Y verso nord, origine geografica e tile di riferimento. `chunks[].layers` contiene
le geometrie gia allineate; gli edifici sono deduplicati per ID. `outer` e `holes`
restano separati. `world_builder.models.load_scene` legge lo stesso formato.

L'attribuzione **© OpenStreetMap contributors, ODbL** accompagna tutti i dati.

Le scene esportate includono `landmark_mode` (`auto` oppure `enhanced`) e, quando
riconosciuto, `render.landmark`: versione, chiave `auto.<modello>` o del catalogo,
modello, parametri, `identity_source`, `evidence` e `confidence`. La ricetta e
calcolata componendo la scena. La modalita automatica non richiede catalogo.

`osm_tags` conserva gli indizi architettonici selezionati. `parts[]` descrive
volumi con `outer`, `holes`, `height` (quota superiore dal terreno), `min_height`
(quota inferiore), `roof_shape`, `roof_height` e `osm_tags`. L'altezza del tetto e
inclusa in `height`; con `building:levels` si aggiungono invece `roof:height` o
`roof:levels`. Le parti costituiscono sia la geometria grafica sia gli ostacoli
a terra. `outline_height` conserva il fallback dell'impronta e `parts_complete`
impedisce di ricomporre due volte le stesse parti. I vuoti interni derivati sono
riportati anche in `holes`. Gli oggetti di scena restano indipendenti dal motore.


## Attributi stradali e vegetazione (feature_schema 4)

I nuovi settori conservano `surface`, `tracktype`, `lanes`, `layer` e
`tunnel_kind` oltre ai flag `bridge` e `tunnel`. Le gallerie non vengono piu
eliminate nell'adattamento a `WorldScene`. `layer` ordina i livelli e non esprime
un'altezza assoluta. `tunnel=building_passage` e `avalanche_protector` conservano
la quota del terreno invece di essere abbassati come una galleria scavata.

Le aree verdi conservano `kind` e `vegetation_tags` (`leaf_type`, `leaf_cycle`,
`genus`, `species`, `crop`). Sono inclusi anche `natural=wood/scrub/heath` e i
frutteti. Nessun nuovo livello numerico viene aggiunto al formato SQLite.
L'aggiornamento dei settori e dei chunk avviene dal PBF locale e mantiene l'ID del
dataset e il formato dell'indice. Modelli e distribuzione degli alberi vengono
calcolati per la scena e non duplicano il dataset sorgente.


## Ferrovie (feature_schema 5)

Il livello numerico `railways` rimane invariato. I tracciati conservano ora
`railway`, `bridge`, `tunnel`, `tunnel_kind`, `layer`, `gauge` e `service`; i tunnel
non vengono eliminati dal parsing. La scena neutrale deduplica per ID e converte
lo scartamento OSM da millimetri a metri. I tipi attivi supportati sono `rail`,
`light_rail`, `tram`, `narrow_gauge`, `funicular` e `subway`. I vecchi settori vengono
aggiornati localmente su richiesta, conservando ID del dataset e indice PBF.
Le curve di quota e il campo d'ombra sono presentazione derivata dal DEM in RAM:
non modificano il formato dei raster, le quote o le geometrie OSM.
