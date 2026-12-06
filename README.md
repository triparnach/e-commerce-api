# E-Commerce API

An e-commerce REST API built with FastAPI and SQLite. It provides JWT-authenticated customer accounts, product search, admin inventory management, shopping carts, order history, and Razorpay Payment Links with signed webhook verification.

**Roadmap project:** [E-Commerce API](https://roadmap.sh/projects/ecommerce-api)

## Features

- Customer registration and password login with signed JWT access tokens
- Argon2 password hashing
- Product catalogue with search and pagination
- Admin-only product creation, updates, and deactivation
- Customer shopping carts with stock checks
- Order history with saved product and price details
- Razorpay hosted Payment Links created with server-side prices
- Inventory reservation while a 30-minute payment link is active
- Signed, idempotent Razorpay webhooks for paid, expired, and cancelled links
- SQLite database with automatic table creation
- Interactive API documentation at `/docs`

## Technology

- Python 3.11+
- FastAPI and Uvicorn
- SQLAlchemy 2 and SQLite
- PyJWT and pwdlib with Argon2
- Razorpay Python SDK

## Run locally on Windows

Open PowerShell in this project folder and enter each line separately.

1. Create a virtual environment:

   ```powershell
   py -3.11 -m venv .venv
   ```

2. Activate it:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

3. Install the packages:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Create your private settings file:

   ```powershell
   Copy-Item .env.example .env
   ```

5. Open `.env`. Set a long random value for `JWT_SECRET_KEY` and enter your Razorpay **Test Mode** key ID and key secret. Keep `.env` private; it is excluded from Git.

6. Create the administrator account. The password is entered privately in the terminal:

   ```powershell
   python -m app.seed_admin
   ```

7. Start the API:

   ```powershell
   uvicorn app.main:app --reload
   ```

Open [http://localhost:8000/docs](http://localhost:8000/docs) to explore the API. SQLite creates `ecommerce.db` in the project folder the first time the app starts.

## Razorpay Test Mode setup

1. Sign in to the Razorpay Dashboard and switch to **Test Mode**.
2. Open **Settings → API Keys → Generate Key**. Copy the test key ID and test key secret into `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` in `.env`.
3. Keep Test Mode enabled. Test credentials simulate payments and do not move real money. Never commit or share your key secret. See [Razorpay's API key instructions](https://axisbank-docs.razorpay.com/payment-links/api/v1/).
4. To receive automatic order updates, create a webhook for your publicly reachable API URL ending in `/checkout/webhook`. Select `payment_link.paid`, `payment_link.expired`, and `payment_link.cancelled`, then copy the webhook secret into `RAZORPAY_WEBHOOK_SECRET` in `.env`.
5. Save `.env` and restart the API after changing it.

Razorpay Payment Links are valid for 30 minutes in this project. The API returns a hosted checkout URL; open it to complete a test payment. A signed webhook marks the order paid or restores the reserved stock when the link expires or is cancelled. The local webhook address must be reachable by Razorpay, so local testing needs a secure public tunnel or a deployed API URL.

Razorpay currently limits Test Mode to 30 Payment Links per business. [Payment Link API details](https://hdfcbank-collectnow-docs.razorpay.com/api/payments/payment-links/create-standard/)

## Try the main workflow

1. Use `POST /auth/register` to create a customer account.
2. Use `POST /auth/login` with the email as the username and the password. The response contains an access token.
3. In `/docs`, click **Authorize** and enter the token so customer-only routes are available.
4. Sign in as the administrator and use `POST /products` to add a product. Prices use paise; for example, ₹199.99 is `19999`.
5. Sign in as the customer, use `GET /products` to browse, then `POST /cart/items` to add a product.
6. Use `POST /checkout/session` to create a Razorpay Payment Link. The cart becomes a pending order and available stock is reserved.
7. Open the returned `checkout_url`. After payment or link expiry, the Razorpay webhook updates the order. Use `GET /orders` to see its status.

## API routes

| Method | Route | Access | Purpose |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | Public | Create a customer account |
| `POST` | `/auth/login` | Public | Get a JWT access token |
| `GET` | `/auth/me` | Customer | View the signed-in account |
| `GET` | `/products` | Public | Browse and search active products |
| `GET` | `/products/{product_id}` | Public | View one product |
| `POST` | `/products` | Admin | Add a product |
| `PATCH` | `/products/{product_id}` | Admin | Update product details or stock |
| `DELETE` | `/products/{product_id}` | Admin | Deactivate a product |
| `GET` | `/cart` | Customer | View the current cart |
| `POST` | `/cart/items` | Customer | Add a product to the cart |
| `PATCH` | `/cart/items/{product_id}` | Customer | Change a cart quantity |
| `DELETE` | `/cart/items/{product_id}` | Customer | Remove a cart item |
| `POST` | `/checkout/session` | Customer | Create a Razorpay Payment Link |
| `POST` | `/checkout/webhook` | Razorpay | Verify payment-link status events |
| `GET` | `/orders` | Customer | View personal order history |
| `GET` | `/health` | Public | Check whether the API is running |

## Important notes

- This implementation is intended for demonstration, not production. A production deployment needs monitoring, rate limiting, database migrations, and payment/inventory review.
- Never commit `.env`, Razorpay keys, customer data, or the local SQLite database. `.env.example` contains placeholders only.
- A browser opening or returning from the checkout link is not proof of payment. A valid Razorpay webhook is the source of truth.
- If a payment succeeds with an unexpected amount or currency, the order is marked `payment_review` and stock remains reserved for manual review.
- Product removal is a soft deactivation so historical order details remain available.

