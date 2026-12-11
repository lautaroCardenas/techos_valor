from django import forms

TEXTO_OPCION_VACIA = "Elegí una opción"


class OpcionVaciaMixin:
    """Los <select> de claves foráneas muestran "Elegí una opción" como primera opción.

    Django 6.1 trae "- Select an option -" y todavía no tiene la traducción al español.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo, forms.ModelChoiceField) and campo.empty_label is not None:
                campo.empty_label = TEXTO_OPCION_VACIA
