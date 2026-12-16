import json
import math

import pipeline as pip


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

STRUCTURAL_INTEGRITY_SCORE=25
GLOBAL_INDEX_SCORE=5
COORDINATES_SCORE=20
QUOTE_SCORE=10
SPEED_SCORE=10
ACTION_SCORE=20
PARAMETERS_SCORE=10

SPEED_DIFFERENCE=0.2 #Tolleranza sulla velocità.
QUOTE_DIFFERENCE=0.2 #Tolleranza sulla quota.

ACTION_PENALTY=1.4 #Coefficiente di penalizzazione delle azioni fuori posizione.


def compare_values(expected_value, generated_value): #Confronta valori anche se rappresentati con tipi numerici differenti.

    if isinstance(expected_value, (int, float)) and not isinstance(expected_value, bool):
        try:
            if isinstance(generated_value, bool):
                return False
            expected_value=float(expected_value)
            generated_value=float(generated_value)

            if not math.isfinite(expected_value) or not math.isfinite(generated_value):
                return False
            return expected_value == generated_value

        except (ValueError, TypeError, OverflowError):
            return False

    return expected_value == generated_value


with open("dataset.json", encoding="utf-8") as json_file:
    dataset=json.load(json_file)

statistics=[] #Lista contenente i risultati di ogni singolo test.

