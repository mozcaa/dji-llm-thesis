import json
import time
from datetime import datetime,timezone
from pathlib import Path

import requests
import config as cfg
import pipeline as pip
from monitor import Monitor


MODELS={
    "LiquidAI/lfm2.5-1.2b-instruct:q4_k_m":"un_miliardo_parametri.json",
    "openbmb/minicpm5-2b":"due_miliardi_parametri.json",
    "qwen3.5:4b-q4_K_M":"quattro_miliardi_parametri.json",
    "qwen3.5:9b-q4_K_M":"nove_miliardi_parametri.json"
}

PIPELINES=["json","json_unrestricted","XML","WPML"]
API=pip.OLLAMA_URL.rsplit("/",1)[0] #Ricava l'indirizzo fino a /api.


def leggi_ollama(endpoint):
    risposta=requests.get(f"{API}/{endpoint}",timeout=5) #Richiede solo informazioni, senza generare missioni.
    risposta.raise_for_status()
    return risposta.json()


def salva(percorso,dati):
    temp=percorso.with_suffix(".tmp") #Protegge il JSON precedente durante la scrittura.

    with open(temp,"w",encoding="utf-8") as file:
        json.dump(dati,file,indent=2,ensure_ascii=False,allow_nan=False)

    temp.replace(percorso) #Sostituisce il JSON precedente solamente dopo aver completato la scrittura.


def configurazione():
    return {
        "experiment":cfg.EXPERIMENT,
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
        "constrained_decoding":{"json":True,"json_unrestricted":False,"XML":False,"WPML":False},

        "dataset_version":cfg.DATASET_VERSION, #Aggiorna la versione quando modifichi il dataset.
        "prompt_version":cfg.PROMPT_VERSION, #Aggiorna la versione quando modifichi i prompt.

        "mission_limits":{k:v for k,v in vars(cfg).items() if k.startswith(("MIN_","MAX_"))},
        "dji":{**pip.valori_attesi,"payload_index":cfg.PAYLOAD_INDEX,"payload_indices":cfg.PAYLOAD_INDICES},
        "units":{"duration":"ns","timeout":"s","sampling_interval":"s","peak_memory":"MiB",
                 "temperature_sensors":"°C","average_power":"W","energy_consumption":"J"}
    }


def esegui_test(prompt,pipeline,seed,digest):
    pip.SEED=seed #Imposta il seed utilizzato da interroga_llama().

    try:
        caricati=leggi_ollama("ps")["models"] #Controlla se il modello è già in memoria.
        cold_start=digest not in [m["digest"] for m in caricati]
    except (requests.RequestException,ValueError,KeyError,TypeError):
        cold_start=None #Se il controllo fallisce, lo stato iniziale rimane sconosciuto.

    monitor=Monitor(cfg.SAMPLING_INTERVAL)
    monitor.start() #Avvia un nuovo monitoraggio per questa singola generazione.
    timestamp=datetime.now(timezone.utc).isoformat()
    inizio=time.perf_counter_ns()

    errore=None
    try:
        risultato=pip.avviopipelines(prompt,pipeline,benchmark=True) #Una sola generazione per seed.
    except requests.RequestException as e:
        errore=e
    finally:
        durata=time.perf_counter_ns()-inizio #Misura solo la chiamata alla pipeline.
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
        stato="invalid"
    elif risultato["error"] is not None or risultato["mission_dict"] is None:
        stato="conversion_error" #La struttura è valida ma la conversione è fallita.
    else:
        stato="ok"

    risultato.update({
        "seed":seed,
        "timestamp":timestamp,
        "status":stato,
        "cold_start":cold_start,
        "pipeline_duration":durata
    })
    risultato.update(misurazioni) #Inserisce i parametri fisici direttamente nella generazione.
    return risultato


def main():
    base=Path(__file__).resolve().parent #Recupera la cartella contenente benchmark.py.
    cartella=base/"generati"/cfg.EXPERIMENT #Cambia EXPERIMENT per iniziare una nuova serie di test.
    cartella.mkdir(parents=True,exist_ok=True)

    with open(base/"dataset.json",encoding="utf-8") as file:
        dataset=json.load(file)

    if not cfg.SEEDS or len(set(cfg.SEEDS))!=len(cfg.SEEDS):
        raise ValueError("La lista dei seed è vuota o contiene duplicati.")

    percorso_config=cartella/"configurazione.json"
    parametri=configurazione()

    if percorso_config.exists():
        with open(percorso_config,encoding="utf-8") as file:
            precedenti=json.load(file)

        for campo in parametri: #Evita di mescolare prove diverse nella stessa cartella.
            if precedenti.get(campo)!=parametri[campo]:
                raise ValueError(f"È cambiato {campo}. Usa un nuovo EXPERIMENT.")
    else:
        if any((cartella/nome).exists() for nome in MODELS.values()):
            raise ValueError("Risultati senza configurazione. Usa una nuova cartella EXPERIMENT.")
        salva(percorso_config,parametri) #Scrive la configurazione globale una sola volta.

    installati={m["name"].lower():m for m in leggi_ollama("tags")["models"]}

    for model,nome_file in MODELS.items():
        pip.MODELLO=model #Imposta il modello utilizzato dalla pipeline.
        percorso=cartella/nome_file
        nome=model.lower()
        info=installati.get(nome) or installati.get(nome+":latest") #Ollama può aggiungere il tag :latest.

        if info is None:
            raise ValueError(f"Modello non trovato in Ollama: {model}. Controlla ollama list.")

        if percorso.exists(): #Riprende i test precedenti.
            with open(percorso,encoding="utf-8") as file:
                risultati=json.load(file) #Conserva i risultati precedenti e aggiunge quelli mancanti.

            if risultati.get("model_digest")!=info["digest"]: #Il digest identifica la versione del modello.
                raise ValueError(f"È cambiato il modello {model}. Usa un nuovo EXPERIMENT.")
        else:
            risultati={"model":model,"model_digest":info["digest"],
                       "quantization":info["details"]["quantization_level"]}

        for pipeline in PIPELINES:
            gruppo=risultati.setdefault(pipeline,{}) #Recupera il dizionario della pipeline oppure lo crea.

            for difficulty,missioni in dataset.items(): #Scorre i livelli di difficoltà.
                livello=gruppo.setdefault(difficulty,{})

                for m in missioni: #Scorre le singole missioni.
                    prove=livello.setdefault(m["id"],{}) #Contiene P1 e P2 della stessa missione.

                    for ptype,prompt in m["prompts"].items(): #Recupera il tipo di prompt e il testo.
                        ripetizioni=prove.setdefault(ptype,{}) #Ogni prompt contiene i propri seed.

                        for seed in cfg.SEEDS:
                            if str(seed) in ripetizioni:
                                continue #Salta anche i fallimenti già registrati.

                            print(model,pipeline,difficulty,m["id"],ptype,seed,flush=True)
                            risultato=esegui_test(prompt,pipeline,seed,risultati["model_digest"])
                            ripetizioni[str(seed)]=risultato #Le chiavi dei JSON sono stringhe.
                            salva(percorso,risultati) #Salva al termine di ogni singola generazione.


if __name__=="__main__":
    main()
