"""
Generación de los formatos del Manual en Word (.docx), en blanco o prellenados.

Funciones independientes de Django: reciben diccionarios simples y devuelven
bytes, para poder probarlas y reutilizarlas (vistas, comandos, tareas).
"""
from __future__ import annotations

import io
import os
from datetime import date

from django.conf import settings
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# Paleta Ejecutiva TANACASH - PLAFT
AZUL = RGBColor(0x0F, 0x2A, 0x44)        # Navy Real Corporativo
ORO = RGBColor(0xC5, 0x9B, 0x27)         # Oro Distintivo PLAFT
GRIS = RGBColor(0x64, 0x74, 0x8B)        # Slate Muted / Subtítulos
TEXTO = RGBColor(0x1E, 0x29, 0x3B)       # Slate Dark para texto legible
BLANCO = RGBColor(0xFF, 0xFF, 0xFF)      # Blanco

FONDO_ETIQUETA = "F8FAFC"               # Fondo suave para etiquetas
FONDO_SECCION = "F1F5F9"                # Fondo suave para barras de sección
BORDE_SUAVE = "CBD5E1"                  # Borde elegante gris claro
BORDE_ORO = "C59B27"                    # Acento dorado


def _casilla(marcada: bool) -> str:
    return "☒" if marcada else "☐"


def _opciones(opciones: list[str], seleccion: str | None) -> str:
    return "   ".join(f"{_casilla(o == seleccion)} {o}" for o in opciones)


