from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.text import slugify
from django.core.exceptions import ValidationError
from custom_auth.models import ShopProfile


class Unit(models.TextChoices):
    DONA = 'dona', "Dona"
    KG = 'kg', "Kilogramm (kg)"
    LITR = 'litr', "Litr (l)"
    METR = 'metr', "Metr (m)"


class Category(models.Model):
    shop = models.ForeignKey(
        ShopProfile,
        on_delete=models.CASCADE,
        related_name='categories',
        verbose_name="Do'kon",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='categories',
        verbose_name="Do'kon egasi",
    )
    name = models.CharField(max_length=255, verbose_name="Kategoriya nomi")
    slug = models.SlugField(max_length=255, blank=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='children',
        verbose_name="Ota kategoriya",
    )
    is_active = models.BooleanField(default=True, verbose_name="Faolligi")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Kategoriya"
        verbose_name_plural = "Kategoriyalar"
        indexes = [
            models.Index(fields=['shop', 'is_active']),
            models.Index(fields=['owner', 'is_active']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['shop', 'slug'],
                name='unique_category_slug_per_shop',
            ),
        ]
    def save(self, *args, **kwargs):
        if not self.slug and self.name:
            base_slug = slugify(self.name) or "category"
            slug = base_slug
            counter = 1
            while Category.objects.filter(shop=self.shop, slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base_slug}-{counter}"
            self.slug = slug
            super().save(*args, **kwargs)


    def __str__(self):
        return self.name


class Product(models.Model):
    shop = models.ForeignKey(
        ShopProfile,
        on_delete=models.CASCADE,
        related_name='products',
        verbose_name="Do'kon",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='products',
        verbose_name="Do'kon egasi",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='products',
        verbose_name="Kategoriya",
    )
    title = models.CharField(max_length=255, verbose_name="Mahsulot nomi")
    description = models.TextField(blank=True, verbose_name="Tavsifi")
    price = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="Sotuv narxi")
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="Tan narxi")
    stock = models.DecimalField(max_digits=10, decimal_places=3, default=0, verbose_name="Ombordagi miqdori")
    unit = models.CharField(max_length=20, choices=Unit.choices, default=Unit.DONA, verbose_name="O'lchov birligi")
    min_stock = models.DecimalField(max_digits=10, decimal_places=3, default=5, verbose_name="Kritik minimal qoldiq")
    image = models.ImageField(upload_to='products/', null=True, blank=True, verbose_name="Rasmi")
    is_active = models.BooleanField(default=True, verbose_name="Faolligi")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Mahsulot"
        verbose_name_plural = "Mahsulotlar"
        indexes = [
            models.Index(fields=['shop', 'is_active']),
            models.Index(fields=['owner', 'is_active']),
            models.Index(fields=['shop', 'title']),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(price__gte=0), name='product_price_gte_0'),
            models.CheckConstraint(condition=Q(cost_price__gte=0), name='product_cost_price_gte_0'),
            models.CheckConstraint(condition=Q(stock__gte=0), name='product_stock_gte_0'),
            models.CheckConstraint(condition=Q(min_stock__gte=0), name='product_min_stock_gte_0'),
        ]


    def clean(self):
        super().clean()
        shop = getattr(self, 'shop', None)
        owner = getattr(self, 'owner', None)
        if shop is not None and owner is not None and owner.pk != shop.owner_id:
            raise ValidationError({
                'owner': "Mahsulot egasi tanlangan do'kon egasi bilan mos bo'lishi kerak."
            })

    def __str__(self):
        unit_label = dict(Unit.choices).get(self.unit, self.unit)
        return f"{self.title} — {self.price} so'm ({self.stock} {unit_label})"