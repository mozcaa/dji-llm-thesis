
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
from mission import Mission, print_mission, create_empty_mission, Waypoint, ACTIONS, Action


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
from config import (
    DRONE_ENUM, PAYLOAD_ENUM, PAYLOAD_INDEX,
    RTH_HEIGHT, TAKEOFF_SECURITY_HEIGHT,
    MIN_LAT, MAX_LAT, MIN_LON, MAX_LON,
    MIN_ALTITUDE, MIN_SPEED,
    MIN_FOCUS, MAX_FOCUS,
    MIN_GIMBAL_ANGLE, MAX_GIMBAL_ANGLE,
    MIN_HOVER_TIME, MAX_HOVER_TIME,
    PAYLOAD_INDICES, MAX_FILE_SUFFIX_LENGTH,
    MAX_SPEED, MAX_ALTITUDE
)

ACTION_SCHEMAS = { #Definito fuori dalla funzione json perchè ci torna utile anche per la pipeline XML
    "takePhoto": {
        "payloadPositionIndex": {"type": "integer", "enum": PAYLOAD_INDICES},
        "fileSuffix": {"type": "string", "maxLength": MAX_FILE_SUFFIX_LENGTH},
    },

    "focus": {
        "payloadPositionIndex": {"type": "integer", "enum": PAYLOAD_INDICES},
        "focusX": {"type": "number", "minimum": MIN_FOCUS, "maximum": MAX_FOCUS},
        "focusY": {"type": "number", "minimum": MIN_FOCUS, "maximum": MAX_FOCUS},
    },

    "zoom": {
        "payloadPositionIndex": {"type": "integer", "enum": PAYLOAD_INDICES},
        "focalLength": {"type": "number", "exclusiveMinimum": 0},
    },

    "gimbalRotate": {
        "payloadPositionIndex": {"type": "integer", "enum": PAYLOAD_INDICES},
        "gimbalRotateMode": {"type": "string", "enum": ["absoluteAngle"]},
        "gimbalPitchRotateEnable": {"type": "integer", "enum": [0, 1]},
        "gimbalPitchRotateAngle": {
            "type": "number", "minimum": MIN_GIMBAL_ANGLE, "maximum": MAX_GIMBAL_ANGLE
        },
        "gimbalYawRotateEnable": {"type": "integer", "enum": [0, 1]},
        "gimbalYawRotateAngle": {
            "type": "number", "minimum": MIN_GIMBAL_ANGLE, "maximum": MAX_GIMBAL_ANGLE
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
            "exclusiveMinimum": MIN_HOVER_TIME,
            "maximum": MAX_HOVER_TIME,
        },
    },
}

#Costruisce automaticamente le sei varianti dello schema JSON.
#"const" fissa il nome dell'azione; "required" richiede tutti i suoi parametri.
action_variants = []

