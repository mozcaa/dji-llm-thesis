import math
import time
import threading
import psutil
import requests

try:
    import pynvml as nv #Si installa con il pacchetto nvidia-ml-py.
except (ImportError,OSError):
    nv=None #Il benchmark può funzionare anche senza GPU NVIDIA.


LHM_URL="http://127.0.0.1:8085/data.json" #Server locale di Libre Hardware Monitor.
MIB=1024**2 #Numero di byte contenuti in un MiB.
prossimo_controllo=0


def ram_ollama():
    processi=list(psutil.process_iter(["name"])) #Il PPID non ci serve più.
    nomi={"ollama","ollama_llama_server","ollama-runner","ollama_runner"}
    pid=set() #Ogni PID compare una sola volta.

    for p in processi:
        nome=(p.info["name"] or "").lower().removesuffix(".exe")
        if nome not in nomi or p.pid in pid:
            continue #Salta i processi estranei e i rami già visitati.

        pid.add(p.pid) #Include il processo Ollama.
        try:
            for figlio in p.children(recursive=True):
                pid.add(figlio.pid) #Include anche nipoti e altri discendenti.
        except (psutil.Error,OSError):
            continue #Il processo potrebbe essere terminato nel frattempo.

    ram=0
    letture=0
    for p in processi:
        if p.pid in pid:
            try:
                ram+=p.memory_info().rss #Le pagine condivise possono essere contate più volte.
                letture+=1
            except (psutil.Error,OSError):
                continue

    return ram/MIB if letture else None


def temperatura_cpu():
    global prossimo_controllo

    if time.perf_counter()<prossimo_controllo:
        return None

    try:
        risposta=requests.get(LHM_URL,timeout=0.15,allow_redirects=False)
        risposta.raise_for_status()
        nodi=[risposta.json()]
        temperature=[]

        while nodi: #Scorre l'albero dei sensori restituito da Libre Hardware Monitor.
            nodo=nodi.pop()
            nodi.extend(nodo.get("Children",[]))
            sensore=str(nodo.get("SensorId","")).lower()

            if "cpu" in sensore and "/temperature/" in sensore:
                testo=str(nodo.get("Value","")).replace(",",".")
                try:
                    valore=float(testo.split("°")[0].strip())
                except ValueError:
                    continue

                if "°F" in testo:
                    valore=(valore-32)/1.8
                if math.isfinite(valore):
                    temperature.append(valore)

        return max(temperature,default=None) #Temperatura più alta tra i sensori della CPU.

    except (requests.RequestException,ValueError,TypeError,AttributeError):
        prossimo_controllo=time.perf_counter()+60 #Se il server è spento riprova dopo un minuto.
        return None