for model in MODELS:

    pip.MODELLO=model #Imposta il modello utilizzato da interroga_llama().

    for pipeline in PIPELINES:
        for difficulty in dataset:
            for m in dataset[difficulty]:
                for ptype, prompt in m["prompts"].items():

                    coordinates_integrity=0 #PARAMETRO DI VALUTAZIONE
                    quote_integrity=0 #PARAMETRO DI VALUTAZIONE
                    speed_integrity=0 #PARAMETRO DI VALUTAZIONE
                    numeratore_action_score=0 #PARAMETRO DI VALUTAZIONE
                    denominatore_action_score=0 #PARAMETRO DI VALUTAZIONE
                    numeratore_parameter_score=0 #PARAMETRO DI VALUTAZIONE
                    denominatore_parameter_score=0 #PARAMETRO DI VALUTAZIONE
                    expected_actions_count=0
                    n_wp=0

                    expected=m["expected"] #Ground truth della missione corrente.

                    result={ #Dizionario contenente i risultati del singolo test.
                        "model": model,
                        "pipeline": pipeline,
                        "difficulty": difficulty,
                        "mission_id": m["id"],
                        "prompt_type": ptype,
                        "structural_integrity": 0,
                        "global_payload_score": 0,
                        "coordinate_score": 0,
                        "speed_score": 0,
                        "quote_score": 0,
                        "action_score": 0,
                        "parameter_score": 0,
                        "mission_score": 0
                    }

                    try:
                        mission_to_analyse=pip.avviopipelines(prompt, pipeline) #Genera e valida la missione.
                        generated=mission_to_analyse.to_dict() #Converte la missione in un dizionario.

                        result["structural_integrity"]=STRUCTURAL_INTEGRITY_SCORE #La validazione strutturale è stata superata.
                        result["error"]=None

                        if compare_values(expected["payloadIndex"], generated["payload_index"]): #Controlla il payload globale.
                            result["global_payload_score"]=GLOBAL_INDEX_SCORE

                        expected_waypoints=expected["waypoints"]
                        generated_waypoints=generated["waypoints"]

                        n_wp=max(len(expected_waypoints), len(generated_waypoints)) #Utilizza il numero maggiore di waypoint per penalizzare quelli mancanti o aggiuntivi.

                        for i in range(n_wp):

                            expected_waypoint=expected_waypoints[i] if i < len(expected_waypoints) else None #Assegna None se il waypoint atteso non esiste.
                            generated_waypoint=generated_waypoints[i] if i < len(generated_waypoints) else None #Assegna None se il waypoint generato non esiste.

                            if expected_waypoint is not None and generated_waypoint is not None: #Confronta i valori solamente se entrambi i waypoint esistono.

                                if compare_values(expected_waypoint["lat"], generated_waypoint["lat"]) and compare_values(expected_waypoint["lon"], generated_waypoint["lon"]):
                                    coordinates_integrity+=1

                                if math.isclose(float(expected_waypoint["speed"]), float(generated_waypoint["speed"]), rel_tol=0, abs_tol=SPEED_DIFFERENCE):
                                    speed_integrity+=1

                                if math.isclose(float(expected_waypoint["quote"]), float(generated_waypoint["quote"]), rel_tol=0, abs_tol=QUOTE_DIFFERENCE):
                                    quote_integrity+=1

                            expected_actions=expected_waypoint["actions"] if expected_waypoint is not None else [] #Se il waypoint non esiste, viene considerato privo di azioni.
                            generated_actions=generated_waypoint["actions"] if generated_waypoint is not None else []

                            expected_actions_count+=len(expected_actions) #Conta tutte le azioni richieste nella missione.

                            generated_action_types=[] #Lista contenente esclusivamente i tipi delle azioni generate, utilizzata per evitare di associare più volte la stessa azione.

                            for generated_action in generated_actions:
                                generated_action_types.append(generated_action["action_type"])

                            for z, expected_action in enumerate(expected_actions): #Cerca la migliore corrispondenza per ogni azione attesa.

                                expected_action_type=expected_action["action_type"]
                                expected_parameters=expected_action["parameters"]

                                best_j=None #Posizione della migliore azione candidata trovata.
                                best_correct_parameters=-1 #Numero di parametri corretti della migliore candidata.
                                best_distance=math.inf #Distanza della migliore candidata dalla posizione attesa.

                                for j, generated_action_type in enumerate(generated_action_types): #Controlla tutte le possibili azioni candidate.

                                    if generated_action_type == expected_action_type:
                                        generated_parameters=generated_actions[j]["parameters"]
                                        correct_parameters=0 #Numero di parametri corretti dell'azione candidata corrente.

                                        for key, expected_value in expected_parameters.items():
                                            if key in generated_parameters:
                                                generated_value=generated_parameters[key]
                                                if compare_values(expected_value, generated_value): #Qui si può fare un esercito di if o una funzione che distingue i parametri delle azioni, ad esempio focusX, focalLength o gimbalPitchRotateAngle, specificando una tolleranza diversa per ciascuno.
                                                    correct_parameters+=1

                                        distance=abs(j-z) #Distanza tra la posizione attesa e quella generata dell'azione.

                                        if correct_parameters > best_correct_parameters or (correct_parameters == best_correct_parameters and distance < best_distance): #Privilegia l'azione con più parametri corretti e, a parità, quella più vicina alla posizione attesa.

                                            best_j=j
                                            best_correct_parameters=correct_parameters
                                            best_distance=distance

                                if best_j is not None: #Assegna il punteggio solamente alla migliore azione trovata.

                                    numeratore_action_score+=1/(ACTION_PENALTY**best_distance)
                                    numeratore_parameter_score+=best_correct_parameters

                                    generated_parameters=generated_actions[best_j]["parameters"]
                                    denominatore_parameter_score+=len(set(expected_parameters) | set(generated_parameters)) #Conta tutti i nomi distinti dei parametri delle due azioni associate.
                                    generated_action_types[best_j]=None #Segna l'azione come già utilizzata, evitando ulteriori associazioni.

                            denominatore_action_score+=max(len(expected_actions), len(generated_actions)) #Penalizza le azioni mancanti o aggiuntive solamente nella metrica delle azioni.

                        if n_wp > 0: #Calcola i punteggi relativi ai waypoint, evitando divisioni per zero.

                            result["coordinate_score"]=(coordinates_integrity/n_wp)*COORDINATES_SCORE
                            result["speed_score"]=(speed_integrity/n_wp)*SPEED_SCORE
                            result["quote_score"]=(quote_integrity/n_wp)*QUOTE_SCORE

                        available_score=STRUCTURAL_INTEGRITY_SCORE+GLOBAL_INDEX_SCORE+COORDINATES_SCORE+QUOTE_SCORE+SPEED_SCORE+ACTION_SCORE+PARAMETERS_SCORE #Punteggio massimo ottenibile prima dell'esclusione delle metriche non applicabili.

                        if denominatore_action_score > 0:
                            result["action_score"]=(numeratore_action_score/denominatore_action_score)*ACTION_SCORE
                        else:
                            available_score-=ACTION_SCORE #Nessuna azione richiesta e nessuna azione generata.

                        if denominatore_parameter_score > 0:
                            result["parameter_score"]=(numeratore_parameter_score/denominatore_parameter_score)*PARAMETERS_SCORE
                        elif expected_actions_count == 0:
                            available_score-=PARAMETERS_SCORE #Nessuna azione richiesta, quindi nessun parametro atteso da valutare.
                        else:
                            result["parameter_score"]=0 #Sono state richieste azioni, ma nessuna ha trovato una corrispondenza.

                        total_score=( #Somma dei punteggi ottenuti nelle singole metriche.
                            result["structural_integrity"]
                            + result["global_payload_score"]
                            + result["coordinate_score"]
                            + result["speed_score"]
                            + result["quote_score"]
                            + result["action_score"]
                            + result["parameter_score"])

                        result["mission_score"]=(total_score/available_score)*100 #Normalizza il punteggio complessivo su 100.

                    except pip.PipelineError as error:

                        result["structural_integrity"]=0 #La validazione strutturale è fallita.
                        result["error"]=str(error)
                        result["raw_response"]=error.raw_response #Conserva la risposta originale dell'LLM.

                        generated=None
                        #generated=analyze_anyway(error.raw_response, pipeline) #TODO: estrazione dei valori anche in caso di errore.
                    statistics.append(result) #Aggiunge il risultato del test alla lista.