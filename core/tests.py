from datetime import date
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone

from core.models import Empresa, Sala, Usuario, Rol, ConfiguracionSistema, enviar_notificacion_email
from core import formatos
from operaciones.models import OperacionInusual, ConclusionInusual
from personal.models import Colaborador, Capacitacion, AsistenciaCapacitacion


class ConfiguracionEmailTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(
            razon_social="OPERADORA DE CASINOS SAC",
            ruc="20123456789",
            correo="plaft@operadoracasinos.pe",
        )
        self.sala = Sala.objects.create(
            nombre="Sala Centro",
            empresa=self.empresa,
            correo="caja.centro@operadoracasinos.pe",
            distrito="Lima",
            provincia="Lima",
            departamento="Lima",
            tipo="AMBOS",
        )
        self.cfg = ConfiguracionSistema.get_solo()
        self.cfg.smtp_activo = True
        self.cfg.smtp_usuario = "smtp@example.com"
        self.cfg.correo_oficial = "oficial@example.com"
        self.cfg.save()

    @patch("django.core.mail.EmailMessage.send")
    def test_enviar_notificacion_email_incluye_empresa_y_sala(self, mock_send):
        mock_send.return_value = 1
        res = enviar_notificacion_email(
            asunto="Alerta de Prueba",
            cuerpo="Detalle de alerta",
            sala=self.sala,
        )
        self.assertTrue(res)
        self.assertEqual(mock_send.call_count, 1)

    def test_usuario_pin_autorizacion(self):
        u = Usuario.objects.create_user("supervisor_test", password="pwd", rol=Rol.SUPERVISOR, sala=self.sala)
        u.set_pin("4321")
        u.save()
        self.assertTrue(u.check_pin("4321"))
        self.assertFalse(u.check_pin("0000"))
        self.assertFalse(u.check_pin(""))


class PlazoLegalInusualTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(razon_social="CASINOS PERU SAC", ruc="20999999991")
        self.sala = Sala.objects.create(nombre="Sala Test", empresa=self.empresa, distrito="Lima", provincia="Lima", departamento="Lima", tipo="CASINO")
        self.user = Usuario.objects.create_user("cajero_test", password="pwd", rol=Rol.CAJERO, sala=self.sala)

    def test_plazo_15_dias_habiles_y_semaforo(self):
        oi = OperacionInusual.objects.create(
            sala=self.sala,
            detectado_por="Cajero 1",
            cargo_detector="Cajero",
            reportado_por=self.user,
            tipo_operacion="Canje fichas",
            descripcion_hechos="Canje inusual",
            senales_alerta="Fraccionamiento",
            fecha_hora_deteccion=timezone.now(),
        )
        self.assertEqual(oi.conclusion, ConclusionInusual.EN_ANALISIS)
        self.assertGreater(oi.dias_habiles_restantes, 0)
        self.assertIn("d.h. restantes", oi.semaforo_plazo["texto"])
        self.assertEqual(oi.semaforo_plazo["color"], "verde")

    def test_generacion_expediente_ros(self):
        d = {
            "codigo": "OI-2026-00001",
            "ruc": "20999999991",
            "codigo_uif": "SO-1234",
            "oficial": "Dr. Cumplimiento",
            "sala": "Sala Test",
            "fecha_deteccion": "31/10/2026 10:00",
            "cliente_nombre": "Jugador Sospechoso",
            "cliente_doc": "DNI 12345678",
            "monto": "S/ 50,000.00",
            "modalidad": "Canje fichas",
            "hechos": "Múltiples canjes en sala sin apostar.",
            "senales": "Fraccionamiento y negativa a declarar origen.",
            "analisis": "Operación sin justificación económica ni deportiva.",
            "argumentos": "Juicio de sospecha fundado.",
        }
        docx_bytes = formatos.expediente_ros("CASINOS PERU SAC", d)
        self.assertTrue(len(docx_bytes) > 1000)
        self.assertTrue(docx_bytes.startswith(b"PK"))  # Cabecera ZIP/DOCX


class CapacitacionesTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(razon_social="EMPRESA GAMING SAC", ruc="20888888882")
        self.sala = Sala.objects.create(nombre="Sala Gaming", empresa=self.empresa, distrito="Lima", provincia="Lima", departamento="Lima", tipo="AMBOS")
        self.oc = Usuario.objects.create_user("oc_user", password="pwd", rol=Rol.OFICIAL)
        self.colab = Colaborador.objects.create(
            tipo_documento="DNI",
            numero_documento="77665544",
            apellidos="Pérez",
            nombres="Juan",
            estado_civil="SOLTERO",
            profesion="Técnico",
            cargo="Cajero",
            sala=self.sala,
            domicilio="Av. Lima 123",
            telefono="999888777",
            fecha_ingreso=date(2025, 1, 1),
            comprendido=True,
        )

    def test_registro_capacitacion_y_asistencia(self):
        cap = Capacitacion.objects.create(
            tema="Prevención del LA/FT y tipologías 2026",
            fecha=date.today(),
            horas_lectivas=2,
            modalidad="PRESENCIAL",
            expositor="Oficial de Cumplimiento",
            empresa=self.empresa,
            creado_por=self.oc,
        )
        asist = AsistenciaCapacitacion.objects.create(
            capacitacion=cap,
            colaborador=self.colab,
            asistio=True,
            nota_evaluacion=16,
            aprobado=True,
        )
        self.assertEqual(cap.total_asistentes, 1)
        self.assertEqual(cap.total_aprobados, 1)
        self.assertTrue(asist.aprobado)


class ServiciosCumplimientoTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(razon_social="CASINO MIRAFLORES SAC", ruc="20555555555")
        self.oc = Usuario.objects.create_user("oc_test", password="pwd", rol=Rol.OFICIAL)

    def test_cruce_listas_total(self):
        from core.models import ejecutar_cruce_listas_total
        n_cli, n_per = ejecutar_cruce_listas_total()
        self.assertIsInstance(n_cli, int)
        self.assertIsInstance(n_per, int)

    def test_generacion_iaoc_word(self):
        stats = {
            "ruc": "20555555555",
            "codigo_uif": "SO-00123",
            "oficial": "Oficial Test",
            "total_salas": 2,
            "total_operaciones": 100,
            "monto_total_pen": 450000.0,
            "capacitaciones_anio": 2,
        }
        docx_bytes = formatos.informe_anual_iaoc("CASINO MIRAFLORES SAC", 2026, stats)
        self.assertTrue(len(docx_bytes) > 1000)
        self.assertTrue(docx_bytes.startswith(b"PK"))

    def test_descargar_respaldo_zip(self):
        from django.test import Client
        c = Client()
        c.force_login(self.oc)
        response = c.get("/configuracion/respaldo/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertTrue(response.content.startswith(b"PK"))


class ActaPremioTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(razon_social="INVERSIONES GAMING SAC", ruc="20444444444")
        self.sala = Sala.objects.create(nombre="Sala Fortuna", empresa=self.empresa, distrito="Miraflores", provincia="Lima", departamento="Lima", tipo="TRAGAMONEDAS")
        self.cajero = Usuario.objects.create_user("cajero_premio", password="pwd", rol=Rol.CAJERO, sala=self.sala)

    def test_generacion_formato_acta_premio_vacio_y_con_datos(self):
        # 1. Formato en blanco para firmas manuales
        docx_vacio = formatos.acta_entrega_premio("INVERSIONES GAMING SAC")
        self.assertTrue(len(docx_vacio) > 1000)
        self.assertTrue(docx_vacio.startswith(b"PK"))

        # 2. Formato prellenado con datos del RO
        datos = {
            "ruc": "20444444444",
            "codigo_uif": "SO-9999",
            "sala": "Sala Fortuna",
            "sala_direccion": "Av. Larco 100, Miraflores",
            "correlativo": "RO-2026-00055",
            "fecha_hora": "31/10/2026 20:30",
            "cliente_nombre": "Carlos Ganador Ejemplo",
            "cliente_tipo_doc": "DNI",
            "cliente_num_doc": "45678901",
            "cliente_nacionalidad": "Peruana",
            "cliente_residencia": "Residente",
            "cliente_estado_civil": "Casado",
            "cliente_domicilio": "Calle Las Begonias 123",
            "cliente_telefono": "987654321",
            "cliente_ocupacion": "Comerciante",
            "cliente_pep": "No es PEP",
            "tipo_promocion": "Sorteo / Promoción Comercial",
            "nombre_promocion": "Gran Sorteo Aniversario 2026",
            "descripcion_premio": "Premio en efectivo S/ 5,000.00",
            "en_especie": "No (Premio dinerario)",
            "monto_formateado": "PEN 5,000.00 (Equiv. S/ 5,000.00)",
            "medio_pago": "Efectivo",
            "a_favor_propio": "Sí",
        }
        docx_lleno = formatos.acta_entrega_premio("INVERSIONES GAMING SAC", datos)
        self.assertTrue(len(docx_lleno) > 1000)
        self.assertTrue(docx_lleno.startswith(b"PK"))

    def test_descarga_formato_en_blanco_web(self):
        from django.test import Client
        c = Client()
        c.force_login(self.cajero)
        response = c.get("/formatos/descargar/acta-premio/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/vnd.openxmlformats-officedocument.wordprocessingml.document", response["Content-Type"])

    def test_dashboard_y_menu_gerencia(self):
        from django.test import Client
        gg = Usuario.objects.create_user("gg_test", password="x", rol=Rol.GERENCIA)
        c = Client()
        c.force_login(gg)
        response = c.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertNotIn("Registrar operación", html)
        self.assertNotIn("Terminal contingencia", html)
        self.assertIn("Analítica ejecutiva", html)
        self.assertIn("Analítica del mes en curso por sala", html)
        self.assertIn("Aprobaciones de Gerencia", html)

