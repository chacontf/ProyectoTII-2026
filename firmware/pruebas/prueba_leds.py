# Prueba unitaria de los LEDs indicadores
# Alterna el LED verde y el rojo cada medio segundo, 10 veces.
from machine import Pin
from time import sleep_ms

verde = Pin(21, Pin.OUT)   # D21 -> R5 (330 Ω) -> LED verde
rojo = Pin(22, Pin.OUT)    # D22 -> R6 (330 Ω) -> LED rojo

for i in range(10):
    verde.value(1); rojo.value(0)
    sleep_ms(500)
    verde.value(0); rojo.value(1)
    sleep_ms(500)

verde.value(0); rojo.value(0)
print("Prueba de LEDs terminada")
