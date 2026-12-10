from django.contrib.auth import get_user_model
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework.exceptions import PermissionDenied

from custom_auth.models import ShopProfile, Role
from custom_auth.permissions import IsOwner, RequireReLoginEvery4Days
from custom_auth.serializers import CustomTokenObtainPairSerializer, OwnerRegisterSerializer, UserSerializer, ShopProfileSerializer
from django.db import transaction

User = get_user_model()


class CustomLoginAPIView(TokenObtainPairView):
    permission_classes = [AllowAny]
    serializer_class = CustomTokenObtainPairSerializer


class RegisterAPIView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = OwnerRegisterSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                'message': "Muvaffaqiyatli ro'yxatdan o'tdingiz.",
                'tokens': {
                    'refresh': str(refresh),
                    'access': str(refresh.access_token),
                },
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'role': user.role,
                },
            },
            status=status.HTTP_201_CREATED,
        )


class MeAPIView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated, RequireReLoginEvery4Days]

    def get_object(self):
        return self.request.user


class ShopEmployeesAPIView(generics.ListAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsOwner, RequireReLoginEvery4Days]

    def get_queryset(self):
        shop_ids = ShopProfile.objects.filter(owner=self.request.user).values_list('id', flat=True)
        return (
            User.objects.filter(working_shops__id__in=shop_ids)
            .prefetch_related('owned_shops', 'working_shops')
            .distinct()
            .order_by('-date_joined')
        )


class LogoutAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return Response(
                {'detail': "Refresh token yuborilishi shart."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return Response(
                {'detail': "Noto'g'ri yoki muddati o'tgan refresh token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({'detail': "Tizimdan muvaffaqiyatli chiqildi."}, status=status.HTTP_200_OK)



class MyShopAPIView(generics.RetrieveUpdateAPIView):
    """
    Joriy owner'ning do'kon profilini olish (GET) va yangilash (PUT/PATCH).
    """

    serializer_class = ShopProfileSerializer
    permission_classes = [IsOwner, RequireReLoginEvery4Days]

    def get_object(self):
        shop = (
            ShopProfile.objects.select_related('owner')    # User modelidagim malumotlarni olish mumkin
            .prefetch_related('employees')                 # ushhbu dokonga biriktirilgan xodimlar
            .filter(owner=self.request.user)               # useri hozirgi sorov yub. userga tegisgli dokonlar
            .first()                                       # 1-sini oladi
        )
        if not shop:
            self.permission_denied(
                self.request,
                message="Sizda hali do'kon profili yaratilmagan. Avval /api/auth/api/shop/create/ orqali yarating.",
            )
        return shop


class ShopCreateAPIView(generics.CreateAPIView):
    """
    Yangi do'kon profili yaratish (faqat owner uchun).
    """

    serializer_class = ShopProfileSerializer
    permission_classes = [IsOwner, RequireReLoginEvery4Days]

    def perform_create(self, serializer):
        if self.request.user.role != Role.OWNER:
            raise PermissionDenied("Faqat do'kon egasi do'kon yarata oladi.")
        with transaction.atomic():
            serializer.save(owner=self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)