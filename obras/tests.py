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

    def test_apellido_y_telefono_son_opcionales(self):
        form = self.form(apellido="", telefono="")
        self.assertTrue(form.is_valid(), form.errors)

    def test_nombres_con_abreviaturas(self):
        form = self.form(nombre="Arq. Laura", apellido="Ridel S.A.")
        self.assertTrue(form.is_valid(), form.errors)


class ListadosPaginadosTests(TestCase):
    def setUp(self):
        from login.models import Usuario
        from presupuestos.models import Material, Presupuesto, Superficie
        self.client.force_login(Usuario.objects.create_superuser("admin", "admin@test.com", "x"))
        zona = Zona.objects.create(localidad="Centro")
        material = Material.objects.create(material="Aluminio")
        superficie = Superficie.objects.create(superficie="Losa")
        for i in range(30):
            cliente = Cliente.objects.create(nombre=f"Cliente", apellido="Paz", telefono=f"2215{i:06d}")
            obra = Obra.objects.create(direccion=f"Calle {i}", zona=zona, cliente=cliente)
            Presupuesto.objects.create(obra=obra, metro_2=10, precio_metro=100, material=material,
                                       superficie=superficie, aceptado=True)

    def test_obras_de_a_24_y_la_segunda_pagina_tiene_el_resto(self):
        primera = self.client.get("/obras/")
        segunda = self.client.get("/obras/?pagina=2")
        self.assertEqual(len(primera.context["obras"]), 24)
        self.assertEqual(len(segunda.context["obras"]), 6)
        self.assertContains(primera, "Página 1 de 2")

    def test_la_pagina_conserva_los_filtros(self):
        respuesta = self.client.get("/presupuestos/?search=Paz")
        self.assertContains(respuesta, "?search=Paz&amp;pagina=2")

    def test_pagina_invalida_muestra_la_primera(self):
        self.assertEqual(self.client.get("/pagos/?pagina=abc").context["presupuestos"].number, 1)
