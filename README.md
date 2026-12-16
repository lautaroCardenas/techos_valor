# Techos Valor — Sistema Web de Gestión de Obras y Presupuestos

Aplicación web responsive para la gestión administrativa y operativa de **Techos Valor** (empresa de impermeabilización de techos). Centraliza el registro de clientes, obras, visitas técnicas, presupuestos con generación de PDF configurable y seguimiento de pagos, saldos pendientes y comisiones.

- **Aplicación desplegada:** <https://techos-valor.onrender.com>

## Funcionalidades Principales

- **Autenticación y Control de Acceso (`login`):**
  - Inicio de sesión con correo electrónico o nombre de usuario.
  - Registro restringido exclusivamente a correos electrónicos habilitados previamente por un administrador (`EmailPermitido`).
  - Bloqueo temporal de 15 minutos tras 5 intentos fallidos consecutivos.
  - Protección global de rutas mediante middleware de sesión (`LoginRequiredMiddleware`).

- **Gestión de Clientes y Obras (`obras`):**
  - Registro centralizado de clientes (nombre, apellido, teléfono) y obras (dirección, zona, estado, próxima acción, garantía vigente, origen de tercero/negocio, fechas de inicio/fin y observaciones).
  - Registro de múltiples fechas de visita técnica por obra (`FechaVisita`).
  - Búsqueda y filtrado por cliente, dirección, zona, estado de obra o trabajos en curso.

- **Presupuestos y Generación de PDF (`presupuestos`):**
  - Soporte para múltiples presupuestos por obra.
  - Alta rápida de obra y cliente directamente desde el formulario de presupuesto.
  - Cálculo automático del monto total a partir de $m^2$, precio por metro y porcentaje de recargo.
  - Completado automático de la descripción técnica según la combinación de material y superficie seleccionada (`DescripcionPredeterminada`).
  - Exportación a formato **PDF** mediante `xhtml2pdf`.

- **Seguimiento de Pagos y Comisiones (`pagos`):**
  - Gestión de pagos parciales o totales sobre presupuestos aceptados.
  - Cálculo automático del saldo restante tras cada pago y validación de integridad (impide abonar montos superiores a lo adeudado).
  - Cálculo automático de comisiones por pago cuando la obra proviene de un tercero (_Negocio_).

- **Configuración y Personalización (`ajustes`):**
  - Administración de listas de referencia: zonas, estados de obra, próximas acciones, materiales y superficies (con protección referencial `RESTRICT` para impedir borrar elementos en uso).
  - Personalización de la plantilla del PDF (logo almacenado como dato binario en base de datos, teléfonos, dirección, título, prefijo, campos visibles y condiciones al pie) con vista previa.

- **Servicios Transversales (`servicios`):**
  - Prevención de registros duplicados ante doble clic o reenvíos mediante tokens de envío único validados en base de datos (`@envio_unico` y `{% token_envio %}`).
  - Validadores comunes reutilizables (`valores_positivos`, `solo_letras`, `campo_obligatorio`).

## Stack Tecnológico

| Categoría                | Tecnología              | Versión / Detalle                                 |
| :----------------------- | :---------------------- | :------------------------------------------------ |
| **Lenguaje**             | Python                  | 3.13.6                                            |
| **Framework Web**        | Django                  | 6.1.1 (Patrón MVT, ORM nativo)                    |
| **Base de Datos**        | PostgreSQL              | 18.7 (con pool de conexiones `psycopg` 3.3.6)     |
| **Frontend**             | HTML5, CSS3, JavaScript | ES6+ nativo, diseño responsive                    |
| **Generación de PDF**    | xhtml2pdf               | 0.2.28 (Renderizado de plantillas HTML/CSS a PDF) |
| **Servidor y Estáticos** | Gunicorn + WhiteNoise   | Gunicorn 23.0.0 / WhiteNoise 6.9.0                |
| **Infraestructura**      | Render + Neon           | Despliegue continuo desde GitHub                  |

## Arquitectura y Estructura del Proyecto

El sistema sigue una arquitectura **cliente-servidor con renderizado del lado del servidor**, estructurada como un monolito modular en Django dividido en seis aplicaciones:

