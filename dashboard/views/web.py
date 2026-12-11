import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import F, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from custom_auth.models import Role, ShopProfile, User
from products.models import Category, Product
from sales.models import Sale, SaleItem
from sales.services import SaleService, get_shop_for_user


def is_owner(user):
    return bool(user and user.is_authenticated and user.is_active and user.role == Role.OWNER)

def is_cashier(user):
    return bool(user and user.is_authenticated and user.is_active and user.role == Role.CASHIER)


def is_owner_or_manager(user):
    return bool(
        user and user.is_authenticated and user.is_active and user.role in (Role.OWNER, Role.MANAGER)
    )


@login_required
def dashboard_redirect_view(request):
    """Foydalanuvchi roliga qarab tegishli panelga yo'naltirish"""
    role = request.user.role
    if role == Role.OWNER:
        return redirect('dashboard:owner_dashboard')
    if role == Role.MANAGER:
        return redirect('dashboard:manager_dashboard')
    if role == Role.CASHIER:
        return redirect('dashboard:cashier_dashboard')
    return redirect('custom_auth:login')


@login_required
@user_passes_test(is_owner)
def owner_dashboard_view(request):
    """Do'kon egasi (Owner) boshqaruv paneli"""
    shops = ShopProfile.objects.filter(owner=request.user).order_by('id')
    if not shops.exists():
        messages.warning(request, "Sizda hali do'kon profili mavjud emas. Avval do'kon yarating.")
        return redirect('custom_auth:profile_settings')

    shop_id = request.GET.get('shop_id')
    if shop_id and shop_id.isdigit():
        current_shop = get_object_or_404(ShopProfile, id=int(shop_id), owner=request.user)
    else:
        session_shop_id = request.session.get('current_shop_id')
        current_shop = shops.filter(id=session_shop_id).first() or shops.first()

    request.session['current_shop_id'] = current_shop.id

    products_qs = Product.objects.select_related('category').filter(shop=current_shop).order_by('-id')
    products_page_obj = Paginator(products_qs, 10).get_page(request.GET.get('product_page'))

    categories_qs = Category.objects.select_related('parent').filter(shop=current_shop).order_by('-id')
    categories_page_obj = Paginator(categories_qs, 10).get_page(request.GET.get('category_page'))

    employees_qs = current_shop.employees.all().order_by('-id')
    employees_page_obj = Paginator(employees_qs, 7).get_page(request.GET.get('employee_page'))

    active_sales = Sale.objects.select_related('cashier').filter(shop=current_shop, is_returned=False).order_by('-created_at')

    today = timezone.localdate()
    today_sales = active_sales.filter(created_at__date=today)
    month_sales = active_sales.filter(created_at__year=today.year, created_at__month=today.month)

    today_totals = today_sales.aggregate(
        revenue=Sum('total_amount'),
        profit=Sum('profit'),
    )
    month_totals = month_sales.aggregate(
        revenue=Sum('total_amount'),
        profit=Sum('profit'),
    )

    low_stock_products = Product.objects.filter(
        shop=current_shop,
        is_active=True,
        stock__lte=F('min_stock'),
    ).order_by('stock')

    product_summary = (
        SaleItem.objects.filter(sale__shop=current_shop, sale__is_returned=False)
        .values('product__title', 'product__unit')
        .annotate(
            total_quantity=Sum('quantity'),
            total_revenue=Sum(F('quantity') * F('price')),
            total_profit=Sum(F('quantity') * (F('price') - F('cost_price'))),
        )
        .order_by('-total_quantity')
    )

    context = {
        'shops': shops,
        'shops_count': shops.count(),
        'current_shop': current_shop,
        'total_products': products_qs.count(),
        'total_categories': categories_qs.count(),
        'employees': employees_qs,
        'sales': active_sales[:10],
        'product_summary': product_summary,
        'grand_total': active_sales.aggregate(total=Sum('total_amount'))['total'] or 0,
        'products_page_obj': products_page_obj,
        'categories_page_obj': categories_page_obj,
        'employees_page_obj': employees_page_obj,
        'today_revenue': today_totals['revenue'] or 0,
        'today_profit': today_totals['profit'] or 0,
        'today_count': today_sales.count(),
        'month_revenue': month_totals['revenue'] or 0,
        'month_profit': month_totals['profit'] or 0,
        'low_stock_products': low_stock_products,
    }
    return render(request, 'dashboard/owner_index.html', context)


