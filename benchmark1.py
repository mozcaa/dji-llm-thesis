import json
import time
from datetime import datetime,timezone
from pathlib import Path

import requests
import config as cfg
import pipeline as pip
from monitor import Monitor


PIPELINES=["json","json_unrestricted","XML","WPML"]
API=pip.OLLAMA_URL.rsplit("/",1)[0] #Ricava l'indirizzo fino a /api.


def leggi_ollama(endpoint):
    risposta=requests.get(f"{API}/{endpoint}",timeout=5) #Interroga Ollama senza avviare una generazione.
    risposta.raise_for_status() #Segnala gli errori HTTP prima di leggere il JSON.
    return risposta.json()


def salva(percorso,dati):
    temp=percorso.with_suffix(".tmp") #Protegge il JSON precedente durante la scrittura.

    with open(temp,"w",encoding="utf-8") as file:
        json.dump(dati,file,indent=2,ensure_ascii=False,allow_nan=False) #Rifiuta NaN e valori infiniti.

    temp.replace(percorso) #Sostituisce il JSON solo a scrittura completata.


def configurazione(): #Raccoglie i parametri da confrontare alla ripresa.
    return {
        "experiment":cfg.EXPERIMENT_BENCHMARK1,
        "hardware":cfg.HARDWARE,
        "cpu":cfg.CPU,
        "gpu":cfg.GPU,
        "ram":cfg.RAM,
        "ram_speed":cfg.RAM_SPEED,
        "vram":cfg.VRAM,
        "cooling":cfg.COOLING,
        "os":cfg.OS,
        "runtime":cfg.RUNTIME,
        "runtime_version":leggi_ollama("version")["version"], #Versione del server Ollama.

        "temperature":cfg.TEMPERATURE,
        "num_ctx":cfg.NUM_CTX, #Dimensione del contesto in token.
        "num_predict":cfg.NUM_PREDICT, #Limite di token da generare (-1 senza limite fisso).
        "think":cfg.THINK,
        "keep_alive":cfg.KEEP_ALIVE, #Quanto resta in memoria il modello dopo la richiesta.
        "seeds":cfg.SEEDS,
        "repetitions":len(cfg.SEEDS), #Una prova per seed a parità di modello, pipeline e prompt.
        "timeout":cfg.TIMEOUT,
        "sampling_interval":cfg.SAMPLING_INTERVAL, #Secondi tra due letture dei sensori.
        "energy_method":"nvml_counter",
        "constrained_decoding":{"json":True,"json_unrestricted":False,"XML":False,"WPML":False}, #Solo json impone lo schema in generazione.

        "dataset_version":cfg.DATASET_VERSION_BENCHMARK1,
        "prompt_version":cfg.PROMPT_VERSION_BENCHMARK1,

        "mission_limits":{k:v for k,v in vars(cfg).items() if k.startswith(("MIN_","MAX_"))}, #Raccoglie i limiti MIN_ e MAX_ da config.py.
        "dji":{**pip.valori_attesi,"payload_index":cfg.PAYLOAD_INDEX,"payload_indices":cfg.PAYLOAD_INDICES}, #Integra i valori DJI con gli indici del payload.
        "units":{"duration":"ns","timeout":"s","sampling_interval":"s","peak_memory":"MiB",
                 "temperature_sensors":"°C","average_power":"W","energy_consumption":"J"}
    }


def esegui_test(prompt,pipeline,seed,digest,model=None):
    try:
        caricati=leggi_ollama("ps")["models"] #Modelli attualmente in memoria.
        cold_start=digest not in [m["digest"] for m in caricati] #True se il modello deve essere caricato.
    except (requests.RequestException,ValueError,KeyError,TypeError):
        cold_start=None #Stato ignoto, la prova prosegue.

    modello_precedente,seed_precedente=cfg.MODELLO,cfg.SEED
    monitor=Monitor(cfg.SAMPLING_INTERVAL)
    monitor.start() #Campiona i sensori durante la prova.
    timestamp=datetime.now(timezone.utc).isoformat() #Registra l'ora di avvio in UTC.
    if model is not None:
        cfg.MODELLO=model
    cfg.SEED=seed #Lo stesso seed viene inviato a Ollama e salvato nel JSON.

    errore=None
    inizio=time.perf_counter_ns() #Cronometra solo la pipeline.
    try:
        risultato=pip.avviopipelines(prompt,pipeline,benchmark=True) #Richiede anche i dati del benchmark.
    except requests.RequestException as e:
        errore=e #Conserva l'errore per classificare la prova.
    finally:
        durata=time.perf_counter_ns()-inizio #Esclude l'avvio e l'arresto del monitor.
        cfg.MODELLO,cfg.SEED=modello_precedente,seed_precedente #Ripristina i valori precedenti.
        misurazioni=monitor.stop() #Ferma il thread anche in caso di errore.

    if errore is not None:
        risultato=pip.risultato_benchmark({},errore=errore) #Mantiene gli stessi campi anche senza risposta.
        if isinstance(errore,requests.Timeout):
            stato="timeout"
        elif isinstance(errore,requests.HTTPError):
            stato="http_error"
        else:
            stato="request_error"

    elif not risultato["valid_structure"]:
        stato="invalid" #La risposta non supera la validazione.
    elif risultato["error"] is not None or risultato["mission_dict"] is None:
        stato="conversion_error" #Struttura valida, conversione fallita.
    else:
        stato="ok" #Missione creata, correttezza semantica da valutare.

    risultato.update({
        "seed":seed,
        "timestamp":timestamp,
        "status":stato,
        "cold_start":cold_start,
        "pipeline_duration":durata
    })
    risultato.update(misurazioni) #Aggiunge le misure hardware alla prova.
    return risultato


