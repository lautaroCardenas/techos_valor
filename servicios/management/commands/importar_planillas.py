"""Carga clientes, obras, presupuestos y pagos desde las planillas de Excel que se usaban antes.

Uso:
    python manage.py importar_planillas                 # simula y muestra el informe, no guarda nada
    python manage.py importar_planillas --confirmar     # borra los datos actuales y carga los de las planillas

Planillas:
    --base   "BASE DE DATOS 20-12.xlsx": clientes y obras (la versión más actualizada).
    --copia  "Copia de Clientes - Lucho 11_12.xlsx": hojas Presupuestos, Ingresos (pagos) y
             Lucas (descripciones del trabajo para el PDF).

Antes de cargar se borran clientes, obras, visitas, presupuestos, pagos, descripciones
predeterminadas y las listas (zonas, estados, próximas acciones, materiales, superficies).
Los usuarios, los emails permitidos y los ajustes del PDF no se tocan.
"""
import re
from collections import Counter, defaultdict
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from ajustes.models import Configuracion
from obras.forms import _es_nombre_valido
from obras.models import Cliente, EstadoObra, FechaVisita, Obra, ProximaAccion, Zona
from pagos.models import Pagos
from presupuestos.models import DescripcionPredeterminada, Material, Presupuesto, Superficie

TITULOS = {"arq": "Arq.", "ara": "Arq.", "ing": "Ing.", "dr": "Dr.", "dra": "Dra."}

# Nombre del material en la planilla -> nombre en el sistema (el validador no acepta paréntesis).
MATERIALES = {
    "aluminio": "Aluminio",
    "geotextil (pintura)": "Geotextil pintura",
    "geotextil (mordiente)": "Geotextil mordiente",
    "antitérmico": "Antitérmico",
}

# Título de cada texto en la hoja "Lucas" -> (material, superficies a las que se aplica).
DESCRIPCIONES = {
    "ALUMINIO - CHAPA": ("Aluminio", ["Chapa"]),
    "ALUMINIO - LOSA": ("Aluminio", ["Losa"]),
    "GEO PINTURA": ("Geotextil pintura", ["Losa", "Chapa"]),
    "GEO MORDIENTE": ("Geotextil mordiente", ["Losa", "Chapa"]),
    "ANTITÉRMICO": ("Antitérmico", ["Losa", "Chapa"]),
}

# Opciones que la planilla anterior ofrecía aunque ninguna fila las use todavía.
ACCIONES_EXTRA = ["Llamar"]

SIN_ACCION = "ninguna"
ESTADO_COMPLETADO = "completado"
MONTO_MAXIMO = Decimal("999999999999.999")  # DecimalField(max_digits=15, decimal_places=3)
MILESIMOS = Decimal("0.001")


# --- Lectura de celdas -------------------------------------------------------------------

def texto(valor):
    """Texto sin espacios de más; "" si la celda está vacía."""
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return " ".join(str(valor).split())


def a_fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return None


def a_decimal(valor):
    return Decimal(str(valor)).quantize(MILESIMOS)


def a_telefono(valor):
    if isinstance(valor, (int, float)):
        return str(int(valor))
    return re.sub(r"\D", "", texto(valor))


def mediodia(dia):
    """Fecha -> fecha y hora (12 h, hora local) para los campos DateTimeField."""
    return timezone.make_aware(datetime.combine(dia, time(12)))


def leer_hoja(hoja, primer_titulo):
    """Devuelve las filas de la hoja como diccionarios {título de columna: valor}.

    La fila de títulos es la primera que contiene `primer_titulo` (en algunas hojas hay
    filtros o totales arriba). Si un título se repite se usa la primera columna.
    """
    filas = hoja.iter_rows(values_only=True)
    for fila in filas:
        titulos = [texto(c) for c in fila]
        if primer_titulo in titulos:
            break
    else:
        raise CommandError(f'No se encontró la fila de títulos en la hoja "{hoja.title}".')

    columnas = {}
    for i, titulo in enumerate(titulos):
        if titulo and titulo not in columnas:
            columnas[titulo] = i

    for fila in filas:
        if any(c not in (None, "") for c in fila):
            yield {t: (fila[i] if i < len(fila) else None) for t, i in columnas.items()}


