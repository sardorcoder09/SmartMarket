from django.http import HttpResponse

from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'', views.SaleViewSet, basename='sale')

app_name = 'sales'

def push(request):
    return HttpResponse("OK",status=200)

urlpatterns = [
    # DRF API
    path('api/', include(router.urls)),

    # Web HTML sahifalar
    path('pos/', views.cashier_pos_view, name='cashier_pos'),
    path('history/', views.sales_list_view, name='sales_list'),
    path('history/<int:pk>/', views.sales_detail_view, name='sales_detail'),
    path('filter/', views.sales_history_filtered_view, name='sales_history_filtered'),
    path('report/', views.sales_report_view, name='sales_report'),
    path('export-excel/', views.export_sales_excel, name='export_sales_excel'),
    path('<int:pk>/return/', views.return_sale_view, name='return_sale'),
    path('ping/', push, name="ping"),
]