import re
from django import forms
from django.utils import timezone
from .models import Obra, Cliente, FechaVisita
from django.forms import inlineformset_factory
from servicios.formularios import OpcionVaciaMixin
from servicios.helpers import colapsar_espacios

class ObraForm(OpcionVaciaMixin, forms.ModelForm):

    class Meta:
        model = Obra
        fields = ['cliente', 'direccion', 'zona', 'observacion', 'negocio', 'estado', 'garantia', 'proxima_accion', 'fecha_inicio', 'fecha_fin']
        widgets =  {'fecha_inicio': forms.DateInput(attrs={'type':'date'}), 'fecha_fin': forms.DateInput(attrs={'type':'date'})}
        labels = {
            'direccion': 'Dirección',
            'observacion': 'Observación',
            'negocio': 'Es del negocio',
            'garantia': 'Garantía',
            'proxima_accion': 'Próxima acción',
            'fecha_inicio': 'Fecha de inicio',
            'fecha_fin': 'Fecha de fin',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'cliente' in self.fields:
            # Los clientes más nuevos primero, con un buscador arriba porque son cientos.
            self.fields['cliente'].queryset = Cliente.objects.order_by('-id')
            self.fields['cliente'].widget.attrs['data-buscador'] = 'Buscar cliente por nombre o teléfono...'

    def clean(self):
        cleaned_data = super().clean()

        fecha_inicio = cleaned_data.get('fecha_inicio')
        fecha_fin = cleaned_data.get('fecha_fin')

        if fecha_inicio and fecha_fin and fecha_fin < fecha_inicio:
            self.add_error(
                'fecha_fin',
                'La fecha de finalización no puede ser anterior a la fecha de inicio.'
            )

        return cleaned_data

# Una palabra son letras, y puede terminar en punto o tener abreviaturas pegadas
# ("Arq.", "S.A.", "Juan F.").
_PALABRA = r"(?:[^\W\d_]+\.?)+"


def _es_nombre_valido(texto):
    """Palabras separadas por espacios o guiones ("María José", "Pérez-Gómez", "Arq. Laura")."""
    return bool(re.fullmatch(rf"{_PALABRA}(?:[ -]{_PALABRA})*", texto))


class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ['nombre', 'apellido', 'telefono']
        labels = {'telefono': 'Teléfono'}
    def clean_nombre(self):
        nombre = colapsar_espacios(self.cleaned_data['nombre'])

        if not _es_nombre_valido(nombre):
            raise forms.ValidationError(
                "El nombre solo puede contener letras, espacios, guiones o puntos."
            )

        return nombre

    def clean_apellido(self):
        apellido = colapsar_espacios(self.cleaned_data['apellido'])

        # El apellido es opcional: hay clientes que se registran solo con un nombre.
        if apellido and not _es_nombre_valido(apellido):
            raise forms.ValidationError(
                "El apellido solo puede contener letras, espacios, guiones o puntos."
            )

        return apellido

    def clean_telefono(self):
        # Se aceptan espacios, guiones, paréntesis y "+" al escribirlo ("351 555-1234"),
        # pero se guardan solo los números.
        telefono = re.sub(r"[\s\-()+]", "", self.cleaned_data['telefono'])

        # El teléfono es opcional, pero si se escribe tiene que ser válido.
        if not telefono:
            return telefono

        if not telefono.isdigit():
            raise forms.ValidationError(
                "El teléfono solo puede contener números."
            )

        if len(telefono) < 8 or len(telefono) > 20:
            raise forms.ValidationError(
                "El teléfono debe tener entre 8 y 20 dígitos."
            )

        return telefono

class FechaVisitaForm(forms.ModelForm):
    class Meta:
        model = FechaVisita
        fields = ['fecha']
        widgets= {'fecha': forms.DateInput(attrs={'type':'date'})}

    def clean_fecha(self):
        fecha = self.cleaned_data.get('fecha')

        # Solo se controla si la fecha es nueva o se cambió: una visita que ya pasó
        # no tiene que impedir guardar otros cambios de la obra.
        if fecha and 'fecha' in self.changed_data and fecha < timezone.localdate():
            raise forms.ValidationError(
                "La fecha de visita no puede ser anterior a la fecha actual."
            )

        return fecha

FechaVisitaFormSet = inlineformset_factory(
    Obra,
    FechaVisita, 
    form=FechaVisitaForm, 
    extra=1,
    can_delete=True
)