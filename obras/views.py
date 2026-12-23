from django.shortcuts import render, redirect, get_object_or_404
from .models import Obra, FechaVisita, EstadoObra
from django.db.models import Q
from django.contrib import messages
from .forms import ObraForm, ClienteForm, FechaVisitaFormSet
from presupuestos.models import Presupuesto
from django.urls import reverse
from servicios.envio_unico import envio_unico
from django.db import transaction
from django.utils import timezone
from agenda.sincronizacion import sincronizar_eventos_obra, borrar_eventos_automaticos
from servicios.paginacion import paginar

# Create your views here.

EXTRA_TAGS = 'obras_messages'

def obra_finalizada(obra):
    if obra.fecha_fin and obra.fecha_fin <= timezone.localdate():
       obra_completada = True
       
    else:
        obra_completada = False
    return obra_completada
        

def obras_total(request):
    # El template muestra cliente, zona y estado de cada obra: se traen con un JOIN
    # en la misma consulta en vez de una consulta extra por obra.
    obras = (Obra.objects.select_related('cliente', 'zona', 'estado').prefetch_related("fechas_visita").order_by('-fecha_contacto', '-id'))

    search_input = request.GET.get('search', '').strip()
    filtro_finalizacion = request.GET.get('finalizacion', '').strip()
    filtro_estado = request.GET.get('estado', '').strip()

    if (search_input):
        obras = obras.filter(
            Q(cliente__nombre__icontains=search_input) | 
            Q(cliente__apellido__icontains=search_input) |
            Q(direccion__icontains=search_input) |
            Q(zona__localidad__icontains=search_input)
        )

    if filtro_finalizacion == 'curso':
        obras = obras.filter(
            Q(fecha_fin__isnull=True) |
            Q(fecha_fin__gt=timezone.localdate())
        )   
    elif filtro_finalizacion == 'finalizada':
        obras = obras.filter(
            fecha_fin__isnull=False,
            fecha_fin__lte=timezone.localdate()
        )

    if filtro_estado:
        obras = obras.filter(estado_id=filtro_estado)

    estados_obra = EstadoObra.objects.all().order_by('estado')
    
    # Las más recientes primero, de a una página por vez.
    obras = paginar(request, obras)

    return render(request, 'obras/obras.html', {'obras': obras, 'search_input': search_input, 'filtro_finalizacion': filtro_finalizacion, 'filtro_estado': filtro_estado, 'estados_obra': estados_obra,})

def obra_detalle(request, pk):
    
        obra = get_object_or_404(Obra.objects.select_related(
            'cliente', 'zona', 'estado', 'proxima_accion'
        ).prefetch_related('fechas_visita'), pk=pk)
        presupuestos = list(Presupuesto.objects.filter(
            obra = obra
        ).select_related('material', 'superficie').order_by('fecha_actual'))
        # El detalle de cada presupuesto muestra datos de su obra: se reutiliza la
        # obra que ya tenemos en vez de que cada presupuesto la vuelva a buscar.
        for pres in presupuestos:
            pres.obra = obra

        return render(request, 'obras/obra_detalle.html', {'obra': obra, 'presupuestos':presupuestos})
    

def _destino_cliente_duplicado(request):
    if request.POST.get("origen") == "obra_crear":
        return reverse("obras:obra_crear")
    return reverse("presupuestos:presupuestos_total")


# Con errores desde el modal de presupuestos también redirige: el guardado fue exitoso
# solo si no se dejó la obra pendiente para volver a mostrarla.
@envio_unico(
    "Obra cargada correctamente",
    lambda request: reverse("presupuestos:presupuestos_total"),
    exito_si=lambda request, response: not request.session.get("abrir_modal_obra"),
)
def obra_crear(request):
    try:
        if request.method == 'POST':
            form = ObraForm(request.POST)
            formset = FechaVisitaFormSet(request.POST, prefix='visitas')

            if form.is_valid() and formset.is_valid():
                obra = guardar_obra_con_visitas(form, formset)
                campos_presupuesto = [
                    "metro_2",
                    "precio_metro",
                    "material",
                    "superficie",
                    "obra",
                    "observacion",
                    "recargo_porcentaje",
                    "descripcion_impresa",
                ]
                datos_presupuesto = {
                    campo: request.POST.get(f"presupuesto__{campo}", "")
                    for campo in campos_presupuesto
                }
                datos_presupuesto["obra"] = str(obra.pk)
                request.session["presupuesto_pendiente"] = datos_presupuesto
                if request.POST.get("origen") == "presupuestos":
                    request.session["abrir_modal_presupuesto"] = True
                return redirect("presupuestos:presupuestos_total")
            else:
                if request.POST.get("origen") == "presupuestos":
                    request.session["obra_pendiente"] = request.POST.dict()
                    request.session["abrir_modal_obra"] = True

                    return redirect("presupuestos:presupuestos_total")
        else:
            formset = FechaVisitaFormSet(prefix='visitas')
            datos_obra = request.session.pop("obra_pendiente", {})
            form = ObraForm(initial=datos_obra)
        return render(request, 'obras/obra_crear.html', {
            'obra_form': form,
            'cliente_form': ClienteForm(),
            'abrir_modal_cliente': False,
            'formset': formset
        })
    except:
        return render(request, 'not_found.html')

