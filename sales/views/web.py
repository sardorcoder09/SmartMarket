from datetime import datetime
import openpyxl
from django.db import transaction
from django.utils import timezone
from django.views.decorators.http import require_POST
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.paginator import Paginator
from django.db.models import Sum, F
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from custom_auth.models import Role
from products.models import Product
from ..models import Sale, SaleItem
from ..services import get_shop_for_user

def has_report_access(user):
    return bool(user and user.is_authenticated and (user.is_superuser or user.role in [Role.OWNER]))



def is_cashier(user):
    return bool(user and user.is_authenticated and user.is_active and (user.is_superuser or user.role == Role.CASHIER))

def is_menejer(user):
    return bool(user and user.is_authenticated and user.is_active and (user.is_superuser or user.role == Role.MANAGER or user.role == Role.OWNER))



@login_required
def cashier_pos_view(request):
    if not is_cashier(request.user):
        messages.error(request, "POS oynasiga faqat kassirlar kira oladi.")
        return redirect('sales:sales_list')
    shop = get_shop_for_user(request.user)
    if not shop:
        messages.error(request, "Sizga biriktirilgan do'kon topilmadi!")
        return redirect('custom_auth:profile_settings')

    products = Product.objects.select_related('category').filter(shop=shop, is_active=True, stock__gt=0).order_by('title')
    return render(request, 'dashboard/cashier_pos.html', {'shop': shop, 'products': products})


@login_required
def sales_list_view(request):
    if not has_report_access(request.user):
        messages.error(request, "Savdo tarixi va foyda hisobotini faqat do'kon egasi  ko'ra oladi.")
        return redirect('dashboard:dashboard_redirect')
    shop = get_shop_for_user(request.user)
    user = request.user

    if not shop:
        return redirect('custom_auth:profile_settings')
    else:
        qs = Sale.objects.filter(shop=shop).select_related('cashier', 'shop').order_by('-created_at')
        if user.role not in [Role.OWNER, Role.MANAGER]:
            qs = qs.filter(cashier=user)
        sales_list = qs

    query = request.GET.get('q')
    if query and query.isdigit():
        sales_list = sales_list.filter(id=int(query))

    paginator = Paginator(sales_list, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'dashboard/sales_list.html', {
        'sales': page_obj.object_list,
        'page_obj': page_obj,
        'is_paginated': page_obj.has_other_pages(),
        'current_shop': shop,
    })


@login_required
def sales_detail_view(request, pk):
    if not has_report_access(request.user):
        messages.error(request, "Bu sahifaga kirish huquqingiz mavjud emas.")
        return redirect('dashboard:dashboard_redirect')
    shop = get_shop_for_user(request.user)
    if not shop:
        return redirect('custom_auth:profile_settings')
    user = request.user
    qs = Sale.objects.select_related('cashier', 'shop').prefetch_related('items__product')

    if user.role in [Role.OWNER, Role.MANAGER]:
        sale = get_object_or_404(qs, pk=pk, shop=shop)
    else:
        sale = get_object_or_404(qs, pk=pk, shop=shop, cashier=user)

    return render(request, 'dashboard/sales_detail.html', {'sale': sale})


@login_required
def sales_history_filtered_view(request):
    if not has_report_access(request.user):
        messages.error(request, "Savdo tarixi va faqat do'kon egasi  ko'ra oladi.")
        return redirect('sales:sales_list')

    shop = get_shop_for_user(request.user)

    if not shop:
        sales = Sale.objects.none()
        sale_items = SaleItem.objects.none()
    else:
        sales = Sale.objects.filter(shop=shop, is_returned=False)
        sale_items = SaleItem.objects.filter(sale__shop=shop, sale__is_returned=False)

    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')

    if start_date:
        try:
            parsed_start = datetime.strptime(start_date, '%Y-%m-%d').date()
            sales = sales.filter(created_at__date__gte=parsed_start)
            sale_items = sale_items.filter(sale__created_at__date__gte=parsed_start)
        except ValueError:
            pass

    if end_date:
        try:
            parsed_end = datetime.strptime(end_date, '%Y-%m-%d').date()
            sales = sales.filter(created_at__date__lte=parsed_end)
            sale_items = sale_items.filter(sale__created_at__date__lte=parsed_end)
        except ValueError:
            pass

    sales = sales.select_related('cashier').order_by('-created_at')

    product_summary = sale_items.values(
        'product__title', 'product__unit'
    ).annotate(
        total_quantity=Sum('quantity'),
        total_revenue=Sum(F('quantity') * F('price')),
        total_profit=Sum(F('quantity') * (F('price') - F('cost_price'))),
    ).order_by('-total_quantity')

    totals = sales.aggregate(
        total=Sum('total_amount'),
        profit=Sum('profit'),
    )

    return render(request, 'dashboard/sales_history.html', {
        'sales': sales,
        'product_summary': product_summary,
        'grand_total': totals['total'] or 0,
        'grand_profit': totals['profit'] or 0,
        'current_shop': shop,
        'start_date': start_date or '',
        'end_date': end_date or '',
    })