class Monitor:

    def __init__(self,intervallo):
        if intervallo<=0:
            raise ValueError("SAMPLING_INTERVAL deve essere positivo.")
        self.intervallo=intervallo
        self.fine=threading.Event() #Permette di interrompere l'attesa appena termina la pipeline.
        self.gpu=None
        self.nvml_attivo=False
        self.potenze=[]
        self.dati={
            "peak_ram":None,
            "peak_vram":None,
            "peak_cpu_temperature":None,
            "peak_gpu_temperature":None,
            "thermal_throttling":None,
            "average_power":None,
            "energy_consumption":None,
            "energy_method":None,
            "measurement_scope":{
                "ram":"Ollama + direct children (RSS)",
                "cpu_temperature":"Libre Hardware Monitor",
                "vram_temperature_throttling":"GPU 0",
                "power_energy":"GPU 0"
            }
        }

    def leggi_gpu(self,nome,*argomenti):
        if self.gpu is None:
            return None
        try:
            return getattr(nv,nome)(self.gpu,*argomenti) #Richiama la funzione NVML indicata.
        except (nv.NVMLError,AttributeError,OSError):
            return None #Il singolo sensore potrebbe non essere supportato.

    def massimo(self,campo,valore):
        if valore is not None and (self.dati[campo] is None or valore>self.dati[campo]):
            self.dati[campo]=valore #Conserva il massimo della generazione corrente.

    def potenza(self):
        valore=self.leggi_gpu("nvmlDeviceGetPowerUsage")
        return valore/1000 if valore is not None else None #Da milliwatt a watt.

    def campiona(self):
        while not self.fine.is_set():
            inizio=time.perf_counter()
            self.potenze.append((inizio,self.potenza()))

            memoria=self.leggi_gpu("nvmlDeviceGetMemoryInfo")
            if memoria is not None:
                self.massimo("peak_vram",memoria.used/MIB) #VRAM dell'intera scheda.

            self.massimo("peak_gpu_temperature",self.leggi_gpu("nvmlDeviceGetTemperature",0))

            if self.maschera_termica:
                motivi=self.leggi_gpu(self.funzione_motivi)
                if motivi is not None:
                    rallentamento=bool(motivi & self.maschera_termica) #Considera solo le cause termiche.
                    self.dati["thermal_throttling"]=rallentamento or bool(self.dati["thermal_throttling"])

            try:
                self.massimo("peak_ram",ram_ollama())
            except (psutil.Error,OSError):
                pass

            self.massimo("peak_cpu_temperature",temperatura_cpu())
            trascorso=time.perf_counter()-inizio
            self.fine.wait(max(0,self.intervallo-trascorso)) #Sottrae il tempo impiegato dalle letture.

    def start(self):
        if nv is not None:
            try:
                nv.nvmlInit()
                self.nvml_attivo=True
                self.gpu=nv.nvmlDeviceGetHandleByIndex(0) #Prima scheda NVIDIA.
            except (nv.NVMLError,OSError):
                self.gpu=None

        supportati=self.leggi_gpu("nvmlDeviceGetSupportedClocksEventReasons")
        self.funzione_motivi="nvmlDeviceGetCurrentClocksEventReasons"

        if supportati is None: #Compatibilità con le versioni precedenti di NVML.
            supportati=self.leggi_gpu("nvmlDeviceGetSupportedClocksThrottleReasons")
            self.funzione_motivi="nvmlDeviceGetCurrentClocksThrottleReasons"

        termico_software=1<<5 #Bit 5 di NVML, riduzione delle frequenze per limite termico software.
        termico_hardware=1<<6 #Bit 6 di NVML, rallentamento termico hardware.
        self.maschera_termica=(supportati or 0) & (termico_software | termico_hardware)

        self.thread=threading.Thread(target=self.campiona,daemon=True)
        self.potenza_iniziale=self.potenza()
        self.energia_iniziale=self.leggi_gpu("nvmlDeviceGetTotalEnergyConsumption")
        self.inizio=time.perf_counter()
        self.thread.start()

    def stop(self):
        fine=time.perf_counter()
        self.fine.set()
        energia_finale=self.leggi_gpu("nvmlDeviceGetTotalEnergyConsumption")
        potenza_finale=self.potenza()
        self.thread.join() #Attende la conclusione del campionamento prima di chiudere NVML.

        if self.nvml_attivo:
            try:
                nv.nvmlShutdown()
            except nv.NVMLError:
                pass

        durata=fine-self.inizio #Durata della finestra di misura in secondi.
        self.dati["measurement_duration"]=round(durata*1e9) #Finestra energetica in nanosecondi.
        self.dati["sample_count"]=len(self.potenze) #Numero di cicli del monitor.
        energia=None

        if self.energia_iniziale is not None and energia_finale is not None and energia_finale>self.energia_iniziale:
            energia=(energia_finale-self.energia_iniziale)/1000 #Da millijoule a joule.
            self.dati["energy_method"]="nvml_counter"

        elif self.potenza_iniziale is not None and potenza_finale is not None:
            campioni=[(self.inizio,self.potenza_iniziale)]
            campioni.extend((t,p) for t,p in self.potenze if t<fine and p is not None)
            campioni.append((fine,potenza_finale))

            energia=0
            for i in range(1,len(campioni)): #Integra la potenza con il metodo dei trapezi.
                t0,p0=campioni[i-1]
                t1,p1=campioni[i]
                energia+=(p0+p1)/2*(t1-t0) #Usa il tempo effettivo tra i due campioni.

            self.dati["energy_method"]="power_integration"

        if energia is not None and durata>0:
            self.dati["energy_consumption"]=energia #Joule consumati dalla GPU durante la prova.
            self.dati["average_power"]=energia/durata #Potenza media della GPU in watt.

        return self.dati
