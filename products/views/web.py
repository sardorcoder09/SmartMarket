from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from custom_auth.models import Role, ShopProfile
from ..forms import CategoryForm, ProductForm
from ..models import Category, Product
from .api import get_shop_for_user
from django.db.models.deletion import ProtectedError
from django.views.decorators.http import require_POST


def get_active_shop(request):
    shop = get_shop_for_user(request.user)
    shop_id = request.GET.get('shop_id') or request.POST.get('shop_id')

    # Agar owner URL orqali aniq bir do'konni tanlagan bo'lsa
    if shop_id and request.user.role == Role.OWNER:
        selected_shop = ShopProfile.objects.filter(id=shop_id, owner=request.user).first()
        if selected_shop:
            return selected_shop

    return shop

def owner_only(user):
    return bool(user and user.is_authenticated and user.is_active and user.role == Role.OWNER)

def menejer_or_owner_only(user):
    return bool(user and user.is_authenticated and user.is_active and (user.role == Role.MANAGER or user.role == Role.OWNER))


@login_required
def product_list_view(request):
    shop = get_active_shop(request)
    products = (
        Product.objects.select_related('shop', 'owner', 'category')
        .filter(shop=shop)
        .order_by('-created_at')
        if shop
        else Product.objects.none()
    )
    return render(request, 'products/product/list.html', {'products': products, 'shop': shop})


@login_required
@user_passes_test(owner_only)
def product_create_view(request):
    shop = get_active_shop(request)
    if not shop:
        messages.warning(request, "Avval do'kon profilini yarating.")
        return redirect('custom_auth:profile_settings')

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, shop=shop)
        if form.is_valid():
            with transaction.atomic():
                product = form.save(commit=False)
                product.shop = shop
                product.owner = shop.owner
                product.save()
            messages.success(request, "Mahsulot qo'shildi.")
            return redirect('products:product_list')
        messages.error(request, "Formada xatolik bor.")
    else:
        form = ProductForm(shop=shop)

    return render(request, 'products/product/form.html', {'form': form, 'shop': shop})


@login_required
@user_passes_test(menejer_or_owner_only)
def product_update_view(request, pk):
    shop = get_active_shop(request)
    product = get_object_or_404(Product, pk=pk, shop=shop)

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product, shop=shop)
        if form.is_valid():
            with transaction.atomic():
                form.save()
            messages.success(request, "Mahsulot yangilandi.")
            return redirect('products:product_list')
        messages.error(request, "Formada xatolik bor.")
    else:
        form = ProductForm(instance=product, shop=shop)

    return render(request, 'products/product/form.html', {'form': form, 'shop': shop, 'product': product})


@login_required
@user_passes_test(owner_only)
@require_POST
def product_delete_view(request, pk):
    if request.method != 'POST':
        return redirect('products:product_list')

    shop = get_active_shop(request)
    product = get_object_or_404(Product, pk=pk, shop=shop)
    product.delete()
    messages.success(request, "Mahsulot o'chirildi.")
    return redirect('products:product_list')


@login_required
def category_list_view(request):
    shop = get_active_shop(request)
    categories = (
        Category.objects.select_related('shop', 'owner', 'parent')
        .filter(shop=shop)
        .order_by('name')
        if shop
        else Category.objects.none()
    )
    return render(request, 'products/category/list.html', {'categories': categories, 'current_shop': shop})


@login_required
@user_passes_test(owner_only)
def category_create_view(request):
    shop = get_active_shop(request)
    if not shop:
        messages.warning(request, "Avval do'kon profilini yarating.")
        return redirect('custom_auth:profile_settings')

    if request.method == 'POST':
        form = CategoryForm(request.POST, shop=shop)
        if form.is_valid():
            with transaction.atomic():
                category = form.save(commit=False)
                category.shop = shop
                category.owner = shop.owner
                category.save()
            messages.success(request, "Kategoriya qo'shildi.")
            return redirect('products:category_list')
        messages.error(request, "Formada xatolik bor.")
    else:
        form = CategoryForm(shop=shop)

    return render(request, 'products/category/form.html', {'form': form, 'shop': shop})


@login_required
@user_passes_test(menejer_or_owner_only)
def category_update_view(request, pk):
    category = get_object_or_404(Category, pk=pk)
    shop = get_active_shop(request)

    if request.method == 'POST':
        form = CategoryForm(request.POST, request.FILES, instance=category, shop=shop)
        if form.is_valid():
            obj = form.save(commit=False)
            if shop is not None and not obj.shop_id:
                obj.shop = shop
            obj.save()
            messages.success(request, f"'{obj.name}' kategoriyasi yangilandi!")
            return redirect('products:category_list')
    else:
        form = CategoryForm(instance=category, shop=shop)

    return render(request, 'products/category/form.html', {
        'form': form,
        'category': category,
        'title': "Kategoriyani tahrirlash",
    })

@login_required
@user_passes_test(owner_only)
@require_POST
def category_delete_view(request, pk):
    category = get_object_or_404(Category, pk=pk)
    try:
        name = category.name
        category.delete()
        messages.success(request, f"'{name}' kategoriyasi o'chirildi!")
    except ProtectedError:
        messages.error(request, "Bu kategoriyaga biriktirilgan mahsulotlar bor, avval ularni boshqa kategoriyaga o'tkazing.")
    return redirect('products:category_list')