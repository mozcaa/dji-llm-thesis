import json
import math

import pipeline as pip
import mission as mis


MODELS = [
    "LiquidAI/lfm2.5-1.2b-instruct:q4_k_m",
    "openbmb/minicpm5-2b",
    "qwen3.5:4b-q4_K_M",
    "qwen3.5:9b-q4_K_M"
]

PIPELINES = [
    "json",
    "XML",
    "WPML"
]

STRUCTURAL_INTEGRITY_SCORE = 25
GLOBAL_INDEX_SCORE=5
COORDINATES_SCORE= 25
QUOTE_SCORE= 10
SPEED_SCORE=10

with open("dataset.json", encoding="utf-8") as json_file:
    dataset = json.load(json_file)

#Lista contenente i risultati di ogni singolo test.
statistics = []

for model in MODELS:

    #Imposta il modello utilizzato da interroga_llama().
    pip.MODELLO = model

    for pipeline in PIPELINES:
        for difficulty in dataset:
            for m in dataset[difficulty]:
                for ptype, prompt in m["prompts"].items():

                    coordinates_integrity=0 #PARAMETRO DI VALUTAZIONE
                    quote_integrity=0 #PARAMETRO DI VALUTAZIONE
                    speed_integrity=0 #PARAMETRO DI VALUTAZIONE

                    #Ground truth della missione corrente.
                    expected = m["expected"]

                    #Dizionario contenente i risultati del singolo test.
                    result = {
                        "model": model,
                        "pipeline": pipeline,
                        "difficulty": difficulty,
                        "mission_id": m["id"],
                        "prompt_type": ptype
                    }

                    try:
                        #Genera e valida la missione.
                        mission_to_analyse = pip.avviopipelines(prompt, pipeline)

                        #Converte la missione in un dizionario.
                        generated = mission_to_analyse.to_dict()

                        #La validazione strutturale è stata superata.
                        result["structural_integrity"] = STRUCTURAL_INTEGRITY_SCORE #PARAMETRO DI VALUTAZIONE
                        result["error"] = None

                        if expected["payloadIndex"] == generated["payload_index"]: #PARAMETRO DI VALUTAZIONE
                           result["global_payload_score"] = GLOBAL_INDEX_SCORE

                        waypoints = expected["waypoints"]
                        for i, waitpoint in enumerate(waypoints):
                            if waitpoint["lat"] == generated [waypoints[i]["lat"]] and waitpoint["lon"] == generated [waypoints[i]["lon"]]:
                              coordinates_integrity+=1
                            if waitpoint["speed"] == generated [waypoints[i]["speed"]]: 
                              speed_integrity+=1 
                            if waitpoint["quote"] == generated [waypoints[i]["quote"]]: 
                              speed_integrity+=1 
                            actions= waitpoint["actions"]
                               
                          






                    except pip.PipelineError as error:

                        #La validazione strutturale è fallita.
                        result["structural_integrity"] = 0 #PARAMETRO DI VALUTAZIONE
                        result["error"] = str(error)

                        #Conserva la risposta originale dell'LLM.
                        result["raw_response"] = error.raw_response

                        generated = None

                        #TODO: estrazione dei valori anche in caso di errore.
                        #generated = analyze_anyway(error.raw_response, pipeline)

                    #TODO: valutazione della correttezza semantica.

                    #Aggiunge il risultato del test alla lista.
                    statistics.append(result)