from django.db import transaction
from rest_framework import generics, permissions
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated

from custom_auth.models import Role, ShopProfile
from custom_auth.permissions import RequireReLoginEvery4Days
from ..models import Category, Product
from ..serializers import CategorySerializer, ProductSerializer

def get_shop_for_user(user):
    """Foydalanuvchi (Owner yoki Xodim) tegishli bo'lgan do'konni aniqlaydi."""
    if not user or not user.is_authenticated:
        return None
    if user.role == Role.OWNER:
        return ShopProfile.objects.filter(owner=user).order_by('id').first()
    return ShopProfile.objects.filter(employees=user).order_by('id').first()


class CatalogPermission(permissions.BasePermission):
    """Ko'rish hamma avtorizatsiyalangan foydalanuvchiga, yozish Owner/Manager ga, o'chirish Owner ga."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.method == 'DELETE':
            return bool(user.is_superuser or user.role == Role.OWNER)
        if request.method == 'PUT':
            return bool(user.is_superuser or user.role == Role.OWNER or user.role == Role.MANAGER)
        if request.method == 'POST':
            return bool(user.is_superuser or user.role == Role.OWNER)
        return bool(user.is_superuser or user.role in (Role.OWNER, Role.MANAGER))


class ShopContextMixin:
    def get_shop(self):
        if hasattr(self, '_shop'):
            return self._shop

        user = self.request.user
        if not user.is_authenticated:
            self._shop = None
            return None

        if user.is_superuser:
            shops = ShopProfile.objects.order_by('id')
        elif user.role == Role.OWNER:
            shops = ShopProfile.objects.filter(owner=user).order_by('id')
        else:
            shops = ShopProfile.objects.filter(employees=user).order_by('id')

        shop_id = self.request.query_params.get('shop_id') or self.request.headers.get('X-Shop-Id')
        shop_count = shops.count()
        if shop_id:
            if not str(shop_id).isdigit():
                raise ValidationError({"shop_id": "Do'kon ID raqam bo'lishi kerak."})
            shop = shops.filter(pk=int(shop_id)).first()
            if not shop:
                raise PermissionDenied("Sizda bu do'konga kirish huquqi yo'q.")
        elif shop_count == 1:
            shop = shops.first()
        elif shop_count > 1:
            raise ValidationError({'shop_id': "Bir nechta do'koningiz bor,Qaysi do'kon ekanligini ko'rsating."})
        else:
            shop = None

        self._shop = shop
        return shop

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['shop'] = self.get_shop()
        return context


class CategoryListCreateAPIView(ShopContextMixin, generics.ListCreateAPIView):
    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticated, RequireReLoginEvery4Days, CatalogPermission]

    def get_queryset(self):
        shop = self.get_shop()
        if not shop:
            return Category.objects.none()
        return Category.objects.select_related('shop', 'owner', 'parent').filter(shop=shop).order_by('name')

    def perform_create(self, serializer):
        shop = self.get_shop()
        if not shop:
            raise ValidationError({"shop": "Avval do'kon profili yaratilishi kerak."})
        with transaction.atomic():
            serializer.save(shop=shop, owner=self.request.user)


class CategoryDetailAPIView(ShopContextMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticated, RequireReLoginEvery4Days, CatalogPermission]

    def get_queryset(self):
        shop = self.get_shop()
        if not shop:
            return Category.objects.none()
        return Category.objects.select_related('shop', 'owner', 'parent').filter(shop=shop)


class ProductListCreateAPIView(ShopContextMixin, generics.ListCreateAPIView):
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated, RequireReLoginEvery4Days, CatalogPermission]

    def get_queryset(self):
        shop = self.get_shop()
        if not shop:
            return Product.objects.none()

        qs = Product.objects.select_related('shop', 'owner', 'category').filter(shop=shop).order_by('-created_at')
        category_id = self.request.query_params.get('category')
        if category_id:
            if not str(category_id).isdigit():
                raise ValidationError({"category": "Kategoriya ID raqam bo'lishi kerak."})
            qs = qs.filter(category_id=int(category_id))
        return qs

    def perform_create(self, serializer):
        shop = self.get_shop()
        if not shop:
            raise ValidationError({"shop": "Avval do'kon profili yaratilishi kerak."})

        category = serializer.validated_data.get('category')
        if category and category.shop_id != shop.id:
            raise ValidationError({"category": "Bu kategoriya boshqa do'konga tegishli."})

        with transaction.atomic():
            serializer.save(shop=shop, owner=self.request.user)


class ProductDetailAPIView(ShopContextMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated, RequireReLoginEvery4Days, CatalogPermission]

    def get_queryset(self):
        shop = self.get_shop()
        if not shop:
            return Product.objects.none()
        return Product.objects.select_related('shop', 'owner', 'category').filter(shop=shop)

    def perform_update(self, serializer):
        shop = self.get_shop()
        category = serializer.validated_data.get('category', serializer.instance.category)
        if shop and category and category.shop_id != shop.id:
            raise ValidationError({"category": "Bu kategoriya boshqa do'konga tegishli."})
        with transaction.atomic():
            serializer.save()