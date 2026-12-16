# Prueba unitaria del sensor HC-SR04
# Imprime la distancia medida cada 200 ms. Sirve para comparar con una cinta métrica (RF1).
from machine import Pin, time_pulse_us
from time import sleep_us, sleep_ms

TRIG = Pin(5, Pin.OUT)    # D5  -> TRIG
ECHO = Pin(18, Pin.IN)    # D18 <- ECHO (por el divisor 3 x 1 kΩ)

def medir_cm():
    TRIG.value(0); sleep_us(2)
    TRIG.value(1); sleep_us(10)          # pulso de disparo de 10 µs
    TRIG.value(0)
    t = time_pulse_us(ECHO, 1, 30000)    # duración del eco, máximo 30 ms
    if t < 0:
        return None                      # no llegó eco
    return t * 0.0343 / 2                # cm (ida y vuelta)

while True:
    d = medir_cm()
    print("sin eco" if d is None else "{:.1f} cm".format(d))
    sleep_ms(200)
