"""Refleja las fechas de una obra como eventos de la agenda"""
from datetime import datetime, time

from django.utils import timezone

from .models import Evento

HORA_POR_DEFECTO = time(9, 0)   # Para fechas que no tienen hora.
CAMPO_VISITA = "fecha"          # Nombre del campo de fecha en FechaVisita.


def _a_datetime(valor):
    if not isinstance(valor, datetime):
        valor = datetime.combine(valor, HORA_POR_DEFECTO)
    if timezone.is_naive(valor):
        valor = timezone.make_aware(valor)
    return valor


def _guardar(obra, origen, valor, titulo, visita=None):
    """Crea, actualiza o borra el evento automático según haya fecha o no."""
    clave = {"obra": obra, "origen": origen, "fecha_visita": visita}

    if not valor:
        Evento.objects.filter(**clave).delete()
        return

    largo = Evento._meta.get_field("titulo").max_length
    # Solo se pisan título y fecha: estado, tipo y descripción se conservan.
    Evento.objects.update_or_create(
        **clave,
        defaults={"titulo": titulo[:largo], "fecha": _a_datetime(valor)},
    )


def sincronizar_eventos_obra(obra):
    # Se vuelve a leer para tener las fechas ya convertidas y las visitas actuales.
    obra = type(obra).objects.select_related("cliente").get(pk=obra.pk)
    nombre = f"{obra.cliente.nombre} {obra.cliente.apellido} ({obra.direccion})"

    _guardar(obra, Evento.Origen.INICIO, obra.fecha_inicio, f"Inicio de obra: {nombre}")
    _guardar(obra, Evento.Origen.FIN, obra.fecha_fin, f"Fin de obra: {nombre}")

    # Las visitas eliminadas se borran solas de la agenda (on_delete=CASCADE).
    for visita in obra.fechas_visita.all():
        _guardar(
            obra,
            Evento.Origen.VISITA,
            getattr(visita, CAMPO_VISITA),
            f"Visita {visita.numero}: {nombre}",
            visita=visita,
        )


def borrar_eventos_automaticos(obra):
    Evento.objects.filter(obra=obra).exclude(origen=Evento.Origen.MANUAL).delete()