

### Diario

- 30/10/2026
- Analizzato (`mission.py`).
- Analizzato (`parser_xml.py`).
- Analizzato (`server.py`).
- Prima analisi (`script.js`).
- Commentato i 3 file .py

- 03/11/2026
- Modificato missione.py in modo da avere quota e velocità non globali, aggiornato il tempo totale considerando anche la distanza verticale e quindi calcolando la distanza totale (assunta v costante). Per la velocità da waypoint a waypoint è stato inserito l' attributo speed ad ogni waypoint, indica la velocità nel tratto che collega il waypoint con quello successivo.
- Adattato server.py per quota e velocità diverse ad ogni tratto.
- Adattato parser_xml.py per quota e velocità diverse ad ogni tratto.
- Appuntate come commenti nel codice le modifiche individuate fino ad ora in script.js per adattarlo a quota e velocità diverse. Alcuni commenti sono ancora provvisori e serviranno come riferimento per il lavoro successivo.

- 06/11/2026
- Modificato script.js per gestire quota e velocità individuali dei waypoint, aggiungendo input e relative chiamate POST.
- Aggiornato server.py per mantenere payloadIndex globale.
- Revisionato il frontend e corretti alcuni errori.

- 08/11/2026
- Completato il primo prototipo del planner, sistemando il CSS.
- Effettuato un leggero refactoring di script.js, riorganizzando le varie componenti e aggiungendo commenti esplicativi.
- Testate le principali funzionalità del planner (importazione ed esportazione KMZ, Undo/Redo, aggiunta e rimozione di waypoint e azioni).
- Creato il primo prototipo di validator.py per verificare i parametri delle azioni. 

- 10/11/2026
- Completata la prima versione di validator.py, con controlli su coordinate, quota, velocità, indici dei waypoint, sei azioni supportate e parametro globale payloadIndex.
- Aggiunti messaggi di errore specifici per valori non validi, parametri mancanti e azioni non supportate.
- Integrata la validazione in cinque route Flask: add_waypoint, add_waypoint_at, update_waypoint, update_waypoint_speed e update_waypoint_quote.
- Implementato il rifiuto delle richieste non valide prima di modificare la missione o registrare lo stato Undo.

- 11/11/2026
- Migliorato il validatore, introducendo messaggi di errore specifici per gli input non validi (ad esempio, valori non numerici per il parametro speed).
- Completata l'integrazione del validatore in server.py, includendo la rimozione dei waypoint, la gestione delle azioni e la modifica dei parametri globali.
- Migliorato il frontend con la gestione degli input non validi, la visualizzazione dei messaggi di errore restituiti dal backend e il ripristino dei valori precedenti in caso di modifiche rifiutate.

- Momentaneo stop in vista dell'esame

- 19/11/2026
- Reso più robusto il frontend, introducendo campi di input di tipo number, text o select in base alla tipologia e ai vincoli dei parametri delle azioni.
- Testato il planner, verificando il corretto funzionamento delle modifiche apportate.
- Compilata l'app Android DJI tramite Android Studio e installata su un dispositivo Android per i test.
- Effettuato con esito positivo un primo test di compatibilità KMZ: l'app ha importato e visualizzato correttamente il percorso di una missione creata con il planner, composta da 3 waypoint nell'area dell'aeroporto di Perugia.

- 20/11/2026
- Modificata la funzione create_kmz() per generare archivi con la struttura standard DJI. I file template.kml e waylines.wpml vengono ora inseriti nella cartella interna wpmz/ anziché nella radice dell'archivio.
- Aggiornato il tempo missione calcolato in mission.py aggiungendo anche l'hoverTime al tempo totale.
- Installato Ollama, scaricato e avviato il modello locale qwen3:4b-instruct.

- 22/11/2026
- Creato proveLLM.py, che comunica con Ollama tramite richieste HTTP POST utilizzando la libreria requests definendo un JSON Schema per le missioni DJI da mettere nel campo format della richiesta di generazione della missione.
- Integrata la conversione del JSON validato in oggetti Python Mission, Waypoint e Action tramite mission_from_dict().
- Eseguiti diversi test di generazione, individuando anche errori nell'interpretazione dei prompt, come coordinate ripetute e tempi di attesa non corrispondenti alle istruzioni.
- Generata correttamente una missione con tre waypoint, coordinate specifiche, quota e velocità uniformi e tre azioni hover rispettivamente di 5, 10 e 15 secondi.
- Importato il KMZ nel planner Flask, verificando il corretto riconoscimento dei waypoint e delle azioni hover con i rispettivi parametri.

- 23/11/2026
- Ricerca su come si crea uno schema XML

- 25/11/2026
- Creazione dello schema XML, per il momento, tutto il file waylines.wpml dovrebbe essere creato dall' LLM, create funzioni python per prendere l'XML creato dall' LLM e aggiustare tempo, durata e i vari indici per poi dopo creare il file kmz senza definire un oggetto missione ma basandosi solo sull' XML creato da OLLAMA. Al momento non è stato testato, necessità di correggere eventuali errori/refusi.

