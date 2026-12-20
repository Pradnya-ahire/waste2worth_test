from django.urls import path

from . import views

app_name = 'hubs'

urlpatterns = [
    path('requests/', views.request_list, name='requests'),
    path('requests/<int:pk>/', views.request_detail, name='request_detail'),
    path('requests/<int:pk>/approve/', views.request_approve, name='request_approve'),
    path('requests/<int:pk>/reject/', views.request_reject, name='request_reject'),
    path('requests/<int:pk>/assign/', views.request_assign, name='request_assign'),
    path('requests/<int:pk>/reassign/', views.request_reassign, name='request_reassign'),
    path('requests/<int:pk>/verify/', views.request_verify, name='request_verify'),
    path('collectors/', views.collector_list, name='collectors'),
    path('collectors/<int:user_id>/availability/', views.collector_availability, name='collector_availability'),
    path('associations/', views.association_list, name='associations'),
    path('associations/<int:association_id>/<str:decision>/', views.association_respond, name='association_respond'),
    path('inventory/', views.inventory, name='inventory'),
]
