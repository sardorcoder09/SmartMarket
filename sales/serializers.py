from decimal import Decimal

from rest_framework import serializers
from .models import Sale, SaleItem


class SaleItemInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=3, min_value=Decimal('0.001'))


class SaleCreateSerializer(serializers.Serializer):
    """Savdo yaratish uchun kiruvchi ma'lumotlar"""
    items = SaleItemInputSerializer(many=True, allow_empty=False)


class SaleItemSerializer(serializers.ModelSerializer):
    product_title = serializers.CharField(source='product.title', read_only=True)
    unit = serializers.CharField(source='product.unit', read_only=True)

    class Meta:
        model = SaleItem
        fields = ['id', 'product', 'product_title', 'unit', 'quantity', 'price', 'cost_price']
        read_only_fields = ['price', 'cost_price']


class SaleSerializer(serializers.ModelSerializer):
    items = SaleItemSerializer(many=True, read_only=True)
    cashier_name = serializers.CharField(source='cashier.username', read_only=True)
    shop_name = serializers.CharField(source='shop.name', read_only=True)

    class Meta:
        model = Sale
        fields = [
            'id',
            'shop',
            'shop_name',
            'cashier',
            'cashier_name',
            'total_amount',
            'profit',
            'is_returned',
            'items',
            'created_at',
        ]
        read_only_fields = ['shop', 'cashier', 'total_amount', 'profit', 'is_returned', 'created_at']