@login_required
def sales_report_view(request):
    if not is_menejer(request.user):
        messages.error(request, "Savdo tarixi va foyda hisobotini faqat do'kon egasi yoki menejer ko'ra oladi.")
        return redirect('sales:sales_list')

    shop = get_shop_for_user(request.user)

    if not shop:
        sale_items = SaleItem.objects.none()
    else:
        sale_items = SaleItem.objects.filter(sale__shop=shop, sale__is_returned=False)

    product_report = sale_items.values(
        'product__title', 'product__unit'
    ).annotate(
        total_qty=Sum('quantity'),
        total_revenue=Sum(F('quantity') * F('price')),
        total_profit=Sum(F('quantity') * (F('price') - F('cost_price'))),
    ).order_by('-total_revenue')

    totals = sale_items.aggregate(
        grand_total=Sum(F('quantity') * F('price')),
        grand_profit=Sum(F('quantity') * (F('price') - F('cost_price'))),
    )

    return render(request, 'dashboard/sales_report.html', {
        'product_report': product_report,
        'total_sales_amount': totals['grand_total'] or 0,
        'total_profit_amount': totals['grand_profit'] or 0,
        'current_shop': shop,
    })


@login_required
def export_sales_excel(request):
    if not is_menejer(request.user):
        messages.error(request, "Savdo tarixi va foyda hisobotini faqat do'kon egasi yoki menejer ko'ra oladi.")
        return redirect('sales:sales_list')

    shop = get_shop_for_user(request.user)

    if not shop:
        sale_items = SaleItem.objects.none()
    else:
        sale_items = SaleItem.objects.filter(sale__shop=shop, sale__is_returned=False)

    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')

    if start_date:
        try:
            parsed_start = datetime.strptime(start_date, '%Y-%m-%d').date()
            sale_items = sale_items.filter(sale__created_at__date__gte=parsed_start)
        except ValueError:
            pass

    if end_date:
        try:
            parsed_end = datetime.strptime(end_date, '%Y-%m-%d').date()
            sale_items = sale_items.filter(sale__created_at__date__lte=parsed_end)
        except ValueError:
            pass

    product_report = sale_items.values(
        'product__title', 'product__unit'
    ).annotate(
        total_qty=Sum('quantity'),
        total_revenue=Sum(F('quantity') * F('price')),
        total_profit=Sum(F('quantity') * (F('price') - F('cost_price'))),
    ).order_by('-total_revenue')

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Savdo Hisoboti"

    ws.append(["#", "Mahsulot Nomi", "Jami Sotilgan Miqdor", "O'lchov Birligi", "Jami Tushum (So'm)", "Sof Foyda (So'm)"])

    for col in range(1, 7):
        cell = ws.cell(row=1, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for index, item in enumerate(product_report, start=1):
        ws.append([
            index,
            item['product__title'],
            float(item['total_qty']) if item['total_qty'] else 0,
            item['product__unit'] or 'dona',
            float(item['total_revenue']) if item['total_revenue'] else 0.0,
            float(item['total_profit']) if item['total_profit'] else 0.0,
        ])

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 5, 15)

    today_str = timezone.localdate().strftime('%Y-%m-%d')
    filename = f"SmartMarket_Savdo_Hisoboti_{today_str}.xlsx"

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename={filename}'
    wb.save(response)
    return response



@login_required
@require_POST
def return_sale_view(request, pk):
    if request.user.role not in [Role.OWNER, Role.MANAGER] and not request.user.is_superuser:
        messages.error(request, "Chekni faqat do'kon egasi yoki menejer qaytarishi mumkin.")
        return redirect('sales:sales_list')

    shop = get_shop_for_user(request.user)
    sale = get_object_or_404(Sale.objects.prefetch_related('items__product'), pk=pk, shop=shop)

    # 2. Avval qaytarilgan chekni ikkinchi marta qaytarmaslik
    if sale.is_returned:
        messages.warning(request, f"#{sale.id} raqamli chek allaqachon qaytarilgan.")
        return redirect('sales:sales_detail', pk=sale.id)

    # 3. Omborga mahsulotlarni qaytarish va chekni yopish
    with transaction.atomic():
        for item in sale.items.all():
            Product.objects.filter(pk=item.product_id).update(
                stock=F('stock') + item.quantity
            )
        sale.is_returned = True
        sale.save(update_fields=['is_returned'])

    messages.success(request, f"#{sale.id} raqamli chek muvaffaqiyatli qaytarildi va mahsulotlar omborga qo'shildi.")
    return redirect('sales:sales_detail', pk=sale.id)