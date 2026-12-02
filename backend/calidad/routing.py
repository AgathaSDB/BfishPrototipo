from django.urls import path

from .consumers import LineaPrimariaConsumer

websocket_urlpatterns = [
    path("ws/linea/", LineaPrimariaConsumer.as_asgi()),
]
