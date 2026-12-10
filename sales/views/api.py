from django.core.exceptions import ValidationError as DjangoValidationError, PermissionDenied
from drf_yasg.utils import swagger_auto_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from custom_auth.models import Role
from custom_auth.permissions import RequireReLoginEvery4Days
from ..models import Sale
from ..serializers import SaleCreateSerializer, SaleSerializer
from ..services import SaleService, get_shop_for_user


class SaleViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Savdolar (Cheklar) API:
    - GET /sales/api/ -> Do'kon savdolari ro'yxati
    - GET /sales/api/{id}/ -> Bitta chek tafsiloti
    - POST /sales/api/ -> Yangi savdo yaratish (ombordan ayiradi va foydani hisoblaydi)
    - POST /sales/api/{id}/refund/ -> Chekni qaytarish (omborga qaytaradi)
    """
    serializer_class = SaleSerializer
    permission_classes = [permissions.IsAuthenticated, RequireReLoginEvery4Days]

    def get_queryset(self):
        # Swagger schema generatsiyasi paytida xato chiqmasligi uchun
        if getattr(self, 'swagger_fake_view', False):
            return Sale.objects.none()

        user = self.request.user
        shop = get_shop_for_user(user)
        if not shop:
            return Sale.objects.none()

        qs = (
            Sale.objects.select_related('shop', 'cashier')
            .prefetch_related('items__product')
            .filter(shop=shop)
            .order_by('-created_at')
        )
        # Kassir faqat o'z cheklarini ko'radi, Owner va Manager hammasini
        if user.role not in [Role.OWNER, Role.MANAGER]:
            qs = qs.filter(cashier=user)
        return qs

    @swagger_auto_schema(request_body=SaleCreateSerializer, responses={201: SaleSerializer})
    def create(self, request, *args, **kwargs):
        input_serializer = SaleCreateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        try:
            sale = SaleService.create_sale(
                cashier=request.user,
                items_data=input_serializer.validated_data['items'],
            )
        except DjangoValidationError as e:
            msg = e.messages[0] if hasattr(e, 'messages') else str(e)
            return Response({'detail': msg}, status=status.HTTP_400_BAD_REQUEST)

        output_serializer = SaleSerializer(sale)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def refund(self, request, pk=None):
        """Chekni qaytarish (Refund) va ombor qoldiqlarini tiklash"""
        if not (request.user.is_superuser or request.user.role in [Role.OWNER, Role.MANAGER]):
            return Response(
                {'detail': "Chekni qaytarish huquqi faqat do'kon egasi yoki menejerda bor."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not (request.user.is_superuser or request.user.role in [Role.OWNER, Role.MANAGER]):
            raise PermissionDenied(
                "Chekni qaytarish huquqi faqat do'kon egasi va menejerga berilgan"
            )

        try:
            sale = SaleService.return_sale(sale_id=pk, user=request.user)
            return Response(
                {
                    'status': 'success',
                    'message': f"Chek #{sale.id} qaytarildi va ombor qoldiqlari tiklandi!",
                },
                status=status.HTTP_200_OK,
            )
        except DjangoValidationError as e:
            msg = e.messages[0] if hasattr(e, 'messages') else str(e)
            return Response({'detail': msg}, status=status.HTTP_400_BAD_REQUEST)