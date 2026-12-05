from decimal import Decimal

from django import template
from django.utils.html import format_html

register = template.Library()

TONOS = {
    "verde": "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
    "ambar": "bg-amber-50 text-amber-800 ring-amber-600/30",
    "rojo": "bg-rose-50 text-rose-700 ring-rose-600/20",
    "azul": "bg-sky-50 text-sky-700 ring-sky-600/20",
    "gris": "bg-slate-100 text-slate-600 ring-slate-500/20",
    "violeta": "bg-violet-50 text-violet-700 ring-violet-600/20",
}

MAPA = {
    "REGISTRADA": "verde", "PENDIENTE": "ambar", "RECHAZADA": "gris", "BLOQUEADA": "rojo",
    "GENERAL": "azul", "REFORZADO": "violeta",
    "NUEVA": "ambar", "DESCARTADA": "gris", "ESCALADA": "rojo",
    "BAJA": "gris", "MEDIA": "azul", "ALTA": "ambar", "CRITICA": "rojo",
    "EN_ANALISIS": "ambar", "NO_SOSPECHOSA": "verde", "SOSPECHOSA": "rojo",
    "BAJO": "verde", "MEDIO": "azul", "MUY_ALTO": "rojo",
}


@register.simple_tag
def badge(texto, clave=None, tono=None):
    tono = tono or MAPA.get(str(clave if clave is not None else texto), "gris")
    return format_html('<span class="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium '
                       'ring-1 ring-inset {}">{}</span>', TONOS[tono], texto)


@register.simple_tag
def semaforo(ok, si="Al día", no="Pendiente"):
    return badge(si if ok else no, tono="verde" if ok else "rojo")


@register.filter
def soles(valor):
    if valor in (None, ""):
        return "—"
    try:
        return f"S/ {Decimal(valor):,.2f}"
    except Exception:
        return valor


@register.filter
def dinero(valor, moneda="PEN"):
    if valor in (None, ""):
        return "—"
    simbolo = "US$" if moneda == "USD" else "S/"
    return f"{simbolo} {Decimal(valor):,.2f}"


@register.inclusion_tag("partials/campo.html")
def campo(f, clases=""):
    return {"f": f, "clases": clases}


@register.filter
def in_list(value, csv):
    """Devuelve True si value está en la lista separada por comas."""
    return str(value) in [s.strip() for s in csv.split(",")]
