from django.shortcuts import render, get_object_or_404
from django.http import Http404

from restaurants.models import Restaurant, Category, MenuItem


def public_menu(request, slug):
    Restaurant.apply_subscription_expiry()
    restaurant = get_object_or_404(
        Restaurant.objects.select_related(),
        slug=slug,
        is_active=True,
    )
    if restaurant.payment_status in ("cancelled",) and not restaurant.is_active:
        raise Http404

    categories = (
        Category.objects.filter(restaurant=restaurant, is_active=True)
        .prefetch_related("items")
    )
    items = (
        MenuItem.objects.filter(
            restaurant=restaurant,
            is_available=True,
            category__is_active=True,
        )
        .select_related("category")
    )

    active_category = request.GET.get("category") or ""
    if active_category.isdigit():
        items = items.filter(category_id=int(active_category))

    ctx = {
        "restaurant": restaurant,
        "categories": categories,
        "items": items,
        "active_category": active_category,
    }
    return render(request, "public/menu.html", ctx)