def forma_mas_usada(valores):
    """Para valores escritos de varias formas ("City Bell", "CIty Bell", "city Bell") devuelve
    {clave en minúsculas: la forma más usada}."""
    por_clave = defaultdict(Counter)
    for valor in valores:
        if valor:
            por_clave[valor.lower()][valor] += 1
    return {clave: formas.most_common(1)[0][0] for clave, formas in por_clave.items()}


# --- Nombres de clientes -----------------------------------------------------------------

def separar_nombre(crudo):
    """'Arq Catanzaro Sergio (amigo Seba)' -> ('Arq. Sergio', 'Catanzaro', 'amigo Seba').

    La planilla tiene "Apellido Nombre" en una sola columna: la primera palabra se toma
    como apellido y el resto como nombre. Lo que está entre paréntesis y las palabras con
    números ("Consorcio 56 n°720") no van al nombre: se devuelven como aclaración.
    """
    aclaraciones = [texto(a) for a in re.findall(r"\(([^)]*)\)", crudo) if texto(a)]
    titulo = ""
    palabras = []
    for palabra in re.sub(r"\([^)]*\)", " ", crudo).split():
        clave = palabra.lower().rstrip(".")
        if clave in TITULOS and not titulo:
            titulo = TITULOS[clave]
            continue
        if any(c.isdigit() for c in palabra):
            aclaraciones.append(palabra)
            continue
        palabra = re.sub(r"[^\w.\-]", "", palabra).strip("-")
        if not any(c.isalpha() for c in palabra):
            continue
        if palabra.islower():
            palabra = palabra[0].upper() + palabra[1:]
        palabras.append(palabra)

    if len(palabras) >= 2:
        apellido, nombre = palabras[0], " ".join(palabras[1:])
    elif palabras:
        apellido, nombre = "", palabras[0]
    else:
        apellido, nombre = "", ""

    nombre = " ".join(p for p in (titulo, nombre) if p) or "Sin nombre"
    return nombre[:50], apellido[:50], " ".join(aclaraciones)


# --- Comando -----------------------------------------------------------------------------

