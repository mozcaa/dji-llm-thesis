import json 
from pathlib import Path 
import pipeline as pip 


MODELS={ 
    "LiquidAI/lfm2.5-1.2b-instruct:q4_k_m":"un_miliardo_parametri.json",
    "openbmb/minicpm5-2b":"due_miliardi_parametri.json",
    "qwen3.5:4b-q4_K_M":"quattro_miliardi_parametri.json",
    "qwen3.5:9b-q4_K_M":"nove_miliardi_parametri.json"
}

PIPELINES=["json","XML","WPML"] 


def main():
    base=Path(__file__).resolve().parent #Recupera il percorso assoluto della cartella contenente benchmark.py.
    cartella=base/"generati"/"prova_01" #Cambia nome per iniziare una nuova serie di test.
    cartella.mkdir(parents=True,exist_ok=True) 

    with open(base/"dataset.json",encoding="utf-8") as file: 
        dataset=json.load(file) 

    for model,nome_file in MODELS.items(): 
        pip.MODELLO=model 
        percorso=cartella/nome_file

        if percorso.exists(): #Riprende i test precedenti.
            with open(percorso,encoding="utf-8") as file: 
                risultati=json.load(file) #Carica i risultati precedenti per conservarli e aggiungere quelli mancanti.
        else:
            risultati={"model":model} #Inizializza un nuovo dizionario dei risultati contenente il nome del modello.

        for pipeline in PIPELINES: 
            gruppo=risultati.setdefault(pipeline,{}) #Recupera il dizionario della pipeline corrente oppure lo crea vuoto se non esiste.

            for difficulty,missioni in dataset.items(): #Recupera il livello di difficoltà e la relativa lista di missioni del dataset.
                livello=gruppo.setdefault(difficulty,{}) 

                for m in missioni: #Scorre le singole missioni 
                    prove=livello.setdefault(m["id"],{}) #Contiene P1 e P2 della stessa missione.

                    for ptype,prompt in m["prompts"].items(): #Recupera il tipo di prompt (P1 o P2) e il relativo testo da inviare all'LLM.
                        if ptype in prove: #Verifica se il prompt della missione corrente è già stato elaborato e salvato.
                            continue 

                        print(model,pipeline,difficulty,m["id"],ptype) 
                        prove[ptype]=pip.avviopipelines(prompt,pipeline,benchmark=True) #avviopipeline restituirà direttamente tutto

                        temp=percorso.with_suffix(".tmp") #Protegge il JSON precedente durante la scrittura.
                        with open(temp,"w",encoding="utf-8") as file: 
                            json.dump(risultati,file,indent=2,ensure_ascii=False,allow_nan=False) 
                        temp.replace(percorso) #Sostituisce il JSON precedente con quello aggiornato solamente dopo aver completato la scrittura.


if __name__=="__main__": 
    main() 