- 27/11/2026
- Testate entrambe le pipeline JSON e XML utilizzando un prompt complesso contenente 8 waypoint, quote e velocità variabili e tutte e sei le tipologie di azione supportate.
- Generati correttamente i file KMZ con entrambe le pipeline e verificata la loro importazione nel planner web.
- Confrontati i risultati delle due pipeline, individuando errori nell'interpretazione delle relazioni matematiche tra quote e velocità e nell'associazione delle azioni ai waypoint.
- Modificato il prompt XML introducendo un esempio di Placemark contenente più azioni, per migliorare la comprensione della struttura richiesta,, non ha funzionato ma anzi genera peggio, mentre la pipeline json è riuscita a generare una missione molto complessa quasi perfettamente.
- Individuata la necessità di migliorare ulteriormente le istruzioni della pipeline XML.

- 29/11/2026
- Aggiunta e testata la terza pipeline in proveLLM.py, basata sulla generazione diretta dell'intero file waylines.wpml tramite Ollama, senza passare per oggetti Mission.
- Testati i modelli Qwen3 4B e Qwen3.5 4B, riscontrando inizialmente problemi di generazione incompleta, XML malformato ed errori nei parametri, Qwen3.5 4B ha offerto prestazioni migliori, Qwen3 4B entrava in loop generando all' infinito.
- Migliorato il prompt WPML, specificando regole per quote, velocità, indici degli actionGroup e calcolo di distanza e durata.
- Aggiunti i parametri di generazione e le stampe diagnostiche di Ollama per monitorare token, durata e motivo di terminazione.
- Eseguito un primo confronto delle tre pipeline con Qwen3.5 4B sulla stessa missione da 8 waypoint e 9 azioni.
- Tutte e tre le pipeline hanno prodotto documenti sintatticamente validi con 8 waypoint e 9 azioni, ma con alcuni errori semantici, soprattutto nelle quote, nelle velocità e nei calcoli della pipeline WPML.

- 30/11/2026
- Implementata la validazione strutturale della terza pipeline WPML, con verifica dei campi obbligatori e delle eventuali azioni.
- Completata la creazione del KMZ a partire dal WPML generato direttamente dall'LLM, soltanto dopo il superamento della validazione strutturale.
- Aggiunto al planner web un form per inserire richieste in linguaggio naturale e selezionare una delle tre pipeline (JSON, XML intermedio, WPML completo).
- Aggiornato il CSS della sidebar per integrare il nuovo form con lo stile dell'interfaccia.
- Creato il modulo Python dedicato alla generazione delle missioni tramite Ollama, separandolo dagli script di benchmark.
- Implementata la route Flask /AInfo per ricevere prompt e pipeline, generare una missione e aggiornare lo stato del backend.
- Integrata e testata con successo la pipeline JSON nel planner web: la missione generata dall'LLM viene convertita in un oggetto Mission e visualizzata direttamente sulla mappa.

- 01/12/2026
- Proseguita l'integrazione e la sperimentazione della pipeline XML intermedia.
- Implementata la validazione strutturale dell'XML tramite XSD, affiancata da controlli su coordinate, quota, velocità e parametri delle azioni.
- Migliorata la propagazione degli errori dalle pipeline al backend Flask e al frontend.
- Migliorato il frontend bloccando ogni input durante la generazione

- 02/12/2026
- Integrata la terza pipeline.
- Aggiunti controlli sui numeri non finiti (NaN e Infinity) durante il parsing JSON, verificati i controlli numerici già presenti nella pipeline XML intermedia.
- Creato config.py per centralizzare i limiti numerici, i vincoli delle azioni e i parametri di configurazione DJI.
- Aggiornati llm_pipeline.py, validator.py e prompt.py per utilizzare le costanti condivise.
- Da ora gli errori di generazione appariranno sulla console,, non tramite alert.

- 04/12/2026
- Creata la funzione di validazione della terza pipeline..
- Definite missioni esempio

- 06/12/2026
- Create 8 metriche per la valutazione dei vari modelli (nel quaderno).
- Creata suddiviosione missioni Easy, Medium, Hard.
- Creata suddivisione P1 (prompt tecnico) e P2 (Prompt naturale) per i futiri benchmark

- 08/12/2026
- Migliorati i controlli della seconda pipeline, ora non si limita a fare un raise al primo errore ma concatena tutti gli errori e li restituisce tutti.
- Migliorato prompt.py
- Definite 6 missioni e testate.
- Abbassata scala difficoltà

