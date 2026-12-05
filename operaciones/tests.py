from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from clientes.models import Cliente, DeclaracionCliente, TipoDJCliente
from core import reglas
from core.models import ListaVigilancia, ParametroMensual, Rol, Sala, Usuario

from . import services
from .models import Alerta, EstadoOperacion, Operacion, TipoAlerta

PDF = b"%PDF-1.4\n%prueba\n"


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.sala = Sala.objects.create(nombre="Sala 1", direccion="x", distrito="Miraflores", provincia="Lima",
                                       departamento="Lima", tipo="AMBOS")
        cls.oc = Usuario.objects.create_user("oc", password="x", rol=Rol.OFICIAL)
        cls.cajero = Usuario.objects.create_user("caj", password="x", rol=Rol.CAJERO, sala=cls.sala,
                                                 codigo_interno="C1")
        cls.sup = Usuario.objects.create_user("sup", password="x", rol=Rol.SUPERVISOR, sala=cls.sala)
        cls.gg = Usuario.objects.create_user("gg", password="x", rol=Rol.GERENCIA)
        ParametroMensual.objects.create(periodo=reglas.periodo_de(timezone.localdate()),
                                        tipo_cambio_promedio=Decimal("3.75"), registrado_por=cls.oc)

    def cliente(self, **kw):
        datos = dict(tipo_documento="DNI", numero_documento=kw.pop("doc", "12345678"), apellido_paterno="Pérez",
                     nombres="Juan", fecha_nacimiento=date(1980, 1, 1), estado_civil="SOLTERO", domicilio="Av 1",
                     telefono="999", ocupacion="Comerciante", creado_por=self.oc)
        datos.update(kw)
        return Cliente.objects.create(**datos)

    def op(self, cliente, monto, tipo="CANJE", **kw):
        o = Operacion(tipo=tipo, modalidad="FICHAS_DINERO" if tipo == "CANJE" else "PREMIO", sala=self.sala,
                      lugar="Caja 1", cliente=cliente, monto=Decimal(monto), moneda=kw.pop("moneda", "PEN"),
                      origen_fondos="GANANCIAS" if tipo == "CANJE" else "PREMIO", fecha_hora=timezone.now(), **kw)
        if tipo == "PREMIO":
            o.tipo_promocion, o.descripcion_premio = "SORTEO", "TV 55"
        return services.registrar_operacion(o, self.cajero)


class RegistroTests(Base):
    def test_operacion_simple_registrada_con_fotografia_del_cliente(self):
        c = self.cliente()
        o = self.op(c, "3500")
        self.assertEqual(o.estado, EstadoOperacion.REGISTRADA)
        self.assertTrue(o.correlativo.startswith("RO-"))
        self.assertEqual(o.cliente_edad, c.edad())
        self.assertTrue(o.supera_umbral_interno)
        self.assertFalse(o.supera_umbral_normativo)  # 3,500 < 2,500 × 3.75
        self.assertTrue(Alerta.objects.filter(operacion=o, tipo=TipoAlerta.DJ_NO_VIGENTE).exists())

    def test_umbral_normativo_y_usd(self):
        o = self.op(self.cliente(), "2500", moneda="USD")
        self.assertEqual(o.monto_pen, Decimal("9375.00"))
        self.assertTrue(o.supera_umbral_normativo)

    def test_acumulado_diario(self):
        c = self.cliente()
        self.op(c, "1500")
        o = self.op(c, "1600")
        self.assertEqual(o.acumulado_dia_pen, Decimal("3100.00"))
        self.assertTrue(o.supera_umbral_interno)
        self.assertTrue(Alerta.objects.filter(operacion=o, tipo=TipoAlerta.ACUMULADO).exists())

    def test_premio_siempre_registrable_y_acta(self):
        o = self.op(self.cliente(), "100", tipo="PREMIO", premio_en_especie=True)
        self.assertTrue(o.supera_umbral_normativo)
        self.assertTrue(o.requiere_acta)

    def test_monto_alto_retiene(self):
        o = self.op(self.cliente(), "15000")
        self.assertEqual(o.estado, EstadoOperacion.PENDIENTE)

    def test_pep_retenido_hasta_aprobacion_gg(self):
        c = self.cliente(condicion_pep="PEP", pep_cargo="Alcalde", pep_institucion="Muni", pep_periodo="2023")
        self.assertTrue(c.es_reforzado)
        o = self.op(c, "3000")
        self.assertEqual(o.estado, EstadoOperacion.PENDIENTE)
        with self.assertRaises(ValidationError):
            services.aprobar_operacion(o, self.sup)
        c.aprobado_por, c.aprobado_en = self.gg, timezone.now()
        c.save()
        o.refresh_from_db()
        services.aprobar_operacion(o, self.sup)
        self.assertEqual(o.estado, EstadoOperacion.REGISTRADA)

    def test_cajero_no_aprueba_su_operacion(self):
        o = self.op(self.cliente(), "20000")
        with self.assertRaises(ValidationError):
            services.aprobar_operacion(o, self.cajero)

    def test_coincidencia_csnu_detiene(self):
        ListaVigilancia.objects.create(tipo_lista="CSNU", nombre="PEREZ JUAN", numero_documento="")
        o = self.op(self.cliente(), "3000")
        self.assertEqual(o.estado, EstadoOperacion.BLOQUEADA)
        services.resolver_coincidencia_csnu(o, self.oc, es_homonimo=True, sustento="Distinta fecha de nacimiento")
        self.assertEqual(o.estado, EstadoOperacion.REGISTRADA)

    def test_fraccionamiento(self):
        c = self.cliente()
        self.op(c, "2600")
        o = self.op(c, "2900")
        self.assertTrue(Alerta.objects.filter(operacion=o, tipo=TipoAlerta.FRACCIONAMIENTO).exists())

    def test_menor_de_edad_rechazado(self):
        c = self.cliente()
        Cliente.objects.filter(pk=c.pk).update(fecha_nacimiento=timezone.localdate() - timedelta(days=365 * 17))
        with self.assertRaises(ValidationError):
            self.op(c, "3000")

    def test_sin_tipo_de_cambio_no_registra(self):
        ParametroMensual.objects.all().delete()
        with self.assertRaises(ValidationError):
            self.op(self.cliente(), "3000")


