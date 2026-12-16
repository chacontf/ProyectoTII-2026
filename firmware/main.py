# =====================================================================
#  WEARABLE HÁPTICO DE NAVEGACIÓN ASISTIDA - UNAL 2026
#  ESP32 DevKit V1 + HC-SR04 + motor vibrador + LEDs + batería + BLE
#  Programa completo (MicroPython). Guardar en el ESP32 como main.py
# =====================================================================
from machine import Pin, PWM, ADC, time_pulse_us
from time import sleep_us, sleep_ms, ticks_ms, ticks_diff

# ===================== PINES (según la PCB) ==========================
PIN_TRIG = 5          # D5  -> TRIG del HC-SR04
PIN_ECHO = 18         # D18 -> ECHO del HC-SR04 (a través del divisor 3 x 1k)
PIN_MOTOR = 19        # D19 -> R4 -> base del 2N2222A (motor)
PIN_LED_VERDE = 21    # D21 -> R5 -> LED verde (motor encendido)
PIN_LED_ROJO = 22     # D22 -> R6 -> LED rojo (motor apagado)
PIN_BATERIA = 34      # D34 <- divisor R7/R8 (100k/100k) desde BAT+

# ===================== AJUSTES DEL AVISO =============================
DIST_MIN = 20           # cm: menos que esto -> PELIGRO (vibración máxima)
DIST_MAX = 60           # cm: menos que esto -> empieza a vibrar
HISTERESIS = 5          # cm de margen para salir de un estado (evita titileo)
DUTY_MIN_MOTOR = 230    # zona muerta medida (~200) + margen para arrancar

ALFA_ACERCA = 0.8       # filtro al ACERCARSE (casi instantáneo -> seguridad)
ALFA_ALEJA = 0.5        # filtro al ALEJARSE (más lento -> robusto)
TIEMPO_SUBIDA = 150     # ms para ir de 0 a vibración máxima
TIEMPO_BAJADA = 500     # ms para apagarse del todo
VENTANA = 3             # lecturas para la mediana
MAX_FALLOS = 3          # lecturas sin eco seguidas antes de decir "no hay nada"
PERIODO = 40            # ms entre mediciones (~25 por segundo)

# ===================== AJUSTES DE BATERÍA Y BLE ======================
USAR_BLE = True                 # False = desactiva el Bluetooth
NOMBRE_BLE = "Wearable-UNAL"    # nombre que aparece en el celular
BAT_LLENA = 4.2                 # V: LiPo cargada al 100 %
BAT_VACIA = 3.3                 # V: LiPo prácticamente vacía (0 %)
BAT_MINIMO_DETECTABLE = 2.5     # V: por debajo -> no hay batería (modo USB)
CADA_BATERIA = 2000             # ms entre lecturas de batería
CADA_BLE = 1000                 # ms entre envíos por Bluetooth

PASO_SUBIDA = PERIODO / TIEMPO_SUBIDA   # cuánto sube el nivel por ciclo
PASO_BAJADA = PERIODO / TIEMPO_BAJADA   # cuánto baja el nivel por ciclo

# ===================== HARDWARE ======================================
TRIG = Pin(PIN_TRIG, Pin.OUT)                   # disparo del sensor
ECHO = Pin(PIN_ECHO, Pin.IN)                    # eco del sensor
motor = PWM(Pin(PIN_MOTOR), freq=1000, duty=0)  # motor, empieza apagado
led_verde = Pin(PIN_LED_VERDE, Pin.OUT)         # LED verde
led_rojo = Pin(PIN_LED_ROJO, Pin.OUT)           # LED rojo
led_verde.value(0)                              # al arrancar: verde apagado
led_rojo.value(1)                               # y rojo encendido (motor quieto)

adc_bat = ADC(Pin(PIN_BATERIA))                 # entrada analógica de la batería
adc_bat.atten(ADC.ATTN_11DB)                    # permite leer hasta ~3.3 V en el pin

# ===================== VARIABLES DE ESTADO ===========================
historial = []          # últimas lecturas válidas del sensor
fallos = 0              # lecturas sin eco seguidas
d_filtrada = None       # distancia filtrada (cm) o None si no hay nada
estado = "LIBRE"        # LIBRE, AVISO o PELIGRO
nivel = 0.0             # nivel de aviso actual (0.0 a 1.0)
v_bateria = 0.0         # voltaje de la batería (V)
pct_bateria = -1        # porcentaje de batería (-1 = sin batería / USB)