for name, parameters in ACTION_SCHEMAS.items():
    action_variants.append({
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








#========================================================================================================================================
#PIPELINE JSON
#========================================================================================================================================

def jsonpipeline(prompt):

 def numero_finito_json(testo): #passato a jsonload per rifiutare NaN e infinito
    numero = float(testo)

    if not math.isfinite(numero):
        raise ValueError(f"Numero non finito: {testo}")

    return numero

#Schema della missione JSON: payload e almeno un waypoint, ciascuno con le azioni.
 MISSION_SCHEMA_JSON = {
    "type": "object",
    "properties": {
        "payloadIndex": {
            "type": "integer",
            "enum": PAYLOAD_INDICES,
        },

        "waypoints": {
            "type": "array",
            "minItems": 1,

            "items": {
                "type": "object",
                "properties": {
                    "lat": {
                        "type": "number",
                        "minimum": MIN_LAT,
                        "maximum": MAX_LAT,
                    },

                    "lon": {
                        "type": "number",
                        "minimum": MIN_LON,
                        "maximum": MAX_LON,
                    },

                    "quote": {
                        "type": "number",
                        "minimum": MIN_ALTITUDE,
                        "maximum": MAX_ALTITUDE,
                    },

                    "speed": {
                        "type": "number",
                        "minimum": MIN_SPEED,
                        "maximum": MAX_SPEED,
                    },

                    "actions": {
                        "type": "array",
                        "items": {
                                  "oneOf": action_variants #"oneOf" richiede che ogni azione corrisponda esattamente a una variante.
                                 },
                    },
                },

                "required": [
                    "lat", "lon", "quote", "speed", "actions"
                ],
                "additionalProperties": False,
            },
        },
    },

    "required": ["payloadIndex", "waypoints"],  #Campi obbligatori al livello della missione.
    "additionalProperties": False,
 }
     
 json_generato = interroga_llama(prompt, MISSION_SCHEMA_JSON)

 mission_data = json.loads(json_generato, parse_float=numero_finito_json, parse_constant=numero_finito_json)  #Trasforma la stringa JSON in dizionari/liste Python.

 try:
    validate(instance=mission_data, schema=MISSION_SCHEMA_JSON)

 except ValidationError as errore:
    percorso = ".".join(str(x) for x in errore.absolute_path)

    raise ValueError(
        f"Schema JSON non valido in {percorso}: {errore.message}"
    ) from errore

 mission_json = mission_from_dict(mission_data)  #Ricostruisce l'oggetto Mission usato dal progetto.
 return mission_json




#========================================================================================================================================
#PIPELINE XML AND WPML (funzionano similmente)
#========================================================================================================================================

#Funzione comune a entrambe le seguenti pipeline una volta creato wayline come root
# kml_root è wayline.wpml in potenza, non è un kmz compresso ma possiamo riciclare def kmz_to_mission del parser per ottenere un oggetto missione, basta solo il waylines per ottenere un oggetto missione
def wpml_to_mission(waylines):

    root = waylines

    namespaces = {
        "kml": "http://www.opengis.net/kml/2.2",   # Prefisso usato per cercare gli elementi KML con XPath.
        "wpml": "http://www.dji.com/wpmz/1.0.3"    # Prefisso usato per gli elementi WPML.
    }

    mission_from_wpml = create_empty_mission()  # Crea una Mission senza waypoint.

    mission_config = root.xpath("//wpml:missionConfig", namespaces=namespaces)[0]  # Cerca missionConfig nell'intero documento e prende il primo risultato.

    mission_from_wpml.payload_index = int(
        mission_config.xpath(
            "wpml:payloadInfo/wpml:payloadPositionIndex/text()",
            namespaces=namespaces
        )[0]
    )                                 # Ricava la posizione del payload dalla configurazione.

    waypoints = root.xpath("//kml:Placemark", namespaces=namespaces)  # Recupera tutti i waypoint presenti nel documento.

    for waypoint in waypoints:
        coordinates = waypoint.xpath("kml:Point/kml:coordinates/text()", namespaces=namespaces)[0]  # Legge le coordinate del Placemark corrente.

        quote = float(waypoint.xpath("wpml:executeHeight/text()", namespaces=namespaces)[0])  # Recupera la quota specifica del waypoint.

        speed = float(waypoint.xpath("wpml:waypointSpeed/text()", namespaces=namespaces)[0])  # Recupera la velocità verso il waypoint successivo.

        lat = float(coordinates.split(",")[1])  # Secondo valore delle coordinate KML.
        lon = float(coordinates.split(",")[0])  # Primo valore delle coordinate KML.

        wp = Waypoint(lat, lon, speed, quote)  # Ricostruisce l'oggetto Waypoint.

        actions = waypoint.xpath(".//wpml:action", namespaces=namespaces)  # Cerca le azioni all'interno del waypoint corrente.

        for action in actions:
            actuator_func = action.xpath("wpml:actionActuatorFunc/text()", namespaces=namespaces)[0]  # Legge il tipo di azione, ad esempio hover o takePhoto.

            actuator_params = action.xpath("wpml:actionActuatorFuncParam", namespaces=namespaces)  # Recupera gli elementi contenenti i parametri dell'azione.

            params = {}               # Dizionario dei parametri che verranno ricostruiti.

            for actuator_param in actuator_params:
                for child in actuator_param:
                    tag_name = child.tag.split('}')[1]  # Rimuove il namespace dal nome XML.

                    if tag_name in ACTIONS[actuator_func]["parameters"]:  # Controlla se il parametro è supportato.
                        tag_value = child.text         # Recupera il contenuto testuale dell'elemento.
                        params[tag_name] = tag_value   # Associa nome e valore nel dizionario.

            action_obj = Action(action_type=actuator_func, **params)  # Ricostruisce l'azione espandendo il dizionario dei parametri.

            wp.add_action(action_obj)  # Associa l'azione al waypoint corrente.

        mission_from_wpml.add_waypoint(wp)       # Aggiunge il waypoint e aggiorna gli identificativi.

    return mission_from_wpml




#========================================================================================================================================
#PIPELINE XML
#========================================================================================================================================

def xmlpipeline(prompt):

 # Schema XSD per la struttura XML intermedia
 # "Placemarks" è un contenitore temporaneo: permette a Llama di restituire
 # più waypoint sotto un'unica radice XML. Non finisce nel KMZ finale.
 # Lo XSD controlla i tag KML e richiede almeno due figli WPML per waypoint.
 # In XSD 1.0 non esiste un coorrispettivo di oneOf basato sul testo di actionActuatorFunc.

 MISSION_SCHEMA_XML = f"""\
 <xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
            targetNamespace="{KML_NS}"
            elementFormDefault="qualified">

  <xs:element name="Placemarks">
    <xs:complexType>
      <xs:sequence>

        <xs:element name="Placemark"
                    minOccurs="1"
                    maxOccurs="unbounded">

          <xs:complexType>
            <xs:sequence>

              <xs:element name="Point">
                <xs:complexType>
                  <xs:sequence>
                    <xs:element name="coordinates"
                                type="xs:string"/>
                  </xs:sequence>
                </xs:complexType>
              </xs:element>

              <xs:any namespace="{WPML_NS}"
                      minOccurs="2"
                      maxOccurs="unbounded"
                      processContents="skip"/>

            </xs:sequence>
          </xs:complexType>

        </xs:element>

      </xs:sequence>
    </xs:complexType>
  </xs:element>

 </xs:schema>
 """

 # Converte una stringa in float, rifiutando anche inf e nan (che float accetterebbe).
 def numero_finito(testo):
    numero = float(testo)

    if not math.isfinite(numero):
        raise ValueError(f"Numero non finito: {testo}")

    return numero

 # Aggiunge un figlio WPML a un elemento XML, scrivendone il valore come testo.
 def aggiungi_wpml(genitore, nome, valore):
    elemento = etree.SubElement(genitore, wpml(nome))
    elemento.text = str(valore)
    return elemento


 # Legge un singolo wpml:action generato da Llama e controlla i suoi parametri.
 # Restituisce un dizionario Python, non un nuovo elemento XML.
 def leggi_azione(elemento):
    figli = list(elemento)  # Solo i figli diretti di wpml:action.

    # L'azione deve contenere esattamente questi due tag, nell'ordine indicato.
    if [x.tag for x in figli] != [
        wpml("actionActuatorFunc"),
        wpml("actionActuatorFuncParam")
    ]:
        raise ValueError("Struttura wpml:action non valida")

    tipo = (figli[0].text or "").strip()  # Elimina spazi e gestisce un testo eventualmente assente.

    if tipo not in ACTION_SCHEMAS:
        raise ValueError(f'Azione sconosciuta: {tipo}')

    specifiche = ACTION_SCHEMAS[tipo]  # Prende le regole del tipo di azione trovato.
    parametri = {}

    for p in figli[1]:
        nome = etree.QName(p).localname  # Estrae hoverTime da {URI}hoverTime.

        # Verifica sia il namespace DJI, sia che il parametro appartenga a questa azione.
        if p.tag != wpml(nome) or nome not in specifiche:
            raise ValueError(f'Parametro non previsto per {tipo}: {nome}')

        # Rifiuta ripetizioni e parametri che contengono altri elementi XML.
        if nome in parametri or len(p) > 0:
            raise ValueError(f'Parametro duplicato o annidato: {nome}')

        testo = (p.text or "").strip()
        tipo_previsto = specifiche[nome]["type"]  # Nel testo XML anche i numeri arrivano come stringhe.

        if tipo_previsto == "integer":
            valore = int(testo)

        elif tipo_previsto == "number":
            valore = numero_finito(testo)

        else:
            valore = testo

        parametri[nome] = valore

    azione = {
        "action_type": tipo,
        "parameters": parametri
    }

    # Riutilizza il JSON Schema per controllare valori, intervalli e campi obbligatori
    # anche nella pipeline XML (lo XSD, da solo, non verifica questi parametri).
    try:
      validate(instance=azione, schema={"oneOf": action_variants})

    except ValidationError as errore:
     percorso = ".".join(str(x) for x in errore.absolute_path)
     raise ValueError(
        f"Non valid action {percorso}: {errore.message}"
     ) from errore

    return azione


 # Interpreta l'XML intermedio, verifica la struttura ed estrae tutti i waypoint.
 # Ritorna una lista di dizionari con lat, lon, quota, velocità e azioni.
 def leggi_placemarks(xml_generato):

    xml_generato= xml_generato.strip()

    if( xml_generato.startswith("```")):
     xml_generato= xml_generato.split("\n",1)[1]
     xml_generato = xml_generato.rsplit("```",1)[0]

    # Disabilita entità esterne e accesso alla rete durante la lettura dell'XML.
    parser = etree.XMLParser(resolve_entities=False, no_network=True)

    # fromstring() legge la stringa XML (qui convertita in byte) e restituisce la radice dell'albero.
    root = etree.fromstring(xml_generato.encode("utf-8"), parser)

    # Interpreta anche il testo dello XSD e lo trasforma in un validatore.
    xsd = etree.XMLSchema(etree.fromstring(MISSION_SCHEMA_XML.encode("utf-8")))

    xsd.assertValid(root)  # Interrompe l'esecuzione se la struttura non rispetta lo XSD.

    waypoints = []

    # findall() cerca tutti i Placemark figli della radice, con namespace KML.
    for placemark in root.findall(kml("Placemark")):
        figli = list(placemark)  # Point, executeHeight, waypointSpeed e le eventuali azioni.

        # Controlla i primi tre figli: lo slice [:3] esclude le azioni successive.
        if [x.tag for x in figli[:3]] != [
            kml("Point"),
            wpml("executeHeight"),
            wpml("waypointSpeed")
        ]:
            raise ValueError("Ordine dei campi del Placemark non valido")

        # any() rileva se almeno uno degli elementi rimasti non è un’azione.
        if any(x.tag != wpml("action") for x in figli[3:]):
            raise ValueError("Elemento non ammesso nel Placemark")

        # Le coordinate XML sono nell'ordine lon,lat.
        coord = figli[0].find(kml("coordinates")).text
        parti = coord.split(",")  # Divide "longitudine,latitudine" in due stringhe.
        if len(parti) != 2:
            while (len(parti)> 2):
             parti.pop()

        if len(parti) != 2:
            raise ValueError("Coordinate attese nel formato lon,lat")

        # Converte entrambe le coordinate in numeri, scartando inf e nan.
        lon, lat = [numero_finito(x.strip()) for x in parti]

        quota = numero_finito((figli[1].text or "").strip())

        speed = numero_finito((figli[2].text or "").strip())

        if not (MIN_LAT <= lat <= MAX_LAT and MIN_LON <= lon <= MAX_LON):
            raise ValueError("Coordinate fuori intervallo")

        if quota < MIN_ALTITUDE or speed < MIN_SPEED:
            raise ValueError("Quota e velocita' devono essere >= 0.1")

        # Legge e valida ogni azione del waypoint usando la funzione precedente.
        azioni = [leggi_azione(a) for a in figli[3:]]

        # Aggiunge il waypoint alla lista, senza conservare il contenitore XML Placemarks.
        waypoints.append({"lat": lat, "lon": lon, "quote": quota, "speed": speed, "actions": azioni})

    return waypoints


 # Pipeline XML: assemblaggio WPML

 # Stima la distanza orizzontale totale e il tempo di percorrenza, sommando gli hover.
 # È una stima semplificata: non include tutte le fasi operative del drone.
 def calcola_distanza_e_durata(waypoints):
    distanza_totale = 0.0
    durata_totale = 0.0

    # Ogni coppia di waypoint consecutivi definisce un tratto.
    for i in range(len(waypoints) - 1):
        a = waypoints[i]
        b = waypoints[i + 1]

        # geodesic() misura la distanza sulla superficie terrestre, in metri.
        distanza_orizzontale = geodesic((a["lat"], a["lon"]), (b["lat"], b["lon"])).meters

        differenza_quota = b["quote"] - a["quote"]

        # hypot() calcola la diagonale 3D del tratto considerando la differenza di quota.
        distanza_3d = math.hypot(distanza_orizzontale, differenza_quota)

        distanza_totale += distanza_orizzontale
        durata_totale += distanza_3d / a["speed"]  # Usa la velocità impostata nel waypoint di partenza.

    # Aggiunge i tempi di attesa richiesti.
    for wp in waypoints:
        for action in wp["actions"]:
            if action["action_type"] == "hover":
                durata_totale += action["parameters"]["hoverTime"]

    return (round(distanza_totale, 2), round(durata_totale, 2))


 # Costruisce manualmente il WPML definitivo dai waypoint già letti e validati.
 # Aggiunge gli elementi fissi che Llama non genera, salva i due XML e crea il KMZ.
 def crea_kmz_xml(waypoints):
    OUT.mkdir(exist_ok=True)
    cartella = OUT / "wpmz"  # La struttura interna del KMZ deve avere la cartella wpmz/.
    cartella.mkdir(parents=True, exist_ok=True)

    # Element() crea la radice <kml>; SubElement() aggiunge i figli al documento.
    # nsmap serve a dichiarare i namespace KML e WPML nella serializzazione.
    kml_root = etree.Element(kml("kml"), nsmap=NSMAP) #rooot albero XML doge aggiungeremo ogni tah per diventare waylines.wpml.
    documento = etree.SubElement(kml_root, kml("Document"))

    # Configurazione generale: valori fissati da Python e non generati da Llama.
    config = etree.SubElement(documento, wpml("missionConfig"))
    aggiungi_wpml(config, "globalRTHHeight", RTH_HEIGHT)
    aggiungi_wpml(config, "flyToWaylineMode", "safely")
    aggiungi_wpml(config, "finishAction", "goHome")  # Comportamento previsto a fine missione.
    aggiungi_wpml(config, "exitOnRCLost", "executeLostAction")
    aggiungi_wpml(config, "executeRCLostAction", "hover")  # Azione configurata in caso di link perso.
    aggiungi_wpml(config, "takeOffSecurityHeight", TAKEOFF_SECURITY_HEIGHT)

    # Usa la velocità del primo waypoint per il campo globale di transizione.
    aggiungi_wpml(config, "globalTransitionalSpeed", waypoints[0]["speed"])

    # Identificativi del drone e del payload: per ora sono costanti di prova.
    drone_info = etree.SubElement(config, wpml("droneInfo"))
    aggiungi_wpml(drone_info, "droneEnumValue", DRONE_ENUM)
    payload_info = etree.SubElement(config, wpml("payloadInfo"))
    aggiungi_wpml(payload_info, "payloadEnumValue", PAYLOAD_ENUM)
    aggiungi_wpml(payload_info, "payloadPositionIndex", PAYLOAD_INDEX)

    # Folder contiene i dati generali della wayline e tutti i Placemark.
    folder = etree.SubElement(documento, kml("Folder"))
    distanza, durata = calcola_distanza_e_durata(waypoints)  # Valori stimati dai tratti e dagli hover.
    aggiungi_wpml(folder, "templateId", 0)
    aggiungi_wpml(folder, "executeHeightMode", "relativeToStartPoint")
    aggiungi_wpml(folder, "waylineId", 0)
    aggiungi_wpml(folder, "distance", distanza)
    aggiungi_wpml(folder, "duration", durata)
    aggiungi_wpml(folder, "autoFlightSpeed", waypoints[0]["speed"])

    # enumerate() fornisce sia il waypoint sia il suo indice, che scriviamo nel WPML.
    # Le coordinate restano nel formato KML: longitudine,latitudine.
    for i, wp in enumerate(waypoints):
        placemark = etree.SubElement(folder, kml("Placemark"))
        point = etree.SubElement(placemark, kml("Point"))
        etree.SubElement(point, kml("coordinates")).text = f'{wp["lon"]},{wp["lat"]}'
        aggiungi_wpml(placemark, "index", i)
        aggiungi_wpml(placemark, "executeHeight", wp["quote"])
        aggiungi_wpml(placemark, "waypointSpeed", wp["speed"])

        # Parametri fissi per orientamento e svolta del drone al waypoint.
        heading = etree.SubElement(placemark, wpml("waypointHeadingParam"))
        aggiungi_wpml(heading, "waypointHeadingMode", "followWayline")
        turn = etree.SubElement(placemark, wpml("waypointTurnParam"))
        aggiungi_wpml(turn, "waypointTurnMode", "toPointAndStopWithDiscontinuityCurvature")
        aggiungi_wpml(turn, "waypointTurnDampingDist", 0)
        aggiungi_wpml(placemark, "useStraightLine", 1)

        # Ogni waypoint con azioni riceve un gruppo attivato al raggiungimento del punto.
        if wp["actions"]:
            gruppo = etree.SubElement(placemark, wpml("actionGroup"))
            aggiungi_wpml(gruppo, "actionGroupId", i)
            aggiungi_wpml(gruppo, "actionGroupStartIndex", i)
            aggiungi_wpml(gruppo, "actionGroupEndIndex", i)
            aggiungi_wpml(gruppo, "actionGroupMode", "sequence")
            trigger = etree.SubElement(gruppo, wpml("actionTrigger"))
            aggiungi_wpml(trigger, "actionTriggerType", "reachPoint")

            # enumerate() assegna a ogni azione un ID locale al gruppo, a partire da zero.
            for j, action in enumerate(wp["actions"]):
                elemento = etree.SubElement(gruppo, wpml("action"))
                aggiungi_wpml(elemento, "actionId", j)
                aggiungi_wpml(elemento, "actionActuatorFunc", action["action_type"])

                # Scrive i parametri già validati come tag WPML, senza inventare altri valori.
                params_xml = etree.SubElement(elemento, wpml("actionActuatorFuncParam"))

                for parametro, valore in action["parameters"].items():
                    aggiungi_wpml(params_xml, parametro, valore)

    return kml_root


 # Prima abbiamo definito le funzioni, ora le usiamo effettivamente
 prompt_completo = (
    get_prompt_xml(KML_NS, WPML_NS)
    + "\nNOW FOLLOWS THE MISSION INFORMATION TO BE GENERATED:\n"
    + prompt
 )

 xml_generato = interroga_llama(prompt_completo)
 
 waypoints = leggi_placemarks(xml_generato)  # Converte l'XML in dati Python validati.

 waylines = crea_kmz_xml(waypoints)  # Completa il WPML e comprime i file in KMZ.

 mission_xml= wpml_to_mission(waylines) #Crea la missione vera e propria

 return mission_xml







#========================================================================================================================================
#PIPELINE WPML
#========================================================================================================================================

valori_attesi = { #servono quando ci sono i for nella validazione strutturale, nella funzione valida_wpml 
    # MissionConfig
    "globalRTHHeight": RTH_HEIGHT,
    "flyToWaylineMode": "safely",
    "finishAction": "goHome",
    "exitOnRCLost": "executeLostAction",
    "executeRCLostAction": "hover",
    "takeOffSecurityHeight": TAKEOFF_SECURITY_HEIGHT,

    # Drone and payload
    "droneEnumValue": DRONE_ENUM,
    "payloadEnumValue": PAYLOAD_ENUM,

    # Folder
    "templateId": 0,
    "executeHeightMode": "relativeToStartPoint",
    "waylineId": 0
}


def wpmlpipeline(prompt):

 # Queste istruzioni spiegano al modello quali tag usare e gli mostrano un esempio.
 # Le due variabili nella f-string inseriscono gli URI dei namespace.


 def valida_wpml(wpml_generato):
    isok = True
    problem = ""

    #Memorizzano le due velocità globali e quella del primo waypoint per il controllo finale di coerenza.
    global_speed = None
    auto_speed = None
    first_speed = None

    #Converte la stringa generata dall'LLM in un albero XML.
    #In caso di sintassi XML non valida viene sollevata una XMLSyntaxError.
    root = etree.fromstring(wpml_generato.encode("utf-8"), etree.XMLParser(resolve_entities=False, no_network=True))

    #Radice
    if root.tag != f"{{{KML_NS}}}kml":
        problem += "Invalid kml root; "
        isok = False

    #Document
    document = root.find(f"{{{KML_NS}}}Document")

    if document is None:
        problem += "Document missing; "
        isok = False

    else:
        #missionConfig contiene i parametri generali della missione.
        mission_config = document.find(f"{{{WPML_NS}}}missionConfig")

        if mission_config is None:
            problem += "missionConfig missing; "
            isok = False

        else:
            for campo in (
                "globalRTHHeight",
                "flyToWaylineMode",
                "finishAction",
                "exitOnRCLost",
                "executeRCLostAction",
                "takeOffSecurityHeight",
                "globalTransitionalSpeed"
            ):
                try:
                    #campo è il nome del tag da cercare, element è il corrispondente elemento XML.
                    element = mission_config.find(f"{{{WPML_NS}}}{campo}")

                    if element is None:
                        problem += f"missionConfig: {campo} missing; "
                        isok = False

                    #Se il campo ha un valore fisso, lo confronta con quello definito nel dizionario.
                    elif campo in valori_attesi:
                        expected_value = valori_attesi[campo]
                        ai_value = (element.text or "").strip()

                        #Converte il valore generato in un numero soltanto se il valore atteso è numerico.
                        if isinstance(expected_value, (float, int)):
                            ai_value = float(ai_value)

                        if expected_value != ai_value:
                            problem += f"Invalid value for {campo}, generated value: {element.text}, expected value: {expected_value}; "
                            isok = False

                    #La velocità di trasferimento non è fissa, quindi ne controlla l'intervallo.
                    elif campo == "globalTransitionalSpeed":
                        ai_value = float((element.text or "").strip())
                        if not math.isfinite(ai_value) or not (MIN_SPEED <= ai_value <= MAX_SPEED):
                            isok = False
                            problem += f"Invalid value for {campo}, generated value: {element.text}, expected range: [{MIN_SPEED}, {MAX_SPEED}]; "
                        else:
                            #Salva la velocità valida per confrontarla successivamente con quella di WP0.
                            global_speed = ai_value

                #Gestisce eventuali conversioni numeriche non riuscite senza interrompere il ciclo.
                except ValueError:
                    isok = False
                    problem += f"Invalid value for {campo}, incorrect data type; "

            #droneInfo contiene le informazioni relative al modello del drone.
            drone_info = mission_config.find(f"{{{WPML_NS}}}droneInfo")

            if drone_info is None:
                problem += "droneInfo missing; "
                isok = False
            else:
                element = drone_info.find(f"{{{WPML_NS}}}droneEnumValue")
                if element is None:
                    problem += "droneEnumValue missing; "
                    isok = False
                else:
                    ai_value = (element.text or "").strip()
                    try:
                        #L'identificativo del drone deve essere un intero uguale a quello in config.py.
                        if int(ai_value) != DRONE_ENUM:
                            isok = False
                            problem += f"Invalid value for droneEnumValue, generated value: {element.text}, expected value: {DRONE_ENUM}; "
                    except ValueError:
                        isok = False
                        problem += "Invalid value for droneEnumValue, expected an integer; "

            #payloadInfo contiene il modello del payload e la sua posizione sul drone.
            payload_info = mission_config.find(f"{{{WPML_NS}}}payloadInfo")

            if payload_info is None:
                problem += "payloadInfo missing; "
                isok = False
            else:
                for campo in ("payloadEnumValue", "payloadPositionIndex"):
                    try:
                        element = payload_info.find(f"{{{WPML_NS}}}{campo}")

                        if element is None:
                            problem += f"payloadInfo: {campo} missing; "
                            isok = False
                        else:
                            #Entrambi i campi devono contenere valori interi.
                            ai_value = int((element.text or "").strip())

                            #Il modello del payload è fisso nel nostro progetto.
                            if campo == "payloadEnumValue":
                                if ai_value != PAYLOAD_ENUM:
                                    isok = False
                                    problem += f"Invalid value for {campo}, generated value: {element.text}, expected value: {PAYLOAD_ENUM}; "
                            else:
                                #La posizione del payload può invece assumere uno dei valori ammessi.
                                if ai_value not in PAYLOAD_INDICES:
                                    isok = False
                                    problem += f"Invalid value for {campo}, generated value: {element.text}, allowed values: {PAYLOAD_INDICES}; "
                    except ValueError:
                        isok = False
                        problem += f"Invalid value for {campo}, expected an integer; "

        #Folder contiene i parametri della traiettoria e tutti i waypoint.
        folder = document.find(f"{{{KML_NS}}}Folder")

        if folder is None:
            problem += "Folder missing; "
            isok = False

        else:
            for campo in (
                "templateId",
                "executeHeightMode",
                "waylineId",
                "distance",
                "duration",
                "autoFlightSpeed"
            ):
                try:
                    element = folder.find(f"{{{WPML_NS}}}{campo}")

                    if element is None:
                        problem += f"Folder: {campo} missing; "
                        isok = False

                    #Controlla i parametri fissi della traiettoria attraverso valori_attesi.
                    elif campo in valori_attesi:
                        expected_value = valori_attesi[campo]
                        ai_value = (element.text or "").strip()

                        #Gli identificativi devono essere interi, mentre gli altri valori numerici possono essere float.
                        if campo in ("templateId", "waylineId"):
                            ai_value = int(ai_value)
                        elif isinstance(expected_value, (float, int)):
                            ai_value = float(ai_value)

                        if expected_value != ai_value:
                            problem += f"Invalid value for {campo}, generated value: {element.text}, expected value: {expected_value}; "
                            isok = False

                    #Distanza e durata possono essere zero, ma non negative o infinite.
                    #Non viene verificata l'effettiva correttezza del calcolo effettuato dall'LLM.
                    elif campo in ("distance", "duration"):
                        ai_value = float((element.text or "").strip())
                        if not math.isfinite(ai_value) or ai_value < 0:
                            isok = False
                            problem += f"Invalid value for {campo}, generated value: {element.text}, expected a finite non-negative number; "

                    #Controlla la velocità globale di riferimento della traiettoria.
                    elif campo == "autoFlightSpeed":
                        ai_value = float((element.text or "").strip())
                        if not math.isfinite(ai_value) or not (MIN_SPEED <= ai_value <= MAX_SPEED):
                            isok = False
                            problem += f"Invalid value for {campo}, generated value: {element.text}, expected range: [{MIN_SPEED}, {MAX_SPEED}]; "
                        else:
                            #Salva la velocità per il controllo finale con WP0.
                            auto_speed = ai_value

                except ValueError:
                    isok = False
                    problem += f"Invalid value for {campo}, incorrect data type; "

            #Waypoint
            #Ogni Placemark rappresenta un waypoint della missione.
            placemarks = folder.findall(f"{{{KML_NS}}}Placemark")

            if len(placemarks) == 0:
                problem += "No waypoints found; "
                isok = False

            #i rappresenta la posizione del waypoint nella lista, wp il corrispondente elemento XML.
            for i, wp in enumerate(placemarks):

                #Point e coordinates
                point = wp.find(f"{{{KML_NS}}}Point")

                if point is None:
                    problem += f"WP{i}: Point missing; "
                    isok = False
                else:
                    element = point.find(f"{{{KML_NS}}}coordinates")
                    if element is None:
                        problem += f"WP{i}: coordinates missing; "
                        isok = False
                    else:
                        #Divide la stringa delle coordinate in due valori separati dalla virgola.
                        #Nel formato utilizzato dal progetto l'ordine è longitudine, latitudine.
                        parti = (element.text or "").strip().split(",")
                        if len(parti) != 2:
                            problem += f"WP{i}: invalid coordinates, expected lon,lat; "
                            isok = False
                        else:
                            try:
                                #Converte entrambe le coordinate da stringa a float.
                                lon, lat = [float(x.strip()) for x in parti]

                                #Controlla che le coordinate siano finite e rispettino gli intervalli geografici.
                                if not math.isfinite(lat) or not (MIN_LAT <= lat <= MAX_LAT):
                                    problem += f"WP{i}: invalid latitude {lat}, expected range: [{MIN_LAT}, {MAX_LAT}]; "
                                    isok = False
                                if not math.isfinite(lon) or not (MIN_LON <= lon <= MAX_LON):
                                    problem += f"WP{i}: invalid longitude {lon}, expected range: [{MIN_LON}, {MAX_LON}]; "
                                    isok = False
                            except ValueError:
                                problem += f"WP{i}: coordinates must be numeric; "
                                isok = False

                #Campi principali del waypoint
                for campo in ("index", "executeHeight", "waypointSpeed", "useStraightLine"):
                    element = wp.find(f"{{{WPML_NS}}}{campo}")

                    if element is None:
                        problem += f"WP{i}: {campo} missing; "
                        isok = False
                    else:
                        try:
                            #testo è il contenuto del tag prima della conversione nel tipo appropriato.
                            testo = (element.text or "").strip()

                            #Gli indici devono essere interi, consecutivi e partire da zero.
                            #L'indice generato deve quindi coincidere con i, ottenuto tramite enumerate.
                            if campo == "index":
                                ai_value = int(testo)
                                if ai_value != i:
                                    problem += f"WP{i}: invalid index {ai_value}, expected value: {i}; "
                                    isok = False

                            #Controlla che la quota del waypoint rispetti i limiti definiti in config.py.
                            elif campo == "executeHeight":
                                ai_value = float(testo)
                                if not math.isfinite(ai_value) or not (MIN_ALTITUDE <= ai_value <= MAX_ALTITUDE):
                                    problem += f"WP{i}: invalid executeHeight {ai_value}, expected range: [{MIN_ALTITUDE}, {MAX_ALTITUDE}]; "
                                    isok = False

                            #Controlla la velocità associata al waypoint.
                            elif campo == "waypointSpeed":
                                ai_value = float(testo)
                                if not math.isfinite(ai_value) or not (MIN_SPEED <= ai_value <= MAX_SPEED):
                                    problem += f"WP{i}: invalid waypointSpeed {ai_value}, expected range: [{MIN_SPEED}, {MAX_SPEED}]; "
                                    isok = False
                                elif i == 0:
                                    #Memorizza soltanto la velocità del primo waypoint per il controllo finale.
                                    first_speed = ai_value

                            #Nel nostro progetto utilizziamo traiettorie con segmenti rettilinei.
                            elif campo == "useStraightLine":
                                if int(testo) != 1:
                                    problem += f"WP{i}: invalid useStraightLine {testo}, expected value: 1; "
                                    isok = False

                        except ValueError:
                            problem += f"WP{i}: invalid value for {campo}, incorrect data type; "
                            isok = False

                #Heading
                #waypointHeadingParam definisce il comportamento dell'orientamento del drone.
                heading = wp.find(f"{{{WPML_NS}}}waypointHeadingParam")

                if heading is None:
                    problem += f"WP{i}: waypointHeadingParam missing; "
                    isok = False
                else:
                    element = heading.find(f"{{{WPML_NS}}}waypointHeadingMode")
                    if element is None:
                        problem += f"WP{i}: waypointHeadingMode missing; "
                        isok = False

                    #La modalità predefinita prevede che il drone segua la direzione della traiettoria.
                    elif (element.text or "").strip() != "followWayline":
                        problem += f"WP{i}: invalid waypointHeadingMode {element.text}, expected value: followWayline; "
                        isok = False

                #Turn
                #waypointTurnParam definisce il comportamento del drone in corrispondenza del waypoint.
                turn = wp.find(f"{{{WPML_NS}}}waypointTurnParam")

                if turn is None:
                    problem += f"WP{i}: waypointTurnParam missing; "
                    isok = False
                else:
                    for campo in ("waypointTurnMode", "waypointTurnDampingDist"):
                        element = turn.find(f"{{{WPML_NS}}}{campo}")
                        if element is None:
                            problem += f"WP{i}: {campo} missing; "
                            isok = False
                        else:
                            try:
                                ai_value = (element.text or "").strip()

                                #Verifica la modalità di arresto del drone sul waypoint prevista dal progetto.
                                if campo == "waypointTurnMode":
                                    if ai_value != "toPointAndStopWithDiscontinuityCurvature":
                                        problem += f"WP{i}: invalid {campo} {ai_value}, expected value: toPointAndStopWithDiscontinuityCurvature; "
                                        isok = False

                                #La distanza di raccordo della curva deve essere zero.
                                elif float(ai_value) != 0:
                                    problem += f"WP{i}: invalid {campo} {ai_value}, expected value: 0; "
                                    isok = False
                            except ValueError:
                                problem += f"WP{i}: invalid value for {campo}, incorrect data type; "
                                isok = False

                #actionGroup è facoltativo perché un waypoint può non contenere azioni.
                #gruppi è la lista degli elementi actionGroup presenti nel waypoint corrente.
                gruppi = wp.findall(f"{{{WPML_NS}}}actionGroup")

                if len(gruppi) > 1:
                    problem += f"WP{i}: multiple actionGroups found; "
                    isok = False

                #Controlla tutti i gruppi, anche se più di uno, per raccogliere eventuali ulteriori errori.
                for gruppo in gruppi:

                    #Nel nostro progetto ogni gruppo appartiene esclusivamente al waypoint corrente.
                    for campo in ("actionGroupId", "actionGroupStartIndex", "actionGroupEndIndex", "actionGroupMode"):
                        element = gruppo.find(f"{{{WPML_NS}}}{campo}")
                        if element is None:
                            problem += f"WP{i}: {campo} missing; "
                            isok = False
                        else:
                            try:
                                #actionGroupId identifica il gruppo.
                                #actionGroupStartIndex e actionGroupEndIndex indicano i waypoint di inizio e fine.
                                #Tutti e tre devono coincidere con i, l'indice del waypoint corrente.
                                #actionGroupMode deve invece essere sequence per eseguire le azioni in ordine.
                                expected_value = "sequence" if campo == "actionGroupMode" else i
                                ai_value = (element.text or "").strip()

                                #Tutti i campi tranne actionGroupMode devono essere interi.
                                if campo != "actionGroupMode":
                                    ai_value = int(ai_value)

                                if ai_value != expected_value:
                                    problem += f"WP{i}: invalid {campo} {ai_value}, expected value: {expected_value}; "
                                    isok = False
                            except ValueError:
                                problem += f"WP{i}: invalid value for {campo}, incorrect data type; "
                                isok = False

                    #actionTrigger definisce quando devono essere eseguite le azioni del gruppo.
                    trigger = gruppo.find(f"{{{WPML_NS}}}actionTrigger")

                    if trigger is None:
                        problem += f"WP{i}: actionTrigger missing; "
                        isok = False
                    else:
                        element = trigger.find(f"{{{WPML_NS}}}actionTriggerType")
                        if element is None:
                            problem += f"WP{i}: actionTriggerType missing; "
                            isok = False

                        #Le azioni devono essere eseguite quando il drone raggiunge il waypoint.
                        elif (element.text or "").strip() != "reachPoint":
                            problem += f"WP{i}: invalid actionTriggerType {element.text}, expected value: reachPoint; "
                            isok = False

                    #azioni è la lista degli elementi action contenuti nel gruppo corrente.
                    azioni = gruppo.findall(f"{{{WPML_NS}}}action")

                    #Un actionGroup, se presente, deve contenere almeno un'azione.
                    if len(azioni) == 0:
                        problem += f"WP{i}: actionGroup contains no actions; "
                        isok = False

                    #j è l'indice dell'azione all'interno del gruppo, azione è il corrispondente elemento XML.
                    for j, azione in enumerate(azioni):

                        #Controlla la presenza dell'identificativo, del tipo e del contenitore dei parametri dell'azione.
                        for campo in ("actionId", "actionActuatorFunc", "actionActuatorFuncParam"):
                            element = azione.find(f"{{{WPML_NS}}}{campo}")
                            if element is None:
                                problem += f"WP{i}, action {j}: {campo} missing; "
                                isok = False
                            elif campo == "actionId":
                                try:
                                    #L'identificativo dell'azione deve coincidere con la sua posizione nel gruppo.
                                    if int((element.text or "").strip()) != j:
                                        problem += f"WP{i}, action {j}: invalid actionId {element.text}, expected value: {j}; "
                                        isok = False
                                except ValueError:
                                    problem += f"WP{i}, action {j}: actionId must be an integer; "
                                    isok = False

                        #tipo_element è l'elemento XML che contiene il nome dell'azione, ad esempio focus.
                        #param_element è l'elemento XML che contiene tutti i parametri dell'azione.
                        tipo_element = azione.find(f"{{{WPML_NS}}}actionActuatorFunc")
                        param_element = azione.find(f"{{{WPML_NS}}}actionActuatorFuncParam")

                        #Se manca il tipo, passa all'azione successiva: l'errore è già stato registrato.
                        if tipo_element is None:
                            continue

                        #Estrae il nome dell'azione come stringa, oppure una stringa vuota se il tag è vuoto.
                        tipo = tipo_element.text or ""

                        #ACTION_SCHEMAS contiene le azioni supportate e gli schemi dei rispettivi parametri.
                        #Se il tipo non è supportato, non esiste uno schema da utilizzare per validarne i parametri.
                        if tipo not in ACTION_SCHEMAS:
                            problem += f"WP{i}, action {j}: unsupported action type {tipo}; "
                            isok = False
                            continue

                        #Se manca il contenitore dei parametri, passa all'azione successiva.
                        #Anche in questo caso l'errore è già stato registrato nel controllo precedente.
                        if param_element is None:
                            continue

                        #Riutilizza gli schemi delle azioni già definiti per le altre pipeline.
                        #specifiche è il dizionario contenente i parametri previsti per l'azione corrente e i relativi vincoli.
                        #Ad esempio, per focus contiene payloadPositionIndex, focusX e focusY.
                        specifiche = ACTION_SCHEMAS[tipo]

                        #Insieme inizialmente vuoto in cui vengono memorizzati i nomi dei parametri incontrati.
                        #Serve per individuare eventuali duplicati e verificare la presenza dei parametri obbligatori.
                        parametri_presenti = set()

                        #Itera su tutti i figli di actionActuatorFuncParam.
                        #p è il singolo elemento XML che rappresenta un parametro dell'azione.
                        for p in param_element:

                            #Verifica che p sia un normale elemento XML e non, ad esempio, un commento.
                            #Negli elementi XML ordinari p.tag è una stringa contenente namespace e nome del tag.
                            if not isinstance(p.tag, str):
                                problem += f"WP{i}, action {j}: invalid element inside actionActuatorFuncParam; "
                                isok = False
                                continue

                            #Estrae soltanto il nome del parametro, senza il namespace.
                            #Ad esempio, da {namespace}focusX ottiene focusX.
                            nome = etree.QName(p).localname

                            #Controlla che il parametro appartenga al namespace WPML e sia previsto per l'azione corrente.
                            #Ad esempio, hoverTime non è un parametro previsto per l'azione focus.
                            if p.tag != f"{{{WPML_NS}}}{nome}" or nome not in specifiche:
                                problem += f"WP{i}, action {j}: unsupported parameter {nome} for {tipo}; "
                                isok = False
                                continue

                            #Se il nome è già nell'insieme, significa che il parametro è duplicato.
                            #len(p) restituisce il numero di elementi figli: un parametro deve contenere solo il proprio valore.
                            if nome in parametri_presenti or len(p) > 0:
                                problem += f"WP{i}, action {j}: duplicate or nested parameter {nome}; "
                                isok = False
                                continue

                            #Registra il nome del parametro incontrato, indipendentemente dalla validità del suo valore.
                            parametri_presenti.add(nome)

                            #testo contiene il valore del parametro così come è stato estratto dall'XML, quindi come stringa.
                            testo = p.text or ""

                            #Recupera dallo schema il tipo di dato che deve avere il parametro.
                            #Ad esempio, specifiche["focusX"]["type"] restituisce "number".
                            #specifiche[nome] contiene invece l'intero schema del singolo parametro.
                            tipo_previsto = specifiche[nome]["type"]

                            try:
                                #Converte il testo XML nel tipo Python richiesto dallo schema JSON.
                                #valore è il dato convertito che verrà passato alla funzione validate.

                                #integer corrisponde a un valore intero, ad esempio payloadPositionIndex.
                                if tipo_previsto == "integer":
                                    valore = int(testo)

                                #number corrisponde a un valore numerico, ad esempio focusX o hoverTime.
                                elif tipo_previsto == "number":
                                    valore = float(testo)

                                    #float accetta anche NaN e Infinity, quindi ne controlla esplicitamente la finitezza.
                                    if not math.isfinite(valore):
                                        raise ValueError("Non-finite number")

                                #Per i parametri di tipo stringa non è necessaria alcuna conversione.
                                #Ad esempio fileSuffix o gimbalRotateMode.
                                else:
                                    valore = testo

                                #instance è il singolo valore del parametro da validare.
                                #schema è il dizionario contenente le regole del parametro corrente.
                                #Ad esempio, per focusX verifica che il numero sia compreso tra MIN_FOCUS e MAX_FOCUS.
                                #Se il valore rispetta lo schema, validate termina normalmente, altrimenti solleva ValidationError.
                                validate(instance=valore, schema=specifiche[nome])

                            #ValueError viene generata se la conversione numerica fallisce o se il numero non è finito.
                            except ValueError:
                                problem += f"WP{i}, action {j}: invalid numeric value for {nome}, generated value: {p.text}; "
                                isok = False

                            #ValidationError viene generata se il valore convertito non rispetta i vincoli dello schema.
                            #errore.message contiene la descrizione del problema fornita da jsonschema.
                            except ValidationError as errore:
                                problem += f"WP{i}, action {j}: invalid {nome}, {errore.message}; "
                                isok = False

                        #Il ciclo precedente controlla soltanto i parametri effettivamente presenti nell'XML. Iterando su specifiche si ottengono invece tutti i nomi dei parametri previsti dallo schema.
                        #Confrontandoli con parametri_presenti è possibile individuare quelli mancanti. Nel progeto tutti i parametri definiti nello schema dell'azione sono obbligatori.
                        for nome in specifiche:
                            if nome not in parametri_presenti:
                                problem += f"WP{i}, action {j}: required parameter {nome} missing; "
                                isok = False

            #Controllo finale di coerenza delle velocità.global_speed contiene globalTransitionalSpeed, cioè la velocità di trasferimento, auto_speed contiene autoFlightSpeed, cioè la velocità globale di riferimento della traiettoria.
            #first_speed contiene waypointSpeed del primo waypoint. Le tre velocità devono coincidere secondo la convenzione adottata nel nostro progetto.

            #Le variabili vengono valorizzate soltanto se i rispettivi campi risultano numericamente validi.
            #Se una velocità è ancora None, il relativo errore è già stato registrato durante i controlli precedenti.
            if first_speed is not None:
                if global_speed is not None and global_speed != first_speed:
                    problem += f"Invalid globalTransitionalSpeed {global_speed}, expected WP0 speed: {first_speed}; "
                    isok = False
                if auto_speed is not None and auto_speed != first_speed:
                    problem += f"Invalid autoFlightSpeed {auto_speed}, expected WP0 speed: {first_speed}; "
                    isok = False

    #Risultato finale
    #In caso positivo restituisce la radice XML, che verrà utilizzata da wpml_to_mission.
    if isok:
        return root
    else:
        #Solleva un'unica eccezione contenente tutti gli errori accumulati durante la validazione.
        raise etree.DocumentInvalid(problem)
 #Fine funzione

 
    
 prompt_completo = (
    get_prompt_wpml(KML_NS, WPML_NS)
    + "\nNOW FOLLOWS THE MISSION INFORMATION TO BE GENERATED:\n"
    + prompt
 )     

 wpml_generato = interroga_llama(prompt_completo)
 wpml_generato = wpml_generato.strip()

 if( wpml_generato.startswith("```")):
     wpml_generato= wpml_generato.split("\n",1)[1]

 if( wpml_generato.endswith("```")):
     wpml_generato = wpml_generato.rsplit("```",1)[0]

 wpml_generato = wpml_generato.strip()

 wpml_testato = valida_wpml(wpml_generato) #returna la di waylines root
 mission_wpml= wpml_to_mission(wpml_testato)

 return mission_wpml
 




def avviopipelines(prompt, pipeline):
 
    if(pipeline=="json"):
       return jsonpipeline(prompt)
    elif(pipeline=="XML"):
       return xmlpipeline(prompt)
    elif(pipeline=="WPML"):
       return wpmlpipeline(prompt)
    else:
      raise ValueError("Pipeline non disponibile")
