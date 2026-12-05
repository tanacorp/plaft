"""Carga datos iniciales de demostración: salas, usuarios por rol, parámetro del mes y clientes."""
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from clientes.models import Cliente
from core import reglas
from core.models import Empresa, ListaVigilancia, ParametroMensual, Rol, Sala, Usuario


class Command(BaseCommand):
    help = "Crea datos de demostración (no usar en producción)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="Plaft2026!demo")

    @transaction.atomic
    def handle(self, *args, **opts):
        pwd = opts["password"]

        emp1, _ = Empresa.objects.get_or_create(
            ruc="20555555551",
            defaults=dict(
                razon_social="CORPORACIÓN GAMING S.A.C.",
                nombre_comercial="Casino Gaming Miraflores",
                codigo_uif="SO-00123",
                direccion_fiscal="Av. Larco 1150, Miraflores, Lima",
                correo="plaft@corporaciongaming.com",
                activa=True,
            )
        )
        if not emp1.correo:
            emp1.correo = "plaft@corporaciongaming.com"
            emp1.save(update_fields=["correo"])

        emp2, _ = Empresa.objects.get_or_create(
            ruc="20666666662",
            defaults=dict(
                razon_social="INVERSIONES Y TRAGAMONEDAS DEL SUR S.A.C.",
                nombre_comercial="Tragamonedas Tacna Centro",
                codigo_uif="SO-00456",
                direccion_fiscal="Av. Bolognesi 455, Tacna",
                correo="plaft@tragamonedastacna.com",
                activa=True,
            )
        )
        if not emp2.correo:
            emp2.correo = "plaft@tragamonedastacna.com"
            emp2.save(update_fields=["correo"])

        sala1, _ = Sala.objects.get_or_create(nombre="Sala Miraflores", defaults=dict(
            empresa=emp1, direccion="Av. Larco 1150", distrito="Miraflores", provincia="Lima", departamento="Lima",
            tipo="AMBOS", numero_maquinas=320, numero_mesas=18, resolucion_mincetur="RD 123-2024-MINCETUR",
            nivel_riesgo="MEDIO", correo="sala.miraflores@corporaciongaming.com", telefono="(01) 445-8900"))
        if not sala1.empresa_id or not sala1.correo:
            sala1.empresa = emp1
            sala1.correo = "sala.miraflores@corporaciongaming.com"
            sala1.telefono = "(01) 445-8900"
            sala1.save(update_fields=["empresa", "correo", "telefono"])

        sala2, _ = Sala.objects.get_or_create(nombre="Sala Tacna Centro", defaults=dict(
            empresa=emp2, direccion="Av. Bolognesi 455", distrito="Tacna", provincia="Tacna", departamento="Tacna",
            tipo="TRAGAMONEDAS", numero_maquinas=210, numero_mesas=0, nivel_riesgo="ALTO",
            correo="sala.tacna@tragamonedastacna.com", telefono="(052) 24-5678"))
        if not sala2.empresa_id or not sala2.correo:
            sala2.empresa = emp2
            sala2.correo = "sala.tacna@tragamonedastacna.com"
            sala2.telefono = "(052) 24-5678"
            sala2.save(update_fields=["empresa", "correo", "telefono"])

        usuarios = [
            ("oficial", "Oficial", "Cumplimiento", Rol.OFICIAL, None, "OC01"),
            ("admin_oc", "Asistente", "Cumplimiento", Rol.ADMINISTRADOR, None, "ADM01"),
            ("gerente", "Gerencia", "General", Rol.GERENCIA, None, "GG01"),
            ("supervisor", "Supervisor", "Miraflores", Rol.SUPERVISOR, sala1, "SUP01"),
            ("cajero", "Cajero", "Miraflores", Rol.CAJERO, sala1, "CAJ01"),
            ("rrhh", "Recursos", "Humanos", Rol.RRHH, None, "RH01"),
            ("auditor", "Auditoría", "Interna", Rol.AUDITOR, None, "AI01"),
        ]
        for username, nombre, apellido, rol, sala, codigo in usuarios:
            u, creado = Usuario.objects.get_or_create(username=username, defaults=dict(
                first_name=nombre, last_name=apellido, rol=rol, sala=sala, codigo_interno=codigo))
            if creado or username == "supervisor":
                u.set_password(pwd)
                if username in ("supervisor", "admin_oc", "oficial"):
                    u.set_pin("1234")
                u.save()
        oc = Usuario.objects.get(username="oficial")

        periodo = reglas.periodo_de(timezone.localdate())
        ParametroMensual.objects.get_or_create(periodo=periodo, defaults=dict(
            tipo_cambio_promedio=Decimal("3.7450"), registrado_por=oc))

        Cliente.objects.get_or_create(tipo_documento="DNI", numero_documento="45678912", defaults=dict(
            apellido_paterno="Quispe", apellido_materno="Huamán", nombres="Rosa Elena",
            fecha_nacimiento=date(1985, 4, 12), estado_civil="SOLTERO", domicilio="Jr. Ica 245",
            distrito="Cercado", provincia="Lima", departamento="Lima", telefono="987654321",
            ocupacion="Comerciante", rango_ingreso="R2", autoriza_datos=True, creado_por=oc))
        Cliente.objects.get_or_create(tipo_documento="PAS", numero_documento="X1234567", defaults=dict(
            apellido_paterno="Smith", nombres="John", nacionalidad="ESTADOUNIDENSE", es_residente=False,
            pais_residencia="Estados Unidos", fecha_nacimiento=date(1970, 9, 2), estado_civil="CASADO",
            conyuge_nombre="Mary Smith", domicilio="Hotel Westin, San Isidro", telefono="+1 555 0100",
            ocupacion="Ingeniero", rango_ingreso="R5", autoriza_datos=True, creado_por=oc))
        ListaVigilancia.objects.get_or_create(tipo_lista="CSNU", nombre="PERSONA DESIGNADA DE PRUEBA",
                                              defaults={"numero_documento": "00000000"})

        # Personal y Capacitación de demostración (Art. 25 y 26)
        from personal.models import Colaborador, Capacitacion, AsistenciaCapacitacion
        colab1, _ = Colaborador.objects.get_or_create(
            tipo_documento="DNI", numero_documento="10203040",
            defaults=dict(
                apellidos="Mendoza Castro", nombres="Carlos Alberto",
                estado_civil="CASADO", conyuge_nombre="María Elena Ramos",
                profesion="Administrador de Empresas", cargo="Cajero Principal",
                area="Caja", sala=sala1, domicilio="Av. Larco 450", telefono="991122334",
                correo="carlos.mendoza@gaming.pe", fecha_ingreso=date(2023, 1, 15),
                puesto_sensible=True, comprendido=True, usuario=Usuario.objects.filter(username="cajero").first()
            )
        )
        colab2, _ = Colaborador.objects.get_or_create(
            tipo_documento="DNI", numero_documento="20304050",
            defaults=dict(
                apellidos="Vega Salazar", nombres="Lucía Patricia",
                estado_civil="SOLTERO", profesion="Contadora Pública",
                cargo="Supervisora de Sala", area="Operaciones", sala=sala1,
                domicilio="Jr. San Martín 320", telefono="992233445",
                correo="lucia.vega@gaming.pe", fecha_ingreso=date(2022, 5, 2),
                puesto_sensible=True, comprendido=True, usuario=Usuario.objects.filter(username="supervisor").first()
            )
        )
        cap1, _ = Capacitacion.objects.get_or_create(
            tema="Detección de Señales de Alerta de LA/FT en Salas de Juego 2026",
            defaults=dict(
                fecha=date(timezone.localdate().year, 3, 15),
                horas_lectivas=3,
                modalidad="PRESENCIAL",
                expositor="Dr. Roberto Silva (Especialista PLAFT)",
                cargo_expositor="Consultor Certificado FIBA / CAMS",
                objetivo="Tipologías de fraccionamiento en canje de fichas y procedimientos del Art. 22 del Manual v3.0.",
                empresa=emp1,
                creado_por=oc,
            )
        )
        AsistenciaCapacitacion.objects.get_or_create(capacitacion=cap1, colaborador=colab1, defaults=dict(asistio=True, nota_evaluacion=18, aprobado=True))
        AsistenciaCapacitacion.objects.get_or_create(capacitacion=cap1, colaborador=colab2, defaults=dict(asistio=True, nota_evaluacion=20, aprobado=True))

        self.stdout.write(self.style.SUCCESS(
            f"Datos de demostración listos. Usuarios: oficial, admin_oc, gerente, supervisor, cajero, rrhh, auditor "
            f"(contraseña: {pwd}, PIN de supervisor: 1234)."))
