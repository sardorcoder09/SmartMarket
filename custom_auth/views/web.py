import logging

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render

from custom_auth.forms import (
    EmployeeCreateForm,
    RegisterForm,
    ShopProfileForm,
    UserLoginForm,
    UserProfileForm,
)
from custom_auth.models import Role, ShopProfile
from sales.services import get_shop_for_user

User = get_user_model()
logger = logging.getLogger(__name__)


def owner_only(user):
    return bool(user and user.is_authenticated and user.is_active and user.role == Role.OWNER)


def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard:dashboard_redirect')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save(commit=False)
                user.is_active = False
                user.save()

            logger.info(
                "Yangi foydalanuvchi ro'yxatdan o'tdi (tasdiq kutmoqda): id=%s, username=%s, role=%s",
                user.pk,
                user.username,
                user.role,
            )
            messages.info(
                request,
                "Arizangiz qabul qilindi. Loyiha egasi akkauntingizni faollashtirgach tizimga kira olasiz.",
            )
            return redirect('custom_auth:login')
    else:
        form = RegisterForm()

    return render(request, 'custom_auth/register.html', {'form': form})




def user_login_view(request):
    if request.user.is_authenticated:
        return redirect('custom_auth:profile_settings')

    if request.method == 'POST':
        form = UserLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            if not user.is_active:
                messages.error(request, "Hisobingiz faol emas.")
                return render(request, 'custom_auth/login.html', {'form': form})

            login(request, user)
            messages.success(request, "Tizimga muvaffaqiyatli kirdingiz.")
            return redirect('dashboard:dashboard_redirect')
        messages.error(request, "Username yoki parol noto'g'ri.")
    else:
        form = UserLoginForm()

    return render(request, 'custom_auth/login.html', {'form': form})


@login_required
def logout_page(request):
    logout(request)
    messages.info(request, "Tizimdan chiqdingiz.")
    return redirect('dashboard:landing_page')


@login_required
def profile_settings(request):
    user = request.user
    shop = get_shop_for_user(user)
    is_owner = (user.role == Role.OWNER or user.is_superuser)

    if request.method == 'POST':
        user_form = UserProfileForm(request.POST, request.FILES, instance=user)
        shop_form = ShopProfileForm(request.POST, instance=shop) if is_owner else None

        user_valid = user_form.is_valid()
        shop_valid = shop_form.is_valid() if shop_form is not None else True

        if user_valid and shop_valid:
            with transaction.atomic():
                user_form.save()
                if shop_form is not None:
                    shop_obj = shop_form.save(commit=False)
                    shop_obj.owner = user
                    shop_obj.save()
            messages.success(request, "Ma'lumotlar saqlandi.")
            return redirect('dashboard:dashboard_redirect')

        messages.error(request, "Ma'lumotlarni tekshiring, xatolik bor.")
    else:
        user_form = UserProfileForm(instance=user)
        shop_form = ShopProfileForm(instance=shop) if user.role == Role.OWNER else None

    return render(
        request,
        'custom_auth/owner_settings.html',
        {'user_form': user_form, 'shop_form': shop_form, 'shop': shop},
    )


@login_required
@user_passes_test(owner_only)
def register_employee(request):
    shop_profile = ShopProfile.objects.filter(owner=request.user).first()
    if not shop_profile:
        messages.warning(request, "Avval do'kon profilini yarating.")
        return redirect('custom_auth:profile_settings')

    if request.method == 'POST':
        form = EmployeeCreateForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                employee = form.save()
                shop_profile.employees.add(employee)
            messages.success(request, f"{employee.username} do'konga xodim sifatida qo'shildi.")
            return redirect('custom_auth:employee_list')
        messages.error(request, "Formada xatolik bor.")
    else:
        form = EmployeeCreateForm()

    return render(
        request,
        'custom_auth/register_employee.html',
        {'form': form, 'shop_profile': shop_profile},
    )


@login_required
@user_passes_test(owner_only)
def employee_list_view(request):
    shop_ids = ShopProfile.objects.filter(owner=request.user).values_list('id', flat=True)
    employees = (
        User.objects.filter(working_shops__id__in=shop_ids)
        .prefetch_related('working_shops')
        .distinct()
        .order_by('-date_joined')
    )
    return render(request, 'custom_auth/employee_list.html', {'employees': employees})


