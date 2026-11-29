# Modelli condivisi precalcolati

`shared_models.json.gz` contiene dati originali generati dalle ricette del progetto:
108 combinazioni di edifici, cinque piante, una sezione stradale e una chiusura
circolare. Circa 112 KiB compressi; nessun dataset geografico e nessuna rete.

Per rigenerarlo dalla cartella principale:

```powershell
.\venv\Scripts\python.exe game-engine/prepare_art.py
```

Il JSON contiene versione del formato, versione della palette e gruppi
`buildings`, `vegetation`, `roads`. Le parti delle mesh contengono coordinate,
colori RGBA e triangoli: sono dati numerici riutilizzabili in altri motori.
Gli edifici sono normalizzati; posizione, orientamento, dimensioni e altezza
vengono applicati all'istanza. Le ricette sono in `core/building_models.py`
e `core/vegetation_models.py`; il lettore e `core/model_assets.py`.

Il backend converte i modelli in nodi condivisi alla prima richiesta, con cache
limitata, poi li istanzia nei chunk. Non e una promessa di hardware instancing:
i dettagli di batching rimangono responsabilita dell'adattatore grafico.
Se il pacchetto manca o ha una versione incompatibile, le ricette costituiscono
il fallback. Le collisioni sono gestite separatamente nel core, con la stessa
impronta semplificata usata dai modelli comuni.

Le pose usano copie del grafo di nodi con buffer inizialmente condivisi.
Il batching del chunk puo cosi applicare le trasformazioni alla copia locale,
senza modificare il modello in cache. Non sostituire `copyTo` con `instanceTo`
prima di `flattenStrong`: quest'ultimo puo modificare il grafo condiviso.
I chunk finalizzati possono invece essere istanziati, senza ulteriori batching.
