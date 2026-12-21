from django.core.paginator import Paginator

POR_PAGINA = 24  # Entra justo en las grillas de 1, 2 y 3 columnas.


def paginar(request, queryset, por_pagina=POR_PAGINA):
    """Devuelve la página pedida en ?pagina= (la primera si falta o no existe)."""
    return Paginator(queryset, por_pagina).get_page(request.GET.get("pagina"))
