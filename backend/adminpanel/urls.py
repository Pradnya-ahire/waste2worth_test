from django.urls import path

from . import views

app_name = 'adminpanel'

urlpatterns = [
    path('hubs/', views.hub_list, name='hubs'),
    path('hubs/<int:hub_id>/<str:decision>/', views.hub_decide, name='hub_decide'),
    path('users/', views.user_list, name='users'),
    path('users/<int:user_id>/toggle/', views.user_toggle, name='user_toggle'),
    path('materials/', views.material_list, name='materials'),
    path('materials/new/', views.material_form, name='material_new'),
    path('materials/<int:material_id>/edit/', views.material_form, name='material_edit'),
    path('materials/<int:material_id>/delete/', views.material_delete, name='material_delete'),
    path('requests/', views.request_list, name='requests'),
    path('requests/<int:pk>/', views.request_detail, name='request_detail'),
    path('inventory/', views.inventory, name='inventory'),
]