```text
techos_valor/
├── config/            # Configuración general: settings.py, urls.py, wsgi.py
├── login/             # Usuarios, inicio de sesión, registro y correos habilitados
├── obras/             # Clientes, obras, fechas de visita, zonas, estados y próximas acciones
├── presupuestos/      # Presupuestos, materiales, superficies, descripciones y PDF (pdf.py)
├── pagos/             # Pagos, saldo restante y comisiones
├── ajustes/           # Configuración editable: listas de referencia y plantilla del PDF
├── servicios/         # Utilidades comunes: envío único, validadores y helpers
├── templates/         # Plantillas HTML (base.html y una carpeta por módulo)
├── static/            # CSS por módulo, JavaScript, tipografía Poppins e imágenes
├── requirements.txt   # Dependencias de Python con versiones fijas
├── build.sh           # Script de compilación que ejecuta Render en cada despliegue
├── render.yaml        # Definición del servicio web en Render (Blueprint)
├── .env.example       # Variables de entorno necesarias, sin valores secretos
└── manage.py          # Punto de entrada de los comandos de Django
```

## Requisitos Previos

- **Python 3.13** o superior y `pip`
- **Git**
- **PostgreSQL 16+** (instancia local o remota)

## Instalación y Ejecución Local

1. **Clonar el repositorio:**

   ```bash
   git clone https://github.com/lautaroCardenas/techos_valor.git
   cd techos_valor
   ```

2. **Crear y activar un entorno virtual:**
   - En Windows:

     ```bash
     python -m venv venv
     venv\Scripts\activate
     ```

   - En Linux / macOS:

     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Instalar las dependencias:**

   ```bash
   pip install -r requirements.txt
   ```

4. **Configurar las variables de entorno:**
   Copia `.env.example` como `.env` en la raíz del proyecto y completa los valores correspondientes:

   ```bash
   cp .env.example .env
   ```

   Para generar una `SECRET_KEY` aleatoria:

   ```bash
   python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
   ```

5. **Ejecutar las migraciones de la base de datos:**

   ```bash
   python manage.py migrate
   ```

6. **Crear un superusuario:**

   ```bash
   python manage.py createsuperuser
   ```

7. **Iniciar el servidor de desarrollo:**

   ```bash
   python manage.py runserver
   ```

   Accede a `http://127.0.0.1:8000` en el navegador. Para registrar usuarios regulares, habilita sus correos desde `/admin/` en la sección **Emails permitidos**.

## Variables de Entorno

| Variable               | Descripción                                                 | Obligatoria / Por defecto |
| :--------------------- | :---------------------------------------------------------- | :------------------------ |
| `SECRET_KEY`           | Clave secreta de Django para firmar sesiones y tokens       | **Obligatoria**           |
| `DEBUG`                | Modo de depuración (`True` en local, `False` en producción) | Opcional (`False`)        |
| `ALLOWED_HOSTS`        | Dominios permitidos separados por comas                     | Opcional (vacío)          |
| `CSRF_TRUSTED_ORIGINS` | Orígenes HTTPS confiables para formularios                  | Opcional (vacío)          |
| `DB_NAME`              | Nombre de la base de datos PostgreSQL                       | **Obligatoria**           |
| `DB_USER`              | Usuario de la base de datos                                 | **Obligatoria**           |
| `DB_PASSWORD`          | Contraseña de la base de datos                              | **Obligatoria**           |
| `DB_HOST`              | Host del servidor de base de datos                          | Opcional (`localhost`)    |
| `DB_PORT`              | Puerto de conexión a PostgreSQL                             | Opcional (`5432`)         |
| `DB_SSLMODE`           | Modo SSL (`require` obligatorio para Neon)                  | Opcional (`prefer`)       |
| `SECURE_SSL_REDIRECT`  | Fuerza redirección HTTP a HTTPS cuando `DEBUG=False`        | Opcional (`True`)         |

## Pruebas Automatizadas

El proyecto incluye **51 pruebas automatizadas** (unitarias y de integración) desarrolladas con el framework de pruebas de Django, con una cobertura del **81 %** del código fuente (`coverage.py`).

Para ejecutar la suite de pruebas:

```bash
python manage.py test
```

## Despliegue en Producción

El repositorio está preparado para despliegue en **Render** conectado a **PostgreSQL en Neon**:

1. **Base de datos:** Instancia PostgreSQL en Neon con conexión cifrada (`DB_SSLMODE=require`) y pool de conexiones nativo de `psycopg`.
2. **Servicio Web:** Definido en `render.yaml` (_Blueprint_). Al integrar cambios en `main`, Render ejecuta `build.sh` (`pip install`, `collectstatic` y `migrate`) y levanta la aplicación con `gunicorn config.wsgi:application` y `WhiteNoise` para archivos estáticos.
