# Prueba unitaria del motor de vibración (2N2222A + PWM)
# Sube el ciclo útil de 0 a 1023 en pasos de 50 para encontrar la zona muerta:
# el primer valor en que el motor empieza a vibrar (medida en ~200; main.py usa 230 con margen).
from machine import Pin, PWM
from time import sleep_ms

motor = PWM(Pin(19), freq=1000, duty=0)   # D19 -> R4 -> base de Q1

try:
    for duty in range(0, 1024, 50):
        motor.duty(duty)
        print("duty =", duty, "({:.0f} %)".format(duty / 1023 * 100))
        sleep_ms(1500)                    # tiempo para sentir cada nivel
    motor.duty(1023)
    print("duty = 1023 (100 %)")
    sleep_ms(1500)
finally:
    motor.duty(0)                         # siempre se apaga al terminar
    print("Motor apagado")
