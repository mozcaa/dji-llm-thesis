import json
import math
import zipfile
from pathlib import Path

import requests
from geopy.distance import geodesic
from jsonschema import validate
from lxml import etree
from jsonschema.exceptions import ValidationError
from mission import mission_from_dict
from parser_xml import mission_to_kmz, write_pretty_xml

from prompt import get_prompt_xml, get_prompt_wpml



OLLAMA_URL = "http://localhost:11434/api/generate"
MODELLO = "qwen3.5:4b-q4_K_M"
OUT = Path("out")  # Cartella in cui salvare i file generati.

# URI dei due namespace usati nei file DJI: KML per i punti, WPML per i parametri del drone.
KML_NS = "http://www.opengis.net/kml/2.2"
WPML_NS = "http://www.dji.com/wpmz/1.0.3"
# None indica il namespace predefinito; "wpml" e il prefisso degli elementi DJI.
NSMAP = {None: KML_NS, "wpml": WPML_NS}

# Valori di configurazione di prova:
# verificare con il drone/payload reale.
DRONE_ENUM = 60
PAYLOAD_ENUM = 42
PAYLOAD_INDEX = 0
RTH_HEIGHT = 30
TAKEOFF_SECURITY_HEIGHT = 30

ACTION_SCHEMAS_JSON = { #Definito fuori dalla funzione json perchè ci torna utile anche per la pipeline XML
    "takePhoto": {
        "payloadPositionIndex": {"type": "integer", "enum": [0, 1, 2]},
        "fileSuffix": {"type": "string", "maxLength": 50},
    },

    "focus": {
        "payloadPositionIndex": {"type": "integer", "enum": [0, 1, 2]},
        "focusX": {"type": "number", "minimum": 0, "maximum": 1},
        "focusY": {"type": "number", "minimum": 0, "maximum": 1},
    },

    "zoom": {
        "payloadPositionIndex": {"type": "integer", "enum": [0, 1, 2]},
        "focalLength": {"type": "number", "exclusiveMinimum": 0},
    },

    "gimbalRotate": {
        "payloadPositionIndex": {"type": "integer", "enum": [0, 1, 2]},
        "gimbalRotateMode": {"type": "string", "enum": ["absoluteAngle"]},
        "gimbalPitchRotateEnable": {"type": "integer", "enum": [0, 1]},
        "gimbalPitchRotateAngle": {
            "type": "number", "minimum": -180, "maximum": 180
        },
        "gimbalYawRotateEnable": {"type": "integer", "enum": [0, 1]},
        "gimbalYawRotateAngle": {
            "type": "number", "minimum": -180, "maximum": 180
        },
    },

    "rotateYaw": {
        "aircraftHeading": {
            "type": "number", "minimum": -180, "maximum": 180
        },
    },

    "hover": {
        "hoverTime": {
            "type": "number",
            "exclusiveMinimum": 0,
            "maximum": 100000,
        },
    },
}

# lxml identifica un tag con namespace tramite la forma {URI}nome.
def kml(nome):
    return f"{{{KML_NS}}}{nome}"


# Stessa cosa per i tag DJI, come wpml:waypointSpeed.
def wpml(nome):
    return f"{{{WPML_NS}}}{nome}"

#Funzione comune per l' interrogazione dell' AI

def interroga_llama(prompt, schema=None):
    data = {
        "model": MODELLO,
        "prompt": prompt,
        "stream": False,  # Attende l'intera risposta, invece di riceverla a pezzi.
        "options": {"temperature": 0, "num_ctx": 16384, "num_predict": -1}, 
        "think": False,
    }

    if schema is not None:
        # Ollama accetta JSON Schema, non XSD (unlucky).
        data["format"] = schema

    # La richiesta HTTP usa JSON anche se chiediamo a Llama di generare XML.
    response = requests.post(OLLAMA_URL, json=data, timeout=1000)

    response.raise_for_status()  # Solleva un errore per risposte HTTP non riuscite.

    result = response.json()
    print("")
    print("Motivo terminazione:", result.get("done_reason"))  # Perché il modello ha terminato (stop, length, ecc.).
    print("Token prompt:", result.get("prompt_eval_count"))  # Numero di token del prompt elaborati dal modello.
    print("Token generati:", result.get("eval_count"))  # Numero di token prodotti durante la generazione.
    print("Durata (s):", result.get("eval_duration", 0) / 1e9)  # Tempo impiegato a generare i token, in secondi.
    print("Caratteri thinking:", len(result.get("thinking") or ""))  # Numero di caratteri del ragionamento restituito.
    print("Caratteri response:", len(result.get("response") or ""))  # Numero di caratteri della risposta finale.
    print("")
    # response.json() legge il JSON dell'API,, ["response"] estrae solo il testo prodotto da Llama.
    return result.get("response","")

#==================================
#PIPELINE JSON
#==================================

def jsonpipeline(prompt):

    # Costruisce automaticamente le sei varianti dello schema JSON.
   # "const" fissa il nome dell'azione; "required" richiede tutti i suoi parametri.
 action_variants_json = []

 for name, parameters in ACTION_SCHEMAS_JSON.items():
    action_variants_json.append({
        "type": "object",
        "properties": {
            "action_type": {"const": name},
            "parameters": {
                "type": "object",
                "properties": parameters,
                "required": list(parameters.keys()),  # Tutte le chiavi del dizionario sono obbligatorie.
                "additionalProperties": False,  # Non accetta parametri non previsti.
            },
        },
        "required": ["action_type", "parameters"],
        "additionalProperties": False,
    })


 # "oneOf" richiede che ogni azione corrisponda esattamente a una variante.
 SCHEMA_AZIONE = {
    "oneOf": action_variants_json
 }


 # Schema della missione JSON: payload e almeno un waypoint, ciascuno con le azioni.
 MISSION_SCHEMA_JSON = {
    "type": "object",
    "properties": {
        "payloadIndex": {
            "type": "integer",
            "enum": [0, 1, 2],
        },

        "waypoints": {
            "type": "array",
            "minItems": 1,

            "items": {
                "type": "object",
                "properties": {
                    "lat": {
                        "type": "number",
                        "minimum": -90,
                        "maximum": 90,
                    },

                    "lon": {
                        "type": "number",
                        "minimum": -180,
                        "maximum": 180,
                    },

                    "quote": {
                        "type": "number",
                        "minimum": 0.1,
                    },

                    "speed": {
                        "type": "number",
                        "minimum": 0.1,
                    },

                    "actions": {
                        "type": "array",
                        "items": SCHEMA_AZIONE,
                    },
                },

                "required": [
                    "lat", "lon", "quote", "speed", "actions"
                ],
                "additionalProperties": False,
            },
        },
    },

    "required": ["payloadIndex", "waypoints"],  # Campi obbligatori al livello della missione.
    "additionalProperties": False,
 }
     
 json_generato = interroga_llama(prompt, MISSION_SCHEMA_JSON)

 mission_data = json.loads(json_generato)  # Trasforma la stringa JSON in dizionari/liste Python.

 try:
    validate(instance=mission_data, schema=MISSION_SCHEMA_JSON)

 except ValidationError as errore:
    raise ValueError(f"Schema JSON non valido: {errore.message}") from errore

 mission_json = mission_from_dict(mission_data)  # Ricostruisce l'oggetto Mission usato dal progetto.
 return mission_json


def avviopipelines(prompt, pipeline):

    if(pipeline=="json"):
       return jsonpipeline(prompt)