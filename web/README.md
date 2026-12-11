# Staj Radar Web Sitesi ve Uygulaması (Next.js + TypeScript)

Staj Radar için ürün tanıtım web sitesi (`/`) ve canlı ilan keşif web uygulaması (`/ilanlar`).

## Geliştirme ve Çalıştırma

```bash
cd web
npm install
npm run dev
```

Tarayıcıda `http://127.0.0.1:3000` adresini açın.

## Kalite Kontrolleri ve Statik Derleme (`out/`)

```bash
npm run typecheck
npm run lint
npm test
npm run build
```

Statik derleme çıktısını (`out/`) yerel olarak sunmak için:

```bash
npm start
```

(`package.json` içindeki `start` betiği `npx --yes serve out` çalıştırır.)

## Backend API Bağlantısı

Varsayılan olarak `http://127.0.0.1:8000` adresindeki FastAPI servisine bağlanır. Farklı bir adres kullanmak için `.env.local` içine yazabilirsiniz:

```bash
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

Ayrıca `/ilanlar` ekranının sağ üstündeki sunucu ayarları ikonundan adres çalışma zamanında da değiştirilebilir.