@envio_unico("Cliente cargado correctamente", _destino_cliente_duplicado)
def cliente_crear(request):
    try:
        if request.method != 'POST':
            return redirect("presupuestos:presupuestos_total")

        form_cliente = ClienteForm(request.POST)

        if form_cliente.is_valid():
            cliente = form_cliente.save()

            campos_obra = [
                "cliente", "direccion", "zona", "observacion",
                "negocio", "estado", "garantia",
                "proxima_accion", "fecha_visita", "fecha_inicio", "fecha_fin"
            ]

            campos_presupuesto = [
                "metro_2", "precio_metro", "material", "superficie",
                "observacion", "recargo_porcentaje", "descripcion_impresa",               
            ]

            datos_obra = {
                campo: request.POST.get(f"obra__{campo}", "")
                for campo in campos_obra
            }

            datos_obra["cliente"] = str(cliente.pk)

            if request.POST.get("origen") == "obra_crear":
                request.session["obra_pendiente"] = datos_obra
                return redirect("obras:obra_crear")

            datos_presupuesto = {
                campo: request.POST.get(f"presupuesto__{campo}", "")
                for campo in campos_presupuesto
            }

            request.session["obra_pendiente"] = datos_obra
            request.session["presupuesto_pendiente"] = datos_presupuesto
            request.session["abrir_modal_obra"] = True
            request.session["abrir_modal_presupuesto"] = True

            return redirect("presupuestos:presupuestos_total")

        datos_obra = {
            campo: request.POST.get(f"obra__{campo}", "")
            for campo in [
                "cliente", "direccion", "zona", "observacion",
                "negocio", "estado", "garantia",
                "proxima_accion", "fecha_visita", "fecha_inicio", "fecha_fin"
            ]
        }
        request.session["cliente_pendiente"] = request.POST.dict()

        if request.POST.get("origen") == "presupuestos":
            request.session["abrir_modal_cliente"] = True
            request.session["abrir_modal_obra"] = True
            request.session["abrir_modal_presupuesto"] = True
            return redirect("presupuestos:presupuestos_total")

        return render(request, "obras/obra_crear.html", {
            "obra_form": ObraForm(initial=datos_obra),
            "cliente_form": form_cliente,
            "abrir_modal_cliente": True,
            'formset': FechaVisitaFormSet(prefix='visitas')
        })
    except:
        return render(request, 'not_found.html')

def obra_actualizar(request, pk):
    obra = get_object_or_404(Obra, pk=pk)

    if request.method == 'POST':
        obra_form = ObraForm(request.POST, instance=obra)
        if not request.POST.get('fecha_inicio'):
            obra_form.data = obra_form.data.copy()
            obra_form.data['fecha_inicio'] = obra.fecha_inicio

        if not request.POST.get('fecha_fin'):
            obra_form.data = obra_form.data.copy()
            obra_form.data['fecha_fin'] = obra.fecha_fin
        
        cliente_form = ClienteForm(request.POST, instance=obra.cliente)
        formset = FechaVisitaFormSet(request.POST or None, instance=obra, prefix='visitas')

        obra_form.fields.pop('cliente') # Se van a editar los datos del cliente, no seleccionarlo de un desplegable.

        if obra_form.is_valid() and cliente_form.is_valid() and formset.is_valid():

            obra = guardar_obra_con_visitas(obra_form, formset, cliente_form)

            messages.success(request, 'Obra actualizada exitosamente.', extra_tags=EXTRA_TAGS)

            return redirect('obras:obra_detalle', pk=obra.pk)

    else:
        obra_form = ObraForm(instance=obra)
        cliente_form = ClienteForm(instance=obra.cliente)
        formset = FechaVisitaFormSet(instance=obra, prefix='visitas')
        obra_form.fields.pop('cliente')

    return render(request, 'obras/obra_actualizar.html', {
        'obra': obra,
        'obra_form': obra_form,
        'cliente_form': cliente_form, 
        'formset': formset
    })


def enumerar_visitas(obra):
    visitas = list(obra.fechas_visita.all())
    for i, v in enumerate(visitas, start=1):
        v.numero = i
    FechaVisita.objects.bulk_update(visitas, ['numero']) # Actualiza el número de todas las visitas de una.

def guardar_obra_con_visitas(obra_form, formset, cliente_form=None):
    with transaction.atomic():
        if cliente_form:
            cliente_form.save()

        obra = obra_form.save()
        formset.instance = obra
        formset.save()
        enumerar_visitas(obra)
        sincronizar_eventos_obra(obra)

    return obra

def obra_borrar(request, pk):
    if request.method == 'POST':
        obra = get_object_or_404(Obra, pk=pk)

        if obra.presupuesto_set.exists():
            messages.error(request, 'No se puede eliminar esta obra porque tiene presupuestos asociados', extra_tags=EXTRA_TAGS)
        else:
            with transaction.atomic():
                borrar_eventos_automaticos(obra)
                obra.delete()
            messages.success(request, 'Obra borrada exitosamente', extra_tags=EXTRA_TAGS)

    return redirect('obras:obras_total')    
