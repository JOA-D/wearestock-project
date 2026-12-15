from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Category
from orders.models import Customer, Order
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
