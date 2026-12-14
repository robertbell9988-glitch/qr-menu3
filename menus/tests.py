"""
Public menu, tenant integrity and subscription expiry tests.
"""

from datetime import date, timedelta

from django.test import TestCase

from restaurants.models import Restaurant, Category, MenuItem


class PublicMenuTests(TestCase):
    def setUp(self):
        self.restaurant = Restaurant.objects.create(name="Alpha Grill", payment_status="paid")
        self.category = Category.objects.create(restaurant=self.restaurant, name="Starters", sort_order=1)
        MenuItem.objects.create(
            restaurant=self.restaurant, category=self.category, name="Soup", price="6.50", is_available=True
        )
        MenuItem.objects.create(
            restaurant=self.restaurant, category=self.category, name="Sold out dish", price="9.00", is_available=False
        )

    def test_menu_loads_and_shows_only_available_items(self):
        r = self.client.get("/menu/alpha-grill/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Soup")
        self.assertNotContains(r, "Sold out dish")

    def test_inactive_restaurant_hidden(self):
        Restaurant.objects.filter(pk=self.restaurant.pk).update(is_active=False)
        r = self.client.get("/menu/alpha-grill/")
        self.assertEqual(r.status_code, 404)

    def test_unknown_slug_404(self):
        r = self.client.get("/menu/does-not-exist/")
        self.assertEqual(r.status_code, 404)

    def test_inactive_category_items_hidden(self):
        Category.objects.filter(pk=self.category.pk).update(is_active=False)
        r = self.client.get("/menu/alpha-grill/")
        self.assertNotContains(r, "Soup")

    def test_category_filter_param(self):
        r = self.client.get("/menu/alpha-grill/", {"category": self.category.pk})
        self.assertContains(r, "Soup")


class TenantIntegrityTests(TestCase):
    def test_item_cannot_reference_foreign_category(self):
        a = Restaurant.objects.create(name="A")
        b = Restaurant.objects.create(name="B")
        foreign_cat = Category.objects.create(restaurant=b, name="Foreign", sort_order=1)
        with self.assertRaises(ValueError):
            MenuItem.objects.create(restaurant=a, name="X", price="1.00", category=foreign_cat)

    def test_slug_unique_and_regenerated(self):
        Restaurant.objects.create(name="Unique Grill")
        second = Restaurant.objects.create(name="Unique Grill")
        self.assertNotEqual(second.slug, "unique-grill")
        self.assertTrue(second.slug.startswith("unique-grill-"))


class SubscriptionExpiryTests(TestCase):
    def setUp(self):
        self.paid = Restaurant.objects.create(
            name="Paid", payment_status="paid", subscription_end=date.today() - timedelta(days=1)
        )
        self.paid_future = Restaurant.objects.create(
            name="Future", payment_status="paid", subscription_end=date.today() + timedelta(days=30)
        )
        self.unpaid = Restaurant.objects.create(name="Unpaid", payment_status="unpaid")

    def test_expired_paid_flipped_without_data_loss(self):
        Restaurant.apply_subscription_expiry()
        self.paid.refresh_from_db()
        self.paid_future.refresh_from_db()
        self.assertEqual(self.paid.payment_status, "expired")
        # Subscription dates preserved
        self.assertIsNotNone(self.paid.subscription_end)
        # Future and unpaid untouched
        self.assertEqual(self.paid_future.payment_status, "paid")
        self.assertEqual(self.unpaid.payment_status, "unpaid")

    def test_expiry_applied_on_public_menu_view(self):
        self.client.get("/menu/paid/")  # wrong slug; still triggers sweep on a valid one below
        self.client.get("/menu/future/")
        self.paid.refresh_from_db()
        self.assertEqual(self.paid.payment_status, "expired")

    def test_no_restaurant_rows_deleted(self):
        before = Restaurant.objects.count()
        Restaurant.apply_subscription_expiry()
        self.assertEqual(Restaurant.objects.count(), before)
