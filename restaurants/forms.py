from django import forms

from .models import Restaurant, Profile, Category, MenuItem

MAX_UPLOAD_MB = 2


def _validate_image_size(image, field_label="Image"):
    if image and hasattr(image, "size") and image.size > MAX_UPLOAD_MB * 1024 * 1024:
        raise forms.ValidationError(
            f"{field_label} is too large. Please choose a file under {MAX_UPLOAD_MB} MB."
        )
    return image


class RestaurantForm(forms.ModelForm):
    class Meta:
        model = Restaurant
        fields = ["name", "slug", "logo", "description", "address", "phone", "email", "is_active", "payment_status", "subscription_start", "subscription_end"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "address": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = css + " w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-100"

    def clean_logo(self):
        return _validate_image_size(self.cleaned_data.get("logo"), "Logo")


class RestaurantOwnerForm(forms.ModelForm):
    """Owner-facing form: cannot touch is_active / payment fields."""

    class Meta:
        model = Restaurant
        fields = ["name", "slug", "logo", "description", "address", "phone", "email"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "address": forms.Textarea(attrs={"rows": 2}),
        }

    def clean_logo(self):
        return _validate_image_size(self.cleaned_data.get("logo"), "Logo")


class OwnerForm(forms.ModelForm):
    """Create/edit a restaurant owner (user + profile + restaurant assignment)."""

    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)
    phone = forms.CharField(max_length=40, required=False)
    is_active_owner = forms.BooleanField(required=False, initial=True)
    password = forms.CharField(widget=forms.PasswordInput, required=False, help_text="Leave blank when editing to keep the current password.")

    class Meta:
        model = Profile
        fields = ["restaurant"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["password"].help_text = "Leave blank to keep the current password."
        for name, field in self.fields.items():
            css = "border-slate-300"
            field.widget.attrs.setdefault("class", "")
            field.widget.attrs["class"] = field.widget.attrs["class"] + " rounded-lg border border-slate-300 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-100"

    def clean_username_unique(self):
        pass

    def save(self, commit=True):
        from django.contrib.auth.models import User

        profile = super().save(commit=False)
        user = profile.user or User()
        username = self.cleaned_data.get("username")
        user.username = username
        user.first_name = self.cleaned_data.get("first_name", "")
        user.last_name = self.cleaned_data.get("last_name", "")
        user.email = self.cleaned_data.get("email", "")
        password = self.cleaned_data.get("password")
        if password:
            user.set_password(password)
        user.is_staff = False
        user.is_superuser = False
        if not user.pk:
            user.save()
        else:
            user.save()
        profile.user = user
        if commit:
            profile.save()
        return profile


class OwnerFormWithUsername(OwnerForm):
    username = forms.CharField(max_length=150)

    def clean_username(self):
        from django.contrib.auth.models import User

        username = self.cleaned_data["username"]
        qs = User.objects.filter(username=username)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise forms.ValidationError("A user with this username already exists.")
        return username


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "")
            field.widget.attrs["class"] = field.widget.attrs["class"] + " rounded-lg border border-slate-300 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-100"


class MenuItemForm(forms.ModelForm):
    class Meta:
        model = MenuItem
        fields = ["name", "description", "price", "category", "image", "is_available"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        self.restaurant = kwargs.pop("restaurant", None)
        super().__init__(*args, **kwargs)
        if self.restaurant:
            self.fields["category"].queryset = Category.objects.filter(restaurant=self.restaurant)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "")
            field.widget.attrs["class"] = field.widget.attrs["class"] + " rounded-lg border border-slate-300 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-100"

    def clean_category(self):
        category = self.cleaned_data.get("category")
        if category and self.restaurant and category.restaurant_id != self.restaurant.id:
            raise forms.ValidationError("This category does not belong to your restaurant.")
        return category

    def clean_image(self):
        return _validate_image_size(self.cleaned_data.get("image"), "Product image")
