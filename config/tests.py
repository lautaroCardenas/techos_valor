from django.test import TestCase


class SaludTests(TestCase):
    def test_responde_ok_sin_iniciar_sesion(self):
        respuesta = self.client.get("/salud/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.content, b"ok")

    def test_no_consulta_la_base_de_datos(self):
        # Así la visita cada 5 minutos no despierta a Neon ni gasta sus horas gratis.
        with self.assertNumQueries(0):
            self.client.get("/salud/")

    def test_no_se_guarda_en_cache(self):
        self.assertIn("no-cache", self.client.get("/salud/")["Cache-Control"])

    def test_acepta_head(self):
        # UptimeRobot puede preguntar con HEAD en vez de GET.
        self.assertEqual(self.client.head("/salud/").status_code, 200)

    def test_no_acepta_post(self):
        self.assertEqual(self.client.post("/salud/").status_code, 405)