class DeclaracionesTests(Base):
    def test_vigencia_segun_regimen(self):
        c = self.cliente()
        dj = DeclaracionCliente.objects.create(
            cliente=c, tipo=TipoDJCliente.SBS_GENERAL, fecha_firma=timezone.localdate(),
            archivo=SimpleUploadedFile("dj.pdf", PDF), subido_por=self.cajero, sha256="x", nombre_original="dj.pdf")
        self.assertEqual(dj.vigente_hasta, reglas.sumar_meses(timezone.localdate(), 12))
        self.assertTrue(c.dj_vigente)
        c.es_residente, c.pais_residencia = False, "Chile"
        c.save()
        self.assertFalse(c.dj_vigente)  # pasó a reforzado: exige DJ de régimen reforzado

    def test_subida_y_descarga_por_vista(self):
        c = self.cliente()
        self.client.force_login(self.cajero)
        r = self.client.post(reverse("cliente_subir_dj", args=[c.pk]), {
            "tipo": TipoDJCliente.SBS_GENERAL, "fecha_firma": timezone.localdate().isoformat(),
            "archivo": SimpleUploadedFile("firmada.pdf", PDF, content_type="application/pdf")})
        self.assertEqual(r.status_code, 302)
        dj = c.declaraciones.get()
        r = self.client.get(reverse("cliente_dj_descargar", args=[dj.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])

    def test_archivo_falso_rechazado(self):
        c = self.cliente()
        self.client.force_login(self.cajero)
        self.client.post(reverse("cliente_subir_dj", args=[c.pk]), {
            "tipo": TipoDJCliente.SBS_GENERAL, "fecha_firma": timezone.localdate().isoformat(),
            "archivo": SimpleUploadedFile("virus.pdf", b"MZ\x90\x00", content_type="application/pdf")})
        self.assertFalse(c.declaraciones.exists())

    def test_descarga_formatos(self):
        self.client.force_login(self.cajero)
        for codigo in ["anexo-iii", "anexo-iv", "anexo-v", "anexo-vii", "anexo-viii"]:
            r = self.client.get(reverse("descargar_formato", args=[codigo]))
            self.assertEqual(r.status_code, 200, codigo)


class VistasTests(Base):
    def test_paginas_principales_por_rol(self):
        c = self.cliente()
        o = self.op(c, "3500")
        self.client.force_login(self.oc)
        for nombre, args in [("dashboard", []), ("operaciones", []), ("operacion_detalle", [o.pk]),
                             ("clientes", []), ("cliente_detalle", [c.pk]), ("alertas", []), ("inusuales", []),
                             ("envios", []), ("parametros", []), ("salas", []), ("listas", []), ("formatos", []),
                             ("personal", []), ("operacion_nueva", []), ("inusual_nueva", [])]:
            r = self.client.get(reverse(nombre, args=args))
            self.assertEqual(r.status_code, 200, nombre)
        r = self.client.get(reverse("operaciones_exportar"))
        self.assertEqual(r.status_code, 200)

    def test_cajero_no_ve_inusuales(self):
        self.client.force_login(self.cajero)
        self.assertEqual(self.client.get(reverse("inusuales")).status_code, 403)

    def test_registro_por_formulario(self):
        c = self.cliente()
        self.client.force_login(self.cajero)
        ahora = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(reverse("operacion_nueva") + f"?cliente={c.pk}", {
            "tipo": "CANJE", "modalidad": "FICHAS_DINERO", "fecha_hora": ahora, "sala": self.sala.pk,
            "lugar": "Caja 2", "monto": "4000", "moneda": "PEN", "medio_pago": "EFECTIVO",
            "origen_fondos": "GANANCIAS", "a_favor_propio": "on"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", {}) and r.context["form"].errors)
        self.assertEqual(Operacion.objects.count(), 1)

    def test_operacion_inusual_horas_restantes_ros(self):
        from .models import ConclusionInusual, OperacionInusual
        oi = OperacionInusual.objects.create(
            sala=self.sala,
            detectado_por="Cajero 1",
            cargo_detector="Cajero",
            reportado_por=self.cajero,
            tipo_operacion="CANJE",
            descripcion_hechos="Operación fuera de perfil detectada en sala",
            senales_alerta="Señal de alerta 1",
            conclusion=ConclusionInusual.SOSPECHOSA,
            calificada_en=timezone.now(),
        )
        horas = oi.horas_restantes_ros
        self.assertIsNotNone(horas)
        self.assertGreater(horas, 0)

    def test_procesar_lote_contingencia_con_mapeo(self):
        from .views import procesar_lote_contingencia
        c = self.cliente()
        lote = [
            {
                "sala": self.sala.pk,
                "cliente_tipo_documento": c.tipo_documento,
                "cliente_numero_documento": c.numero_documento,
                "monto": "5000",
                "moneda": "PEN",
                "tipo": "CANJE",
                "modalidad": "TRAGAMONEDAS",
                "medio_pago": "EFECTIVO",
            }
        ]
        creadas, errores = procesar_lote_contingencia(lote, self.cajero)
        self.assertEqual(len(creadas), 1)
        self.assertEqual(len(errores), 0)
        op = Operacion.objects.get(correlativo=creadas[0]["correlativo"])
        self.assertEqual(op.modalidad, "TICKET_DINERO")

    def test_procesar_lote_contingencia_sorteo_con_acta(self):
        from .views import procesar_lote_contingencia
        lote_sorteo = [
            {
                "sala": self.sala.pk,
                "cliente_tipo_documento": "DNI",
                "cliente_numero_documento": "87654321",
                "cliente_nombres": "MARIA",
                "cliente_apellido_paterno": "LOPEZ",
                "monto": "4500",
                "moneda": "PEN",
                "tipo": "PREMIO",
                "tipo_promocion": "SORTEO",
                "nombre_promocion": "Gran Sorteo Nocturno",
                "descripcion_premio": "S/ 4,500 en efectivo",
                "premio_en_especie": False,
                "medio_pago": "EFECTIVO",
            }
        ]
        creadas, errores = procesar_lote_contingencia(lote_sorteo, self.cajero)
        self.assertEqual(len(creadas), 1)
        self.assertEqual(len(errores), 0)
        self.assertTrue(creadas[0]["es_premio"])
        self.assertEqual(creadas[0]["nombre_promocion"], "Gran Sorteo Nocturno")

        op = Operacion.objects.get(correlativo=creadas[0]["correlativo"])
        self.assertEqual(op.tipo, "PREMIO")
        self.assertEqual(op.nombre_promocion, "Gran Sorteo Nocturno")
        self.assertEqual(op.descripcion_premio, "S/ 4,500 en efectivo")
        self.assertEqual(op.origen_fondos, "PREMIO")
        self.assertTrue(op.contingencia)

        # Prueba de subida de acta firmada
        self.client.force_login(self.cajero)
        archivo = SimpleUploadedFile("acta_firmada.pdf", PDF, content_type="application/pdf")
        r = self.client.post(reverse("operacion_subir_acta", args=[op.pk]), {"acta_entrega": archivo})
        self.assertEqual(r.status_code, 302)
        op.refresh_from_db()
        self.assertTrue(bool(op.acta_entrega))

        # Prueba de vista importar contingencia GET (renderizado sin errores)
        resp = self.client.get(reverse("operaciones_importar_contingencia"))
        self.assertEqual(resp.status_code, 200)

    def test_cajero_registra_premio_dia_anterior_con_contingencia(self):
        c = self.cliente()
        self.client.force_login(self.cajero)
        ayer = (timezone.localtime() - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(reverse("operacion_nueva") + f"?cliente={c.pk}", {
            "tipo": "PREMIO",
            "fecha_hora": ayer,
            "sala": self.sala.pk,
            "lugar": "Ánfora",
            "monto": "200",
            "moneda": "PEN",
            "medio_pago": "EFECTIVO",
            "tipo_promocion": "SORTEO",
            "nombre_promocion": "SORTEO DE FIN DE MES",
            "descripcion_premio": "500",
            "a_favor_propio": "on",
            "contingencia": "on",
        })
        self.assertEqual(r.status_code, 302, getattr(r, "context", {}) and r.context["form"].errors)
        op = Operacion.objects.latest("pk")
        self.assertTrue(op.contingencia)
        self.assertEqual(op.tipo, "PREMIO")
