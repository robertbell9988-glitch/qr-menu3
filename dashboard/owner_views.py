from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.db.models import Count, Q
from django.http import HttpResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.utils import owner_required, get_owner_restaurant
from restaurants.models import Category, MenuItem, Restaurant
from restaurants.forms import RestaurantOwnerForm, CategoryForm, MenuItemForm
from restaurants.qr import build_qr_png


def _restaurant(request):
    restaurant = get_owner_restaurant(request.user)
    if restaurant is None:
        raise Http404
    return restaurant


@owner_required
def owner_dashboard(request):
    restaurant = _restaurant(request)
    Restaurant.apply_subscription_expiry()
    items = restaurant.menu_items.all()
    ctx = {
        "restaurant": restaurant,
        "total_categories": restaurant.categories.count(),
        "total_products": items.count(),
        "available_products": items.filter(is_available=True).count(),
        "unavailable_products": items.filter(is_available=False).count(),
        "recent_items": items.order_by("-created_at")[:5],
    }
    return render(request, "owner/dashboard.html", ctx)


@owner_required
def owner_restaurant_settings(request):
    restaurant = _restaurant(request)
    form = RestaurantOwnerForm(request.POST or None, request.FILES or None, instance=restaurant)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        # Owners must never touch Super-Admin-only fields.
        obj.is_active = restaurant.is_active
        obj.payment_status = restaurant.payment_status
        obj.subscription_start = restaurant.subscription_start
        obj.subscription_end = restaurant.subscription_end
        obj.save()
        messages.success(request, "Restaurant settings saved.")
        return redirect("owner:settings")
    return render(request, "owner/settings.html", {"form": form, "restaurant": restaurant})


# ---------- Categories ----------

@owner_required
def category_list(request):
    restaurant = _restaurant(request)
    categories = restaurant.categories.annotate(item_count=Count("items"))
    return render(request, "owner/categories/list.html", {"categories": categories, "restaurant": restaurant})


@owner_required
def category_create(request):
    restaurant = _restaurant(request)
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        category = form.save(commit=False)
        category.restaurant = restaurant
        category.sort_order = restaurant.categories.count() + 1
        category.save()
        messages.success(request, f"Category '{category.name}' added.")
        return redirect("owner:category_list")
    return render(request, "owner/categories/form.html", {"form": form, "title": "Add Category"})


@owner_required
def category_edit(request, pk):
    restaurant = _restaurant(request)
    category = get_object_or_404(Category, pk=pk, restaurant=restaurant)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category updated.")
        return redirect("owner:category_list")
    return render(request, "owner/categories/form.html", {"form": form, "title": f"Edit: {category.name}"})


@owner_required
@require_POST
def category_toggle(request, pk):
    restaurant = _restaurant(request)
    category = get_object_or_404(Category, pk=pk, restaurant=restaurant)
    category.is_active = not category.is_active
    category.save(update_fields=["is_active", "updated_at"])
    messages.success(request, f"Category is now {'active' if category.is_active else 'inactive'}.")
    return redirect("owner:category_list")


@owner_required
@require_POST
def category_move(request, pk, direction):
    restaurant = _restaurant(request)
    category = get_object_or_404(Category, pk=pk, restaurant=restaurant)
    siblings = list(restaurant.categories.order_by("sort_order", "id"))
    index = siblings.index(category)
    swap_with = None
    if direction == "up" and index > 0:
        swap_with = siblings[index - 1]
    elif direction == "down" and index < len(siblings) - 1:
        swap_with = siblings[index + 1]
    if swap_with:
        category.sort_order, swap_with.sort_order = swap_with.sort_order, category.sort_order
        Category.objects.bulk_update([category, swap_with], ["sort_order"])
    return redirect("owner:category_list")


@owner_required
@require_POST
def category_delete(request, pk):
    restaurant = _restaurant(request)
    category = get_object_or_404(Category, pk=pk, restaurant=restaurant)
    name = category.name
    category.delete()
    messages.success(request, f"Category '{name}' deleted.")
    return redirect("owner:category_list")


# ---------- Menu items ----------

