import json
import time
from datetime import datetime,timezone
from pathlib import Path

import requests
import config as cfg
import coordinates_evaluation as crd
from monitor import Monitor


PIPELINES={"NON_ASSISTED":False,"ASSISTED":True} #Nome nel JSON e valore booleano per generation().
API=crd.OLLAMA_URL.rsplit("/",1)[0] #Ricava l'indirizzo fino a /api.


def leggi_ollama(endpoint):
    risposta=requests.get(f"{API}/{endpoint}",timeout=5) #Richiede solo informazioni, senza generare missioni.
    risposta.raise_for_status()
    return risposta.json()


def salva(percorso,dati):
    temp=percorso.with_suffix(".tmp") #Protegge il JSON precedente durante la scrittura.

    with open(temp,"w",encoding="utf-8") as file:
        json.dump(dati,file,indent=2,ensure_ascii=False,allow_nan=False)

    temp.replace(percorso) #Sostituisce il JSON solo a scrittura completata.


def configurazione():
    return {
        "experiment":cfg.EXPERIMENT_BENCHMARK2,
        "hardware":cfg.HARDWARE,
        "cpu":cfg.CPU,
        "gpu":cfg.GPU,
        "ram":cfg.RAM,
        "ram_speed":cfg.RAM_SPEED,
        "vram":cfg.VRAM,
        "cooling":cfg.COOLING,
        "os":cfg.OS,
        "runtime":cfg.RUNTIME,
        "runtime_version":leggi_ollama("version")["version"], #Versione del server Ollama utilizzato.

        "temperature":cfg.TEMPERATURE,
        "num_ctx":cfg.NUM_CTX,
        "num_predict":cfg.NUM_PREDICT,
        "think":cfg.THINK,
        "keep_alive":cfg.KEEP_ALIVE,
        "seeds":cfg.SEEDS,
        "repetitions":len(cfg.SEEDS),
        "timeout":cfg.TIMEOUT,
        "sampling_interval":cfg.SAMPLING_INTERVAL,
        "energy_method":"nvml_counter",
        "constrained_decoding":{pipeline:True for pipeline in PIPELINES}, #Entrambe usano uno schema JSON.

        "dataset_version":cfg.DATASET_VERSION_BENCHMARK2,
        "prompt_version":cfg.PROMPT_VERSION_BENCHMARK2,
        "units":{"duration":"ns","timeout":"s","sampling_interval":"s","peak_memory":"MiB",
                 "temperature_sensors":"°C","average_power":"W","energy_consumption":"J"}
    }


