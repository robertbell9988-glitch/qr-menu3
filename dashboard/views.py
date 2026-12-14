from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from accounts.utils import super_admin_required
from restaurants.models import Restaurant, Profile, Category, MenuItem
from restaurants.forms import RestaurantForm, OwnerFormWithUsername


def _apply_subscription_expiry():
    Restaurant.apply_subscription_expiry()


def error_404(request, exception=None):
    return render(request, "dashboard/404.html", status=404)


def error_500(request):
    return render(request, "dashboard/500.html", status=500)


@super_admin_required
def dashboard_home(request):
    _apply_subscription_expiry()
    restaurants = Restaurant.objects.all()
    owners = Profile.objects.select_related("user")
    ctx = {
        "total_restaurants": restaurants.count(),
        "active_restaurants": restaurants.filter(is_active=True).count(),
        "inactive_restaurants": restaurants.filter(is_active=False).count(),
        "total_owners": owners.count(),
        "total_categories": Category.objects.count(),
        "total_products": MenuItem.objects.count(),
        "recent_restaurants": restaurants.order_by("-created_at")[:5],
        "paid_restaurants": restaurants.filter(payment_status="paid").count(),
    }
    return render(request, "dashboard/home.html", ctx)


@super_admin_required
def restaurant_list(request):
    queryset = Restaurant.objects.prefetch_related("profiles__user").annotate(
        category_count=Count("categories", distinct=True),
        item_count=Count("menu_items", distinct=True),
    )
    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    payment = request.GET.get("payment", "")

    if search:
        queryset = queryset.filter(Q(name__icontains=search) | Q(slug__icontains=search) | Q(email__icontains=search))
    if status == "active":
        queryset = queryset.filter(is_active=True)
    elif status == "inactive":
        queryset = queryset.filter(is_active=False)
    if payment:
        queryset = queryset.filter(payment_status=payment)

    ctx = {
        "restaurants": queryset,
        "search": search,
        "status": status,
        "payment": payment,
        "payment_choices": Restaurant.PAYMENT_CHOICES,
    }
    return render(request, "dashboard/restaurants/list.html", ctx)


@super_admin_required
def restaurant_create(request):
    form = RestaurantForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        restaurant = form.save()
        messages.success(request, f"Restaurant '{restaurant.name}' created.")
        return redirect("dashboard:restaurant_detail", pk=restaurant.pk)
    return render(request, "dashboard/restaurants/form.html", {"form": form, "title": "Create Restaurant"})


@super_admin_required
def restaurant_detail(request, pk):
    restaurant = get_object_or_404(Restaurant, pk=pk)
    categories = restaurant.categories.all()
    items = restaurant.menu_items.select_related("category")
    profile = restaurant.profiles.select_related("user").first()
    ctx = {
        "restaurant": restaurant,
        "categories": categories,
        "items": items,
        "profile": profile,
    }
    return render(request, "dashboard/restaurants/detail.html", ctx)


@super_admin_required
def restaurant_edit(request, pk):
    restaurant = get_object_or_404(Restaurant, pk=pk)
    form = RestaurantForm(request.POST or None, request.FILES or None, instance=restaurant)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Restaurant updated.")
        return redirect("dashboard:restaurant_detail", pk=restaurant.pk)
    return render(request, "dashboard/restaurants/form.html", {"form": form, "title": f"Edit: {restaurant.name}", "restaurant": restaurant})


@super_admin_required
@require_POST
def restaurant_toggle_active(request, pk):
    restaurant = get_object_or_404(Restaurant, pk=pk)
    restaurant.is_active = not restaurant.is_active
    restaurant.save(update_fields=["is_active", "updated_at"])
    messages.success(request, f"Restaurant '{restaurant.name}' is now {'active' if restaurant.is_active else 'inactive'}.")
    return redirect("dashboard:restaurant_detail", pk=restaurant.pk)


@super_admin_required
@require_POST
def restaurant_update_payment(request, pk):
    from django.utils import timezone

    restaurant = get_object_or_404(Restaurant, pk=pk)
    new_status = request.POST.get("payment_status")
    if new_status not in dict(Restaurant.PAYMENT_CHOICES):
        messages.error(request, "Invalid payment status.")
        return redirect("dashboard:restaurant_detail", pk=restaurant.pk)
    restaurant.payment_status = new_status
    if new_status == "paid":
        restaurant.subscription_start = restaurant.subscription_start or timezone.now().date()
    restaurant.save(update_fields=["payment_status", "subscription_start", "updated_at"])
    messages.success(request, "Payment status updated.")
    return redirect("dashboard:restaurant_detail", pk=restaurant.pk)


@super_admin_required
@require_POST
def restaurant_delete(request, pk):
    restaurant = get_object_or_404(Restaurant, pk=pk)
    name = restaurant.name
    restaurant.delete()
    messages.success(request, f"Restaurant '{name}' deleted.")
    return redirect("dashboard:restaurant_list")


# ---------- Owner management ----------

@super_admin_required
def owner_list(request):
    profiles = Profile.objects.select_related("user", "restaurant")
    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if search:
        profiles = profiles.filter(Q(user__username__icontains=search) | Q(user__email__icontains=search) | Q(restaurant__name__icontains=search))
    if status == "active":
        profiles = profiles.filter(is_active_owner=True)
    elif status == "inactive":
        profiles = profiles.filter(is_active_owner=False)
    ctx = {"profiles": profiles, "search": search, "status": status}
    return render(request, "dashboard/owners/list.html", ctx)


@super_admin_required
def owner_create(request):
    form = OwnerFormWithUsername(request.POST or None)
    if request.method == "POST" and form.is_valid():
        profile = form.save()
        messages.success(request, f"Owner '{profile.user.username}' created and assigned to '{profile.restaurant.name}'.")
        return redirect("dashboard:owner_list")
    return render(request, "dashboard/owners/form.html", {"form": form, "title": "Create Owner"})


@super_admin_required
def owner_edit(request, pk):
    profile = get_object_or_404(Profile.objects.select_related("user"), pk=pk)
    initial = {
        "username": profile.user.username,
        "first_name": profile.user.first_name,
        "last_name": profile.user.last_name,
        "email": profile.user.email,
        "phone": profile.phone,
        "is_active_owner": profile.is_active_owner,
        "restaurant": profile.restaurant_id,
    }
    form = OwnerFormWithUsername(request.POST or None, instance=profile, initial=initial)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Owner updated.")
        return redirect("dashboard:owner_list")
    return render(request, "dashboard/owners/form.html", {"form": form, "title": f"Edit Owner: {profile.user.username}", "profile": profile, "editing": True})


@super_admin_required
@require_POST
def owner_toggle_active(request, pk):
    profile = get_object_or_404(Profile, pk=pk)
    profile.is_active_owner = not profile.is_active_owner
    profile.save(update_fields=["is_active_owner", "updated_at"])
    messages.success(request, f"Owner '{profile.user.username}' is now {'active' if profile.is_active_owner else 'inactive'}.")
    return redirect("dashboard:owner_list")


@super_admin_required
@require_POST
def owner_reset_password(request, pk):
    from django.contrib.auth.forms import SetPasswordForm

    profile = get_object_or_404(Profile.objects.select_related("user"), pk=pk)
    password = request.POST.get("password", "")
    form = SetPasswordForm(profile.user, data={"new_password1": password, "new_password2": password})
    if form.is_valid():
        form.save()
        messages.success(request, f"Password reset for '{profile.user.username}'.")
    else:
        messages.error(request, " ".join(form.errors.as_text().splitlines()))
    return redirect("dashboard:owner_edit", pk=profile.pk)
