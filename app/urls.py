from django.urls import path
from . import api_views, views

urlpatterns = [
    # Pages
    path('', views.index, name='home'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('history/', views.history, name='history'),
    path('radar/', views.radar, name='radar'),
    path('incidents/<int:report_id>/', views.incident_detail, name='incident_detail'),

    # REST APIs
    path('api/health/', api_views.api_health, name='api_health'),
    path('api/telemetry/', api_views.api_telemetry, name='api_telemetry'),
    path('api/geocode/', api_views.api_geocode, name='api_geocode'),
    path('api/radar/', api_views.api_radar, name='api_radar'),
    path('api/analyze/', api_views.api_analyze, name='api_analyze'),
    path('api/incidents/', api_views.api_incidents_list, name='api_incidents_list'),
    path('api/incidents/retriage-unknown/', api_views.api_retriage_unknown, name='api_retriage_unknown'),
    path('api/incidents/<int:report_id>/', api_views.api_incident_detail, name='api_incident_detail'),
    path('api/incidents/<int:report_id>/status/', api_views.api_incident_status, name='api_incident_status'),
    path('api/incidents/<int:report_id>/delete/', api_views.api_incident_delete, name='api_incident_delete'),
    path('api/incidents/<int:report_id>/chat/', api_views.api_incident_chat, name='api_incident_chat'),
    path('api/dashboard-stats/', api_views.api_dashboard_stats, name='api_dashboard_stats'),
    path('api/export/csv/', api_views.api_export_csv, name='api_export_csv'),
    path('api/export/geojson/', api_views.api_export_geojson, name='api_export_geojson'),
    path('api/tiles/<str:provider>/<int:z>/<int:x>/<int:y>.png', api_views.api_tile_proxy, name='api_tile_proxy'),
]
