# Texture sostituibili

PNG originali generati da `texture_library.py`, normalmente 64x64 pixel:

- `ground.png`: fondo urbano generico.
- `asphalt.png`: asfalto.
- `paving.png`: piazze e marciapiedi.
- `grass.png`, `water.png`: verde e acqua.
- `roof_tiles.png`, `roof_flat.png`: coperture.
- `facade.png`: finestre e facciate.
- `vent.png`: piccoli impianti sui tetti.

Puoi sostituire un PNG mantenendo il nome e riavviare il client. I file esistenti
non vengono sovrascritti. Se elimini un file, il motivo originale viene rigenerato
al prossimo utilizzo. Sono supportate altre dimensioni; per una ripetizione regolare
usa texture quadrate senza bordi esterni. Una dimensione di 32 o 64 pixel e adatta
alla visuale attuale. I motivi predefiniti sono in scala di grigi: il materiale
aggiunge la tinta. Anche una texture a colori viene moltiplicata per quella tinta.

Le texture usano nearest in ingrandimento e mipmap trilineari in riduzione:
questo evita il moire dei dettagli piu piccoli dei pixel della scena 320x180.
L'ingrandimento finale della scena resta nearest, quindi l'aspetto rimane pixelato.
Le UV sono in metri; i tetti sono ancorati all'impronta dell'edificio, le facciate
alla lunghezza delle pareti. Il ricentramento del mondo non fa scorrere le tegole.
I PNG sono riutilizzabili in altri motori; camera, geometrie e materiali Panda3D
restano separati da giocatore e collisioni.
