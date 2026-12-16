import datetime

from django.test import TestCase

from .forms import ClienteForm, FechaVisitaFormSet
from .models import Cliente, FechaVisita, Obra, Zona


class FechaVisitaFormSetTests(TestCase):
    def setUp(self):
        zona = Zona.objects.create(localidad="Centro")
        cliente = Cliente.objects.create(nombre="Ana", apellido="Paz", telefono="12345678")
        self.obra = Obra.objects.create(direccion="Calle 1", zona=zona, cliente=cliente)
        self.visita = FechaVisita.objects.create(obra=self.obra, fecha=datetime.date(2025, 1, 1))

    def datos(self, fecha_existente, fecha_nueva=""):
        return {
            "visitas-TOTAL_FORMS": "2",
            "visitas-INITIAL_FORMS": "1",
            "visitas-MIN_NUM_FORMS": "0",
            "visitas-MAX_NUM_FORMS": "1000",
            "visitas-0-id": str(self.visita.pk),
            "visitas-0-obra": str(self.obra.pk),
            "visitas-0-fecha": fecha_existente,
            "visitas-1-fecha": fecha_nueva,
        }

    def test_visita_pasada_sin_cambios_no_impide_guardar(self):
        formset = FechaVisitaFormSet(self.datos("2025-01-01"), instance=self.obra, prefix="visitas")
        self.assertTrue(formset.is_valid(), formset.errors)

    def test_no_se_puede_cambiar_una_visita_a_una_fecha_pasada(self):
        formset = FechaVisitaFormSet(self.datos("2025-02-01"), instance=self.obra, prefix="visitas")
        self.assertFalse(formset.is_valid())

    def test_no_se_puede_agregar_una_visita_pasada(self):
        formset = FechaVisitaFormSet(self.datos("2025-01-01", "2025-03-01"), instance=self.obra, prefix="visitas")
        self.assertFalse(formset.is_valid())


class ClienteFormTests(TestCase):
    def form(self, **cambios):
        datos = {"nombre": "Ana", "apellido": "Paz", "telefono": "3515551234"}
        datos.update(cambios)
        return ClienteForm(data=datos)

    def test_telefono_con_espacios_y_guiones_se_guarda_solo_con_numeros(self):
        form = self.form(telefono="+54 (351) 555-1234")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["telefono"], "543515551234")

    def test_telefono_con_letras_es_invalido(self):
        self.assertFalse(self.form(telefono="351abc1234").is_valid())

    def test_nombres_compuestos_con_guion_y_espacios_extra(self):
        form = self.form(nombre="  María   José ", apellido="Pérez-Gómez")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["nombre"], "María José")

    def test_nombre_con_numeros_es_invalido(self):
        self.assertFalse(self.form(nombre="Ana2").is_valid())
