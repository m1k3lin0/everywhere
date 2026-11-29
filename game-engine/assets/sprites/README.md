# Sprite del debugger

Atlanti RGBA originali generati dalla griglia di `game_engine/core/sprite_art.py`.
Tutti i frame sono affiancati orizzontalmente, senza spazi intermedi:

| File | Dimensioni atlas | Fotogramma | Sequenza |
| --- | --- | --- | --- |
| person.png | 216x24 | 18x24 | Nord, est, sud, ovest; 3 pose per direzione: fermo, passo 1, passo 2 |
| helicopter.png | 64x32 | 32x32 | 2 posizioni del rotore |
| airliner.png | 80x40 | 40x40 | Aereo di linea con due pose e motori |
| plane.png | 80x40 | 40x40 | 2 posizioni dell'elica |
| boat.png | 48x32 | 24x32 | 2 pose della scia |
| rocket.png | 48x40 | 24x40 | 2 pose della fiamma |

I PNG mancanti vengono creati al primo uso. Si possono sostituire mantenendo
nome, dimensioni e trasparenza. Il caricatore aggiorna soltanto i vecchi PNG
standard riconosciuti tramite hash, per applicare i contorni neri; conserva i
file personalizzati. La cache geografica non c'entra con questi file.

Il backend Panda3D usa un quad e texture condivise con filtro nearest. L'omino
rimane dritto e cambia vista direzionale; i mezzi ruotano a passi di 45 gradi.
L'animazione cambia solo l'offset nell'atlante. Non si generano immagini per frame.

Omino ed aeromobili sono indicatori leggibili di dimensione costante in pixel.
La barca usa uno scafo alto 6.5 m sulla mappa e un raggio fisico di 3.5 m, cosi
il disegno resta in acqua quando si avvicina alla riva. Questi parametri sono in
`core/mobility.py`; le ricette possono essere adattate al gameplay senza cambiare
le regole di navigazione. PNG e griglie RGBA sono riutilizzabili in altri motori.

Gli indicatori di elicottero e aereo locale sono piu piccoli del relativo atlas
(75% e 85%) per limitare la copertura degli edifici; quota e collisioni sono
indipendenti dalla dimensione grafica dello sprite. Il tasto 5 seleziona la linea; il razzo e al tasto 6.

Il mezzo viene composto dopo il filtro del mondo, cosi i contorni non lo
attraversano. Solo il pedone in una galleria attiva viene nascosto.
