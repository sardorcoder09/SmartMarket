from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError, ValidationError

from .models import Role, ShopProfile, User


class UserLoginForm(AuthenticationForm):
    """Username va parol orqali web login formasi."""

    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Username kiriting',
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Parolni kiriting',
        })
    )


class EmployeeCreateForm(forms.ModelForm):
    """Do'kon egasi tomonidan menejer yoki kassir yaratish formasi."""

    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Parol kiriting',
        })
    )

    class Meta:
        model = User
        fields = ['username', 'full_name', 'password', 'role']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Username'}),
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'F.I.O'}),
            'role': forms.Select(
                attrs={'class': 'form-select'},
                choices=[
                    (Role.MANAGER, "Menejer"),
                    (Role.CASHIER, "Kassir"),
                ],
            ),
        }

    def clean_role(self):
        role = self.cleaned_data.get('role')
        if role not in [Role.MANAGER, Role.CASHIER]:
            raise forms.ValidationError("Faqat Menejer yoki Kassir rolini tanlash mumkin.")
        return role

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if password:
            try:
                validate_password(password)
            except DjangoValidationError as exc:
                raise forms.ValidationError(list(exc.messages))
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        raw_password = self.cleaned_data.get('password')
        if raw_password:
            user.set_password(raw_password)
        if commit:
            user.save()
        return user


class ShopProfileForm(forms.ModelForm):
    """Do'kon profili formasi."""

    class Meta:
        model = ShopProfile
        fields = ['name', 'shop_address']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': "Do'kon nomini kiriting",
            }),
            'shop_address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'placeholder': "Do'kon manzilini kiriting",
            }),
        }


class UserProfileForm(forms.ModelForm):
    """Foydalanuvchi profilini (F.I.O va avatar) yangilash formasi."""

    class Meta:
        model = User
        fields = ['full_name', 'avatar']
        widgets = {
            'full_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'F.I.O',
            }),
            'avatar': forms.FileInput(attrs={
                'class': 'form-control',
            }),
        }







class RegisterForm(forms.ModelForm):
    """Yangi userning ro'yxatdan o'tishi uchun"""
    full_name = forms.CharField(
        label="To'liq ism-sharif",
        max_length=255,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "Ism-sharifingizni kiriting...",
        }),
    )
    username = forms.CharField(
        label="Foydalanuvchi nomi (username)",
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "Masalan: sardor_shop",
        }),
    )
    password1 = forms.CharField(
        label="Parol",
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': "Kamida 6 ta belgi...",
        }),
    )
    password2 = forms.CharField(
        label="Parolni tasdiqlang",
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': "Parolni qayta kiriting...",
        }),
    )

    class Meta:
        model = User
        fields = ['full_name', 'username']

    def clean_full_name(self):
        full_name = (self.cleaned_data.get('full_name') or '').strip()
        if not full_name:
            raise forms.ValidationError("To'liq ism-sharif bo'sh bo'lishi mumkin emas.")
        return full_name

    def clean_username(self):
        username = (self.cleaned_data.get('username') or '').strip()
        if not username:
            raise forms.ValidationError("Username bo'sh bo'lishi mumkin emas.")
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Bu username allaqachon band.")
        return username

    def clean_password2(self):
        password1 = self.cleaned_data.get('password1')
        password2 = self.cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Kiritilgan parollar bir-biriga mos kelmadi.")

        if password2:
            if len(password2) < 8:
                raise forms.ValidationError("Parol kamida 8 ta belgidan iborat bo'lishi kerak.")
            try:
                validate_password(password2)
            except ValidationError as exc:
                raise forms.ValidationError(list(exc.messages))

        return password2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data['username']
        user.full_name = self.cleaned_data['full_name']
        user.role = Role.OWNER
        user.is_active = False
        user.is_staff = False
        user.is_superuser = False
        user.set_password(self.cleaned_data['password2'])
        if commit:
            user.save()
        return user