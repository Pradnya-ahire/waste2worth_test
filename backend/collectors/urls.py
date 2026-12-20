from django.urls import path

from . import views

app_name = 'collectors'

urlpatterns = [
    path('pickups/', views.pickup_list, name='pickups'),
    path('pickups/<int:pk>/', views.pickup_detail, name='pickup_detail'),
    path('pickups/<int:pk>/start/', views.start, name='start'),
    path('pickups/<int:pk>/collect/', views.collect, name='collect'),
    path('pickups/<int:pk>/pay/', views.pay, name='pay'),
    path('pickups/<int:pk>/submit/', views.submit, name='submit'),
]
