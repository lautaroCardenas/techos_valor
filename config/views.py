from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe


def not_found(request, exception=None):
    return render(request, 'not_found.html', status=404)


@login_not_required
@never_cache
@require_safe
def salud(request):
    """Responde "ok" para que un servicio externo (UptimeRobot) entre cada pocos minutos.

    Así Render no apaga la página por falta de visitas (en el plan gratis la apaga a los
    15 minutos y tarda casi un minuto en volver a arrancar). No pide sesión ni consulta
    la base de datos: Neon puede dormirse igual y no gasta horas de cómputo.
    """
    return HttpResponse("ok", content_type="text/plain")