class Command(BaseCommand):
    help = "Borra los datos actuales y carga clientes, obras, presupuestos y pagos desde las planillas de Excel."

    def add_arguments(self, parser):
        parser.add_argument("--base", default="BASE DE DATOS 20-12.xlsx",
                            help="Planilla con clientes y obras.")
        parser.add_argument("--copia", default="Copia de Clientes - Lucho 11_12.xlsx",
                            help="Planilla con las hojas Presupuestos, Ingresos y Lucas.")
        parser.add_argument("--confirmar", action="store_true",
                            help="Guarda los cambios. Sin esto solo simula y muestra el informe.")
        parser.add_argument("--informe",
                            help="Archivo donde guardar los avisos (nombres unidos, montos ajustados, etc.).")

    def handle(self, *args, **opciones):
        try:
            import openpyxl
        except ImportError as error:
            raise CommandError("Falta openpyxl: pip install -r requirements.txt") from error

        for clave in ("base", "copia"):
            if not Path(opciones[clave]).exists():
                raise CommandError(f'No se encontró la planilla "{opciones[clave]}".')

        self.avisos = []
        base = openpyxl.load_workbook(opciones["base"], data_only=True, read_only=True)
        copia = openpyxl.load_workbook(opciones["copia"], data_only=True, read_only=True)

        filas_obras = list(leer_hoja(base.worksheets[0], "Nombre del cliente"))
        filas_presupuestos = [f for f in leer_hoja(copia["Presupuestos"], "ID_Presupuesto") if texto(f["ID_Presupuesto"])]
        filas_pagos = [f for f in leer_hoja(copia["Ingresos"], "Presupuesto") if texto(f["Presupuesto"])]
        descripciones = self.leer_descripciones(copia["Lucas"])

        bd = settings.DATABASES["default"]
        destino = f'{bd.get("NAME")} en {bd.get("HOST") or "este equipo"}'
        modo = "CARGA REAL" if opciones["confirmar"] else "SIMULACIÓN (no se guarda nada)"
        self.stdout.write(f"Base de datos: {destino}\nModo: {modo}\n")

        with transaction.atomic():
            borrados = self.borrar_datos()
            resumen = self.cargar(filas_obras, filas_presupuestos, filas_pagos, descripciones)
            # Postgres revisa las relaciones entre tablas recién al guardar: se revisan
            # ahora para que la simulación también avise si algo impide borrar o cargar
            # (por ejemplo, tablas de otra rama que apuntan a las obras).
            connection.check_constraints()
            if not opciones["confirmar"]:
                transaction.set_rollback(True)

        self.stdout.write("Se borraron: " + ", ".join(f"{n} {nombre}" for nombre, n in borrados.items()))
        self.stdout.write("Se cargaron: " + ", ".join(f"{n} {nombre}" for nombre, n in resumen.items()))
        self.mostrar_avisos(opciones.get("informe"))

        if opciones["confirmar"]:
            self.stdout.write(self.style.SUCCESS("Listo: los datos quedaron guardados."))
        else:
            self.stdout.write(self.style.WARNING(
                "Fue una simulación: no se guardó nada. Para cargar de verdad, agregá --confirmar."))

    # --- Lectura ---------------------------------------------------------------------------

    def leer_descripciones(self, hoja):
        """En la columna D de la hoja "Lucas" cada título ("ALUMINIO - LOSA") va seguido de su texto."""
        celdas = [c[3] for c in hoja.iter_rows(values_only=True) if len(c) > 3 and c[3]]
        textos = {}
        for i, celda in enumerate(celdas[:-1]):
            titulo = texto(celda).upper()
            if titulo in DESCRIPCIONES:
                # Se respetan los saltos de línea pero no los espacios de más.
                textos[titulo] = " ".join(str(celdas[i + 1]).split())
        faltan = set(DESCRIPCIONES) - set(textos)
        if faltan:
            self.aviso("Descripciones", f"No se encontró el texto de: {', '.join(sorted(faltan))}.")
        return textos

    # --- Borrado ---------------------------------------------------------------------------

    def borrar_datos(self):
        borrados = {}
        # En orden: primero lo que depende de otra tabla (los pagos dependen del
        # presupuesto, el presupuesto de la obra, etc.).
        for nombre, modelo in [
            ("pagos", Pagos), ("presupuestos", Presupuesto),
            ("descripciones predeterminadas", DescripcionPredeterminada),
            ("visitas", FechaVisita), ("obras", Obra), ("clientes", Cliente),
            ("materiales", Material), ("superficies", Superficie), ("zonas", Zona),
            ("estados", EstadoObra), ("próximas acciones", ProximaAccion),
        ]:
            borrados[nombre] = modelo.objects.count()
            modelo.objects.all().delete()
        return borrados

    # --- Carga -----------------------------------------------------------------------------

    def cargar(self, filas_obras, filas_presupuestos, filas_pagos, descripciones):
        zonas = self.crear_lista(Zona, "localidad", [texto(f["Zona"]) for f in filas_obras])
        estados = self.crear_lista(EstadoObra, "estado", [texto(f["Estado"]) for f in filas_obras])
        acciones = self.crear_lista(
            ProximaAccion, "accion",
            [texto(f["Próxima acción"]) for f in filas_obras if texto(f["Próxima acción"]).lower() != SIN_ACCION]
            + ACCIONES_EXTRA)
        materiales = {
            clave: Material.objects.create(material=nombre) for clave, nombre in MATERIALES.items()
        }
        superficies = self.crear_lista(
            Superficie, "superficie",
            [texto(f["Superficie"]) for f in filas_presupuestos]
            + [s for _, sups in DESCRIPCIONES.values() for s in sups])

        clientes_por_fila = self.crear_clientes(filas_obras)
        obras = self.crear_obras(filas_obras, clientes_por_fila, zonas, estados, acciones)
        visitas = self.crear_visitas(filas_obras, obras)
        cantidad_descripciones = self.crear_descripciones(descripciones, materiales, superficies)
        presupuestos = self.crear_presupuestos(filas_presupuestos, obras, materiales, superficies, descripciones)
        pagos = self.crear_pagos(filas_pagos, presupuestos)
        self.cerrar_obras_completadas(obras, presupuestos, pagos)

        return {
            "clientes": len(set(c.pk for c in clientes_por_fila.values())),
            "obras": len(obras),
            "visitas": visitas,
            "presupuestos": len(presupuestos),
            "pagos": len(pagos),
            "descripciones predeterminadas": cantidad_descripciones,
            "zonas": len(set(z.pk for z in zonas.values())),
            "estados": len(set(e.pk for e in estados.values())),
            "próximas acciones": len(set(a.pk for a in acciones.values())),
            "materiales": len(materiales),
            "superficies": len(set(s.pk for s in superficies.values())),
        }

    def crear_lista(self, modelo, campo, valores):
        """Crea una opción por cada valor distinto (sin importar mayúsculas) y devuelve
        {valor en minúsculas: objeto}."""
        formas = forma_mas_usada(valores)
        return {clave: modelo.objects.create(**{campo: forma}) for clave, forma in formas.items()}

    def crear_clientes(self, filas):
        """Un cliente por teléfono (o por nombre, si no tiene teléfono). Devuelve {N° de techo: cliente}."""
        grupos = defaultdict(list)
        for fila in filas:
            telefono = a_telefono(fila["Teléfono"])
            clave = telefono or "nombre:" + texto(fila["Nombre del cliente"]).lower()
            grupos[clave].append(fila)

        clientes = {}
        self.nombre_elegido = {}
        for clave, grupo in grupos.items():
            nombres = Counter(texto(f["Nombre del cliente"]) for f in grupo)
            # El nombre que más se repite; si empatan, el más completo.
            elegido = max(nombres, key=lambda n: (nombres[n], len(n.split()), len(n)))
            if len(nombres) > 1:
                self.aviso("Clientes unidos por teléfono",
                           f"{clave}: quedó \"{elegido}\" (en la planilla también: "
                           + ", ".join(f'"{n}"' for n in nombres if n != elegido) + ")")
            nombre, apellido, aclaracion = separar_nombre(elegido)
            telefono = "" if clave.startswith("nombre:") else clave
            if len(telefono) > 20 or (telefono and len(telefono) < 8):
                self.aviso("Teléfonos raros", f'"{elegido}": {telefono}')
            cliente = Cliente(nombre=nombre, apellido=apellido, telefono=telefono[:20])
            for fila in grupo:
                clientes[texto(fila["N°"])] = cliente
                self.nombre_elegido[texto(fila["N°"])] = (elegido, bool(aclaracion))
            for valor, que in ((nombre, "nombre"), (apellido, "apellido")):
                if valor and not _es_nombre_valido(valor):
                    self.aviso("Nombres que el formulario no acepta",
                               f'"{elegido}": {que} "{valor}" (hay que corregirlo al editar el cliente)')

        unicos = list({id(c): c for c in clientes.values()}.values())
        Cliente.objects.bulk_create(unicos)
        return clientes

    def crear_obras(self, filas, clientes, zonas, estados, acciones):
        """Devuelve {N° de techo: obra}."""
        obras = {}
        for fila in filas:
            numero = texto(fila["N°"])
            nombre_planilla = texto(fila["Nombre del cliente"])
            elegido, tenia_aclaracion = self.nombre_elegido[numero]

            partes = [texto(fila["Observaciones"])]
            if nombre_planilla != elegido or tenia_aclaracion:
                partes.append(f"Cliente en la planilla: {nombre_planilla}")
            fecha_accion = a_fecha(fila["Fecha próxima acción"])
            if fecha_accion:
                partes.append(f"Fecha de la próxima acción: {fecha_accion:%d/%m/%Y}")
            partes.append(f"N° en la planilla: {numero}")

            direccion = texto(fila["Dirección"])
            if not direccion:
                direccion = "Sin dirección"
                self.aviso("Obras sin dirección", f'{numero} ({nombre_planilla}): quedó "Sin dirección"')

            accion = texto(fila["Próxima acción"]).lower()
            obra = Obra(
                cliente=clientes[numero],
                direccion=direccion[:100],
                zona=zonas[texto(fila["Zona"]).lower()],
                observacion="\n".join(p for p in partes if p),
                negocio=texto(fila["NEG / MIO"]).lower() == "negocio",
                estado=estados.get(texto(fila["Estado"]).lower()),
                proxima_accion=None if accion in ("", SIN_ACCION) else acciones[accion],
            )
            obra.fecha_planilla = a_fecha(fila["Fecha de contacto"])
            obra.visita_planilla = a_fecha(fila["Fecha de visita"])
            obra.completada = texto(fila["Estado"]).lower() == ESTADO_COMPLETADO
            obras[numero] = obra

        Obra.objects.bulk_create(obras.values())
        # fecha_contacto se completa sola al crear (auto_now_add): se pone la de la planilla después.
        for numero, obra in obras.items():
            obra.fecha_contacto = obra.fecha_planilla or obra.visita_planilla or timezone.localdate()
            if not obra.fecha_planilla:
                self.aviso("Obras sin fecha de contacto",
                           f"{numero}: se usó {obra.fecha_contacto:%d/%m/%Y}")
        Obra.objects.bulk_update(obras.values(), ["fecha_contacto"], batch_size=500)
        return obras

    def crear_visitas(self, filas, obras):
        visitas = [
            FechaVisita(obra=obra, numero=1, fecha=obra.visita_planilla)
            for obra in obras.values() if obra.visita_planilla
        ]
        FechaVisita.objects.bulk_create(visitas)
        return len(visitas)

    def crear_descripciones(self, descripciones, materiales, superficies):
        cantidad = 0
        por_nombre = {m.material.lower(): m for m in materiales.values()}
        for titulo, texto_descripcion in descripciones.items():
            nombre_material, nombres_superficies = DESCRIPCIONES[titulo]
            for nombre_superficie in nombres_superficies:
                DescripcionPredeterminada.objects.create(
                    material=por_nombre[nombre_material.lower()],
                    superficie=superficies[nombre_superficie.lower()],
                    texto=texto_descripcion)
                cantidad += 1
        return cantidad

    def crear_presupuestos(self, filas, obras, materiales, superficies, descripciones):
        """Devuelve {ID de la planilla (P12): presupuesto}."""
        textos = {
            (DESCRIPCIONES[t][0].lower(), s.lower()): texto_d
            for t, texto_d in descripciones.items() for s in DESCRIPCIONES[t][1]
        }
        superficie_por_obra = {}
        for fila in filas:
            if texto(fila["Superficie"]):
                superficie_por_obra.setdefault(texto(fila["N° techo"]), texto(fila["Superficie"]).lower())
        superficie_mas_usada = Counter(
            texto(f["Superficie"]).lower() for f in filas if texto(f["Superficie"])).most_common(1)[0][0]

        presupuestos = {}
        repeticiones = Counter()
        for fila in filas:
            codigo = texto(fila["ID_Presupuesto"])
            # Hay códigos repetidos: son dos opciones para el mismo techo. Se cargan las dos.
            repeticiones[codigo] += 1
            if repeticiones[codigo] > 1:
                codigo = f"{codigo} (opción {repeticiones[codigo]})"
                self.aviso("Códigos de presupuesto repetidos", f"{codigo}: se cargó como otra opción del mismo techo")
            techo = texto(fila["N° techo"])
            obra = obras.get(techo)
            if obra is None:
                self.aviso("Presupuestos sin obra", f"{codigo}: no existe la obra {techo}, no se cargó")
                continue

            clave_material = texto(fila["Material"]).lower()
            material = materiales.get(clave_material)
            if material is None:
                self.aviso("Presupuestos sin material", f'{codigo}: material "{texto(fila["Material"])}" desconocido, no se cargó')
                continue

            partes = [texto(fila["Observaciones"])]
            clave_superficie = texto(fila["Superficie"]).lower()
            if not clave_superficie:
                clave_superficie = superficie_por_obra.get(techo, superficie_mas_usada)
                partes.append("La superficie no estaba indicada en la planilla.")
                self.aviso("Presupuestos sin superficie",
                           f"{codigo}: se puso {superficies[clave_superficie].superficie}")
            if texto(fila["Nombre"]):
                partes.append(f"Presupuesto {texto(fila['Nombre']).lower()}.")
            if texto(fila["Garantía"]):
                partes.append(f"Garantía: {texto(fila['Garantía'])}")
            partes.append(f"N° en la planilla: {codigo}")

            metros = a_decimal(fila["m2"])
            precio = a_decimal(fila["Precio x m2"])
            monto = (metros * precio).quantize(MILESIMOS)
            if monto > MONTO_MAXIMO:
                self.aviso("Montos demasiado grandes", f"{codigo}: ${monto} no entra en el sistema, no se cargó")
                continue

            aceptado = fila["ACEPTADO"] is True
            hecho = texto(fila["HECHO"]) == "✅" or fila["FINALIZADO"] is True
            presupuesto = Presupuesto(
                obra=obra,
                metro_2=metros,
                precio_metro=precio,
                recargo_porcentaje=Decimal("0"),
                monto=monto,
                material=material,
                superficie=superficies[clave_superficie],
                aceptado=aceptado,
                # "Utilizado" = el presupuesto con el que se hizo el trabajo; solo puede
                # estarlo si fue aceptado (es la misma regla que el formulario).
                utilizado=aceptado and hecho,
                observacion="\n".join(p for p in partes if p),
                descripcion_impresa=textos.get((material.material.lower(), clave_superficie), ""),
            )
            presupuesto.fecha_planilla = a_fecha(fila["Fecha"])
            presupuestos[codigo] = presupuesto

        Presupuesto.objects.bulk_create(presupuestos.values())
        # fecha_actual se completa sola al guardar (auto_now): se pone la de la planilla
        # después; si no tiene, la de la visita o el contacto de la obra.
        for presupuesto in presupuestos.values():
            dia = presupuesto.fecha_planilla or presupuesto.obra.visita_planilla or presupuesto.obra.fecha_contacto
            presupuesto.fecha_actual = mediodia(dia)
        Presupuesto.objects.bulk_update(presupuestos.values(), ["fecha_actual"], batch_size=500)
        return presupuestos

    def crear_pagos(self, filas, presupuestos):
        configuracion = Configuracion.objects.first()
        comision_por_defecto = configuracion.porcentaje_comision if configuracion else Decimal("10")

        por_presupuesto = defaultdict(list)
        for fila in filas:
            por_presupuesto[texto(fila["Presupuesto"])].append(fila)

        pagos = []
        for codigo, grupo in por_presupuesto.items():
            presupuesto = presupuestos.get(codigo)
            if presupuesto is None:
                self.aviso("Pagos sin presupuesto", f"{codigo}: {len(grupo)} pago(s) no se cargaron")
                continue
            if not presupuesto.aceptado:
                self.aviso("Pagos de presupuestos no aceptados",
                           f"{codigo}: se marcó el presupuesto como aceptado para poder cargar sus pagos")
                Presupuesto.objects.filter(pk=presupuesto.pk).update(aceptado=True)

            grupo.sort(key=lambda f: f["Fecha"] if isinstance(f["Fecha"], datetime) else datetime.min)
            resto = presupuesto.monto
            for numero, fila in enumerate(grupo, start=1):
                monto = a_decimal(fila["Ingreso"] or 0)
                if monto > resto:
                    self.aviso("Pagos ajustados",
                               f"{codigo}: se pagaron ${monto} y quedaban ${resto}; se cargó ${resto} para que quede pagado")
                    monto = resto
                resto -= monto

                if presupuesto.obra.negocio:
                    ingreso, comision = fila["Ingreso"], fila["Comisión"]
                    if ingreso and comision:
                        porcentaje = (Decimal(str(comision)) / Decimal(str(ingreso)) * 100).quantize(MILESIMOS)
                    else:
                        porcentaje = comision_por_defecto
                        self.aviso("Pagos sin comisión",
                                   f"{codigo} pago {numero}: se usó el {porcentaje}% de los ajustes")
                    comision_monto = (monto * porcentaje / 100).quantize(MILESIMOS)
                else:
                    porcentaje = comision_monto = None

                fecha = a_fecha(fila["Fecha"])
                if fecha is None:
                    fecha = presupuesto.fecha_actual.date()
                    self.aviso("Pagos sin fecha", f"{codigo} pago {numero}: se usó la fecha del presupuesto")

                pago = Pagos(
                    presupuesto=presupuesto, numero=numero, fecha=fecha, monto_pagado=monto,
                    resto=resto, comision_porcentaje=porcentaje, comision_monto=comision_monto,
                )
                pagos.append(pago)

        Pagos.objects.bulk_create(pagos)
        return pagos

    def cerrar_obras_completadas(self, obras, presupuestos, pagos):
        """Las obras "Completado" llevan fecha de fin para que no aparezcan como "en curso".

        La planilla no tiene fecha de fin: se usa la del último pago, si no la del
        presupuesto utilizado, si no la de la visita y si no la de contacto.
        """
        ultimo_pago = {}
        for pago in pagos:
            obra_id = pago.presupuesto.obra_id
            ultimo_pago[obra_id] = max(ultimo_pago.get(obra_id, pago.fecha), pago.fecha)
        fecha_utilizado = {}
        for presupuesto in presupuestos.values():
            if presupuesto.utilizado:
                fecha_utilizado[presupuesto.obra_id] = presupuesto.fecha_actual.date()

        hoy = timezone.localdate()
        completadas = []
        for obra in obras.values():
            if obra.completada:
                fin = (ultimo_pago.get(obra.pk) or fecha_utilizado.get(obra.pk)
                       or obra.visita_planilla or obra.fecha_contacto)
                obra.fecha_fin = min(fin, hoy)
                completadas.append(obra)
        Obra.objects.bulk_update(completadas, ["fecha_fin"], batch_size=500)

    # --- Avisos ----------------------------------------------------------------------------

    def aviso(self, tipo, detalle):
        self.avisos.append((tipo, detalle))

    def mostrar_avisos(self, archivo):
        if not self.avisos:
            self.stdout.write("Sin avisos.")
            return
        por_tipo = defaultdict(list)
        for tipo, detalle in self.avisos:
            por_tipo[tipo].append(detalle)

        self.stdout.write("\nAvisos:")
        for tipo, detalles in por_tipo.items():
            self.stdout.write(f"  {tipo}: {len(detalles)}")

        if archivo:
            lineas = []
            for tipo, detalles in por_tipo.items():
                lineas.append(f"== {tipo} ({len(detalles)})")
                lineas.extend(f"  {d}" for d in detalles)
                lineas.append("")
            Path(archivo).write_text("\n".join(lineas), encoding="utf-8")
            self.stdout.write(f"El detalle de los avisos quedó en {archivo}")
        else:
            self.stdout.write("Para ver el detalle de cada aviso, agregá --informe avisos.txt")
