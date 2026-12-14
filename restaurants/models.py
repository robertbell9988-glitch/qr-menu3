from django.db import models
from django.contrib.auth.models import User
from django.db.models import Q
from django.utils import text


class Restaurant(models.Model):
    PAYMENT_CHOICES = [
        ("unpaid", "Unpaid"),
        ("paid", "Paid"),
        ("expired", "Expired"),
        ("cancelled", "Cancelled"),
    ]

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    logo = models.ImageField(upload_to="restaurant_logos/", blank=True, null=True)
    description = models.TextField(blank=True)
    address = models.CharField(max_length=300, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default="unpaid")
    subscription_start = models.DateField(blank=True, null=True)
    subscription_end = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._generate_unique_slug()
        super().save(*args, **kwargs)

    def _generate_unique_slug(self):
        base = text.slugify(self.name)[:200] or "restaurant"
        slug = base
        counter = 2
        while Restaurant.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug = f"{base}-{counter}"
            counter += 1
        return slug

    @property
    def owner_profile(self):
        return getattr(self, "profiles", None) and self.profiles.first()

    @classmethod
    def apply_subscription_expiry(cls, today=None):
        """Flip paid subscriptions past their end date to 'expired'.

        Never deletes data: subscription dates and payment history stay intact.
        """
        from django.utils import timezone

        today = today or timezone.now().date()
        return cls.objects.filter(
            payment_status="paid",
            subscription_end__lt=today,
        ).update(payment_status="expired")

    @property
    def owner(self):
        profile = self.profiles.select_related("user").first()
        return profile.user if profile else None


class Profile(models.Model):
    """Links a user account to exactly one restaurant."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    restaurant = models.ForeignKey(Restaurant, on_delete=models.CASCADE, related_name="profiles")
    phone = models.CharField(max_length=40, blank=True)
    is_active_owner = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.restaurant.name}"


class Category(models.Model):
    restaurant = models.ForeignKey(Restaurant, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=120)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["restaurant", "name"],
                condition=Q(is_active=True),
                name="unique_active_category_name_per_restaurant",
            )
        ]

    def __str__(self):
        return f"{self.restaurant.name} / {self.name}"


class MenuItem(models.Model):
    restaurant = models.ForeignKey(Restaurant, on_delete=models.CASCADE, related_name="menu_items")
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, related_name="items", blank=True, null=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    image = models.ImageField(upload_to="product_images/", blank=True, null=True)
    is_available = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category__sort_order", "sort_order", "name"]

    def __str__(self):
        return f"{self.restaurant.name} / {self.name}"

    def save(self, *args, **kwargs):
        # Enforce data isolation invariant: product and its category share the restaurant.
        if self.category and self.category.restaurant_id != self.restaurant_id:
            raise ValueError("MenuItem category must belong to the same restaurant.")
        super().save(*args, **kwargs)
