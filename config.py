#MISSION LIMITS

#Geographic coordinates
MIN_LAT=-90
MAX_LAT=90
MIN_LON=-180
MAX_LON=180

#Waypoint altitude and speed
MIN_ALTITUDE=0.1 #Metri.
MAX_ALTITUDE=100
MIN_SPEED=0.1 #Metri al secondo.
MAX_SPEED=15


#ACTION PARAMETERS

MIN_FOCUS=0.0
MAX_FOCUS=1.0

MIN_GIMBAL_ANGLE=-180 #Gradi.
MAX_GIMBAL_ANGLE=180

MAX_FILE_SUFFIX_LENGTH=50 #Numero massimo di caratteri.

MIN_HOVER_TIME=0 #Secondi. Il tempo deve essere maggiore di zero.
MAX_HOVER_TIME=1500

MIN_AIRCRAFT_HEADING=-180 #Gradi.
MAX_AIRCRAFT_HEADING=180

MIN_FOCAL_LENGTH=0 #Millimetri. La lunghezza focale deve essere positiva.

PAYLOAD_INDICES=[0,1,2] #Posizioni ammesse dal validatore.


#DJI CONFIGURATION

#Valori di prova da verificare sul drone e sulla fotocamera reali.
DRONE_ENUM=60
PAYLOAD_ENUM=42
PAYLOAD_INDEX=0 #Posizione predefinita del payload.

RTH_HEIGHT=30 #Quota di ritorno in metri.
TAKEOFF_SECURITY_HEIGHT=30 #Quota di sicurezza al decollo in metri.


# ========================== BENCHMARK 1 ==========================

EXPERIMENT_BENCHMARK1="v1.0" #Versione dell'esperimento dentro generati/benchmark_01/.
DATASET_VERSION_BENCHMARK1="1.0" #Aggiorna quando modifichi il dataset.
PROMPT_VERSION_BENCHMARK1="1.0" #Aggiorna quando modifichi le istruzioni delle pipeline.


# ========================== BENCHMARK 2 ==========================

EXPERIMENT_BENCHMARK2="v1.0" #Versione dell'esperimento dentro generati/benchmark_02/.
DATASET_VERSION_BENCHMARK2="1.0" #Aggiorna quando modifichi il dataset.
PROMPT_VERSION_BENCHMARK2="1.0" #Aggiorna quando modifichi le istruzioni delle pipeline.


#PARAMETRI COMUNI AI BENCHMARK

MODELS={ #Associa ogni modello Ollama al suo file di risultati.
    "LiquidAI/lfm2.5-1.2b-instruct:q4_k_m":"un_miliardo_parametri.json",
    "openbmb/minicpm5-2b":"due_miliardi_parametri.json",
    "qwen3.5:4b-q4_K_M":"quattro_miliardi_parametri.json",
    "qwen3.5:9b-q4_K_M":"nove_miliardi_parametri.json"
}

SEEDS=[42,43,44,45,46] #Una generazione per ogni seed, a parità di modello, pipeline e prompt.
SAMPLING_INTERVAL=0.2 #Intervallo in secondi tra le letture dei sensori.


#OLLAMA

MODELLO="qwen3.5:4b-q4_K_M" #Modello predefinito fuori dai benchmark.
SEED=None #Il benchmark imposta il seed della singola prova.
RUNTIME="Ollama" #Il benchmark legge la versione dal server.
TEMPERATURE=0.1 #Temperatura di generazione.
NUM_CTX=16384 #Dimensione del contesto in token.
NUM_PREDICT=-1 #Nessun limite fisso di token in uscita.
THINK=False #Disabilita la modalità di ragionamento.
KEEP_ALIVE="5m" #Tempo di inattività prima di scaricare il modello dalla memoria.
TIMEOUT=1000 #Timeout della richiesta HTTP in secondi.


#HARDWARE

HARDWARE="PC"
CPU="AMD Ryzen 7 3800X"
GPU="NVIDIA GeForce RTX 2070"
RAM=16 #GB installati.
RAM_SPEED=2400 #MHz dichiarati.
VRAM=8 #GB di memoria video.
COOLING="Liquid cooling"
OS="Windows 11"
