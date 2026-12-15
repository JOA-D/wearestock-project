# WearStock

WearStock is a multi-tenant SaaS fashion-commerce platform. Each merchant manages a store workspace, catalog, stock and orders. Customer checkout uses **cash on delivery (COD)**. AI outfit coordination is deferred to a future phase.

## Stack
- Python / Django 5.2
- PostgreSQL in production; SQLite for local development
- Django templates, HTML, CSS, Bootstrap 5 and vanilla JavaScript
- Pillow for product and store image uploads

## Included in this initial MVP foundation
- Custom email-authenticated user model
- Multi-store model and owner / manager / staff membership records
- Individual storefront URLs, product listing, search and product detail
- Categories, products, image and color/size variant data models
- Customer records and COD order placement
- Order item snapshots, stock decrement, order status workflow
- Merchant dashboard, product creation, order list and basic metrics
- Django admin registrations

## Local setup (macOS / Linux)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py makemigrations accounts stores catalog orders
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Visit http://127.0.0.1:8000. Register a user, then create a store in the dashboard.

## PostgreSQL
Create a database and set `DATABASE_URL` in `.env`, e.g.:
```
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/wearstock
```
When `DATABASE_URL` is empty, SQLite is used. Never commit your real `.env` file or credentials.

## Product decisions
- Multi-tenant SaaS with store-scoped catalog, customer and order records.
- Cash on delivery is the only payment method in v1.
- Fashion categories are intended for men's, women's and children's collections.
- AI styling is a later phase, not included in v1.

## Known gaps before production
This repository is still an evolving MVP and is not production-ready. The merchant dashboard currently limits product creation and order-status changes to owners/managers; staff are read-only for these screens. Basic automated permission and tenant-isolation tests have been added, together with a GitHub Actions workflow, but the workflow has not yet reported a run in the repository. Still required: a real multi-item cart and checkout, product image upload UI and validation, variant/stock management UI, category management, customer accounts and order history, discounts, reporting, shipping configuration, pagination, audit trail, rate limiting, deployment setup, database backups and a full security review. Checkout now validates variant selection and uses database row locks for variant stock on databases that support them; it still needs broader integration testing before public launch.
