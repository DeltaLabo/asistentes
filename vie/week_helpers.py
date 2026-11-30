from datetime import datetime, date, timedelta


def calc_fecha_sem(sem_ini, semanas):
    """Calcula la fecha final sumando semanas a una fecha inicial"""
    fecha_inicial = sem_ini
    fecha_semana = fecha_inicial + timedelta(weeks= (semanas-1) )
    return fecha_semana


def ultimo_dia_semana(sem_ini):
    """Calcula el ultimo dia de la semana dada su fecha inicial."""
    fecha_inicial = sem_ini
    fecha_final = fecha_inicial + timedelta(days=4)
    return fecha_final


def semanas_entre_fechas(fecha_ini, fecha_fin, ultimo_dia=6):
    """
    Calcula la cantidad de semanas entre los lunes de dos fechas dadas
    """
    return (fecha_fin - fecha_ini).days // 7


def calc_fechas(sem_uno, sem_lib, sem_ini, sem_fin):
    fechas = []
    fechas.append(calc_fecha_sem(sem_uno, sem_ini))
    if sem_lib != 0 and sem_fin >= sem_lib:
        fechas.append(ultimo_dia_semana(calc_fecha_sem(sem_uno, sem_lib - 1))) # viernes de la semana anterior a la semana libre
        fechas.append(calc_fecha_sem(sem_uno, sem_lib + 1)) # lunes de la semana posterior a la semana libre
        fechas.append(ultimo_dia_semana(calc_fecha_sem(sem_uno, sem_fin + 1))) # se suma 1 semana por la semana libre
    else:
        fechas.append(ultimo_dia_semana(calc_fecha_sem(sem_uno, sem_fin)))
    return fechas

def costo_por_mes(fechas, horas_por_semana, costo_hora):
    horas_por_periodo = {}
    semanas_por_periodo = {}
    loops = 2 if len(fechas) == 4 else 1
    for loop in range(loops):
        fecha = fechas[loop * 2]
        fecha_fin = fechas[loop*2 + 1]
        while fecha <= fecha_fin:
            periodo = fecha.replace(day=1)
            while semanas_por_periodo.get(periodo, 0) >= 4:
                periodo = (periodo + timedelta(days=32)).replace(day=1)
            semanas_por_periodo[periodo] = (
                semanas_por_periodo.get(periodo, 0) + 1
            )
            horas_por_periodo[periodo] = (
                horas_por_periodo.get(periodo, 0) + horas_por_semana
            )
            fecha += timedelta(weeks=1)
    return [
        (periodo.month, horas, round(horas * costo_hora, 2))
        for periodo, horas in sorted(horas_por_periodo.items())
    ]
