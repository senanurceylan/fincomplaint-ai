# Web arayüzü (Aşama 6): kurulum ve çalıştırma

React 19 + TypeScript + Vite 7, Tailwind CSS 4, React Router 7, TanStack Query 5, Recharts 3.
Kod `frontend/` klasöründe. Arayüz mevcut FastAPI backend'ini kullanır; API alanları
`src/fincomplaint/api/schemas.py` ile birebir aynı (`frontend/src/api/types.ts`).

## MacBook'ta backend ve frontend birlikte

Ön koşullar: backend kurulumu tamam ([BACKEND_KURULUM.md](BACKEND_KURULUM.md): PostgreSQL, `models/`, kullanıcılar),
Node.js 20.19+ ya da 22 (`brew install node@22`).

**Terminal 1: backend**

```bash
cd fincomplaint-ai
source .venv/bin/activate
export PYTHONPATH=src
export FINCOMPLAINT_DATABASE_URL=postgresql+psycopg://fincomplaint:<parola>@localhost:5432/fincomplaint
export FINCOMPLAINT_MODEL_DIR=models
uvicorn fincomplaint.api.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2: frontend**

```bash
cd fincomplaint-ai/frontend
npm ci
npm run dev            # http://127.0.0.1:5173
```

Tarayıcıda http://127.0.0.1:5173 açılır. Giriş ekranına `python -m fincomplaint.api.cli create-user ...` komutunun
verdiği tokenı girin. Rol (intake / expert / admin) tokenın sahibinden gelir (`GET /me`).

Vite geliştirme sunucusu `/api/*` isteklerini `http://127.0.0.1:8000`'e aktarır (`vite.config.ts`). Bu yüzden
backend'e CORS eklemek gerekmedi. Backend başka adresteyse: `FINCOMPLAINT_API_URL=http://... npm run dev`.

Üretim derlemesini yerelde denemek: `npm run build && npm run preview` (http://127.0.0.1:4173, aynı proxy).

## Komutlar

| Komut | İşlev |
|---|---|
| `npm run typecheck` | TypeScript (strict) |
| `npm run lint` | ESLint, uyarı sınırı 0, `no-console` hata |
| `npm test` | Vitest + Testing Library + MSW (bileşen ve API entegrasyon testleri) |
| `npm run build` | Typecheck + production build (`dist/`) |

GitHub Actions'ta `frontend` işi bu dört adımı çalıştırır (`.github/workflows/tests.yml`).

## Ekranlar

| Ekran | Rol | Uç noktalar |
|---|---|---|
| Dashboard | hepsi | `/model/info`; uzman/admin: `/queues`; intake/admin: `/complaints/mine` |
| Şikâyet Analizi | hepsi (kaydetme: intake/admin) | `POST /analyze`, `POST /complaints` |
| Uzman İnceleme | expert, admin | `/review/product-queue`, `/queues`, `/queues/{ürün}`, `/complaints/{id}`, `/complaints/{id}/issue-suggestions`, `POST /complaints/{id}/product`, `POST /complaints/{id}/issue`, `/complaints/{id}/history` |
| Model İzleme | hepsi | `/model/info` + statik `frontend/src/content/research-results.json` |

Aşama 6'da backend'e eklenenler (testleri `tests/test_api.py`):
- `GET /me`: tokenın kullanıcı adı ve rolü. Arayüz yalnızca görünümü seçer, yetkiyi her uç nokta yine kendisi denetler.
- `GET /complaints/mine` (intake, admin): kullanıcının kendi gönderdiği kayıtların durumu. Metin ve uzman geçmişi yok.
- `GET /complaints/{id}/history` yanıtına `actors` (kullanıcı kimliği → kullanıcı adı) eklendi.

## Bilimsel kurallar arayüzde nasıl uygulanıyor

- 0,83 eşiği ve %5 hedefi yalnızca **ürün** güveninin yanında gösterilir. Güven çubuğu ve yüzde yalnızca ürün için var.
- Sorun önerileri sıra numarası ve "sıralama skoru" ile gösterilir; yüzde, güven çubuğu ya da eşik yoktur ve her
  yerde "kalibre olasılık değildir" notu bulunur.
- Sorunu her zaman uzman seçer. Seçim iki adımlıdır (seç → "Onayla ve tamamla"). Tamamlanan kayıtta form gösterilmez;
  backend de 409 döndürür.
- Uzman ürünü değiştirmeden önce yeni ürünün Top-3 önerileri önizlenir (`issue-suggestions`, kaydedilmez).
- Model İzleme'deki tüm sayılar `scripts/build_research_json.py` ile `reports/` altındaki JSON/CSV çıktılarından
  üretilir ve "çevrimdışı deney" olarak etiketlenir. Canlı kuyruk sayıları yalnızca Dashboard'dadır.
  `tests/test_research_json.py`, JSON raporlardan farklılaşırsa CI'ı kırar. Raporlar değişince:
  `python scripts/build_research_json.py`.
- Aşama 4'ün %5 ortak hata hedefinin sağlanamadığı ayrı, kırmızı bir bölümde gösterilir.
- Analiz ekranındaki örnek metinler elle yazılmıştır (`frontend/src/content/demoTexts.ts`); gerçek şikâyet ya da ölçüm değildir.

## Güvenlik

Geliştirme ortamı tasarımı:
- Token yalnızca JavaScript belleğinde tutulur (`frontend/src/auth/tokenStore.ts`). localStorage, sessionStorage,
  çerez ya da URL kullanılmaz; sayfa yenilenince oturum kapanır.
- Token yalnızca `Authorization: Bearer` başlığında gönderilir. Giriş alanı `type=password`, `autocomplete=off`.
  ESLint `no-console` kuralı hata verir; arayüz token ya da şikâyet metnini loglamaz. `Referrer-Policy: no-referrer`.
- Herhangi bir istek 401 alırsa oturum kapanır ve giriş ekranına dönülür. 403 yetki mesajı olarak gösterilir.
- Uzman İnceleme ekranı arayüzde rol kontrolüyle korunur (intake kullanıcısı ekranı açamaz, istek de atılmaz),
  ama asıl yetki backend'dedir. Intake kullanıcısı şikâyet metinlerini ve uzman geçmişini göremez: backend bu rol için
  metni `null` döndürür, `/history` 403 verir.

**Üretimde ayrıca gerekenler (bu prototipte yok):**
- Elle girilen uzun ömürlü token yerine gerçek kimlik doğrulama: kurumsal SSO / OIDC (Authorization Code + PKCE).
- Oturumun tarayıcıda JavaScript'in okuyamadığı `HttpOnly; Secure; SameSite=Strict` çerezde tutulması, kısa ömürlü
  erişim tokenı, yenileme ve sunucu tarafında oturum iptali; çerez kullanılırsa CSRF koruması.
- Yalnızca HTTPS, sıkı Content-Security-Policy, HSTS; API ile arayüzün aynı kökten (ters vekil) sunulması.
- Token/kullanıcı denetim kayıtları, hız sınırlama, kişisel veri için saklama ve maskeleme politikası.
