from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Case, F, IntegerField, When

from catalog.filters import get_tag_groups
from catalog.models import MenuItem, Station, Tag
from core.validators import validate_raster_image

from .models import Report, Review

RATING_CHOICES = [
    (1, "1 out of 5 stars — Bad"),
    (2, "2 out of 5 stars — Mediocre"),
    (3, "3 out of 5 stars — Fine"),
    (4, "4 out of 5 stars — Good"),
    (5, "5 out of 5 stars — Amazing"),
]


class ReviewForm(forms.ModelForm):
    station = forms.ModelChoiceField(
        queryset=Station.objects.order_by("name"),
        required=False,
        empty_label="Select a station (optional)",
        label="Station",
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
        self.matched_menu_item: MenuItem | None = None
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
        dish_name = cleaned_data.get("dish_name")
        selected_station = cleaned_data.get("station")
        if dish_name:
            whens = []
            if selected_station is not None:
                whens.append(When(station=selected_station, then=0))
            whens.append(When(station__isnull=False, then=1))
            self.matched_menu_item = (
                MenuItem.objects.select_related("food_item", "station")
                .filter(food_item__name__iexact=dish_name)
                .order_by(
                    Case(*whens, default=2, output_field=IntegerField()),
                    "-is_active",
                    F("available_on").desc(nulls_last=True),
                    "-id",
                )
                .first()
            )
        else:
            self.matched_menu_item = None
        return cleaned_data

    def save(self, commit: bool = True):
        review = super().save(commit=False)
        review.menu_item = self.matched_menu_item
        if (
            review.station is None
            and self.matched_menu_item is not None
            and self.matched_menu_item.station is not None
        ):
            review.station = self.matched_menu_item.station
        if commit:
            review.save()
            self.save_m2m()
        return review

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
        fields = ["station", "dish_name", "reviewer_name", "rating", "text", "tags"]
        widgets = {
            "dish_name": forms.TextInput(
                attrs={
                    "autocomplete": "off",
                    "aria-describedby": "dish-name-help",
                    "list": "menu-item-suggestions",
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
