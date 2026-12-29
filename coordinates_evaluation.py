import json
import math
import time

import requests
from geopy.distance import geodesic
from jsonschema import validate
from jsonschema.exceptions import ValidationError

import config as cfg
from prompt import get_assisted_prompt, get_non_assisted_prompt


OLLAMA_URL = "http://localhost:11434/api/generate"
MODELLO = "qwen3.5:4b-q4_K_M"
SEED = None  # Il benchmark imposta il seed prima di ogni generazione.

POINT_SCHEMA = {
    "type": "object",
    "properties": {
        "lat": {"type": "number", "minimum": cfg.MIN_LAT, "maximum": cfg.MAX_LAT},
        "lon": {"type": "number", "minimum": cfg.MIN_LON, "maximum": cfg.MAX_LON},
    },
    "required": ["lat", "lon"],
    "additionalProperties": False,
}

SCHEMA_COORDINATES_ASSISTED = {
    "type": "object",
    "properties": {
        "start_point": POINT_SCHEMA,
        "directions": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "properties": {
                    "distance": {"type": "number", "exclusiveMinimum": 0},
                    "bearing": {"type": "integer", "enum": [0, 45, 90, 135, 180, 225, 270, 315]},
                },
                "required": ["distance", "bearing"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["start_point", "directions"],
    "additionalProperties": False,
}

SCHEMA_COORDINATES = {
    "type": "object",
    "properties": {
        "start_point": POINT_SCHEMA,
        "new_coordinates": {"type": "array", "minItems": 1, "items": POINT_SCHEMA},
    },
    "required": ["start_point", "new_coordinates"],
    "additionalProperties": False,
}


class CoordError(ValueError):
    """Conserva la risposta originale di Ollama anche se la validazione fallisce."""

    def __init__(self, message, full_AI_response):
        super().__init__(message)
        self.full_AI_response = full_AI_response


def risultato_benchmark(full_AI_response, coordinates=None, errore=None):
    return {
        "raw_answer": full_AI_response.get("response"),
        "coordinates": coordinates,
        "valid_structure": full_AI_response.get("valid_structure"),
        "error": str(errore) if errore is not None else None,
        "termination_reason": full_AI_response.get("done_reason"),
        "prompt_tokens": full_AI_response.get("prompt_eval_count"),
        "generated_tokens": full_AI_response.get("eval_count"),
        "prompt_eval_cached_count": full_AI_response.get("prompt_eval_cached_count"),
        "load_duration": full_AI_response.get("load_duration"),  # Durate in nanosecondi.
        "prompt_eval_duration": full_AI_response.get("prompt_eval_duration"),
        "eval_duration": full_AI_response.get("eval_duration"),
        "total_duration": full_AI_response.get("total_duration"),
        "validation_duration": full_AI_response.get("validation_duration"),
        "conversion_duration": full_AI_response.get("conversion_duration"),
    }


def numero_finito(testo):
    # Intercetta anche valori come 1e999, che float converte in infinito.
    valore = float(testo)
    if not math.isfinite(valore):
        raise ValueError(f"Numero non finito: {testo}")
    return valore


def valida_risposta(full_AI_response, schema):
    inizio = time.perf_counter_ns()
    full_AI_response["valid_structure"] = False
    try:
        # Il campo response contiene una stringa JSON anche con format impostato.
        testo = full_AI_response.get("response")
        if not isinstance(testo, str):
            raise ValueError("Campo response mancante o non testuale.")
        dati = json.loads(testo, parse_float=numero_finito, parse_constant=numero_finito)
        validate(instance=dati, schema=schema)
        full_AI_response["valid_structure"] = True
        return dati
    except ValidationError as errore:
        percorso = ".".join(str(x) for x in errore.absolute_path) or "root"
        raise CoordError(f"Schema JSON non valido in {percorso}: {errore.message}", full_AI_response) from errore
    except ValueError as errore:
        raise CoordError(str(errore), full_AI_response) from errore
    finally:
        full_AI_response["validation_duration"] = time.perf_counter_ns() - inizio


def calcola_coordinate(dati):
    """Restituisce lo stesso formato della modalità diretta, senza ripetere la partenza."""
    partenza = dati["start_point"]
    punto = (partenza["lat"], partenza["lon"])
    arrivi = []
    for movimento in dati["directions"]:
        # Ogni tratto parte dall'ultimo arrivo, senza arrotondamenti intermedi.
        punto = geodesic(meters=movimento["distance"]).destination(punto, movimento["bearing"])
        arrivi.append({"lat": punto.latitude, "lon": punto.longitude})
    return {"start_point": partenza, "new_coordinates": arrivi}


def interroga_sml(prompt, schema):
    options = {"temperature": cfg.TEMPERATURE, "num_ctx": cfg.NUM_CTX, "num_predict": cfg.NUM_PREDICT}
    if SEED is not None:
        options["seed"] = SEED

    data = {
        "model": MODELLO,
        "prompt": prompt,
        "stream": False,
        "options": options,
        "think": cfg.THINK,
        "keep_alive": cfg.KEEP_ALIVE,
        "format": schema,
    }
    response = requests.post(OLLAMA_URL, json=data, timeout=cfg.TIMEOUT)
    response.raise_for_status()
    return response.json()


def generation(prompt, assisted=False):
    """Esegue una singola generazione, diretta o assistita da geopy."""
    if assisted:
        istruzioni = get_assisted_prompt()
        schema = SCHEMA_COORDINATES_ASSISTED
    else:
        istruzioni = get_non_assisted_prompt()
        schema = SCHEMA_COORDINATES

    prompt_completo = (
        "YOU ARE A COORDINATES GENERATOR FOR DRONE WAYPOINTS.\n"
        + istruzioni
        + "\nROUTE TO PROCESS:\n"
        + prompt
    )
    try:
        risposta = interroga_sml(prompt_completo, schema)
        dati = valida_risposta(risposta, schema)
    except requests.RequestException as errore:
        return risultato_benchmark({}, errore=errore)
    except CoordError as errore:
        return risultato_benchmark(errore.full_AI_response, errore=errore)

    if not assisted:
        return risultato_benchmark(risposta, dati)

    coordinates = None
    errore_conversione = None
    inizio = time.perf_counter_ns()
    try:
        coordinates = calcola_coordinate(dati)
    except (ValueError, OverflowError) as errore:
        errore_conversione = errore  # Il JSON resta valido anche se il calcolo fallisce.
    risposta["conversion_duration"] = time.perf_counter_ns() - inizio
    return risultato_benchmark(risposta, coordinates, errore_conversione)
