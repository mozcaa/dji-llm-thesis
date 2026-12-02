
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


def wpmlpipeline(prompt):

# Queste istruzioni spiegano al modello quali tag usare e gli mostrano un esempio.
# Le due variabili nella f-string inseriscono gli URI dei namespace.

 def valida_wpml(wpml_generato):
    isok = True
    problem=""

    try:
        root = etree.fromstring(
            wpml_generato.encode("utf-8"),
            etree.XMLParser(resolve_entities=False, no_network=True)
        )

    except etree.XMLSyntaxError as errore:
      
      raise errore


    # Radice
    if root.tag != f"{{{KML_NS}}}kml":
        problem += "Radice kml non valida; "
        isok = False

    # Document
    document = root.find(f"{{{KML_NS}}}Document")

    if document is None:
        problem = problem + (" Document mancante ")
        isok = False

    else:
        # missionConfig
        mission_config = document.find(f"{{{WPML_NS}}}missionConfig")

        if mission_config is None:
            problem = problem +("missionConfig mancante")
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
                if mission_config.find(f"{{{WPML_NS}}}{campo}") is None:
                    problem = problem +(f"missionConfig: {campo} mancante")
                    isok = False

            # droneInfo
            drone_info = mission_config.find(f"{{{WPML_NS}}}droneInfo")

            if drone_info is None:
                problem = problem +("droneInfo mancante")
                isok = False
            elif drone_info.find(f"{{{WPML_NS}}}droneEnumValue") is None:
                problem = problem +("droneEnumValue mancante")
                isok = False

            # payloadInfo
            payload_info = mission_config.find(f"{{{WPML_NS}}}payloadInfo")

            if payload_info is None:
                problem = problem +("payloadInfo mancante")
                isok = False
            else:
                for campo in ("payloadEnumValue", "payloadPositionIndex"):
                    if payload_info.find(f"{{{WPML_NS}}}{campo}") is None:
                        problem = problem +(f"payloadInfo: {campo} mancante")
                        isok = False

        # Folder
        folder = document.find(f"{{{KML_NS}}}Folder")

        if folder is None:
            problem = problem +("Folder mancante")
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
                if folder.find(f"{{{WPML_NS}}}{campo}") is None:
                    problem = problem +(f"Folder: {campo} mancante")
                    isok = False

            # Waypoint
            placemarks = folder.findall(f"{{{KML_NS}}}Placemark")

            if len(placemarks) == 0:
                problem = problem +("Nessun waypoint presente")
                isok = False

            for i, wp in enumerate(placemarks):

                # Point e coordinates
                point = wp.find(f"{{{KML_NS}}}Point")

                if point is None:
                    problem = problem +(f"WP{i}: Point mancante")
                    isok = False
                elif point.find(f"{{{KML_NS}}}coordinates") is None:
                    problem = problem +(f"WP{i}: coordinates mancante")
                    isok = False

                # Campi principali del waypoint
                for campo in (
                    "index",
                    "executeHeight",
                    "waypointSpeed",
                    "useStraightLine"
                ):
                    if wp.find(f"{{{WPML_NS}}}{campo}") is None:
                        problem = problem +(f"WP{i}: {campo} mancante")
                        isok = False

                # Heading
                heading = wp.find(f"{{{WPML_NS}}}waypointHeadingParam")

                if heading is None:
                    problem = problem +(f"WP{i}: waypointHeadingParam mancante")
                    isok = False
                elif heading.find(f"{{{WPML_NS}}}waypointHeadingMode") is None:
                    problem = problem +(f"WP{i}: waypointHeadingMode mancante")
                    isok = False

                # Turn
                turn = wp.find(f"{{{WPML_NS}}}waypointTurnParam")

                if turn is None:
                    problem = problem +(f"WP{i}: waypointTurnParam mancante")
                    isok = False
                else:
                    for campo in ("waypointTurnMode", "waypointTurnDampingDist"):
                        if turn.find(f"{{{WPML_NS}}}{campo}") is None:
                            problem = problem +(f"WP{i}: {campo} mancante")
                            isok = False

                # actionGroup è facoltativo
                gruppi = wp.findall(f"{{{WPML_NS}}}actionGroup")

                if len(gruppi) > 1:
                    problem = problem +(f"WP{i}: più actionGroup presenti")
                    isok = False

                for gruppo in gruppi:

                    for campo in (
                        "actionGroupId",
                        "actionGroupStartIndex",
                        "actionGroupEndIndex",
                        "actionGroupMode"
                    ):
                        if gruppo.find(f"{{{WPML_NS}}}{campo}") is None:
                            problem = problem +(f"WP{i}: {campo} mancante")
                            isok = False

                    trigger = gruppo.find(f"{{{WPML_NS}}}actionTrigger")

                    if trigger is None:
                        problem = problem +(f"WP{i}: actionTrigger mancante")
                        isok = False
                    elif trigger.find(f"{{{WPML_NS}}}actionTriggerType") is None:
                        problem = problem +(f"WP{i}: actionTriggerType mancante")
                        isok = False

                    azioni = gruppo.findall(f"{{{WPML_NS}}}action")

                    if len(azioni) == 0:
                        problem = problem +(f"WP{i}: actionGroup senza azioni")
                        isok = False

                    for j, azione in enumerate(azioni):
                        for campo in (
                            "actionId",
                            "actionActuatorFunc",
                            "actionActuatorFuncParam"
                        ):
                            if azione.find(f"{{{WPML_NS}}}{campo}") is None:
                                problem = problem +(f"WP{i}, azione {j}: {campo} mancante")
                                isok = False

    # Risultato finale
    if isok:
        return root
    else:
     raise etree.DocumentInvalid (problem)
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
