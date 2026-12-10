# SmartMarket

**SmartMarket** — do‘konlar, mahsulotlar, savdo jarayoni (chek va refund) hamda foydalanuvchi rollarini boshqarish uchun Django asosida yozgan loyiham. Tizim Docker orqali ishga tushirishga moslangan.

## Loyiha tuzilmasi

- **`custom_auth`** — foydalanuvchilar, rollar (`Owner`, `Manager`, `Cashier`) va do‘kon profillari (`ShopProfile`)
- **`products`** — kategoriyalar va mahsulotlar (`Category`, `Product`), narx va ombor qoldig‘i nazorati
- **`sales`** — savdo yaratish, cheklar, qaytarish (`refund`) va hisobotlar (`Sale`, `SaleItem`)
- **`dashboard`** — boshqaruv paneli va kundalik ish oqimlari

## Kerakli dasturlar

Loyihani noldan ishga tushirish uchun kompyuteringizda quyidagilar o‘rnatilgan bo‘lishi kerak:
- **Git**
- **Docker** va **Docker Compose**

## Loyihani noldan Docker orqali ishga tushirish

### 1. Loyihani ko‘chirib olish

```bash
git clone https://github.com/sardorcoder09/SmartMarket.git
cd SmartMarket
copy .env.example .env
docker compose up --build -d
docker compose logs -f 
docker compose down