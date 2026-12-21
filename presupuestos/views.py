from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import Presupuesto, DescripcionPredeterminada
from django.db.models import Q, Count, Max, Prefetch
from obras.models import Obra, ProximaAccion, EstadoObra
from obras.forms import ObraForm, ClienteForm, FechaVisitaFormSet
from .forms import PresupuestoForm
from django.http import HttpResponse, JsonResponse
from django.utils.text import slugify
from .pdf import generar_pdf_presupuesto
from django.urls import reverse
from servicios.envio_unico import envio_unico
from servicios.paginacion import paginar

# Create your views here.
EXTRA_TAG = 'presupuestos_messages'

def presupuestos_total(request):
    # presupuestos = Presupuesto.objects.all().order_by('fecha_actual')
    # Primero las obras con el presupuesto más reciente.
    obras = Obra.objects.annotate(
        cant_presupuestos=Count('presupuesto', distinct=True),
        ultimo_presupuesto=Max('presupuesto__fecha_actual'),
    ).filter(cant_presupuestos__gt=0).order_by('-ultimo_presupuesto', '-id')

    search_input = request.GET.get('search', '').strip()
    if search_input:
        obras = obras.filter(
            Q(cliente__nombre__icontains=search_input) |
            Q(cliente__apellido__icontains=search_input) |
            Q(direccion__icontains=search_input) |
            Q(zona__localidad__icontains=search_input) |
            Q(presupuesto__material__material__icontains=search_input)
        )

    search_filter = request.GET.get('filter', '').strip()
    if (search_filter):
        obras = obras.filter(
            Q(proxima_accion__accion__icontains=search_filter)
        )

    estado_filter = request.GET.get('estado_filter', '').strip()
    if (estado_filter):
        obras = obras.filter(
            estado__estado=estado_filter
        ) 

    negocio_filter = request.GET.get('negocio_filter') == 'on'
    if negocio_filter:
        obras = obras.filter(
            negocio=True
        )

    # Cada tarjeta muestra datos de la obra y de todos sus presupuestos. Sin esto el
    # template hacía una consulta por cada cliente, zona, presupuesto, material, etc.
    obras = obras.distinct().select_related(
        'cliente', 'zona', 'estado', 'proxima_accion'
    ).prefetch_related(
        Prefetch(
            'presupuesto_set',
            queryset=Presupuesto.objects.select_related('material', 'superficie').order_by('fecha_actual'),
            to_attr='presupuestos',
        )
    )

    obras = paginar(request, obras)

    proxima_acciones = ProximaAccion.objects.all().order_by('accion')
    estados_obra = EstadoObra.objects.all().order_by('estado')
    # form = PresupuestoForm()
    # datos_presupuesto = request.session.get(
    #     "presupuesto_pendiente", {}
    # )
    datos_presupuesto = request.session.pop(
        "presupuesto_pendiente", None
    )

    if datos_presupuesto:
        form = PresupuestoForm(datos_presupuesto)
        form.is_valid()
    else:
        form = PresupuestoForm()
    
    datos_obra = request.session.pop("obra_pendiente", None)

    if datos_obra:
        obra_form = ObraForm(datos_obra)
        obra_form.is_valid()
        if "visitas-TOTAL_FORMS" in datos_obra:
            formset = FechaVisitaFormSet(datos_obra, prefix="visitas")
            formset.is_valid()
        else:
            formset=FechaVisitaFormSet(prefix="visitas")
    else:
        obra_form = ObraForm()
        formset = FechaVisitaFormSet(prefix="visitas")
    
    datos_cliente = request.session.pop("cliente_pendiente", None)

    if datos_cliente:
        cliente_form = ClienteForm(datos_cliente)
        cliente_form.is_valid()
    else:
        cliente_form = ClienteForm()

    abrir_modal_obra = request.session.pop("abrir_modal_obra", False)
    abrir_modal_cliente = request.session.pop(
        "abrir_modal_cliente", False
    )
    abrir_modal_presupuesto = request.session.pop(
        "abrir_modal_presupuesto", False
    )

    return render(request, 'presupuestos/presupuestos.html', {'obras': obras, 'search_input': search_input, 'search_filter': search_filter, 'proxima_acciones': proxima_acciones, 'estado_filter': estado_filter, 'estados_obra': estados_obra, 'negocio_filter': negocio_filter, 'form': form, 'obra_form': obra_form, 'formset':formset, 'cliente_form': cliente_form, 'abrir_modal_obra':abrir_modal_obra, 'abrir_modal_presupuesto': abrir_modal_presupuesto, 'abrir_modal_cliente': abrir_modal_cliente,})

