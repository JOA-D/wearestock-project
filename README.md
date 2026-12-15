# WearStock

WearStock is a multi-tenant fashion-commerce platform. Each merchant can manage one or more store workspaces, products, categories, images, sizes, colors, inventory, customers, discount codes and orders. Customers can shop each store independently. **Cash on delivery (COD) is the only payment method in v1.** AI outfit coordination remains deferred to a future phase.

## Technology
- Python 3.12+ and Django 5.2
- PostgreSQL for production; SQLite for local development
- Django templates, HTML, CSS, Bootstrap 5 and vanilla JavaScript
- Pillow for product and store image uploads

## Current features

### Platform and merchant accounts
- Email-authenticated custom user model and account registration/login/logout.
- Multi-store memberships with owner, manager and staff roles.
- Merchant dashboard store switcher for accounts with more than one store.
- Store profile, contact details, logo, currency, address and delivery-fee settings.
- Store-scoped dashboard queries and role checks.

### Storefront and shopping
- Public store pages with product search and category filters.
- Product detail pages and multiple product images.
- Product options for color and size with individual prices and stock levels.
- Base inventory for products that do not use variants.
- Session-based cart supporting multiple products, quantity updates and item removal.
- Store-specific shipping fee and discount-code application.
- Multi-item checkout with server-side price and stock revalidation.
- Cash-on-delivery order confirmation and itemized receipt.

### Orders and customers
- Store-scoped customer profiles and order records.
- Customer order history for orders associated with their authenticated customer profile.
- Order status workflow for merchant owners and managers.
- Stock restoration when an order is cancelled; cancelled orders cannot be reopened through the merchant dashboard.
- Coupon codes with percentage or fixed discounts, active dates and usage limits.

### Merchant operations
- Product create/edit, multiple image uploads and image removal.
- Variant create/edit/delete and inventory updates.
- Category creation and deletion.
- Customer directory, sales summary and best-selling product report.
- Discount-code create/delete.
- Django admin registrations for platform-level management.

### Safety and testing
- Store scoping for catalog, customers, coupons and orders.
- Owner/manager write permissions for products, inventory, categories, discounts and store settings.
- Staff can view product and order screens but cannot change product/order management data.
- Automated tests cover merchant permissions, tenant isolation, multi-item checkout, coupons, customer order history and stock restoration.
- GitHub Actions workflow installs dependencies, checks migrations, runs Django system checks and runs the test suite.

## Local setup (macOS / Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Visit http://127.0.0.1:8000, register an account, create a store and add products from the dashboard. For inventory-managed products, set base stock or add color/size variants and their stock. Upload product images from the product edit page.

## PostgreSQL

Create a database and set `DATABASE_URL` in `.env`, for example:

```dotenv
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/wearstock
```

When `DATABASE_URL` is empty, SQLite is used. Never commit your real `.env` file or database credentials. Existing PostgreSQL databases and local DBngin configuration are not modified by this repository.

## Product decisions
- Multi-tenant commerce: each store's catalog, customers, coupons and orders are isolated.
- Cash on delivery only in v1; no online payment gateway is enabled.
- The storefront supports collections such as men's, women's and children's fashion through merchant-managed categories.
- AI styling/outfit coordination is a future phase and is not part of v1.

## Remaining work before production
WearStock now includes the core shopping and merchant workflows, but it is **not yet production-ready**. Remaining hardening includes deployment configuration, production media storage, email verification and password-reset email configuration, pagination and advanced reporting, audit logging, rate limiting, backup/restore procedures, monitoring, accessibility review, and a full security review. Customer order history is linked to orders placed while signed in; securely claiming older guest orders requires a verified identity flow. Run the local checks and review the CI result before deploying.
