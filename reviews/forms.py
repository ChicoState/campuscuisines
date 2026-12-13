from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.formats import date_format, time_format

from catalog.models import MenuItem
from core.validators import validate_raster_image

from .models import Report, Review

RATING_CHOICES = [
    (1, "1 out of 5 stars — Bad"),
    (2, "2 out of 5 stars — Mediocre"),
    (3, "3 out of 5 stars — Fine"),
    (4, "4 out of 5 stars — Good"),
    (5, "5 out of 5 stars — Amazing"),
]
REVIEW_IMAGE_ACCEPT = "image/jpeg,image/png,image/webp"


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
        queryset=MenuItem.objects.none(),
        label="Dish",
        empty_label="Choose a dish",
        error_messages={"invalid_choice": "Choose a dish from today's active menu."},
    )
    image = forms.ImageField(
        label="Browse",
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": REVIEW_IMAGE_ACCEPT}),
    )
    camera_image = forms.ImageField(
        label="Camera",
        required=False,
        widget=forms.ClearableFileInput(
            attrs={"accept": REVIEW_IMAGE_ACCEPT, "capture": "environment"}
        ),
    )

    def __init__(self, *args, allow_image_upload: bool = False, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.allow_image_upload = allow_image_upload
        self.fields["menu_item"].queryset = (
            MenuItem.objects.filter(available_on=timezone.localdate(), is_active=True)
            .select_related("food_item", "station")
            .order_by("food_item__name", "available_from", "station__name", "id")
        )

    def save(self, commit: bool = True):
        review = super().save(commit=False)
        review.dish_name = self.cleaned_data["menu_item"].food_item.name
        if commit:
            review.save()
        return review

    def clean(self):
        cleaned_data = super().clean()
        image = cleaned_data.get("image")
        camera_image = cleaned_data.get("camera_image")
        if image is not None and camera_image is not None:
            raise ValidationError("Attach only one photo.")

        photo = image or camera_image
        if photo is None:
            return cleaned_data

        field_name = "image" if image is not None else "camera_image"
        if not self.allow_image_upload:
            self.add_error(
                field_name, "Image uploads are only available in local debug mode."
            )
            return cleaned_data

        try:
            validate_raster_image(photo)
        except ValidationError as error:
            self.add_error(field_name, error)
        else:
            cleaned_data["image"] = photo
        return cleaned_data

    class Meta:
        model = Review
        fields = ["menu_item", "rating", "text"]
        widgets = {
            "rating": forms.RadioSelect(choices=RATING_CHOICES),
            "text": forms.Textarea(attrs={"rows": 5}),
        }
        labels = {
            "rating": "Your rating",
            "text": "Your review",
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