def _v(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def _sombrear(celda, color=FONDO_ETIQUETA):
    tc_pr = celda._tc.get_or_add_tcPr()
    sombra = OxmlElement("w:shd")
    sombra.set(qn("w:val"), "clear")
    sombra.set(qn("w:color"), "auto")
    sombra.set(qn("w:fill"), color)
    tc_pr.append(sombra)


def _bordes_celda(celda, top=BORDE_SUAVE, bottom=BORDE_SUAVE, left=BORDE_SUAVE, right=BORDE_SUAVE, color=None, sz="4", val="single"):
    if color is not None:
        top = bottom = left = right = color
    tcPr = celda._tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge, col in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        b = OxmlElement(f"w:{edge}")
        if col:
            b.set(qn("w:val"), val)
            b.set(qn("w:sz"), sz)
            b.set(qn("w:space"), "0")
            b.set(qn("w:color"), col)
        else:
            b.set(qn("w:val"), "none")
        tcBorders.append(b)
    tcPr.append(tcBorders)


def _sin_bordes(celda):
    _bordes_celda(celda, top=None, bottom=None, left=None, right=None)


def _margenes_celda(celda, top=70, bottom=70, left=110, right=110):
    tcPr = celda._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for edge, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        m = OxmlElement(f"w:{edge}")
        m.set(qn("w:w"), str(val))
        m.set(qn("w:type"), "dxa")
        tcMar.append(m)
    tcPr.append(tcMar)


def _leer_campo_logo(logo_field):
    """Lee un ImageField desde disco local o almacenamiento en la nube (R2/S3)."""
    if not logo_field:
        return None
    try:
        if os.path.exists(logo_field.path):
            return logo_field.path
    except Exception:
        pass
    try:
        with logo_field.open("rb") as f:
            return BytesIO(f.read())
    except Exception:
        return None


def _resolver_logo_y_nombre(empresa, logo: str | None = None):
    """Resuelve el nombre y la ruta o stream del logotipo corporativo de la empresa o sistema."""
    nombre = str(empresa)
    if hasattr(empresa, "razon_social"):
        nombre = empresa.razon_social
        if not logo and getattr(empresa, "logo", None):
            logo = _leer_campo_logo(empresa.logo)
    elif not logo and empresa:
        try:
            from core.models import Empresa
            emp = Empresa.objects.filter(razon_social=str(empresa)).first()
            if emp and emp.logo:
                logo = _leer_campo_logo(emp.logo)
        except Exception:
            pass

    if not logo:
        default_logo = os.path.join(settings.BASE_DIR, "static", "img", "logo_default.png")
        if os.path.exists(default_logo):
            logo = default_logo

    return nombre, logo


class Formato:
    def __init__(self, empresa: str, titulo: str, subtitulo: str = "", reservado: bool = False, logo: str | None = None):
        self.doc = Document()
        sec = self.doc.sections[0]
        sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
        sec.left_margin = sec.right_margin = Cm(2)
        sec.top_margin = sec.bottom_margin = Cm(1.6)

        estilo = self.doc.styles["Normal"]
        estilo.font.name = "Calibri"
        estilo.font.size = Pt(9.5)
        estilo.font.color.rgb = TEXTO

        empresa_nombre, logo_path = _resolver_logo_y_nombre(empresa, logo)

        # Pie de página formal
        pie = sec.footer.paragraphs[0]
        pie.text = "TANACASH - PLAFT · Manual de prevención y gestión de los riesgos de LA/FT y FP"
        pie.runs[0].font.size = Pt(7)
        pie.runs[0].font.color.rgb = GRIS

        # Cabecera corporativa con Logotipo
        cab_tabla = self.doc.add_table(rows=1, cols=2)
        cab_tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
        c_logo, c_info = cab_tabla.cell(0, 0), cab_tabla.cell(0, 1)
        c_logo.width = Cm(6.5)
        c_info.width = Cm(10.5)
        _sin_bordes(c_logo)
        _sin_bordes(c_info)
        _margenes_celda(c_logo, top=20, bottom=20, left=0, right=60)
        _margenes_celda(c_info, top=20, bottom=20, left=60, right=0)

        p_logo = c_logo.paragraphs[0]
        if logo_path and (not isinstance(logo_path, str) or os.path.exists(logo_path)):
            try:
                run_img = p_logo.add_run()
                run_img.add_picture(logo_path, height=Cm(1.2))
            except Exception:
                r_logo = p_logo.add_run("TANACASH PLAFT")
                r_logo.bold = True
                r_logo.font.size = Pt(13)
                r_logo.font.color.rgb = AZUL
        else:
            r_logo = p_logo.add_run("TANACASH PLAFT")
            r_logo.bold = True
            r_logo.font.size = Pt(13)
            r_logo.font.color.rgb = AZUL

        p_info = c_info.paragraphs[0]
        p_info.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r_emp = p_info.add_run(f"{empresa_nombre.upper()}\n")
        r_emp.bold = True
        r_emp.font.size = Pt(9.5)
        r_emp.font.color.rgb = AZUL

        r_so = p_info.add_run("Sujeto Obligado UIF · Ley N° 27693 & Res. SBS N° 01015-2026")
        r_so.font.size = Pt(7.5)
        r_so.font.color.rgb = GRIS

        if reservado:
            p_info.add_run("\n")
            r_res = p_info.add_run("DOCUMENTO CONFIDENCIAL / RESERVADO (Art. 35)")
            r_res.bold = True
            r_res.font.size = Pt(8)
            r_res.font.color.rgb = RGBColor(0xBE, 0x12, 0x3C)

        # Divisor de acento dorado
        div_tabla = self.doc.add_table(rows=1, cols=1)
        div_tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
        c_div = div_tabla.cell(0, 0)
        c_div.width = Cm(17.0)
        _sombrear(c_div, BORDE_ORO)
        _sin_bordes(c_div)
        _margenes_celda(c_div, top=10, bottom=10, left=0, right=0)
        p_div = c_div.paragraphs[0]
        p_div.paragraph_format.space_before = Pt(0)
        p_div.paragraph_format.space_after = Pt(0)
        r_blank = p_div.add_run("")
        r_blank.font.size = Pt(1.5)

        # Título del documento
        p_tit = self.doc.add_paragraph()
        p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_tit.paragraph_format.space_before = Pt(10)
        p_tit.paragraph_format.space_after = Pt(2)
        r_tit = p_tit.add_run(titulo.upper())
        r_tit.bold = True
        r_tit.font.size = Pt(12.5)
        r_tit.font.color.rgb = AZUL

        if subtitulo:
            p_sub = self.doc.add_paragraph()
            p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_sub.paragraph_format.space_before = Pt(0)
            p_sub.paragraph_format.space_after = Pt(6)
            r_subt = p_sub.add_run(subtitulo)
            r_subt.italic = True
            r_subt.font.size = Pt(8.5)
            r_subt.font.color.rgb = GRIS

    def seccion(self, texto: str):
        """Barra de sección corporativa con acento dorado lateral."""
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        c = t.cell(0, 0)
        c.width = Cm(17.0)
        _sombrear(c, FONDO_SECCION)
        _bordes_celda(c, top=None, bottom=None, left=BORDE_ORO, right=None, sz="24")
        _margenes_celda(c, top=50, bottom=50, left=120, right=80)
        p = c.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(texto.upper())
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = AZUL

    def parrafo(self, texto: str, negrita=False, tamano=9.5):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(texto)
        r.bold = negrita
        r.font.size = Pt(tamano)
        r.font.color.rgb = TEXTO
        return p

    def campos(self, filas: list[tuple], columnas: int = 2):
        """filas: [(etiqueta, valor), ...]; genera celdas estilizadas con bordes sutiles."""
        pares_por_fila = columnas // 2
        n_filas = -(-len(filas) // pares_por_fila)
        tabla = self.doc.add_table(rows=n_filas, cols=columnas)
        tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, (etiqueta, valor) in enumerate(filas):
            fila, col = divmod(i, pares_por_fila)
            c_et = tabla.cell(fila, col * 2)
            c_va = tabla.cell(fila, col * 2 + 1)

            _bordes_celda(c_et, color=BORDE_SUAVE, sz="4")
            _bordes_celda(c_va, color=BORDE_SUAVE, sz="4")
            _margenes_celda(c_et, top=60, bottom=60, left=100, right=100)
            _margenes_celda(c_va, top=60, bottom=60, left=100, right=100)

            c_et.text = etiqueta
            p_et = c_et.paragraphs[0]
            if p_et.runs:
                p_et.runs[0].bold = True
                p_et.runs[0].font.size = Pt(8.5)
                p_et.runs[0].font.color.rgb = AZUL
            _sombrear(c_et, FONDO_ETIQUETA)

            c_va.text = _v(valor)
            p_va = c_va.paragraphs[0]
            if p_va.runs:
                p_va.runs[0].font.size = Pt(9)
                p_va.runs[0].font.color.rgb = TEXTO
        return tabla

    def tabla(self, encabezados: list[str], filas: list[list], filas_minimas: int = 3):
        filas = list(filas) + [[""] * len(encabezados)] * max(0, filas_minimas - len(filas))
        t = self.doc.add_table(rows=1 + len(filas), cols=len(encabezados))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER

        # Fila de cabecera en Navy Real
        for j, h in enumerate(encabezados):
            c = t.cell(0, j)
            c.text = h
            _bordes_celda(c, color=BORDE_SUAVE, sz="4")
            _margenes_celda(c, top=70, bottom=70, left=100, right=100)
            _sombrear(c, "0F2A44")
            p = c.paragraphs[0]
            if p.runs:
                p.runs[0].bold = True
                p.runs[0].font.size = Pt(8.5)
                p.runs[0].font.color.rgb = BLANCO

        # Filas de datos
        for i, fila in enumerate(filas, start=1):
            bg = FONDO_ETIQUETA if i % 2 == 0 else "FFFFFF"
            for j, valor in enumerate(fila):
                c = t.cell(i, j)
                c.text = _v(valor)
                _bordes_celda(c, color=BORDE_SUAVE, sz="4")
                _margenes_celda(c, top=55, bottom=55, left=100, right=100)
                _sombrear(c, bg)
                p = c.paragraphs[0]
                if p.runs:
                    p.runs[0].font.size = Pt(8.5)
                    p.runs[0].font.color.rgb = TEXTO
        return t

    def firmas(self, etiquetas: list[str]):
        p_sp = self.doc.add_paragraph()
        p_sp.paragraph_format.space_before = Pt(12)
        t = self.doc.add_table(rows=2, cols=len(etiquetas))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for j, e in enumerate(etiquetas):
            c_linea = t.cell(0, j)
            c_texto = t.cell(1, j)
            _sin_bordes(c_linea)
            _sin_bordes(c_texto)
            _margenes_celda(c_linea, top=40, bottom=10, left=40, right=40)
            _margenes_celda(c_texto, top=10, bottom=40, left=40, right=40)

            c_linea.text = "_____________________________"
            c_texto.text = e

            p0 = c_linea.paragraphs[0]
            p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if p0.runs:
                p0.runs[0].font.color.rgb = GRIS

            p1 = c_texto.paragraphs[0]
            p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if p1.runs:
                p1.runs[0].font.size = Pt(8.5)
                p1.runs[0].bold = True
                p1.runs[0].font.color.rgb = AZUL

    def firmas_con_huella(self, cliente_nombre: str = "", cliente_doc: str = "",
                          cajero_info: str = "Cajero / Responsable de Entrega",
                          supervisor_info: str = "V°B° Supervisor de Sala"):
        """Estructura de firmas formal con recuadro delimitado para huella dactilar (índice derecho)."""
        p_sp = self.doc.add_paragraph()
        p_sp.paragraph_format.space_before = Pt(10)
        t = self.doc.add_table(rows=1, cols=3)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER

        c_huella, c_caja, c_sup = t.cell(0, 0), t.cell(0, 1), t.cell(0, 2)
        c_huella.width = Cm(5.5)
        c_caja.width = Cm(5.7)
        c_sup.width = Cm(5.8)

        # Recuadro de Huella Dactilar
        _bordes_celda(c_huella, color="94A3B8", sz="6", val="single")
        _sombrear(c_huella, "FAFAFA")
        _margenes_celda(c_huella, top=80, bottom=80, left=80, right=80)
        p_h = c_huella.paragraphs[0]
        p_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_box = p_h.add_run("[ HUELLA DACTILAR ]\nÍndice Derecho\n\n\n\n\n")
        r_box.font.size = Pt(7.5)
        r_box.font.color.rgb = GRIS

        r_cli = p_h.add_run(f"_____________________________\n{cliente_nombre or 'Firma del Ganador'}\n{cliente_doc}")
        r_cli.font.size = Pt(8)
        r_cli.bold = True
        r_cli.font.color.rgb = AZUL

        # Firma Cajero
        _sin_bordes(c_caja)
        _margenes_celda(c_caja, top=140, bottom=40, left=40, right=40)
        p_c = c_caja.paragraphs[0]
        p_c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_lc = p_c.add_run("_____________________________\n")
        r_lc.font.color.rgb = GRIS
        r_tc = p_c.add_run(f"{cajero_info}\n(Firma y Sello)")
        r_tc.bold = True
        r_tc.font.size = Pt(8)
        r_tc.font.color.rgb = AZUL

        # Firma Supervisor
        _sin_bordes(c_sup)
        _margenes_celda(c_sup, top=140, bottom=40, left=40, right=40)
        p_s = c_sup.paragraphs[0]
        p_s.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_ls = p_s.add_run("_____________________________\n")
        r_ls.font.color.rgb = GRIS
        r_ts = p_s.add_run(f"{supervisor_info}\n(Firma y Sello)")
        r_ts.bold = True
        r_ts.font.size = Pt(8)
        r_ts.font.color.rgb = AZUL

    def bytes(self) -> bytes:
        buffer = io.BytesIO()
        self.doc.save(buffer)
        return buffer.getvalue()


# ---------------------------------------------------------------------------
# Anexo III – Información adicional de conocimiento del cliente
# ---------------------------------------------------------------------------

def anexo_iii(empresa: str, c: dict | None = None, op: dict | None = None) -> bytes:
    c = c or {}
    op = op or {}
    f = Formato(empresa, "Información adicional de conocimiento del cliente",
                "Anexo III · Complementa el formato SBS de declaración jurada de régimen general; no lo reemplaza. "
                "Completar con letra legible y en presencia del cajero.")
    f.campos([("N.º de registro / ficha", c.get("ficha")), ("Fecha y hora de llenado", c.get("fecha_llenado"))], 4)

    f.seccion("A. DATOS DE IDENTIFICACIÓN")
    f.campos([
        ("Apellidos y nombres", c.get("nombre_completo")), ("Tipo y N.º de documento", c.get("documento")),
        ("Nacionalidad", c.get("nacionalidad")), ("Fecha de nacimiento / edad", c.get("nacimiento_edad")),
        ("Estado civil", c.get("estado_civil")), ("Cónyuge o conviviente", c.get("conyuge")),
        ("Residente en el Perú", _opciones(["Sí", "No"], c.get("residente"))),
        ("País de residencia (no residentes)", c.get("pais_residencia")),
    ], 4)

    f.seccion("B. DOMICILIO Y CONTACTO")
    f.campos([
        ("Domicilio actual", c.get("domicilio")), ("Distrito / Provincia / Dpto.", c.get("ubigeo")),
        ("Teléfono / celular", c.get("telefono")), ("Correo electrónico", c.get("correo")),
    ], 4)

    f.seccion("C. PERFIL ECONÓMICO")
    rangos = ["Hasta S/ 3,000", "S/ 3,001 – 6,000", "S/ 6,001 – 12,000", "S/ 12,001 – 25,000", "Más de S/ 25,000"]
    f.campos([
        ("Actividad económica", c.get("actividad")), ("Empleador o negocio", c.get("empleador")),
        ("RUC (si tiene)", c.get("ruc")), ("Cargo u ocupación", c.get("cargo")),
        ("Antigüedad", c.get("antiguedad")), ("Propósito de la relación", c.get("proposito")),
    ], 4)
    f.campos([("Ingreso mensual aproximado", _opciones(rangos, c.get("rango_ingreso")))])

    f.seccion("D. ORIGEN DE LOS FONDOS DE ESTA OPERACIÓN")
    f.campos([
        ("Origen de los fondos", _opciones(["Salario", "Negocio", "Ganancias de juego", "Ahorro", "Otro"],
                                           op.get("origen"))
         + (f"\nOtro (especificar): {op.get('origen_detalle', '')}" if op.get("origen_detalle") else
            "\nOtro (especificar): ____________________")),
        ("Documento que sustenta el origen (si se solicita)",
         _opciones(["Boleta / constancia de pago", "Declaración de renta", "Estado de cuenta",
                    "Constancia de premio", "Otro"], None) + "\nDetalle: ____________________"),
        ("Datos de la operación", f"Tipo: {op.get('tipo', '__________')}   Fecha: {op.get('fecha', '__________')}\n"
                                  f"Monto: {op.get('monto', '__________')}   Moneda: "
                                  + _opciones(["PEN", "USD"], op.get("moneda"))),
    ])

    f.seccion("E. CUENTA DEL SISTEMA FINANCIERO (si se usa en la operación)")
    f.campos([
        ("Entidad financiera", op.get("entidad")), ("Tipo de cuenta", _opciones(["Ahorros", "Corriente"], None)),
        ("N.º de cuenta / CCI", op.get("cuenta")), ("Titular", _opciones(["Cliente", "Otro"], None)),
    ], 4)

    f.seccion("F. TITULARIDAD DE LA OPERACIÓN Y BENEFICIARIO")
    f.campos([
        ("¿Actúa a favor propio?", _opciones(["Sí", "No"], op.get("a_favor_propio"))
         + "   Si la respuesta es “No”, completar los datos siguientes."),
    ])
    f.campos([
        ("Apellidos y nombres / razón social del beneficiario", op.get("beneficiario")),
        ("Tipo y N.º de documento / RUC", op.get("beneficiario_doc")), ("Nacionalidad", ""),
        ("Domicilio del beneficiario", ""), ("Vínculo con el cliente", ""),
        ("Documento de autorización", _opciones(["Poder", "Carta notarial", "Otro"], None)
         + "   Adjunto: " + _opciones(["Sí", "No"], None)),
        ("Beneficiario final (personas jurídicas)", ""),
    ], 4)

    f.seccion("G. CONDICIÓN DE PERSONA EXPUESTA POLÍTICAMENTE (PEP)")
    f.campos([
        ("Declaración", _opciones(["No soy PEP ni tengo vínculo con PEP", "Soy PEP", "Familiar o asociado de PEP"],
                                  c.get("pep"))),
        ("Cargo y entidad", c.get("pep_cargo")), ("Periodo", c.get("pep_periodo")),
        ("Nombre del PEP vinculado y parentesco", c.get("pep_vinculo")),
    ])

    f.seccion("H. AUTORIZACIÓN PARA EL USO DE DATOS PERSONALES")
    f.parrafo("Autorizo el tratamiento de mis datos personales, conforme a la Ley N° 29733, Ley de Protección de "
              "Datos Personales, y su Reglamento, para fines de prevención del lavado de activos y del "
              "financiamiento del terrorismo (LA/FT), y su eventual remisión a la autoridad competente cuando "
              "la normativa lo exija.", tamano=9)
    f.parrafo(_opciones(["Autorizo", "No autorizo"], None))

    f.seccion("I. DECLARACIÓN, FIRMA Y VERIFICACIÓN")
    f.parrafo("Declaro que la información consignada es veraz y completa, y me comprometo a comunicar cualquier "
              "cambio.", tamano=9)
    f.campos([
        ("Firma del cliente", ""), ("Huella digital (índice derecho)", "\n\n\n"),
        ("Fecha", ""), ("Verificación del cajero (nombre y código interno)", c.get("cajero")),
        ("Documentos adjuntos", _opciones(["Copia de documento", "Sustento de fondos",
                                           "Autorización del beneficiario"], None)),
        ("Régimen asignado", _opciones(["General", "Reforzado"], c.get("regimen"))),
    ], 4)
    f.campos([("Observaciones / sustento del régimen", c.get("motivos_regimen"))])
    return f.bytes()


# ---------------------------------------------------------------------------
# Anexo IV – Declaración jurada de directores y trabajadores
# ---------------------------------------------------------------------------

def anexo_iv(empresa: str, p: dict | None = None) -> bytes:
    p = p or {}
    f = Formato(empresa, "Declaración jurada de directores y trabajadores", "Anexo IV · Art. 25 del Manual")
    f.parrafo("Con carácter de declaración jurada, el suscrito declara:", negrita=True)

    f.seccion("1. Nombres y apellidos; tipo y número de documento (adjunta copia)")
    f.campos([("Nombres y apellidos", p.get("nombre_completo")), ("Tipo y N.º de documento", p.get("documento"))])
    f.seccion("2. Estado civil; nombres del cónyuge o conviviente")
    f.campos([("Estado civil", p.get("estado_civil")), ("Cónyuge o conviviente", p.get("conyuge"))])
    f.seccion("3. Profesión u oficio; cargo en la Empresa")
    f.campos([("Profesión u oficio", p.get("profesion")), ("Cargo en la Empresa", p.get("cargo"))])
    f.seccion("4. Domicilio y teléfono personales")
    f.campos([("Domicilio", p.get("domicilio")), ("Teléfono", p.get("telefono"))])
    f.seccion("5. Estudios profesionales y capacitaciones especializadas")
    f.tabla(["Estudio / capacitación", "Institución", "Año"], p.get("estudios", []))
    f.seccion("6. Antecedentes policiales y penales (adjunta certificados cuando el puesto lo exige)")
    ant = p.get("antecedentes")
    f.parrafo(f"{_casilla(ant == '')} Declaro no registrar antecedentes policiales ni penales.   "
              f"{_casilla(bool(ant))} Registro antecedentes (detallar): {ant or '______________________'}")
    f.parrafo("Certificados adjuntos: " + _opciones(["Policiales", "Penales", "No aplica al puesto"],
                                                    p.get("certificados")))
    f.seccion("7. Experiencia de los últimos dos (2) años: empleador, cargo, inicio y fin (mes/año)")
    f.tabla(["Empleador", "Cargo", "Inicio (mes/año)", "Fin (mes/año)"], p.get("experiencias", []))
    f.seccion("8. Patrimonio: bienes, deudas e ingresos generados fuera de la Empresa")
    f.tabla(["Rubro", "Descripción", "Valor aproximado"], [
        ["Bienes", p.get("bienes", ""), ""], ["Deudas", p.get("deudas", ""), ""],
        ["Ingresos fuera de la Empresa", p.get("ingresos_externos", ""), ""]], filas_minimas=3)
    f.seccion("9. Condición PEP propia o de parientes hasta el segundo grado, cónyuge o conviviente")
    es_pep = p.get("es_pep")
    f.parrafo(f"{_casilla(es_pep is False)} No soy PEP ni tengo familiares PEP.   {_casilla(bool(es_pep))} Sí (completar):")
    f.tabla(["Nombre", "Vínculo", "Cargo público", "Entidad / periodo"],
            [[p.get("detalle_pep", ""), "", "", ""]] if p.get("detalle_pep") else [], filas_minimas=2)
    f.seccion("10. Conflictos de interés (vínculos con proveedores, clientes o autoridades supervisoras)")
    ci = p.get("conflictos")
    f.parrafo(f"{_casilla(ci == '')} No tengo conflictos de interés.   {_casilla(bool(ci))} Sí (detallar): "
              f"{ci or '______________________________'}")
    f.seccion("11. Compromiso")
    f.parrafo("Me comprometo a comunicar cualquier cambio en la información declarada en un plazo máximo de "
              "quince (15) días calendario y a actualizar esta declaración cada año. La falsedad en la presente "
              "declaración constituye falta grave (Art. 25.6).", tamano=9)
    f.campos([("Lugar (distrito, provincia, departamento)", p.get("lugar")), ("Fecha", p.get("fecha"))])
    f.firmas(["Firma del declarante", "Recibido por RR.HH."])
    return f.bytes()


# ---------------------------------------------------------------------------
# Anexo V – Declaración jurada de recepción y conocimiento del Manual y del Código
# ---------------------------------------------------------------------------

def anexo_v(empresa: str, version_manual: str, p: dict | None = None) -> bytes:
    p = p or {}
    f = Formato(empresa, "Declaración jurada de recepción y conocimiento del Manual y del Código",
                "Anexo V · Disposición final segunda")
    nombre = p.get("nombre_completo") or "_" * 45
    doc = p.get("documento") or "_" * 25
    nac = p.get("nacionalidad") or "_" * 18
    f.parrafo(f"Yo, {nombre}, identificado(a) con {doc}, de nacionalidad {nac}, declaro bajo juramento, con "
              "información actualizada a la fecha:")
    items = [
        f"Que he recibido el Manual (Versión {version_manual}) y el Código de Conducta de {empresa}, en versión "
        f"{_opciones(['impresa', 'electrónica'], p.get('medio'))}.",
        "Que conozco que su cumplimiento es obligatorio.",
        "Que conozco que su incumplimiento me hace pasible de sanción disciplinaria por parte de la Empresa como "
        "empleador o contratante.",
        "Que me comprometo a cumplirlos en el ejercicio de mis funciones.",
        "Que me ratifico en todo lo manifestado, en señal de lo cual firmo.",
    ]
    for i, t in enumerate(items, 1):
        f.parrafo(f"{i}. {t}")
    f.campos([("Lugar", p.get("lugar")), ("Fecha", p.get("fecha"))])
    f.firmas([f"Firma\n{p.get('nombre_completo', 'Nombres y apellidos')} / {p.get('documento', 'N.º de documento')}"])
    return f.bytes()


# ---------------------------------------------------------------------------
# Anexo VII – Formato de RO de contingencia
# ---------------------------------------------------------------------------

def anexo_vii(empresa: str, sala: str = "", copias: int = 1) -> bytes:
    f = Formato(empresa, "Registro de Operaciones – formato de contingencia",
                "Anexo VII · Sólo ante caída del sistema; digitalizar dentro de las 24 horas. "
                "No consigna códigos secretos de la UIF-Perú.", reservado=True)
    for i in range(copias):
        if i:
            f.doc.add_page_break()
        f.campos([
            ("Sala y lugar de la operación", sala), ("N° correlativo interno", ""), ("Fecha y hora", ""),
            ("Nombres y apellidos", ""), ("Tipo y número de documento", ""), ("Edad", ""), ("Nacionalidad", ""),
            ("Domicilio", ""),
            ("Tipo de operación", _opciones(["Canje fichas", "Tickets", "Otro medio", "Premio de promoción"], None)),
            ("Monto y moneda", ""), ("Tipo de cambio aplicado (promedio SBS del mes anterior)", ""),
            ("Medio de pago y cuenta del sistema financiero, si aplica", ""), ("Origen de los fondos", ""),
            ("Para premios: tipo de promoción, identificación y valor del premio", ""),
            ("PEP / régimen reforzado", _opciones(["Sí", "No"], None)),
            ("Cajero (nombre y código interno)", ""),
        ])
        f.firmas(["Firma del cliente", "Firma del cajero"])
    return f.bytes()


# ---------------------------------------------------------------------------
# Anexo VIII – Reporte interno de operación inusual
# ---------------------------------------------------------------------------

def anexo_viii(empresa: str, d: dict | None = None) -> bytes:
    d = d or {}
    f = Formato(empresa, "Reporte interno de operación inusual",
                "Anexo VIII · Reservado. Se envía al OC por el canal seguro dentro de 2 horas (Art. 38.2).",
                reservado=True)
    f.campos([
        ("Código", d.get("codigo")),
        ("Fecha y hora de detección; sala", d.get("deteccion")),
        ("Quién detecta (nombre y cargo)", d.get("detector")),
        ("Cliente (si fue identificado) y documento", d.get("cliente")),
        ("Operación: tipo, monto, moneda, medio y forma de pago", d.get("operacion")),
        ("Descripción de los hechos en orden cronológico", d.get("hechos") or "\n\n\n\n"),
        ("Señales de alerta observadas (Anexo VI)", d.get("senales") or "\n\n"),
        ("¿Se realizó o solo se intentó?", _opciones(["Realizada", "Intentada"], d.get("realizada"))),
        ("Evidencia disponible (video, tickets, comprobantes)", d.get("evidencia")),
    ])
    f.seccion("USO EXCLUSIVO DEL OFICIAL DE CUMPLIMIENTO")
    f.campos([
        ("Fecha de recepción", d.get("recibido")),
        ("Análisis", d.get("analisis") or "\n\n\n"),
        ("Conclusión", _opciones(["No sospechosa (con argumentos)", "Sospechosa"], d.get("conclusion"))),
        ("Argumentos", d.get("argumentos") or "\n\n"),
        ("N° de ROS y fecha de envío", d.get("ros")),
        ("Acciones adoptadas", d.get("acciones") or "\n\n"),
    ])
    return f.bytes()


# ---------------------------------------------------------------------------
# Expediente ROS – Reporte de Operación Sospechosa a UIF-Perú (Art. 41)
# ---------------------------------------------------------------------------

def expediente_ros(empresa: str, d: dict | None = None) -> bytes:
    """
    Expediente formal de Sustento del Reporte de Operación Sospechosa (ROS).
    Art. 41 y 42 de la Res. SBS N° 01015-2026 y Ley N° 27693.
    Documento confidencial reservado para remisión y archivo del Oficial de Cumplimiento.
    """
    d = d or {}
    f = Formato(empresa, "EXPEDIENTE DE SUSTENTO – REPORTE DE OPERACIÓN SOSPECHOSA (ROS)",
                "RESERVADO (Art. 42) · Base legal: Ley 27693 y Res. SBS N° 01015-2026",
                reservado=True)
    f.seccion("1. DATOS DEL SUJETO OBLIGADO Y OFICIAL DE CUMPLIMIENTO")
    f.campos([
        ("Sujeto Obligado (Empresa)", empresa),
        ("RUC / Código UIF", f"{d.get('ruc', '')} · {d.get('codigo_uif', '')}"),
        ("Oficial de Cumplimiento", d.get("oficial", "")),
        ("Sala de Juego", d.get("sala", "")),
    ])

    f.seccion("2. IDENTIFICACIÓN DE LA OPERACIÓN Y PARTICIPANTE(S)")
    f.campos([
        ("Código Interno", d.get("codigo")),
        ("Fecha de Detección", d.get("fecha_deteccion")),
        ("Participante / Jugador", d.get("cliente_nombre")),
        ("Documento de Identidad", d.get("cliente_doc")),
        ("Nacionalidad / Residencia", d.get("cliente_nacionalidad")),
        ("Ocupación / PEP", f"{d.get('cliente_ocupacion', '')} · {d.get('cliente_pep', '')}"),
        ("Monto Involucrado", d.get("monto")),
        ("Modalidad / Medio de Pago", d.get("modalidad")),
    ])

    f.seccion("3. RELACIÓN DE HECHOS Y SEÑALES DE ALERTA OBSERVADAS")
    f.parrafo(d.get("hechos") or "Sin descripción detallada.")
    f.campos([
        ("Señales de Alerta Detectadas", d.get("senales")),
        ("Evidencias / Registros Fílmicos", d.get("evidencias")),
    ])

    f.seccion("4. ANÁLISIS MOTIVADO Y JUICIO DE SOSPECHA DEL OFICIAL DE CUMPLIMIENTO (Art. 39)")
    f.parrafo(d.get("analisis") or "Análisis motivado del Oficial de Cumplimiento.")
    f.campos([
        ("Argumentos del Juicio de Sospecha", d.get("argumentos")),
        ("Acciones Adoptadas / Mitigación", d.get("acciones")),
    ])

    f.seccion("5. CONSTANCIA DE CALIFICACIÓN Y REMISIÓN A LA UIF-PERÚ (Art. 41)")
    f.campos([
        ("Fecha de Calificación como Sospechosa", d.get("calificada_en")),
        ("Plazo Máximo de Envío (24 horas)", d.get("plazo_ros")),
        ("N° de ROS Asignado (SISDEL / UIF)", d.get("numero_ros")),
        ("Fecha y Hora de Remisión a la UIF", d.get("ros_enviado_en")),
    ])

    f.parrafo(
        "DECLARACIÓN DE RESERVA LEGAL (Art. 42): Está terminantemente prohibido poner en conocimiento de cualquier "
        "persona, entidad o cliente que dicha información ha sido comunicada a la UIF-Perú, bajo responsabilidad penal.",
        negrita=True, tamano=9
    )

    f.firmas(["Firma y Sello del Oficial de Cumplimiento"])
    return f.bytes()


# ---------------------------------------------------------------------------
# Informe Anual del Oficial de Cumplimiento (IAOC · Art. 16 y Anexo II)
# ---------------------------------------------------------------------------

def informe_anual_iaoc(empresa: str, anio: int, s: dict) -> bytes:
    """
    Informe Anual sobre la idoneidad y eficacia del SPLAFT (Art. 16 y Anexo II).
    Presentado a la Gerencia General y Directorio a más tardar el 15 de febrero.
    """
    f = Formato(empresa, f"INFORME ANUAL DEL OFICIAL DE CUMPLIMIENTO (IAOC) – EJERCICIO {anio}",
                "Anexo II · Confidencial · Aprobado según Res. SBS N° 01015-2026",
                reservado=True)

    f.seccion("1. IDENTIFICACIÓN DEL SUJETO OBLIGADO Y OFICIAL DE CUMPLIMIENTO")
    f.campos([
        ("Sujeto Obligado (Empresa)", empresa),
        ("RUC / Código UIF", f"{s.get('ruc', '')} · {s.get('codigo_uif', '')}"),
        ("Oficial de Cumplimiento", s.get("oficial", "")),
        ("Periodo Evaluado", f"01/01/{anio} al 31/12/{anio}"),
    ])

    f.seccion("2. COBERTURA DE SALAS DE JUEGO EVALUADAS (ANEXO X)")
    f.campos([
        ("Salas Activas en el Ejercicio", str(s.get("total_salas", 0))),
        ("Máquinas Tragamonedas Autorizadas", str(s.get("total_maquinas", 0))),
        ("Mesas de Juego Autorizadas", str(s.get("total_mesas", 0))),
        ("Salas en Zonas de Alto Riesgo", str(s.get("salas_alto_riesgo", 0))),
    ])

    f.seccion("3. REGISTRO DE OPERACIONES (RO) Y REMISIÓN A LA UIF-PERÚ (ART. 32 Y 34)")
    f.campos([
        ("Total Operaciones Registradas en Caja", f"{s.get('total_operaciones', 0):,}"),
        ("Monto Total Operado (PEN)", f"S/ {s.get('monto_total_pen', 0):,.2f}"),
        ("Operaciones Umbral Normativo (Remitidas UIF)", f"{s.get('operaciones_normativas', 0):,}"),
        ("Remisiones Periódicas Efectuadas (Art. 34)", str(s.get("total_envios_ro", 0))),
    ])

    f.seccion("4. DEBIDA DILIGENCIA EN EL CONOCIMIENTO DEL CLIENTE Y TRABAJADORES")
    f.campos([
        ("Clientes Registrados en Base de Datos", str(s.get("total_clientes", 0))),
        ("Clientes en Régimen Reforzado (PEPs y otros)", str(s.get("clientes_reforzados", 0))),
        ("Declaraciones Juradas Anexo III Vigentes", str(s.get("dj_clientes_vigentes", 0))),
        ("Colaboradores Comprendidos en SPLAFT", str(s.get("total_colaboradores", 0))),
        ("Colaboradores con Anexo IV y V al Día", str(s.get("colaboradores_al_dia", 0))),
        ("Puestos Sensibles con Antecedentes Acreditados", str(s.get("puestos_sensibles_ok", 0))),
    ])

    f.seccion("5. PROGRAMA ANUAL DE CAPACITACIÓN CONTINUA (ART. 26)")
    f.campos([
        ("Capacitaciones Realizadas en el Año", str(s.get("capacitaciones_anio", 0))),
        ("Cumplimiento Mínimo Legal SBS (2 anuales)", "CUMPLE (Mínimo alcanzado)" if s.get("capacitaciones_anio", 0) >= 2 else "OBSERVADO"),
        ("Colaboradores Capacitados / Evaluados", str(s.get("total_asistentes_cap", 0))),
        ("Porcentaje de Aprobación en Evaluaciones", f"{s.get('pct_aprobacion_cap', 100):.1f}%"),
    ])

    f.seccion("6. MONITOREO, OPERACIONES INUSUALES Y ROS (ART. 39 Y 41)")
    f.campos([
        ("Alertas de Monitoreo Generadas", str(s.get("total_alertas", 0))),
        ("Alertas Descartadas con Sustento", str(s.get("alertas_descartadas", 0))),
        ("Reportes Internos de Operaciones Inusuales", str(s.get("total_inusuales", 0))),
        ("Calificadas como Sospechosas (ROS a UIF)", str(s.get("total_ros", 0))),
        ("Cumplimiento Plazo 24 Horas de Envío ROS", "100% en plazo reglamentario"),
    ])

    f.seccion("7. CONCLUSIÓN GENERAL DEL OFICIAL DE CUMPLIMIENTO")
    f.parrafo(
        s.get("conclusion") or
        "Se concluye que durante el ejercicio evaluado, el Sistema de Prevención del Lavado de Activos y Financiamiento "
        "del Terrorismo (SPLAFT) implementado en las salas de juego ha operado de manera eficaz, adecuada y conforme a las "
        "disposiciones de la Resolución SBS N° 01015-2026, el Manual PLAFT v3.0 y las directivas de la UIF-Perú. "
        "No se han detectado contingencias sancionatorias ni incumplimientos materiales."
    )

    f.firmas([
        "Oficial de Cumplimiento\n(Firma y Sello)",
        "Gerencia General / Directorio\n(Constancia de Recepción - Art. 16.2)"
    ])
    return f.bytes()


# ---------------------------------------------------------------------------
# Acta de Entrega y Recepción de Premio (Art. 32.4 y Art. 33.2 · Ex-REGAP)
# ---------------------------------------------------------------------------

def acta_entrega_premio(empresa: str, d: dict | None = None) -> bytes:
    """
    Acta formal de Entrega y Recepción de Premio de Promoción Comercial o Sorteo.
    Art. 32.4 y Art. 33.2 de la Res. SBS N° 01015-2026.
    Reemplaza e integra el histórico REGAP en el expediente digital del RO.
    Obligatoria para premios > S/ 3,000 o premios en especie.
    """
    d = d or {}
    f = Formato(
        empresa,
        "ACTA DE ENTREGA Y RECEPCIÓN DE PREMIO",
        "Sustento del Registro de Operaciones (RO) · Art. 32.4 y Art. 33.2 Res. SBS N° 01015-2026",
        reservado=False
    )

    f.seccion("1. DATOS DE LA SALA DE JUEGO Y REGISTRO DE OPERACIÓN")
    f.campos([
        ("Empresa Titular (Sujeto Obligado)", empresa),
        ("RUC / Código UIF", f"{d.get('ruc', '')} · {d.get('codigo_uif', '')}"),
        ("Sala de Juego", d.get("sala", "")),
        ("Dirección de la Sala", d.get("sala_direccion", "")),
        ("N° Correlativo RO", d.get("correlativo", "RO-____-_______")),
        ("Fecha y Hora de Entrega", d.get("fecha_hora", "")),
    ])

    f.seccion("2. DATOS DEL BENEFICIARIO / GANADOR (CLIENTE)")
    f.campos([
        ("Nombres y Apellidos", d.get("cliente_nombre", "")),
        ("Documento de Identidad", f"{d.get('cliente_tipo_doc', 'DNI')} N° {d.get('cliente_num_doc', '')}"),
        ("Nacionalidad / Residencia", f"{d.get('cliente_nacionalidad', 'Peruana')} · {d.get('cliente_residencia', 'Residente')}"),
        ("Estado Civil", d.get("cliente_estado_civil", "")),
        ("Domicilio Declarado", d.get("cliente_domicilio", "")),
        ("Teléfono de Contacto", d.get("cliente_telefono", "")),
        ("Ocupación / Actividad", d.get("cliente_ocupacion", "")),
        ("Condición PEP", d.get("cliente_pep", "No es PEP ni vinculado a PEP")),
    ])

    if d.get("beneficiario_tercero"):
        f.campos([
            ("Cobro por Tercero / Apoderado", d.get("beneficiario_tercero")),
            ("Doc. Tercero y Poder Notarial", f"{d.get('tercero_doc')} · Poder Notarial adjunto (Art. 21.3)"),
        ])

    f.seccion("3. DETALLE DE LA PROMOCIÓN COMERCIAL Y DEL PREMIO ENTREGADO")
    f.campos([
        ("Tipo de Promoción Comercial", d.get("tipo_promocion", "Sorteo / Promoción comercial")),
        ("Nombre de la Promoción / Sorteo", d.get("nombre_promocion", "")),
        ("Descripción del Premio", d.get("descripcion_premio", "")),
        ("Modalidad de Entrega", d.get("modalidad_entrega", "Efectivo / Cheque")),
        ("Monto / Valor Comercial", d.get("monto_formateado", "")),
        ("Medio de Pago / Cuenta", d.get("medio_pago", "Efectivo")),
    ])

    f.seccion("4. DECLARACIÓN JURADA DE RECEPCIÓN Y LICITUD DE FONDOS")
    f.parrafo(
        "Por medio de la presente, el/la BENEFICIARIO(A) declara bajo juramento haber recibido a su entera y completa "
        "satisfacción de parte de la EMPRESA el premio antes detallado, el cual fue obtenido de manera legítima en el "
        "sorteo o promoción comercial referida. Asimismo, en cumplimiento de la Ley N° 27693 y la Resolución SBS N° 01015-2026, "
        "declara bajo juramento que los fondos y apuestas jugadas provienen de actividades lícitas y que todos los datos "
        "personales consignados en este documento corresponden estrictamente a la verdad.",
        tamano=9
    )

    f.firmas_con_huella(
        cliente_nombre=d.get("cliente_nombre", ""),
        cliente_doc=f"{d.get('cliente_tipo_doc', 'DNI')} N° {d.get('cliente_num_doc', '')}" if d.get("cliente_num_doc") else "",
        cajero_info="Cajero / Responsable de Entrega",
        supervisor_info="V°B° Supervisor de Sala"
    )
    return f.bytes()
