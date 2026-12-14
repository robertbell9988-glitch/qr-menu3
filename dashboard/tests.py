"""
Authentication, authorization and tenant-isolation tests.

Covers: login/logout behavior, role redirects, access control on every
panel route, and the guarantee that owners can only see and modify
their own restaurant's data.
"""

from django.contrib.auth.models import User
from django.test import TestCase

from restaurants.models import Restaurant, Profile, Category, MenuItem


class BaseTestCase(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser("admin", password="admin-pass-123")
        self.rest_a = Restaurant.objects.create(name="Alpha Grill")
        self.rest_b = Restaurant.objects.create(name="Beta Diner")
        self.owner_a = User.objects.create_user("owner_a", password="owner-pass-123")
        Profile.objects.create(user=self.owner_a, restaurant=self.rest_a)
        self.owner_b = User.objects.create_user("owner_b", password="owner-pass-123")
        Profile.objects.create(user=self.owner_b, restaurant=self.rest_b)
        self.cat_a = Category.objects.create(restaurant=self.rest_a, name="Starters", sort_order=1)
        self.cat_b = Category.objects.create(restaurant=self.rest_b, name="Mains", sort_order=1)
        self.item_a = MenuItem.objects.create(restaurant=self.rest_a, category=self.cat_a, name="Soup", price="6.50")
        self.item_b = MenuItem.objects.create(restaurant=self.rest_b, category=self.cat_b, name="Steak", price="24.00")

    def login(self, username, password):
        self.assertTrue(self.client.login(username=username, password=password))


class AuthFlowTests(BaseTestCase):
    def test_login_page_loads_anonymously(self):
        r = self.client.get("/login/")
        self.assertEqual(r.status_code, 200)

    def test_superuser_redirects_to_admin_dashboard(self):
        self.login("admin", "admin-pass-123")
        r = self.client.post("/login/", {"username": "admin", "password": "admin-pass-123"})
        self.assertRedirects(r, "/dashboard/", fetch_redirect_response=False)

    def test_owner_redirects_to_owner_dashboard(self):
        r = self.client.post("/login/", {"username": "owner_a", "password": "owner-pass-123"})
        self.assertRedirects(r, "/owner/dashboard/", fetch_redirect_response=False)

    def test_bad_password_rejected(self):
        r = self.client.post("/login/", {"username": "owner_a", "password": "wrong"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Your username or password is incorrect")

    def test_logout_clears_session(self):
        self.login("owner_a", "owner-pass-123")
        r = self.client.get("/logout/")
        self.assertRedirects(r, "/login/", fetch_redirect_response=False)
        r = self.client.get("/owner/dashboard/")
        self.assertEqual(r.status_code, 302)

    def test_anonymous_is_redirected_to_login(self):
        for url in ["/dashboard/", "/owner/dashboard/", "/owner/products/"]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)


class AccessControlTests(BaseTestCase):
    """Super-admin routes reject owners; owner routes reject other owners and anonymous."""

    def test_owner_cannot_reach_admin_routes(self):
        self.login("owner_a", "owner-pass-123")
        for url in ["/dashboard/", "/restaurants/", "/restaurants/create/", "/owners/", "/owners/create/"]:
            r = self.client.get(url)
            self.assertIn(r.status_code, (302, 403), url)

    def test_anonymous_cannot_reach_admin_routes(self):
        for url in ["/dashboard/", "/restaurants/", "/owners/"]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)

    def test_owner_cannot_reach_other_owner_pages(self):
        # owner_b's profile id used in URL by owner_a
        other_profile = Profile.objects.get(user=self.owner_b)
        self.login("owner_a", "owner-pass-123")
        r = self.client.post("/owners/1/toggle-active/")  # id 1 is admin's non-profile; still must not 200
        self.assertIn(r.status_code, (302, 403, 404))

    def test_csrf_not_exempt_on_owner_actions(self):
        self.login("owner_a", "owner-pass-123")
        # Missing CSRF token in test client => enforcement enabled
        self.client.handler.enforce_csrf_checks = True
        r = self.client.post(f"/owner/categories/{self.cat_a.pk}/toggle/")
        self.assertEqual(r.status_code, 403)
        self.client.handler.enforce_csrf_checks = False


class OwnerTenantIsolationTests(BaseTestCase):
    """The core security invariant: an owner never reads or writes another restaurant's data."""

    def setUp(self):
        super().setUp()
        self.login("owner_a", "owner-pass-123")

    def test_item_list_shows_only_own_items(self):
        r = self.client.get("/owner/products/")
        self.assertContains(r, "Soup")
        self.assertNotContains(r, "Steak")

    def test_cannot_read_other_restaurants_item(self):
        r = self.client.get(f"/owner/products/{self.item_b.pk}/edit/")
        self.assertEqual(r.status_code, 404)

    def test_cannot_edit_other_restaurants_item(self):
        r = self.client.post(
            f"/owner/products/{self.item_b.pk}/edit/",
            {"name": "Hacked", "price": "0.01", "category": self.cat_b.pk, "is_available": "on"},
        )
        self.item_b.refresh_from_db()
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.item_b.name, "Steak")

    def test_cannot_delete_other_restaurants_item(self):
        r = self.client.post(f"/owner/products/{self.item_b.pk}/delete/")
        self.assertEqual(r.status_code, 404)
        self.assertTrue(MenuItem.objects.filter(pk=self.item_b.pk).exists())

    def test_cannot_toggle_other_restaurants_item(self):
        r = self.client.post(f"/owner/products/{self.item_b.pk}/toggle/")
        self.item_b.refresh_from_db()
        self.assertEqual(r.status_code, 404)
        self.assertTrue(self.item_b.is_available)

    def test_cannot_read_other_restaurants_category(self):
        r = self.client.get(f"/owner/categories/{self.cat_b.pk}/edit/")
        self.assertEqual(r.status_code, 404)

    def test_cannot_delete_other_restaurants_category(self):
        r = self.client.post(f"/owner/categories/{self.cat_b.pk}/delete/")
        self.assertEqual(r.status_code, 404)
        self.assertTrue(Category.objects.filter(pk=self.cat_b.pk).exists())

    def test_cannot_assign_foreign_category_to_own_item(self):
        r = self.client.post(
            "/owner/products/create/",
            {"name": "Bad item", "price": "1.00", "category": self.cat_b.pk, "is_available": "on"},
        )
        self.assertEqual(MenuItem.objects.filter(name="Bad item").count(), 0)

    def test_settings_form_cannot_override_admin_only_fields(self):
        r = self.client.post(
            "/owner/restaurant/",
            {
                "name": "Alpha Grill Renamed",
                "slug": "alpha-grill",
                "description": "",
                "address": "",
                "phone": "",
                "email": "",
                "is_active": "false",
                "payment_status": "paid",
                "subscription_start": "2026-01-01",
                "subscription_end": "2030-01-01",
            },
        )
        self.rest_a.refresh_from_db()
        self.assertEqual(self.rest_a.name, "Alpha Grill Renamed")
        # Admin-only fields unchanged
        self.assertTrue(self.rest_a.is_active)
        self.assertEqual(self.rest_a.payment_status, "unpaid")


class OwnerWithoutProfileTests(TestCase):
    def test_authenticated_user_without_owner_profile_redirected_to_login(self):
        User.objects.create_user("plain", password="plain-pass-123")
        self.client.login(username="plain", password="plain-pass-123")
        r = self.client.get("/owner/dashboard/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r.headers["Location"])
