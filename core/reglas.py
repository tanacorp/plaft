"""
Reglas de negocio del Manual PLAFT v3.0 sin dependencias de Django.

Se mantienen aquí como funciones puras para poder probarlas de forma aislada
y para que cualquier cambio del Manual se haga en un único lugar.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

# --- Constantes del Manual -------------------------------------------------

UMBRAL_NORMATIVO_USD = Decimal("2500")          # Art. 32.3 (Norma, Art. 14)
UMBRAL_INTERNO_PEN = Decimal("3000")            # Art. 32.3 (umbral interno)
UMBRAL_SUPERVISOR_PEN = Decimal("15000")        # Art. 22.7
FRACCIONAMIENTO_MIN_PEN = Decimal("2500")       # Anexo VI
FRACCIONAMIENTO_MAX_PEN = Decimal("2999.99")    # Anexo VI
PREMIO_ACTA_PEN = Decimal("3000")               # Art. 33.2
MESES_VIGENCIA_DJ_GENERAL = 12                  # Art. 24
MESES_VIGENCIA_DJ_REFORZADO = 6                 # Art. 19.2.e / Art. 24
DIAS_PLAZO_CALIFICACION = 15                    # Art. 40.2
HORAS_PLAZO_ROS = 24                            # Art. 41.1
DIAS_COMUNICAR_CAMBIOS_PERSONAL = 15            # Art. 25.4
DIAS_DIFUSION_MANUAL = 30                       # Disposición final segunda
ANIOS_CONSERVACION = 5                          # Art. 35.1

DEPARTAMENTOS_RIESGO_ALTO = {
    "TACNA", "PUNO", "UCAYALI", "LORETO", "TUMBES", "MADRE DE DIOS",
}  # Anexo X, criterios de llenado

DOS_DECIMALES = Decimal("0.01")


def redondear(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)


# --- Fechas ----------------------------------------------------------------

def sumar_meses(fecha: date, meses: int) -> date:
    """Suma meses calendario respetando fin de mes (31-ene + 1 = 28/29-feb)."""
    mes_total = fecha.month - 1 + meses
    anio = fecha.year + mes_total // 12
    mes = mes_total % 12 + 1
    dias_mes = [31, 29 if _bisiesto(anio) else 28, 31, 30, 31, 30,
                31, 31, 30, 31, 30, 31][mes - 1]
    return date(anio, mes, min(fecha.day, dias_mes))


def _bisiesto(anio: int) -> bool:
    return anio % 4 == 0 and (anio % 100 != 0 or anio % 400 == 0)


def calcular_edad(fecha_nacimiento: date, a_la_fecha: date) -> int:
    edad = a_la_fecha.year - fecha_nacimiento.year
    if (a_la_fecha.month, a_la_fecha.day) < (fecha_nacimiento.month, fecha_nacimiento.day):
        edad -= 1
    return edad


def es_mayor_de_edad(fecha_nacimiento: date, a_la_fecha: date) -> bool:
    return calcular_edad(fecha_nacimiento, a_la_fecha) >= 18


def periodo_de(fecha: date) -> date:
    """Primer día del mes de la fecha: clave del parámetro mensual de tipo de cambio."""
    return date(fecha.year, fecha.month, 1)


def fin_conservacion(fecha_base: date) -> date:
    """Art. 35: no menos de 5 años desde la operación o fin de la relación."""
    return sumar_meses(fecha_base, ANIOS_CONSERVACION * 12)


# --- Declaraciones juradas -------------------------------------------------

def vigencia_dj_cliente(fecha_firma: date, reforzado: bool) -> date:
    """Art. 24: reforzado cada 6 meses; régimen general cada 12 meses."""
    meses = MESES_VIGENCIA_DJ_REFORZADO if reforzado else MESES_VIGENCIA_DJ_GENERAL
    return sumar_meses(fecha_firma, meses)


def vigencia_dj_personal(fecha_firma: date) -> date:
    """Art. 25.4 / Anexo IV punto 11: actualización anual (verificación en enero)."""
    return date(fecha_firma.year + 1, 1, 31)


# --- Umbrales y montos -----------------------------------------------------

def monto_en_soles(monto: Decimal, moneda: str, tipo_cambio: Decimal) -> Decimal:
    if moneda == "PEN":
        return redondear(monto)
    if moneda == "USD":
        return redondear(Decimal(monto) * Decimal(tipo_cambio))
    raise ValueError(f"Moneda no soportada: {moneda}")


def umbral_normativo_en_soles(tipo_cambio: Decimal, umbral_usd: Decimal = UMBRAL_NORMATIVO_USD) -> Decimal:
    """Art. 32.3: equivalente en soles con el TC promedio SBS del mes anterior."""
    return redondear(Decimal(umbral_usd) * Decimal(tipo_cambio))


@dataclass
class EvaluacionOperacion:
    supera_umbral_interno: bool
    supera_umbral_normativo: bool
    requiere_supervisor: bool
    motivos_supervisor: list[str]
    requiere_acta: bool


def evaluar_operacion(
    *,
    tipo: str,
    monto_pen: Decimal,
    acumulado_dia_pen: Decimal,
    tipo_cambio: Decimal,
    es_pep: bool,
    no_residente: bool,
    regimen_reforzado: bool,
    premio_en_especie: bool = False,
    umbral_interno_pen: Decimal = UMBRAL_INTERNO_PEN,
    umbral_usd: Decimal = UMBRAL_NORMATIVO_USD,
    umbral_supervisor_pen: Decimal = UMBRAL_SUPERVISOR_PEN,
) -> EvaluacionOperacion:
    """
    Aplica Art. 22 y 32.3.
    - tipo: 'CANJE' o 'PREMIO'. Los premios de promociones se registran siempre.
    - acumulado_dia_pen: suma de las operaciones del cliente en el día, incluida esta.
    """
    es_premio = tipo == "PREMIO"
    supera_interno = es_premio or monto_pen >= umbral_interno_pen or acumulado_dia_pen >= umbral_interno_pen
    umbral_norm = umbral_normativo_en_soles(tipo_cambio, umbral_usd)
    supera_normativo = es_premio or monto_pen >= umbral_norm or acumulado_dia_pen >= umbral_norm

    motivos = []
    if es_pep:
        motivos.append("Cliente PEP o vinculado a PEP")
    if no_residente:
        motivos.append("Cliente no residente")
    if regimen_reforzado and not (es_pep or no_residente):
        motivos.append("Cliente marcado en régimen reforzado")
    if monto_pen >= umbral_supervisor_pen:
        motivos.append(f"Monto igual o mayor a S/ {umbral_supervisor_pen:,.2f}")

    requiere_acta = es_premio and (premio_en_especie or monto_pen > PREMIO_ACTA_PEN)

    return EvaluacionOperacion(
        supera_umbral_interno=supera_interno,
        supera_umbral_normativo=supera_normativo,
        requiere_supervisor=bool(motivos),
        motivos_supervisor=motivos,
        requiere_acta=requiere_acta,
    )


# --- Señales de alerta parametrizables (Anexo VI) --------------------------

def es_posible_fraccionamiento(montos_canje_24h_pen: list[Decimal]) -> bool:
    """2 o más canjes entre S/ 2,500 y S/ 2,999 en 24 horas."""
    en_rango = [m for m in montos_canje_24h_pen
                if FRACCIONAMIENTO_MIN_PEN <= m <= FRACCIONAMIENTO_MAX_PEN]
    return len(en_rango) >= 2


def es_ganador_reiterado(premios_90_dias: int) -> bool:
    """3 o más premios en 90 días (incluido el actual)."""
    return premios_90_dias >= 3


def es_cambio_abrupto(monto_mes_actual: Decimal, promedio_6_meses: Decimal) -> bool:
    """Monto mensual mayor a 3 veces su promedio de 6 meses."""
    return promedio_6_meses > 0 and monto_mes_actual > promedio_6_meses * 3


def es_incompatible_con_ingresos(canjes_mes_pen: Decimal, ingreso_mensual_pen: Decimal | None) -> bool:
    """Canjes mensuales mayores a 3 veces el ingreso declarado."""
    return bool(ingreso_mensual_pen) and canjes_mes_pen > Decimal(ingreso_mensual_pen) * 3


def sumar_dias_habiles(fecha_inicio: date, dias_habiles: int) -> date:
    """Suma días hábiles (lunes a viernes) a partir del día hábil siguiente."""
    actual = fecha_inicio
    agregados = 0
    while agregados < dias_habiles:
        actual += timedelta(days=1)
        if actual.weekday() < 5:  # 0=Lunes, 4=Viernes
            agregados += 1
    return actual


def contar_dias_habiles(desde: date, hasta: date) -> int:
    """Calcula cuántos días hábiles hay entre 'desde' y 'hasta' (puede ser negativo si venció)."""
    if desde == hasta:
        return 0
    signo = 1 if hasta > desde else -1
    d_inicio = min(desde, hasta)
    d_fin = max(desde, hasta)
    actual = d_inicio
    habiles = 0
    while actual < d_fin:
        actual += timedelta(days=1)
        if actual.weekday() < 5:
            habiles += 1
    return habiles * signo


def plazo_calificacion(detectada_en: datetime) -> datetime:
    """Art. 40.2: 15 días hábiles contados desde la recepción o detección."""
    fecha_limite = sumar_dias_habiles(detectada_en.date(), DIAS_PLAZO_CALIFICACION)
    return datetime.combine(fecha_limite, detectada_en.time())


def plazo_envio_ros(calificada_en: datetime) -> datetime:
    """Art. 41.1: 24 horas siguientes a la calificación como sospechosa."""
    return calificada_en + timedelta(hours=HORAS_PLAZO_ROS)
