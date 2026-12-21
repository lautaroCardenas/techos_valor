from django.urls import path
from .views import agenda, agenda_eventos, evento_crear, evento_borrar, evento_editar, evento_mover

app_name = 'agenda'

urlpatterns = [
   path('', agenda, name='agenda'),
   path('eventos', agenda_eventos, name='agenda_eventos'),
   path("eventos/crear/", evento_crear, name="evento_crear"),
   path("eventos/<int:pk>/editar/", evento_editar, name="evento_editar"),
   path("eventos/<int:pk>/eliminar/", evento_borrar, name="evento_borrar"),
   path("eventos/<int:pk>/mover/", evento_mover, name="evento_mover"),
]