def presupuesto_detalle(request, pk):
    try:
        pres = Presupuesto.objects.select_related(
            'material', 'superficie', 'obra__cliente', 'obra__zona',
            'obra__estado', 'obra__proxima_accion'
        ).get(pk=pk)
        return render(request, 'presupuestos/presupuesto_detalle.html', {'presupuesto': pres})
    except:
        return render(request, 'not_found.html')

# Con errores también redirige (deja el presupuesto pendiente para volver a mostrarlo).
@envio_unico(
    "Presupuesto cargado correctamente",
    lambda request: reverse("presupuestos:presupuestos_total"),
    exito_si=lambda request, response: "presupuesto_pendiente" not in request.session,
)
def presupuesto_crear(request):
    try:
        form = PresupuestoForm()
        obra_form = ObraForm()
        if request.method == 'POST':
            form = PresupuestoForm(request.POST)

            if form.is_valid():
                form.save()
                return redirect('presupuestos:presupuestos_total')
            
            request.session["presupuesto_pendiente"] = request.POST.dict()
            request.session["abrir_modal_presupuesto"] = True

            return redirect('presupuestos:presupuestos_total')
        else:
            form = PresupuestoForm()
        return render(request, 'presupuestos/presupuesto_crear.html', {'form': form, 'obra_form': obra_form})
    except:
        return render(request, 'not_found.html')

def presupuesto_borrar(request, pk):
    if request.method == 'POST':
        presupuesto = get_object_or_404(Presupuesto, pk=pk)

        if presupuesto.pagos_set.exists():
            messages.error(request, 'No se puede eliminar un presupuesto que tiene pagos asociados', extra_tags=EXTRA_TAG)
        else:
            presupuesto.delete()
            messages.success(request, 'Presupuesto eliminado correctamente', extra_tags=EXTRA_TAG)

    return redirect('presupuestos:presupuestos_total')

def presupuesto_actualizar(request, pk):
    pres = get_object_or_404(Presupuesto, pk=pk)

    if request.method == 'POST':
        presupuesto_form = PresupuestoForm(
            request.POST,
            instance=pres
        )

        if presupuesto_form.is_valid():
            presupuesto_form.save()

            messages.success(
                request,
                'Presupuesto actualizado correctamente',
                extra_tags=EXTRA_TAG
            )

            return render(
                request,
                'presupuestos/presupuesto_actualizado.html',
                {'presupuesto': pres}
            )

        return render(
            request,
            'presupuestos/_form_editar.html',
            {
                'pres': pres,
                'presupuesto_form': presupuesto_form
            },
            status=400
        )

def presupuesto_editar_form(request, pk):
    pres = get_object_or_404(Presupuesto, pk=pk)

    presupuesto_form = PresupuestoForm(instance=pres)

    return render(request, 'presupuestos/_form_editar.html', {
        'pres': pres,
        'presupuesto_form': presupuesto_form
    })

def presupuesto_pdf(request, pk):
    pres = get_object_or_404(
        Presupuesto.objects.select_related('material', 'superficie', 'obra__cliente', 'obra__zona'),
        pk=pk,
    )
    pdf = generar_pdf_presupuesto(pres)
    if pdf is None:
        return HttpResponse('No se pudo generar el PDF del presupuesto.', status=500)

    cliente = pres.obra.cliente
    nombre = slugify(f'presupuesto P{pres.pk} {cliente.nombre} {cliente.apellido}')
    response = HttpResponse(pdf, content_type='application/pdf')
    # inline: se abre en una pestaña del navegador, desde donde se puede descargar o imprimir.
    response['Content-Disposition'] = f'inline; filename="{nombre}.pdf"'
    return response


def descripcion_predeterminada(request):
    """Texto predeterminado para un material y una superficie (lo usa el JS de los formularios).
    Como todas las vistas, exige sesión iniciada por el LoginRequiredMiddleware."""
    try:
        material_id = int(request.GET.get('material', ''))
        superficie_id = int(request.GET.get('superficie', ''))
    except ValueError:
        return JsonResponse({'texto': ''})

    predeterminada = DescripcionPredeterminada.objects.filter(
        material_id=material_id, superficie_id=superficie_id
    ).first()
    return JsonResponse({'texto': predeterminada.texto if predeterminada else ''})
