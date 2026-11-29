# FashionBay — fashionbay.biz

A Django store for garments, shoes and leather goods with real product photos,
cash on delivery and online payment through **SSLCommerz** (cards, bKash, Nagad, internet banking).

## What's inside

| Part | Where |
|---|---|
| Shop: categories, search, sort, product photo gallery, sizes | `/` and `/product/<slug>/` |
| Cart and checkout (COD or SSLCommerz) | `/cart/`, `/checkout/` |
| Order page with "Pay again" after a failed payment | `/order/<token>/` |
| **Admin**: upload photos, set prices and stock, manage orders, delivery fees | `/manage/` |
| SSLCommerz callbacks | `/payment/sslcommerz/success/ fail/ cancel/ ipn/` |

## Run it on your computer

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # keep DJANGO_DEBUG=True and SITE_URL=http://127.0.0.1:8000 locally
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/manage/, sign in, then:

1. **Store settings** → add: phone, address, delivery fees (inside/outside Dhaka), turn COD / SSLCommerz on or off.
2. **Products → Add**: name, category, price (৳), optional old price (shows a discount), stock, sizes,
   description, and upload photos at the bottom (lowest *position* = cover photo).
3. Change prices and stock straight from the product list (the columns are editable).
4. **Orders**: see every order, whether it was paid online, the bank reference, and change status
   (New → Confirmed → Shipped → Delivered).

## SSLCommerz

1. Get a **sandbox** account: https://developer.sslcommerz.com/registration/ — you'll get a Store ID and Store Password by email.
2. Put them in `.env` (`SSLCZ_STORE_ID`, `SSLCZ_STORE_PASSWORD`, `SSLCZ_SANDBOX=True`).
3. Test checkout with the sandbox test cards/wallets SSLCommerz gives you.
4. The IPN (server notice) only works when SSLCommerz can reach your site, so test IPN on the live server
   (or with a tunnel like ngrok and `SITE_URL` set to the tunnel address).
   Also set the IPN URL in your SSLCommerz merchant panel: `https://fashionbay.biz/payment/sslcommerz/ipn/`
5. To go live: apply for a live merchant account with SSLCommerz (trade licence etc.), then set the live
   Store ID/Password and `SSLCZ_SANDBOX=False`.

**How payments stay safe:** the store password is only on the server. An order is marked paid only after
the server calls SSLCommerz's Validation API with the `val_id` and checks that status is VALID/VALIDATED and that
`tran_id`, amount and currency (BDT) match the order. Success redirect and IPN can both arrive; marking
paid and taking stock happen only once. If SSLCommerz flags a payment as high risk (`risk_level` 1), it's
saved on the order so you can check before shipping.

## Put it online at fashionbay.biz

**Option A — cPanel hosting with "Setup Python App"** (common with BD hosting providers)
1. Create a Python app (3.10+), application root e.g. `fashionbay`, startup file `passenger_wsgi.py`, entry point `application`.
2. Upload this folder, create `.env` from `.env.example` (DEBUG False, your domain, SSLCommerz keys).
3. In the app's terminal: `pip install -r requirements.txt`, `python manage.py migrate`,
   `python manage.py collectstatic`, `python manage.py createsuperuser`.
4. Serve `/media/` (uploaded photos) from the `media/` folder: in cPanel point an alias or symlink
   `public_html/media` → `<app root>/media`. Enable free SSL (AutoSSL / Let's Encrypt) — SSLCommerz needs HTTPS.

**Option B — VPS (Ubuntu)**: gunicorn + nginx, nginx serving `/static/` from `staticfiles/` and `/media/` from `media/`,
Let's Encrypt for HTTPS.

## Tests

```bash
python manage.py test shop
```
Covers COD stock deduction, the gateway redirect, validated payment, double callbacks, wrong-amount rejection and failed payments (SSLCommerz is mocked).
