from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Category, Product, ProductVariant
from orders.models import Coupon, Customer, Order, OrderItem
from .models import Membership, Store


class MerchantDashboardPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="test-password-123",
        )
        cls.staff = User.objects.create_user(
            username="staff",
            email="staff@example.com",
            password="test-password-123",
        )
        cls.manager = User.objects.create_user(
            username="manager",
            email="manager@example.com",
            password="test-password-123",
        )
        cls.store = Store.objects.create(name="Main Store", slug="main-store")
        cls.other_store = Store.objects.create(
            name="Other Store",
            slug="other-store",
        )
        Membership.objects.create(
            store=cls.store,
            user=cls.owner,
            role=Membership.OWNER,
        )
        Membership.objects.create(
            store=cls.store,
            user=cls.staff,
            role=Membership.STAFF,
        )
        Membership.objects.create(
            store=cls.store,
            user=cls.manager,
            role=Membership.MANAGER,
        )
        cls.customer = Customer.objects.create(
            store=cls.store,
            full_name="Test Customer",
            phone="0590000000",
            address="Gaza",
        )
        cls.order = Order.objects.create(
            store=cls.store,
            customer=cls.customer,
            order_number="ORDER123456",
        )
        cls.other_customer = Customer.objects.create(
            store=cls.other_store,
            full_name="Other Customer",
            phone="0591111111",
            address="Gaza",
        )
        cls.other_order = Order.objects.create(
            store=cls.other_store,
            customer=cls.other_customer,
            order_number="ORDER654321",
        )
        cls.foreign_category = Category.objects.create(
            store=cls.other_store,
            name="Foreign category",
            slug="foreign-category",
        )

    def test_anonymous_user_cannot_create_a_store(self):
        response = self.client.get(reverse("dashboard:create_store"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)

    def test_staff_cannot_open_product_creation(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("dashboard:product_create"))
        self.assertRedirects(response, reverse("dashboard:products"))

    def test_staff_cannot_change_order_status(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("dashboard:order_status", args=[self.order.pk]),
            {"status": Order.CONFIRMED},
        )
        self.assertRedirects(response, reverse("dashboard:orders"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.PENDING)

    def test_manager_can_change_order_status(self):
        self.client.force_login(self.manager)
        self.client.post(
            reverse("dashboard:order_status", args=[self.order.pk]),
            {"status": Order.CONFIRMED},
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.CONFIRMED)

    def test_member_cannot_access_another_stores_order(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("dashboard:order_status", args=[self.other_order.pk]),
            {"status": Order.CONFIRMED},
        )
        self.assertEqual(response.status_code, 404)
        self.other_order.refresh_from_db()
        self.assertEqual(self.other_order.status, Order.PENDING)

    def test_product_form_rejects_category_from_another_store(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("dashboard:product_create"),
            {
                "category": self.foreign_category.pk,
                "name": "Invalid cross-store product",
                "description": "Should not be saved",
                "base_price": "25.00",
                "compare_at_price": "",
                "is_active": "on",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            self.store.products.filter(
                name="Invalid cross-store product"
            ).exists()
        )



class StorefrontCartAndCheckoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="buyer", email="buyer@example.com",
            password="test-password-123",
        )
        self.store = Store.objects.create(
            name="Fashion Store", slug="fashion-store",
            shipping_fee="3.50",
        )
        self.other_store = Store.objects.create(
            name="Other Fashion Store", slug="other-fashion-store",
        )
        self.variant_product = Product.objects.create(
            store=self.store, name="Jacket", slug="jacket",
            base_price="30.00", stock_quantity=0,
        )
        self.variant = ProductVariant.objects.create(
            product=self.variant_product, sku="JACKET-BLK-M",
            color="Black", size="M", price="20.00", stock_quantity=4,
        )
        self.simple_product = Product.objects.create(
            store=self.store, name="Cap", slug="cap",
            base_price="10.00", stock_quantity=8,
        )
        self.foreign_product = Product.objects.create(
            store=self.other_store, name="Foreign item", slug="foreign-item",
            base_price="5.00", stock_quantity=5,
        )
        self.coupon = Coupon.objects.create(
            store=self.store, code="SAVE10",
            discount_type=Coupon.PERCENTAGE, value="10.00",
        )

    def test_cart_can_hold_multiple_products(self):
        self.client.post(
            reverse("storefront:cart_add", args=[self.store.slug]),
            {"product_id": self.variant_product.pk, "variant_id": self.variant.pk, "quantity": 1},
        )
        self.client.post(
            reverse("storefront:cart_add", args=[self.store.slug]),
            {"product_id": self.simple_product.pk, "quantity": 2},
        )
        response = self.client.get(reverse("storefront:cart", args=[self.store.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["lines"]), 2)
        self.assertEqual(response.context["subtotal"], Decimal("40.00"))

    def test_checkout_creates_multi_item_cod_order_and_decrements_stock(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("storefront:cart_add", args=[self.store.slug]),
            {"product_id": self.variant_product.pk, "variant_id": self.variant.pk, "quantity": 2},
        )
        self.client.post(
            reverse("storefront:cart_add", args=[self.store.slug]),
            {"product_id": self.simple_product.pk, "quantity": 1},
        )
        response = self.client.post(
            reverse("storefront:checkout", args=[self.store.slug]),
            {
                "full_name": "Buyer Person", "phone": "0591234567",
                "email": "buyer@example.com", "city": "Gaza",
                "address": "Gaza City", "coupon_code": "save10",
            },
        )
        order = Order.objects.get(store=self.store)
        self.assertRedirects(
            response,
            reverse("storefront:order_success", args=[self.store.slug, order.order_number]),
        )
        self.assertEqual(order.payment_method, "cash_on_delivery")
        self.assertEqual(order.items.count(), 2)
        self.assertEqual(order.subtotal, Decimal("50.00"))
        self.assertEqual(order.discount_amount, Decimal("5.00"))
        self.assertEqual(order.shipping_fee, Decimal("3.50"))
        self.assertEqual(order.total, Decimal("48.50"))
        self.variant.refresh_from_db()
        self.simple_product.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 2)
        self.assertEqual(self.simple_product.stock_quantity, 7)
        self.assertEqual(order.customer.user, self.user)
        self.coupon.refresh_from_db()
        self.assertEqual(self.coupon.uses, 1)

    def test_customer_can_see_only_their_linked_orders(self):
        customer = Customer.objects.create(
            store=self.store, user=self.user, full_name="Buyer",
            phone="0597654321", address="Gaza",
        )
        Order.objects.create(
            store=self.store, customer=customer, order_number="BUYERORDER01"
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:orders"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["orders"].values_list("order_number", flat=True)), ["BUYERORDER01"])

    def test_cart_cannot_add_product_from_another_store(self):
        response = self.client.post(
            reverse("storefront:cart_add", args=[self.store.slug]),
            {"product_id": self.foreign_product.pk, "quantity": 1},
        )
        self.assertEqual(response.status_code, 404)

    def test_invalid_coupon_does_not_create_order_or_reduce_stock(self):
        self.client.post(
            reverse("storefront:cart_add", args=[self.store.slug]),
            {"product_id": self.simple_product.pk, "quantity": 1},
        )
        response = self.client.post(
            reverse("storefront:checkout", args=[self.store.slug]),
            {
                "full_name": "Guest Buyer", "phone": "0599999999",
                "address": "Gaza", "coupon_code": "NOTREAL",
            },
        )
        self.assertRedirects(response, reverse("storefront:checkout", args=[self.store.slug]))
        self.assertFalse(Order.objects.filter(store=self.store).exists())
        self.simple_product.refresh_from_db()
        self.assertEqual(self.simple_product.stock_quantity, 8)



class OrderCancellationInventoryTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user(
            username="stockmanager", email="stockmanager@example.com",
            password="test-password-123",
        )
        self.store = Store.objects.create(name="Stock Store", slug="stock-store")
        Membership.objects.create(
            store=self.store, user=self.manager, role=Membership.MANAGER
        )
        self.customer = Customer.objects.create(
            store=self.store, full_name="Stock Buyer",
            phone="0598888888", address="Gaza",
        )
        self.simple_product = Product.objects.create(
            store=self.store, name="Simple item", slug="simple-item",
            base_price="12.00", stock_quantity=6,
        )
        self.variant_product = Product.objects.create(
            store=self.store, name="Variant item", slug="variant-item",
            base_price="20.00", stock_quantity=0,
        )
        self.variant = ProductVariant.objects.create(
            product=self.variant_product, sku="VAR-M",
            size="M", stock_quantity=3,
        )
        self.order = Order.objects.create(
            store=self.store, customer=self.customer,
            order_number="CANCELORDER1",
        )
        OrderItem.objects.create(
            order=self.order, product=self.simple_product,
            product_name=self.simple_product.name, unit_price="12.00",
            quantity=2, line_total="24.00",
        )
        OrderItem.objects.create(
            order=self.order, product=self.variant_product,
            variant=self.variant, product_name=self.variant_product.name,
            variant_label="M", unit_price="20.00",
            quantity=1, line_total="20.00",
        )
        self.simple_product.stock_quantity = 4
        self.simple_product.save(update_fields=["stock_quantity"])
        self.variant.stock_quantity = 2
        self.variant.save(update_fields=["stock_quantity"])

    def test_cancelling_order_restores_inventory_only_once(self):
        self.client.force_login(self.manager)
        url = reverse("dashboard:order_status", args=[self.order.pk])
        self.client.post(url, {"status": Order.CANCELLED})
        self.simple_product.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(self.simple_product.stock_quantity, 6)
        self.assertEqual(self.variant.stock_quantity, 3)
        self.client.post(url, {"status": Order.CANCELLED})
        self.simple_product.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(self.simple_product.stock_quantity, 6)
        self.assertEqual(self.variant.stock_quantity, 3)

    def test_cancelled_order_cannot_be_reopened(self):
        self.client.force_login(self.manager)
        self.order.status = Order.CANCELLED
        self.order.save(update_fields=["status"])
        response = self.client.post(
            reverse("dashboard:order_status", args=[self.order.pk]),
            {"status": Order.CONFIRMED},
        )
        self.assertRedirects(response, reverse("dashboard:orders"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.CANCELLED)


class ProductArchiveTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user(
            username="archive-manager", email="archive@example.com",
            password="test-password-123",
        )
        self.staff = User.objects.create_user(
            username="archive-staff", email="archive-staff@example.com",
            password="test-password-123",
        )
        self.store = Store.objects.create(name="Archive Store", slug="archive-store")
        Membership.objects.create(store=self.store, user=self.manager, role=Membership.MANAGER)
        Membership.objects.create(store=self.store, user=self.staff, role=Membership.STAFF)
        self.product = Product.objects.create(
            store=self.store, name="Order-linked item", slug="order-linked-item",
            base_price="15.00", stock_quantity=4,
        )
        self.customer = Customer.objects.create(
            store=self.store, full_name="Archive Buyer", phone="0591234000",
            address="Gaza",
        )
        self.order = Order.objects.create(
            store=self.store, customer=self.customer, order_number="ARCHIVEORDER01",
        )
        self.order_item = OrderItem.objects.create(
            order=self.order, product=self.product, product_name=self.product.name,
            unit_price="15.00", quantity=1, line_total="15.00",
        )

    def test_manager_can_archive_without_breaking_order_history(self):
        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("dashboard:product_delete", args=[self.product.pk])
        )
        self.assertRedirects(response, reverse("dashboard:products"))
        self.product.refresh_from_db()
        self.order_item.refresh_from_db()
        self.assertFalse(self.product.is_active)
        self.assertEqual(self.order_item.product_id, self.product.pk)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_archiving_requires_post(self):
        self.client.force_login(self.manager)
        response = self.client.get(
            reverse("dashboard:product_delete", args=[self.product.pk])
        )
        self.assertRedirects(response, reverse("dashboard:products"))
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_active)

    def test_staff_cannot_archive_products(self):
        self.client.force_login(self.staff)
        self.client.post(reverse("dashboard:product_delete", args=[self.product.pk]))
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_active)