def main():
    base=Path(__file__).resolve().parent #Usa la cartella dello script come base.
    cartella=base/"generati"/"benchmark_01"/cfg.EXPERIMENT_BENCHMARK1 #Una cartella per versione dell'esperimento.
    cartella.mkdir(parents=True,exist_ok=True)

    with open(base/"dataset"/"dataset_benchmark1.json",encoding="utf-8") as file:
        dataset=json.load(file)

    if not cfg.SEEDS or len(set(cfg.SEEDS))!=len(cfg.SEEDS): #Ogni seed deve identificare una sola ripetizione.
        raise ValueError("La lista dei seed è vuota o contiene duplicati.")

    percorso_config=cartella/"configurazione.json"
    parametri=configurazione()

    if percorso_config.exists():
        with open(percorso_config,encoding="utf-8") as file:
            precedenti=json.load(file)

        for campo in parametri: #Confronta i parametri attuali con quelli salvati.
            if precedenti.get(campo)!=parametri[campo]:
                raise ValueError(f"È cambiato {campo}. Cambia versione in EXPERIMENT_BENCHMARK1.")
    else:
        if any((cartella/nome).exists() for nome in cfg.MODELS.values()): #Blocca la ripresa se manca la configurazione originale.
            raise ValueError("Risultati senza configurazione. Cambia versione in EXPERIMENT_BENCHMARK1.")
        salva(percorso_config,parametri) #Salva la configurazione al primo avvio.

    installati={m["name"].lower():m for m in leggi_ollama("tags")["models"]} #Indicizza i modelli installati per nome in minuscolo.

    for model,nome_file in cfg.MODELS.items(): #Scorre i modelli scelti per il benchmark.
        percorso=cartella/nome_file #File del modello per questa versione.
        nome=model.lower() #Ignora le differenze tra maiuscole e minuscole.
        info=installati.get(nome) or installati.get(nome+":latest") #Se il nome manca, prova anche con il tag :latest.

        if info is None: #Nessuno dei due nomi è presente in Ollama.
            raise ValueError(f"Modello non trovato in Ollama: {model}. Controlla ollama list.")

        if percorso.exists(): #Riprende le prove del modello.
            with open(percorso,encoding="utf-8") as file:
                risultati=json.load(file) #Recupera i risultati e i seed già registrati.

            if risultati.get("model_digest")!=info["digest"]: #Il digest rileva cambi di modello a parità di nome.
                raise ValueError(f"È cambiato il modello {model}. Cambia versione in EXPERIMENT_BENCHMARK1.")
        else: #Prima esecuzione per questo modello.
            risultati={"model":model,"model_digest":info["digest"], #Conserva il digest per la ripresa.
                       "quantization":info["details"]["quantization_level"]} #Quantizzazione rilevata da Ollama.

        for pipeline in PIPELINES:
            gruppo=risultati.setdefault(pipeline,{}) #Crea il gruppo solo se manca, preservando i risultati.

            for difficulty,missioni in dataset.items(): #Scorre i livelli di difficoltà.
                livello=gruppo.setdefault(difficulty,{})

                for m in missioni: #Scorre le singole missioni.
                    prove=livello.setdefault(m["id"],{}) #Raggruppa P1 e P2 per ID missione.

                    for ptype,prompt in m["prompts"].items(): #P1 tecnico, P2 naturale.
                        ripetizioni=prove.setdefault(ptype,{}) #Separa i seed delle due formulazioni.

                        for seed in cfg.SEEDS:
                            if str(seed) in ripetizioni: #Nel JSON i seed sono chiavi testuali.
                                continue #Salta anche i fallimenti già registrati.

                            print(model,pipeline,difficulty,m["id"],ptype,seed,flush=True) #Mostra subito la prova in corso.
                            risultato=esegui_test(prompt,pipeline,seed,risultati["model_digest"],model)
                            ripetizioni[str(seed)]=risultato #Usa la stessa chiave anche dopo la rilettura.
                            salva(percorso,risultati) #Salva ogni prova per poter riprendere il benchmark.


if __name__=="__main__":
    main()
