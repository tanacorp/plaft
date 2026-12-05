from django.db import models
from django.utils import timezone


class SalaSync(models.Model):
    """Registro de salas autorizadas a sincronizar con el servidor central."""
    sala = models.OneToOneField("core.Sala", on_delete=models.CASCADE, related_name="sync")
    api_key = models.CharField("API key", max_length=64, unique=True)
    activa = models.BooleanField(default=True)
    ultima_sync = models.DateTimeField("última sincronización", null=True, blank=True)
    ultimo_error = models.TextField(blank=True)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "sala autorizada para sync"
        verbose_name_plural = "salas autorizadas para sync"

    def __str__(self):
        return f"{self.sala} — {'activa' if self.activa else 'inactiva'}"

    def registrar_sync_ok(self):
        self.ultima_sync = timezone.now()
        self.ultimo_error = ""
        self.save(update_fields=["ultima_sync", "ultimo_error"])

    def registrar_error(self, mensaje: str):
        self.ultimo_error = mensaje[:500]
        self.save(update_fields=["ultimo_error"])
