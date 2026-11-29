#!/usr/bin/env bash
# Lo corre Render en cada deploy (ver render.yaml). Si un paso falla, no se publica.
set -o errexit

pip install -r requirements.txt

# Junta CSS, JS e imágenes en staticfiles/ para que los sirva WhiteNoise.
python manage.py collectstatic --no-input

# En el plan Free no hay paso de "pre-deploy": las migraciones se aplican acá.
python manage.py migrate --no-input
