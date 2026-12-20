from django.urls import path

from . import views

app_name = 'customers'

urlpatterns = [
    path('dashboard/', views.customer_dashboard, name='dashboard'),
    path('rates/', views.rates, name='rates'),
    path('hubs/', views.hub_search, name='find_hubs'),
    path('request/new/<int:hub_id>/', views.create_request, name='create_request'),
    path('requests/', views.request_history, name='request_history'),
    path('requests/<int:pk>/', views.request_detail, name='request_detail'),
    path('requests/<int:pk>/status/', views.request_status, name='request_status'),
]
