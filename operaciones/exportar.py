"""
Exportación del RO a Excel.

La estructura definitiva de remisión la fija la Plantilla e Instructivo RO del
Portal PLAFT (Art. 34.1, 34.3). Este archivo contiene todos los campos del
Art. 32.4 para que el OC los vuelque a la plantilla vigente y verifique la
integridad antes del envío (Art. 34.2).
"""
import io

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

COLUMNAS = [
    ("Correlativo", 16, lambda o: o.correlativo),
    ("Fecha", 11, lambda o: timezone.localtime(o.fecha_hora).date()),
    ("Hora", 8, lambda o: timezone.localtime(o.fecha_hora).strftime("%H:%M")),
    ("Sala", 22, lambda o: o.sala.nombre),
    ("Lugar", 14, lambda o: o.lugar),
    ("Tipo de operación", 14, lambda o: o.get_tipo_display()),
    ("Modalidad", 16, lambda o: o.get_modalidad_display()),
    ("Apellidos y nombres", 32, lambda o: o.cliente_nombre),
    ("Tipo doc.", 8, lambda o: o.cliente_tipo_documento),
    ("N° documento", 14, lambda o: o.cliente_numero_documento),
    ("Edad", 6, lambda o: o.cliente_edad),
    ("Nacionalidad", 13, lambda o: o.cliente_nacionalidad),
    ("Domicilio", 36, lambda o: o.cliente_domicilio),
    ("Monto", 13, lambda o: float(o.monto)),
    ("Moneda", 7, lambda o: o.moneda),
    ("Tipo de cambio", 10, lambda o: float(o.tipo_cambio) if o.moneda != "PEN" else ""),
    ("Monto S/", 13, lambda o: float(o.monto_pen)),
    ("Medio de pago", 16, lambda o: o.get_medio_pago_display()),
    ("Entidad financiera", 16, lambda o: o.entidad_financiera),
    ("Cuenta del cliente", 18, lambda o: o.numero_cuenta),
    ("Origen de los fondos", 18, lambda o: o.get_origen_fondos_display()
     + (f" – {o.origen_fondos_detalle}" if o.origen_fondos_detalle else "")),
    ("Tipo de promoción", 14, lambda o: o.get_tipo_promocion_display() if o.tipo_promocion else ""),
    ("Promoción", 18, lambda o: o.nombre_promocion),
    ("Premio", 22, lambda o: o.descripcion_premio),
    ("PEP", 10, lambda o: o.get_condicion_pep_display() if o.condicion_pep != "NO" else "No"),
    ("Régimen", 10, lambda o: o.get_regimen_display()),
    ("A favor propio", 8, lambda o: "Sí" if o.a_favor_propio else "No"),
    ("Beneficiario", 24, lambda o: o.beneficiario_nombre),
    ("Doc. beneficiario", 14, lambda o: o.beneficiario_documento),
    ("Beneficiario final", 24, lambda o: o.beneficiario_final),
    ("Umbral normativo", 9, lambda o: "Sí" if o.supera_umbral_normativo else "No"),
    ("Acumulado día S/", 13, lambda o: float(o.acumulado_dia_pen)),
    ("Cajero", 18, lambda o: f"{o.cajero.get_full_name() or o.cajero.username} ({o.cajero.codigo_interno})"),
    ("Estado", 12, lambda o: o.get_estado_display()),
    ("Contingencia", 8, lambda o: "Sí" if o.contingencia else "No"),
]

AZUL = "0F2A44"
BORDE = Border(*(Side(style="thin", color="D0D7E1"),) * 4)


def verificar_integridad(operaciones) -> list[str]:
    """Art. 34.2: campos obligatorios completos, tipo de cambio correcto y sin duplicados."""
    observaciones = []
    vistos = {}
    for o in operaciones:
        faltan = [n for n, v in [("domicilio", o.cliente_domicilio), ("origen de fondos", o.origen_fondos),
                                 ("lugar", o.lugar)] if not v]
        if o.medio_pago in ("TARJETA", "TRANSFERENCIA", "CHEQUE") and not o.numero_cuenta:
            faltan.append("cuenta")
        if o.tipo == "PREMIO" and not (o.tipo_promocion and o.descripcion_premio):
            faltan.append("datos del premio")
        if faltan:
            observaciones.append(f"{o.correlativo}: faltan {', '.join(faltan)}")
        if not o.tipo_cambio or o.tipo_cambio <= 0:
            observaciones.append(f"{o.correlativo}: tipo de cambio inválido")
        clave = (o.cliente_id, o.fecha_hora, o.monto, o.tipo)
        if clave in vistos:
            observaciones.append(f"{o.correlativo}: posible duplicado de {vistos[clave]}")
        vistos[clave] = o.correlativo
    return observaciones


def libro_ro(operaciones, titulo: str, empresa: str) -> bytes:
    operaciones = list(operaciones)
    wb = Workbook()
    ws = wb.active
    ws.title = "RO"
    ws["A1"] = f"{empresa} – Registro de Operaciones (confidencial)"
    ws["A1"].font = Font(bold=True, size=13, color=AZUL)
    ws["A2"] = titulo
    ws["A2"].font = Font(italic=True, color="555F6D")
    fila_cab = 4
    for j, (nombre, ancho, _) in enumerate(COLUMNAS, start=1):
        c = ws.cell(row=fila_cab, column=j, value=nombre)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=AZUL)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDE
        ws.column_dimensions[get_column_letter(j)].width = ancho
    ws.row_dimensions[fila_cab].height = 32
    for i, o in enumerate(operaciones, start=fila_cab + 1):
        for j, (nombre, _, extractor) in enumerate(COLUMNAS, start=1):
            c = ws.cell(row=i, column=j, value=extractor(o))
            c.border = BORDE
            if nombre in ("Monto", "Monto S/", "Acumulado día S/"):
                c.number_format = "#,##0.00"
            elif nombre == "Fecha":
                c.number_format = "DD/MM/YYYY"
            elif nombre == "Tipo de cambio":
                c.number_format = "0.0000"
    ws.freeze_panes = ws.cell(row=fila_cab + 1, column=3)
    if operaciones:
        ws.auto_filter.ref = f"A{fila_cab}:{get_column_letter(len(COLUMNAS))}{fila_cab + len(operaciones)}"

    resumen = wb.create_sheet("Verificación")
    resumen["A1"] = "Verificación previa al envío (Art. 34.2)"
    resumen["A1"].font = Font(bold=True, size=12, color=AZUL)
    resumen["A3"], resumen["B3"] = "Registros", len(operaciones)
    resumen["A4"], resumen["B4"] = "Total S/", float(sum(o.monto_pen for o in operaciones))
    resumen["B4"].number_format = "#,##0.00"
    observaciones = verificar_integridad(operaciones)
    resumen["A6"] = "Observaciones" if observaciones else "Sin observaciones"
    resumen["A6"].font = Font(bold=True)
    for k, obs in enumerate(observaciones, start=7):
        resumen.cell(row=k, column=1, value=obs)
    resumen.column_dimensions["A"].width = 70
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
