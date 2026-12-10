from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.core.exceptions import ValidationError
from custom_auth.models import Role, ShopProfile
from products.models import Product
from .models import Sale, SaleItem


def get_shop_for_user(user, shop_id=None):
    """Faol foydalanuvchi (Owner, Manager yoki Cashier) tegishli do'konni aniqlaydi."""
    if not user or not user.is_authenticated or not getattr(user, 'is_active', False):
        return None

    if user.role == Role.OWNER:
        shops = ShopProfile.objects.filter(owner=user).order_by('id')
    elif user.role in (Role.MANAGER, Role.CASHIER):
        shops = ShopProfile.objects.filter(employees=user).order_by('id')
    else:
        return None

    if shop_id is not None:
        return shops.filter(pk=shop_id).first()

    return shops.first()


class SaleService:
    @staticmethod
    @transaction.atomic
    def create_sale(cashier, items_data):
        """
        items_data formati: [{'product_id': 1, 'quantity': 2}, ...]
        Ombordagi qoldiqni tekshiradi, kamaytiradi va sof foydani hisoblab chek yaratadi.
        """
        if not items_data:
            raise ValidationError("Savdo qilish uchun kamida bitta mahsulot tanlanishi shart.")

        shop = get_shop_for_user(cashier)
        if not shop:
            raise ValidationError("Foydalanuvchiga biriktirilgan do'kon topilmadi.")

        total_amount = Decimal('0.00')
        total_profit = Decimal('0.00')
        sale_items_to_create = []
        products_to_update = []

        for item in items_data:
            product_id = item.get('product_id')
            try:
                quantity = Decimal(str(item.get('quantity', 0)))
            except (InvalidOperation, TypeError):
                raise ValidationError("Mahsulot miqdori noto'g'ri formatda kiritilgan.")

            if quantity <= 0:
                raise ValidationError("Sotilayotgan miqdor 0 dan katta bo'lishi shart.")

            try:
                product = Product.objects.select_for_update().get(id=product_id, shop=shop, is_active=True)
            except Product.DoesNotExist:
                raise ValidationError(f"ID {product_id} bo'lgan faol mahsulot bu do'konda topilmadi.")

            if product.stock < quantity:
                raise ValidationError(
                    f"'{product.title}' mahsulotidan omborda yetarli emas! Qoldiq: {product.stock} {product.get_unit_display()}."
                )

            item_total = product.price * quantity
            item_profit = (product.price - product.cost_price) * quantity

            total_amount += item_total
            total_profit += item_profit

            product.stock -= quantity
            products_to_update.append(product)

            sale_items_to_create.append({
                'product': product,
                'quantity': quantity,
                'price': product.price,
                'cost_price': product.cost_price,
            })

        sale = Sale.objects.create(
            shop=shop,
            cashier=cashier,
            total_amount=total_amount,
            profit=total_profit,
        )

        SaleItem.objects.bulk_create([
            SaleItem(
                sale=sale,
                product=data['product'],
                quantity=data['quantity'],
                price=data['price'],
                cost_price=data['cost_price'],
            )
            for data in sale_items_to_create
        ])

        Product.objects.bulk_update(products_to_update, ['stock'])
        return sale

    @staticmethod
    @transaction.atomic
    def return_sale(sale_id, user):
        """
        Chekni qaytarish (Refund): faqat Owner yoki Manager bajara oladi
        va ombordagi mahsulot qoldiqlarini qayta tiklaydi.
        """
        if not user or not user.is_authenticated:
            raise ValidationError("Avtorizatsiyadan o'tish talab etiladi.")

        if not (user.is_superuser or user.role in [Role.OWNER, Role.MANAGER]):
            raise ValidationError("Chekni qaytarish huquqi faqat do'kon egasi yoki menejerda bor.")

        shop = get_shop_for_user(user)
        if not shop:
            raise ValidationError("Sizga biriktirilgan do'kon topilmadi.")

        try:
            sale = Sale.objects.select_for_update().get(id=sale_id, shop=shop)
        except Sale.DoesNotExist:
            raise ValidationError("Bunday chek topilmadi yoki sizning do'koningizga tegishli emas.")

        if sale.is_returned:
            raise ValidationError("Bu chek allaqachon qaytarilgan.")

        items = list(sale.items.select_related('product').all())
        product_ids = [item.product_id for item in items]

        # Barcha mahsulotlarni bitta so'rovda qulflab olamiz
        locked_products = {
            p.id: p for p in Product.objects.select_for_update().filter(id__in=product_ids)
        }

        products_to_update = []
        for item in items:
            product = locked_products.get(item.product_id)
            if product:
                product.stock += item.quantity
                products_to_update.append(product)

        if products_to_update:
            Product.objects.bulk_update(products_to_update, ['stock'])

        sale.is_returned = True
        sale.save(update_fields=['is_returned'])
        return sale