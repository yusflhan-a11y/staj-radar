# Staj Radar Mobil Uygulaması (Expo + React Native)

iOS, Android ve Web için geliştirilmiş Staj Radar mobil istemcisi.

## Sekmeler
- **Keşfet:** Aktif ve Geçmiş (son 30 günde kapanan) ilanlar, bölüm hapları, arama ve filtre penceresi
- **Kaydedilenler:** Kaydedildi / Başvuruldu / Mülakat durum takibi
- **Başvurulanlar:** Kartlardaki onay ikonuyla işaretlenen başvuruların listesi
- **Radar:** Canlı aktif/geçmiş sayaçları, bölüm yoğunluğu, tema seçimi ve API bağlantısı

## Kurulum ve Çalıştırma

```bash
cd mobile
npm install
npx expo start
```

## Doğrulama

```bash
npm --prefix mobile run typecheck
npm --prefix mobile run lint
npm --prefix mobile test
```

## Backend API ile Bağlantı

1. Proje kök dizininde FastAPI sunucusunu aynı ağdaki cihazların erişebileceği şekilde başlatın:
   ```bash
   python3 main.py --api --host 0.0.0.0
   ```
2. Emülatör / Simülatör için varsayılan adresler otomatik seçilir:
   - iOS Simulator: `http://127.0.0.1:8000`
   - Android Emulator: `http://10.0.2.2:8000`
3. Fiziksel telefonda (Expo Go) kullanıyorsanız uygulamadaki **Radar** sekmesinden bilgisayarınızın yerel Wi-Fi IP adresini (`http://192.168.x.x:8000`) girip **Test et ve kaydet** butonuna dokunun.
