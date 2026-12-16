# Prueba unitaria de la medición de batería
# Lee D34 (mitad de BAT+ por el divisor 100 kΩ / 100 kΩ) e imprime el voltaje real.
# Compárelo con el multímetro medido directamente en los cables de la batería.
from machine import Pin, ADC
from time import sleep_us, sleep_ms

adc = ADC(Pin(34))
adc.atten(ADC.ATTN_11DB)          # rango de lectura hasta ~3,3 V en el pin

while True:
    total = 0
    for _ in range(8):            # promedio de 8 lecturas para reducir ruido
        total += adc.read_uv()
        sleep_us(200)
    v_pin = total / 8 / 1_000_000
    v_bat = v_pin * 2             # x2 por el divisor
    print("Pin D34: {:.3f} V  ->  batería: {:.2f} V".format(v_pin, v_bat))
    sleep_ms(1000)
