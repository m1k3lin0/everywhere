# Texture sostituibili

PNG generati da `game_engine/rendering/panda3d/textures.py`, normalmente 64x64:

- `ground.png`: fondo naturale, modulato dai colori del terreno.
- `asphalt.png`, `paving.png`: asfalto e pavimentazione urbana.
- `grass.png`, `water.png`: prato e acqua.
- `roof_tiles.png`, `roof_flat.png`: tegole e coperture piane.
- `facade.png`: modulo finestra di un palazzo, un piano ogni 3.2 m.
- `facade_house.png`: poche finestre e una porta, modulo alto quanto la casa.
- `facade_plain.png`: piccoli volumi senza file ripetute di finestre.
- `facade_industrial.png`: pannelli e aperture semplici dei capannoni.
- `vent.png`: impianti riservati ai fabbricati abbastanza grandi.
- `gravel.png`, `dirt.png`, `stone.png`, `concrete.png`, `wood.png`: superfici stradali.
- `rail_track.png`: traversine e massicciata; le rotaie restano geometriche.
- `steps.png`: pedata, bordo scuro e labbro chiaro; le UV seguono il percorso della scala.

Le campiture hanno pochi motivi raggruppati: niente rumore casuale su ogni texel.
I materiali aggiungono la tinta della palette; finestre e traversine hanno
anche un colore proprio. I motivi sono deterministici e riutilizzati fra chunk.

Per cambiare una texture, sostituire il PNG e riavviare. Un file personalizzato
non viene sovrascritto. Il caricatore riconosce via SHA-256 soltanto i vecchi
PNG standard generati dal progetto e li aggiorna una volta alla nuova ricetta.
Se un PNG manca viene generato quando serve. Le facciate hanno nomi distinti:
sostituire `facade_house.png` per le case e `facade.png` per i palazzi.

Sono supportate altre dimensioni; usare immagini ripetibili senza bordi esterni.
Le texture usano nearest in ingrandimento e nearest con interpolazione fra
livelli mipmap in riduzione, per contenere lo scintillio. La finestra predefinita
1296x732 mostra un buffer 648x366 a scala intera 2x nelle viste locali;
le viste regionali e del globo usano 432x244 a 3x. P non cambia risoluzione.
`ViewSettings.pixel_scale` controlla la scala dei pixel; usare dimensioni della
finestra divisibili per tale valore.

Le variazioni tonali sono raggruppate in blocchi di 4x4 texel, senza rumore
indipendente per pixel. L'acqua usa poche onde orizzontali. I motivi restano
ancorati alle geometrie, non allo schermo. Un passaggio GPU leggero aggiunge
contorni neri dalla profondita e limita i toni della palette.

Gli edifici comuni usano i prefab condivisi di `core/building_models.py`;
le facciate specifiche restano disponibili per i volumi non standard. Le
collisioni seguono la stessa impronta semplificata del modello comune.
PNG e ricette sono esportabili ad altri motori.


Le scale sono identificate da `highway=steps` gia presente nei chunk. La texture
ripete un gradino grafico ogni 0.65 m lungo la way originale; e una scelta di
leggibilita, non il conteggio dei gradini reali. La mesh segue il DEM o il profilo
di un ponte/galleria gia disponibile. Senza DEM resta leggibile anche in piano.
La texture non genera nuovi oggetti o triangoli per ogni gradino. Le mipmap
sfumano i gradini troppo piccoli quando si allontana lo zoom.


La ricetta pixel art aggiunge piccole campiture di ombra e luce nella stessa
famiglia cromatica, raggruppate su pochi texel. Non e rumore casuale indipendente
per pixel: i motivi restano stabili nel mondo, con una palette tonale limitata.
`material_tone` in `textures.py` controlla questi accenti; `foliage.png` aggiunge
una trama tenue alle chiome dei modelli gia condivisi. La migrazione riconosce
anche gli hash della precedente ricetta standard, preservando i PNG personalizzati.