- 14/12/2026
- Rivisti i prompt delle pipeline XML e WPML, migliorando le istruzioni relative alle velocità globali, alle conversioni delle unità di misura e alle operazioni matematiche. Permangono alcuni errori semantici, che verranno valutati nel benchmark.
- Definita la struttura del dataset JSON per il benchmark1, suddiviso in tre livelli di difficoltà (Easy, Medium, Hard), con due formulazioni per scenario (Technical e Natural) e una ground truth condivisa.
- Predisposti i primi cinque scenari di sviluppo: E01, E02, E03, M01 e H01.
- Individuati quattro modelli candidati per il benchmark: LFM2.5 1.2B, MiniCPM5 2B, Qwen3.5 4B e Qwen3.5 9B, sulla base delle indicazioni del professore.

- 15/12/2026
- Introdotta l'eccezione personalizzata PipelineError, derivata da ValueError, per conservare la risposta originale dell'LLM in caso di fallimento della validazione strutturale.
- Avviata l'implementazione di benchmark.py, definendo i cicli di iterazione sui modelli, sulle pipeline, sulle difficoltà, sugli scenari e sulle formulazioni dei prompt.

- 16/12/2026
- Migliorate le metriche di valutazione del primo benchmark, passando da LCS a penalizzazione indice azioni.
- Continuato lo sviluppo di benchmark1.py con aggiunta controllo azioni e parametri.
- Creazione PDF metriche.

- 17/12/2026
- Riorganizzate le missioni di esempio in inglese con le due formulazioni P1 (tecnica) e P2 (naturale).

- 20/12/2026
- Rivisti i prompt XML e WPML. Tolti distanza e durata dai campi obbligatori per la validazione del WPML.

- 22/12/2026
- Aggiunto monitor.py per rilevare memoria, temperature e consumi durante le generazioni.
- Aggiornato benchmark1.py per salvare i risultati dopo ogni generazione e riprendere le prove interrotte.

- 27/12/2026
- Aggiunta la pipeline JSON senza vincoli in generazione (json_unrestricted), con struttura descritta nel prompt.
- Aggiornato il monitoraggio dei consumi della GPU tramite il contatore di energia NVML.

- 29/12/2026
- Spostate le 30 missioni in dataset/dataset_benchmark1.json e separati i risultati del primo benchmark per versione.
- Completate le due modalità di coordinates_evaluation.py per gli spostamenti relativi nelle otto direzioni. Calcolo diretto dell'LLM o assistito da geopy.
- Prime prove con Qwen3.5 4B (seed 42) su due spostamenti di 100 m. JSON validi, ma nel calcolo diretto errori di 75,89 m a est e 88,83 m a nord. Nella modalità assistita distanze e azimut corretti.

- 30/12/2026
- Completati `benchmark2.py` e `dataset/dataset_benchmark2.json`. I 16 percorsi combinati con quattro punti di partenza formano 64 scenari, con 128 arrivi attesi su WGS-84.
- Rivisti i prompt per il calcolo diretto delle coordinate e per l’estrazione di distanze e azimut. Entrambe le modalità includono un esempio di 36 m a nord-ovest.
- Centralizzati in `config.py` i modelli e i seed dei due benchmark. Gli script salvano ogni prova e alla ripresa saltano i seed già registrati, inclusi gli errori.

- 01/01/2027
- Eseguito un pilota locale con i quattro modelli e il seed 42. Nel primo benchmark 31 missioni su 48 hanno superato la validazione e 29 coincidevano con la missione attesa. Nel secondo, tutti i 24 JSON erano validi. Il numero di arrivi era corretto in 7 casi su 12 nel calcolo diretto e in 11 su 12 con assistenza.
- Aggiunte istruzioni brevi al JSON vincolato, mantenendo lo schema nel campo `format`. Corretto l’esempio WPML con velocità di 5 e 10 m/s.
- Sostituito `localhost` con `127.0.0.1` nelle chiamate a Ollama di entrambi i benchmark. Sul PC di prova il tempo mediano di risposta di `/api/version` è sceso da circa 2 secondi a meno di 2 millisecondi.
- Verificato con altre 11 generazioni che Ollama mantenga al massimo un modello in memoria. Registrati quattro avvii a freddo, uno per modello. Ogni richiesta usa solo il prompt corrente.
- Esclusi da Git i risultati locali in `generati/` e l’ambiente virtuale `.venv/`. I due dataset restano nel repository per poter riprodurre le prove.

### Next steps

- Eseguire la raccolta definitiva con i seed da 42 a 46. Sono previste 4.800 generazioni per il primo benchmark e 2.560 per il secondo.
- Controllare eventuali errori di connessione e di conversione WPML. In una prova sintetica un’azione fuori dal gruppo e priva del tipo ha causato un `IndexError`.
- Implementare le metriche semantiche del primo benchmark e confrontare il numero di arrivi e gli errori in metri per direzione e per tappa nel secondo.
- Confrontare tempi ed energia a parità di modello, scenario, prompt e seed usando le coppie con `cold_start = false` in entrambe le pipeline. Valutare anche la qualità su tutte le generazioni, comprese le risposte invalide.
- Definire i casi di richiesta di chiarimenti e rifiuto delle missioni per il terzo benchmark.