@owner_required
def item_list(request):
    restaurant = _restaurant(request)
    items = restaurant.menu_items.select_related("category")
    search = request.GET.get("q", "").strip()
    availability = request.GET.get("available", "")
    category_id = request.GET.get("category", "")
    if search:
        items = items.filter(Q(name__icontains=search) | Q(description__icontains=search))
    if availability == "yes":
        items = items.filter(is_available=True)
    elif availability == "no":
        items = items.filter(is_available=False)
    if category_id.isdigit():
        items = items.filter(category_id=int(category_id))
    return render(request, "owner/items/list.html", {
        "items": items,
        "categories": restaurant.categories.all(),
        "search": search,
        "availability": availability,
        "category_id": category_id,
        "restaurant": restaurant,
    })


@owner_required
def item_create(request):
    restaurant = _restaurant(request)
    form = MenuItemForm(request.POST or None, request.FILES or None, restaurant=restaurant)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.restaurant = restaurant
        item.sort_order = restaurant.menu_items.count() + 1
        item.save()
        messages.success(request, f"Product '{item.name}' added.")
        return redirect("owner:item_list")
    return render(request, "owner/items/form.html", {"form": form, "title": "Add Product"})


@owner_required
def item_edit(request, pk):
    restaurant = _restaurant(request)
    item = get_object_or_404(MenuItem, pk=pk, restaurant=restaurant)
    form = MenuItemForm(request.POST or None, request.FILES or None, instance=item, restaurant=restaurant)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.restaurant = restaurant
        obj.save()
        messages.success(request, "Product updated.")
        return redirect("owner:item_list")
    return render(request, "owner/items/form.html", {"form": form, "title": f"Edit: {item.name}"})


@owner_required
@require_POST
def item_toggle_availability(request, pk):
    restaurant = _restaurant(request)
    item = get_object_or_404(MenuItem, pk=pk, restaurant=restaurant)
    item.is_available = not item.is_available
    item.save(update_fields=["is_available", "updated_at"])
    messages.success(request, f"'{item.name}' is now {'available' if item.is_available else 'unavailable'}.")
    return redirect("owner:item_list")


@owner_required
@require_POST
def item_move(request, pk, direction):
    restaurant = _restaurant(request)
    item = get_object_or_404(MenuItem, pk=pk, restaurant=restaurant)
    siblings = list(restaurant.menu_items.filter(category=item.category).order_by("sort_order", "id"))
    index = siblings.index(item)
    swap_with = None
    if direction == "up" and index > 0:
        swap_with = siblings[index - 1]
    elif direction == "down" and index < len(siblings) - 1:
        swap_with = siblings[index + 1]
    if swap_with:
        item.sort_order, swap_with.sort_order = swap_with.sort_order, item.sort_order
        MenuItem.objects.bulk_update([item, swap_with], ["sort_order"])
    return redirect("owner:item_list")


@owner_required
@require_POST
def item_delete(request, pk):
    restaurant = _restaurant(request)
    item = get_object_or_404(MenuItem, pk=pk, restaurant=restaurant)
    name = item.name
    item.delete()
    messages.success(request, f"Product '{name}' deleted.")
    return redirect("owner:item_list")


# ---------- QR code ----------

@owner_required
def owner_qr(request):
    restaurant = _restaurant(request)
    menu_url = request.build_absolute_uri(reverse("menus:public_menu", args=[restaurant.slug]))
    qr_data_uri = None
    qr_png = build_qr_png(menu_url)
    import base64
    qr_data_uri = "data:image/png;base64," + base64.b64encode(qr_png).decode()
    return render(request, "owner/qr.html", {
        "restaurant": restaurant,
        "menu_url": menu_url,
        "qr_data_uri": qr_data_uri,
    })


@owner_required
def owner_qr_download(request):
    restaurant = _restaurant(request)
    menu_url = request.build_absolute_uri(reverse("menus:public_menu", args=[restaurant.slug]))
    png = build_qr_png(menu_url)
    response = HttpResponse(png, content_type="image/png")
    response["Content-Disposition"] = f'attachment; filename="{restaurant.slug}-menu-qr.png"'
    return response