def esegui_test(prompt,assisted,seed,digest,model=None):
    try:
        caricati=leggi_ollama("ps")["models"] #Modelli attualmente in memoria.
        cold_start=digest not in [m["digest"] for m in caricati] #True se il modello deve essere caricato.
    except (requests.RequestException,ValueError,KeyError,TypeError):
        cold_start=None #Se il controllo fallisce, lo stato iniziale rimane sconosciuto.

    modello_precedente,seed_precedente=cfg.MODELLO,cfg.SEED
    monitor=Monitor(cfg.SAMPLING_INTERVAL)
    monitor.start() #Campiona i sensori durante la prova.
    timestamp=datetime.now(timezone.utc).isoformat() #Inizio della prova in UTC.
    if model is not None:
        cfg.MODELLO=model
    cfg.SEED=seed #Lo stesso seed viene inviato a Ollama e salvato nel JSON.

    errore=None
    inizio=time.perf_counter_ns() #Cronometra solo la pipeline.
    try:
        risultato=crd.generation(prompt,assisted)
    except requests.RequestException as e:
        errore=e
    finally:
        durata=time.perf_counter_ns()-inizio #Esclude l'avvio e l'arresto del monitor.
        cfg.MODELLO,cfg.SEED=modello_precedente,seed_precedente #Ripristina i valori precedenti.
        misurazioni=monitor.stop() #Ferma il thread anche in caso di errore.

    if errore is not None:
        risultato=crd.risultato_benchmark({},errore=errore) #Mantiene gli stessi campi anche senza risposta.
        if isinstance(errore,requests.Timeout):
            stato="timeout"
        elif isinstance(errore,requests.HTTPError):
            stato="http_error"
        else:
            stato="request_error"

    elif not risultato["valid_structure"]:
        stato="invalid" #La risposta non supera la validazione.
    elif risultato["error"] is not None or risultato["coordinates"] is None:
        stato="conversion_error" #JSON valido, calcolo delle coordinate fallito.
    else:
        stato="ok" #Coordinate disponibili, precisione da valutare.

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
    cartella=base/"generati"/"benchmark_02"/cfg.EXPERIMENT_BENCHMARK2

    with open(base/"dataset"/"dataset_benchmark2.json",encoding="utf-8") as file:
        dataset=json.load(file)

    if not cfg.SEEDS or len(set(cfg.SEEDS))!=len(cfg.SEEDS):
        raise ValueError("La lista dei seed è vuota o contiene duplicati.")

    cartella.mkdir(parents=True,exist_ok=True)
    percorso_config=cartella/"configurazione.json"
    parametri=configurazione()

    if percorso_config.exists():
        with open(percorso_config,encoding="utf-8") as file:
            precedenti=json.load(file)

        for campo in parametri: #Evita di mescolare prove diverse nella stessa cartella.
            if precedenti.get(campo)!=parametri[campo]:
                raise ValueError(f"È cambiato {campo}. Cambia versione in EXPERIMENT_BENCHMARK2.")
    else:
        if any((cartella/nome).exists() for nome in cfg.MODELS.values()):
            raise ValueError("Risultati senza configurazione. Cambia versione in EXPERIMENT_BENCHMARK2.")
        salva(percorso_config,parametri) #Scrive la configurazione globale una sola volta.

    installati={m["name"].lower():m for m in leggi_ollama("tags")["models"]}

    for model,nome_file in cfg.MODELS.items():
        percorso=cartella/nome_file
        nome=model.lower()
        info=installati.get(nome) or installati.get(nome+":latest") #Ollama può aggiungere il tag :latest.

        if info is None:
            raise ValueError(f"Modello non trovato in Ollama: {model}. Controlla ollama list.")

        if percorso.exists(): #Riprende i test precedenti.
            with open(percorso,encoding="utf-8") as file:
                risultati=json.load(file) #Conserva i risultati precedenti e aggiunge quelli mancanti.

            if risultati.get("model_digest")!=info["digest"]: #Il digest identifica la versione del modello.
                raise ValueError(f"È cambiato il modello {model}. Cambia versione in EXPERIMENT_BENCHMARK2.")
        else:
            risultati={"model":model,"model_digest":info["digest"],
                       "quantization":info["details"]["quantization_level"]}

        for pipeline,assisted in PIPELINES.items():
            gruppo=risultati.setdefault(pipeline,{}) #Separa i risultati delle due modalità.

            for difficulty,missioni in dataset.items(): #Ogni livello può avere percorsi di lunghezza diversa.
                livello=gruppo.setdefault(difficulty,{})

                for m in missioni: #Scorre le singole missioni.
                    prove=livello.setdefault(m["id"],{}) #Raggruppa i prompt dello stesso percorso.

                    for ptype,prompt in m["prompts"].items(): #Recupera il tipo di prompt e il testo.
                        ripetizioni=prove.setdefault(ptype,{}) #Ogni prompt contiene i propri seed.

                        for seed in cfg.SEEDS:
                            if str(seed) in ripetizioni: #Nel JSON i seed sono chiavi testuali.
                                continue #Salta anche i fallimenti già registrati.

                            print(model,pipeline,difficulty,m["id"],ptype,seed,flush=True)
                            risultato=esegui_test(prompt,assisted,seed,risultati["model_digest"],model)
                            ripetizioni[str(seed)]=risultato
                            salva(percorso,risultati) #Salva al termine di ogni singola generazione.


if __name__=="__main__":
    main()
