from django.db import models
from servicios.validadores import solo_letras, fecha_futura

# Create your models here.

class TipoEvento(models.Model):
    tipo = models.TextField(max_length=20, validators=[solo_letras])

    class Meta:
        verbose_name = "tipo de evento"
        verbose_name_plural = "tipos de evento"

    def __str__(self):
        return self.tipo

class EstadoEvento(models.Model):
    estado = models.TextField(max_length=20, validators=[solo_letras])

    class Meta:
        verbose_name = "estado de evento"
        verbose_name_plural = "estados de evento"

    def __str__(self):
        return self.estado

class Evento(models.Model):
    class Origen(models.TextChoices):
        MANUAL = "manual", "Manual"
        INICIO = "inicio", "Inicio de obra"
        FIN = "fin", "Fin de obra"
        VISITA = "visita", "Visita"

    titulo = models.CharField(max_length=150)
    fecha = models.DateTimeField(db_index=True)
    tipo = models.ForeignKey(TipoEvento, on_delete=models.SET_NULL, blank=True, null=True)
    estado = models.ForeignKey(EstadoEvento, on_delete=models.SET_NULL, blank=True, null=True)
    origen = models.CharField(max_length=10, choices=Origen.choices,
                              default=Origen.MANUAL, editable=False)
    descripcion = models.TextField(blank=True)
    obra = models.ForeignKey("obras.Obra", on_delete=models.SET_NULL, blank=True, null=True)
    fecha_visita = models.ForeignKey("obras.FechaVisita", on_delete=models.CASCADE,
                                     blank=True, null=True, editable=False,
                                     related_name="eventos")

    class Meta:
        ordering = ["fecha"]

    @property
    def es_automatico(self):
        return self.origen != self.Origen.MANUAL

    def __str__(self):
        return f"{self.titulo} - {self.fecha:%d/%m/%Y %H:%M}"