@login_required
@user_passes_test(owner_only)
def employee_toggle_status_view(request, employee_id):
    if request.method != 'POST':
        return redirect('custom_auth:employee_list')

    shop_ids = ShopProfile.objects.filter(owner=request.user).values_list('id', flat=True)
    employee = get_object_or_404(User, id=employee_id, working_shops__id__in=shop_ids)

    employee.is_active = not employee.is_active
    employee.save(update_fields=['is_active', 'updated_at'])

    holat = "faollashtirildi" if employee.is_active else "bloklandi"
    messages.success(request, f"Xodim {holat}.")
    return redirect('custom_auth:employee_list')


@login_required
@user_passes_test(owner_only)
def shop_delete_view(request, shop_id):
    if request.method != 'POST':
        return redirect('custom_auth:profile_settings')

    shop = get_object_or_404(ShopProfile, id=shop_id, owner=request.user)
    try:
        shop.delete()
        messages.success(request, "Do'kon o'chirildi.")
    except ProtectedError:
        messages.error(
            request,
            "❌ Bu do'konni o'chirib bo'lmaydi! Bu do'konda mahsulotlar va sotuvlar tarixi mavjud!",
        )
    return redirect('custom_auth:profile_settings')


@login_required
@user_passes_test(owner_only)
def employee_edit_view(request, user_id):
    employee = get_object_or_404(User, id=user_id)
    shop = ShopProfile.objects.filter(owner=request.user, employees=employee).first()

    if not shop:
        messages.error(request, "Bu xodim sizning do'koningizga tegishli emas!")
        return redirect('dashboard:employees_list')

    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        role = (request.POST.get('role') or '').strip()
        full_name = (request.POST.get('full_name') or '').strip()
        password = (request.POST.get('password') or '').strip()

        if not username:
            messages.error(request, "Username kiritish majburiy!")
            return render(request, 'dashboard/employee_edit.html', {'employee': employee, 'shop': shop})

        if role not in (Role.MANAGER, Role.CASHIER):
            messages.error(request, "Noto'g'ri rol tanlandi!")
            return render(request, 'dashboard/employee_edit.html', {'employee': employee, 'shop': shop})

        if User.objects.filter(username__iexact=username).exclude(id=employee.id).exists():
            messages.error(request, "Bu username allaqachon band!")
            return render(request, 'dashboard/employee_edit.html', {'employee': employee, 'shop': shop})

        employee.username = username
        employee.role = role
        employee.full_name = full_name or ''

        if password:
            employee.set_password(password)

        employee.save()
        messages.success(request, f"'{employee.username}' ma'lumotlari muvaffaqiyatli yangilandi!")
        return redirect('dashboard:employees_list')

    return render(request, 'dashboard/employee_edit.html', {'employee': employee, 'shop': shop})


@login_required
def password_change_view(request):
    user = request.user

    if request.method == 'POST':
        old_password = (request.POST.get('old_password') or '').strip()
        new_password1 = (request.POST.get('new_password1') or '').strip()
        new_password2 = (request.POST.get('new_password2') or '').strip()

        if not old_password or not new_password1 or not new_password2:
            messages.error(request, "Barcha maydonlarni to'ldirish majburiy!")
            return render(request, 'custom_auth/password_change.html')

        if not user.check_password(old_password):
            messages.error(request, "Joriy parol noto'g'ri kiritildi!")
            return render(request, 'custom_auth/password_change.html')

        if new_password1 != new_password2:
            messages.error(request, "Yangi parollar bir-biriga mos kelmadi!")
            return render(request, 'custom_auth/password_change.html')

        if len(new_password1) < 8:
            messages.error(request, "Yangi parol kamida 8 ta belgidan iborat bo'lishi kerak!")
            return render(request, 'custom_auth/password_change.html')

        user.set_password(new_password1)
        user.save()
        update_session_auth_hash(request, user)

        messages.success(request, "Parolingiz muvaffaqiyatli o'zgartirildi!")
        return redirect('dashboard:dashboard_redirect')

    return render(request, 'custom_auth/password_change.html')