@login_required
@user_passes_test(is_owner_or_manager)
def manager_dashboard_view(request):
    """Menejer (va Owner) boshqaruv paneli"""
    current_shop = get_shop_for_user(request.user)
    if not current_shop:
        return render(
            request,
            'dashboard/menejer_index.html',
            {'error': "Siz birorta ham do'konga biriktirilmagansiz!"},
        )

    products_qs = Product.objects.select_related('category').filter(shop=current_shop).order_by('-id')
    products_page_obj = Paginator(products_qs, 10).get_page(request.GET.get('product_page'))

    categories_qs = Category.objects.select_related('parent').filter(shop=current_shop).order_by('-id')
    categories_page_obj = Paginator(categories_qs, 5).get_page(request.GET.get('category_page'))

    recent_sales = Sale.objects.select_related('cashier').filter(shop=current_shop).order_by('-created_at')[:10]

    context = {
        'current_shop': current_shop,
        'products': products_page_obj.object_list,
        'products_page_obj': products_page_obj,
        'total_products': products_qs.count(),
        'categories': categories_page_obj.object_list,
        'categories_page_obj': categories_page_obj,
        'total_categories': categories_qs.count(),
        'recent_sales': recent_sales,
    }
    return render(request, 'dashboard/menejer_index.html', context)


@login_required
@user_passes_test(is_cashier)
def cashier_dashboard_view(request):
    """Kassir boshqaruv paneli"""
    current_shop = get_shop_for_user(request.user)
    if not current_shop:
        messages.error(request, "Siz hali birorta ham do'konga biriktirilmagansiz!")
        return render(request, 'dashboard/cashier_index.html', {'current_shop': None})

    today = timezone.localdate()
    today_sales = Sale.objects.filter(
        shop=current_shop,
        created_at__date=today,
        cashier=request.user,
        is_returned=False,
    )

    today_sales_total = today_sales.aggregate(total=Sum('total_amount'))['total'] or 0
    today_receipts_count = today_sales.count()
    total_products = Product.objects.filter(shop=current_shop, is_active=True).count()

    cashier_product_summary = (
        SaleItem.objects.filter(
            sale__shop=current_shop,
            sale__created_at__date=today,
            sale__cashier=request.user,
            sale__is_returned=False,
        )
        .values('product__title', 'product__unit')
        .annotate(
            total_quantity=Sum('quantity'),
            total_revenue=Sum(F('quantity') * F('price')),
        )
        .order_by('-total_quantity')
    )

    context = {
        'current_shop': current_shop,
        'today_sales_total': today_sales_total,
        'today_receipts_count': today_receipts_count,
        'total_products': total_products,
        'cashier_product_summary': cashier_product_summary,
        'recent_sales': today_sales.prefetch_related('items__product').order_by('-created_at')[:10],
    }
    return render(request, 'dashboard/cashier_index.html', context)


@login_required
@user_passes_test(is_cashier)
def cashier_pos_view(request):
    """Kassir uchun POS savdo oynasi"""
    shop = get_shop_for_user(request.user)
    if not shop:
        messages.error(request, "Sizga biriktirilgan do'kon topilmadi!")
        return redirect('dashboard:dashboard_redirect')

    products = Product.objects.select_related('category').filter(
        shop=shop,
        is_active=True,
        stock__gt=0,
    ).order_by('title')

    return render(request, 'dashboard/cashier_pos.html', {'shop': shop, 'products': products})