# ===================== SENSOR ULTRASÓNICO ============================
def medir_una_vez():
    TRIG.value(0)
    sleep_us(2)                           # aseguramos que arranque en bajo
    TRIG.value(1)
    sleep_us(10)                          # pulso de disparo de 10 µs
    TRIG.value(0)
    t = time_pulse_us(ECHO, 1, 30000)     # duración del eco (máx. 30 ms)
    if t < 0:
        return None                       # no llegó eco
    d = (t * 0.0343) / 2                  # cm (ida y vuelta -> /2)
    if d < 2 or d > 400:
        return None                       # fuera del rango real del sensor
    return d

def actualizar_distancia():
    global historial, fallos, d_filtrada
    d = medir_una_vez()
    if d is None:                         # lectura fallida
        fallos += 1
        if fallos >= MAX_FALLOS:          # varios fallos seguidos -> no hay nada
            historial = []
            d_filtrada = None
        return d_filtrada                 # si no, conservamos el último valor
    fallos = 0                            # lectura buena -> reiniciamos el contador
    historial.append(d)
    if len(historial) > VENTANA:
        historial.pop(0)                  # quitamos la lectura más vieja
    if d_filtrada is None:                # primera detección -> se acepta de inmediato
        d_filtrada = d
    elif d < d_filtrada:                  # ATAQUE RÁPIDO: algo se acerca
        d_filtrada = ALFA_ACERCA * d + (1 - ALFA_ACERCA) * d_filtrada
    else:                                 # LIBERACIÓN: algo se aleja -> mediana + filtro
        mediana = sorted(historial)[len(historial) // 2]
        d_filtrada = ALFA_ALEJA * mediana + (1 - ALFA_ALEJA) * d_filtrada
    return d_filtrada

# ===================== MÁQUINA DE ESTADOS ============================
def actualizar_estado(d):
    global estado
    if d is None:
        estado = "LIBRE"
    elif estado == "LIBRE":
        if d < DIST_MIN:
            estado = "PELIGRO"
        elif d < DIST_MAX:
            estado = "AVISO"
    elif estado == "AVISO":
        if d > DIST_MAX + HISTERESIS:     # sale solo si se aleja un poco más del límite
            estado = "LIBRE"
        elif d < DIST_MIN:
            estado = "PELIGRO"
    elif estado == "PELIGRO":
        if d > DIST_MIN + HISTERESIS:
            estado = "AVISO"

# ===================== NIVEL DE AVISO ================================
def calcular_objetivo(d):
    """Nivel al que DEBERÍA llegar el aviso (0.0 a 1.0) según la distancia."""
    if estado == "LIBRE":
        return 0.0
    if estado == "PELIGRO":
        return 1.0
    x = (DIST_MAX - d) / (DIST_MAX - DIST_MIN)   # 0 = lejos, 1 = cerca
    return max(0.0, min(1.0, x))                 # limitamos entre 0 y 1

def acercar(actual, objetivo):
    """Sube rápido y baja más despacio hacia el nivel objetivo (rampa)."""
    if objetivo > actual:
        return min(actual + PASO_SUBIDA, objetivo)   # ataque rápido
    return max(actual - PASO_BAJADA, objetivo)       # liberación

# ===================== SALIDAS: MOTOR Y LEDS =========================
def aplicar_salidas(n):
    if n < 0.02:
        duty_motor = 0                    # prácticamente nada -> motor apagado
    else:                                 # se salta la zona muerta del motor
        duty_motor = int(DUTY_MIN_MOTOR + n * (1023 - DUTY_MIN_MOTOR))
    motor.duty(duty_motor)
    encendido = duty_motor > 0
    led_verde.value(1 if encendido else 0)    # verde = motor vibrando
    led_rojo.value(0 if encendido else 1)     # rojo = motor quieto
    return duty_motor

def apagar_todo():
    motor.duty(0)                         # apagamos el motor
    led_verde.value(0)                    # y los dos LEDs: sistema detenido
    led_rojo.value(0)

# ===================== BATERÍA =======================================
def leer_bateria():
    """Promedia 8 lecturas del ADC y devuelve (voltaje, porcentaje)."""
    total = 0
    for _ in range(8):
        total += adc_bat.read_uv()        # microvoltios en el pin D34
        sleep_us(200)
    v_pin = total / 8 / 1000000           # voltios en el pin
    v_bat = v_pin * 2                     # x2 por el divisor 100k/100k
    if v_bat < BAT_MINIMO_DETECTABLE:     # sin batería conectada (modo USB)
        return v_bat, -1
    pct = (v_bat - BAT_VACIA) / (BAT_LLENA - BAT_VACIA) * 100
    return v_bat, int(max(0, min(100, pct)))

# ===================== BLUETOOTH (BLE, servicio UART de Nordic) ======
ble = None
if USAR_BLE:
    import bluetooth
    from micropython import const

    _IRQ_CONECTADO = const(1)
    _IRQ_DESCONECTADO = const(2)
    _UART = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
    _TX = (bluetooth.UUID("6E400003-B5A3-F393-E0A9-E50E24DCCA9E"),
           bluetooth.FLAG_READ | bluetooth.FLAG_NOTIFY)      # ESP32 -> celular
    _RX = (bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E"),
           bluetooth.FLAG_WRITE | bluetooth.FLAG_WRITE_NO_RESPONSE)  # celular -> ESP32

    class BLEUart:
        def __init__(self, nombre):
            self._ble = bluetooth.BLE()
            self._ble.active(True)                     # enciende la radio Bluetooth
            self._ble.irq(self._irq)                   # avisos de conexión/desconexión
            ((self._tx, self._rx),) = self._ble.gatts_register_services(((_UART, (_TX, _RX)),))
            self._conexiones = set()
            n = nombre.encode()
            # paquete de anuncio: banderas + nombre del dispositivo
            self._anuncio = b"\x02\x01\x06" + bytes((len(n) + 1, 0x09)) + n
            self._anunciar()

        def _irq(self, evento, datos):
            if evento == _IRQ_CONECTADO:
                self._conexiones.add(datos[0])         # guardamos el celular conectado
            elif evento == _IRQ_DESCONECTADO:
                self._conexiones.discard(datos[0])
                self._anunciar()                       # volver a ser visible

        def _anunciar(self):
            self._ble.gap_advertise(500000, adv_data=self._anuncio)  # cada 0.5 s

        def conectado(self):
            return len(self._conexiones) > 0

        def enviar(self, texto):
            datos = texto.encode()[:20]               # máx. 20 bytes por mensaje
            self._ble.gatts_write(self._tx, datos)     # valor para "leer"
            for c in self._conexiones:
                try:
                    self._ble.gatts_notify(c, self._tx, datos)  # envío automático
                except OSError:
                    pass

        def apagar(self):
            self._ble.active(False)

    ble = BLEUart(NOMBRE_BLE)

def mensaje_ble(d):
    """Texto corto para el celular, ej: 'D:35.2 B:3.95V 72%' o 'D:-- B:USB'."""
    txt_d = "D:--" if d is None else "D:{:.1f}".format(d)
    if pct_bateria < 0:
        return txt_d + " B:USB"
    return "{} B:{:.2f}V {}%".format(txt_d, v_bateria, pct_bateria)

# ===================== PROGRAMA PRINCIPAL ============================
print("Wearable háptico iniciado. BLE:", "activo como " + NOMBRE_BLE if USAR_BLE else "desactivado")
try:
    v_bateria, pct_bateria = leer_bateria()      # primera lectura de batería
    t_bat = ticks_ms()
    t_ble = ticks_ms()
    contador = 0
    while True:
        d = actualizar_distancia()               # 1. medir y filtrar
        actualizar_estado(d)                     # 2. decidir el estado
        objetivo = calcular_objetivo(d)          # 3. nivel deseado
        nivel = acercar(nivel, objetivo)         # 4. avanzar hacia él (rampa)
        duty_motor = aplicar_salidas(nivel)      # 5. mover motor y LEDs

        ahora = ticks_ms()
        if ticks_diff(ahora, t_bat) >= CADA_BATERIA:      # 6. batería cada 2 s
            v_bateria, pct_bateria = leer_bateria()
            t_bat = ahora
        if ble and ticks_diff(ahora, t_ble) >= CADA_BLE:  # 7. Bluetooth cada 1 s
            ble.enviar(mensaje_ble(d))
            t_ble = ahora

        contador += 1
        if contador % 5 == 0:                    # consola cada ~200 ms
            txt_bat = "USB" if pct_bateria < 0 else "{:.2f}V {}%".format(v_bateria, pct_bateria)
            txt_d = "  --  " if d is None else "{:5.1f}cm".format(d)
            print("{:8s}| {} | motor: {:4d} | bat: {}".format(estado, txt_d, duty_motor, txt_bat))

        sleep_ms(PERIODO)

finally:
    apagar_todo()                                # STOP o error -> todo apagado
    if ble:
        ble.apagar()                             # apagamos el Bluetooth
    print("Programa detenido: motor, LEDs y Bluetooth apagados.")