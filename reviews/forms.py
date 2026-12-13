from django import forms
from django.core.exceptions import ValidationError
from django.utils.formats import date_format, time_format

from catalog.filters import get_tag_groups
from catalog.models import MenuItem, Tag
from core.validators import validate_raster_image

from .models import Report, Review

RATING_CHOICES = [
    (1, "1 out of 5 stars — Bad"),
    (2, "2 out of 5 stars — Mediocre"),
    (3, "3 out of 5 stars — Fine"),
    (4, "4 out of 5 stars — Good"),
    (5, "5 out of 5 stars — Amazing"),
]


class ReviewMenuItemChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, serving: MenuItem) -> str:
        label = str(serving.food_item)
        if serving.available_on:
            label += f" — {date_format(serving.available_on, 'M j, Y')}"
        if serving.available_from and serving.available_until:
            start = time_format(serving.available_from, "g:i A")
            end = time_format(serving.available_until, "g:i A")
            label += f", {start}–{end}"
        if serving.station:
            label += f" · {serving.station}"
        return label


class ReviewForm(forms.ModelForm):
    menu_item = ReviewMenuItemChoiceField(
        queryset=MenuItem.objects.filter(is_active=True)
        .select_related("food_item", "station")
        .order_by("food_item__name", "-available_on", "available_from", "id"),
        required=False,
        label="Menu dish",
        empty_label="Select a menu dish",
    )
    tags = forms.ModelMultipleChoiceField(
        queryset=Tag.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    image = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(
            attrs={"accept": ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"}
        ),
    )

    def __init__(self, *args, allow_image_upload: bool = False, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.allow_image_upload = allow_image_upload
        self.fields["dish_name"].required = False
        tags = Tag.objects.select_related("category")
        self.fields["tags"].queryset = tags
        self.tag_groups = get_tag_groups()
        selected_tags = self["tags"].value() or []
        selected_tag_ids = {str(tag_id) for tag_id in selected_tags}
        self.selected_tag_ids = {
            str(tag.pk)
            for group in self.tag_groups
            for tag in group["tags"]
            if str(tag.pk) in selected_tag_ids
        }

    def clean(self):
        cleaned_data = super().clean()
        if "dish_name" in cleaned_data and "menu_item" in cleaned_data:
            if serving := cleaned_data["menu_item"]:
                cleaned_data["dish_name"] = serving.food_item.name
            elif not cleaned_data["dish_name"]:
                self.add_error("dish_name", "Select a menu dish or enter a dish name.")
        return cleaned_data

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image is None:
            return None
        if not self.allow_image_upload:
            raise ValidationError(
                "Image uploads are only available in local debug mode."
            )
        validate_raster_image(image)
        return image

    class Meta:
        model = Review
        fields = ["menu_item", "dish_name", "reviewer_name", "rating", "text", "tags"]
        widgets = {
            "dish_name": forms.TextInput(
                attrs={
                    "autocomplete": "off",
                    "aria-describedby": "dish-name-help",
                }
            ),
            "reviewer_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "rating": forms.RadioSelect(choices=RATING_CHOICES),
            "text": forms.Textarea(attrs={"rows": 5}),
        }
        labels = {
            "dish_name": "Dish name",
            "reviewer_name": "Your name",
            "rating": "Your rating",
            "text": "Your review",
            "tags": "Applicable tags",
        }


class ReportForm(forms.ModelForm):
    report_type = forms.ChoiceField(
        choices=Report.REPORT_TYPE_CHOICES,
        widget=forms.RadioSelect,
        initial=Report.REPORT_TYPE_REVIEW,
    )
    reason = forms.ChoiceField(
        choices=Report.REASON_CHOICES,
        widget=forms.RadioSelect,
        required=True,
    )

    class Meta:
        model = Report
        fields = ["report_type", "reason", "custom_reason"]
        widgets = {
            "custom_reason": forms.TextInput(
                attrs={"autocomplete": "off", "data-report-custom-reason": ""}
            )
        }
        labels = {"custom_reason": "Custom reason"}

    def clean_custom_reason(self):
        return self.cleaned_data.get("custom_reason", "").strip()

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("reason") == Report.REASON_OTHER and not cleaned_data.get(
            "custom_reason"
        ):
            self.add_error("custom_reason", "Enter a custom reason.")
        return cleaned_data