@login_required
@require_POST
@user_passes_test(is_cashier)
def create_sale_api(request):
    """POS terminaldan kelgan savatni SaleService orqali rasmiylashtirish"""
    try:
        data = json.loads(request.body)
        cart = data.get('cart', [])
        if not isinstance(cart, list) or not cart:
            return JsonResponse({'status': 'error', 'message': "Savat bo'sh!"}, status=400)

        items_data = [
            {
                'product_id': item.get('id') or item.get('product_id'),
                'quantity': item.get('quantity', 1),
            }
            for item in cart
        ]
        sale = SaleService.create_sale(cashier=request.user, items_data=items_data)
        return JsonResponse(
            {
                'status': 'success',
                'message': "Savdo muvaffaqiyatli saqlandi va ombor yangilandi!",
                'sale_id': sale.id,
                'total_amount': str(sale.total_amount),
            },
            status=201,
        )
    except ValidationError as e:
        msg = e.messages[0] if hasattr(e, 'messages') else str(e)
        return JsonResponse({'status': 'error', 'message': msg}, status=400)
    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': "Noto'g'ri JSON format!"}, status=400)


@login_required
@user_passes_test(is_owner)
def shop_list_view(request):
    shops = ShopProfile.objects.filter(owner=request.user).order_by('id')
    return render(request, 'dashboard/shop_list.html', {'shops': shops})


@login_required
@user_passes_test(is_owner)
def shop_add_view(request):
    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        shop_address = (request.POST.get('shop_address') or '').strip()
        if not name:
            messages.error(request, "Do'kon nomini kiritish majburiy!")
            return render(request, 'dashboard/shop_form.html', {'shop': None})

        shop = ShopProfile.objects.create(owner=request.user, name=name, shop_address=shop_address)
        messages.success(request, f"'{shop.name}' do'koni muvaffaqiyatli qo'shildi!")
        return redirect('dashboard:owner_dashboard')

    return render(request, 'dashboard/shop_form.html', {'shop': None})


@login_required
@user_passes_test(is_owner)
def shop_edit_view(request, shop_id):
    shop = get_object_or_404(ShopProfile, id=shop_id, owner=request.user)
    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        shop_address = (request.POST.get('shop_address') or '').strip()
        if name:
            shop.name = name
        shop.shop_address = shop_address
        shop.save(update_fields=['name', 'shop_address'])
        messages.success(request, "Do'kon ma'lumotlari yangilandi!")
        return redirect('dashboard:shop_list')

    return render(request, 'dashboard/shop_form.html', {'shop': shop})


@login_required
@user_passes_test(is_owner)
def employees_list_view(request):
    owner_shops = ShopProfile.objects.filter(owner=request.user)
    employees = User.objects.filter(working_shops__in=owner_shops).distinct().order_by('-id')
    return render(request, 'dashboard/employee_list.html', {'employees': employees})


@login_required
@user_passes_test(is_owner)
@require_POST
def toggle_employee_status(request, user_id):
    employee = get_object_or_404(User, id=user_id)
    shop = ShopProfile.objects.filter(owner=request.user, employees=employee).first()
    if not shop:
        messages.error(request, "Bu xodim sizning do'koningizga tegishli emas!")
        return redirect('dashboard:employees_list')

    employee.is_active = not employee.is_active
    employee.save(update_fields=['is_active'])
    holat = "bloklandi" if not employee.is_active else "faollashtirildi"
    messages.success(request, f"Xodim {employee.username} {holat}.")
    return redirect('dashboard:employees_list')


@login_required
@user_passes_test(is_owner)
@require_POST
def remove_employee_from_shop(request, user_id):
    employee = get_object_or_404(User, id=user_id)
    shop = ShopProfile.objects.filter(owner=request.user, employees=employee).first()
    if not shop:
        messages.error(request, "Bu xodim sizning do'koningizga tegishli emas!")
        return redirect('dashboard:employees_list')

    shop.employees.remove(employee)
    messages.success(request, f"Xodim {employee.username} do'kondan o'chirildi.")
    return redirect('dashboard:employees_list')


@login_required
def help_page_view(request):
    return render(request, 'dashboard/help.html')


def terms_page(request):
    return render(request, 'dashboard/terms.html')


def landing_page_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard:dashboard_redirect')
    return render(request, 'dashboard/landing_index.html')