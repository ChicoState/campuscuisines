from datetime import time

from django import forms
from django.utils import timezone

from .filters import get_tag_groups
from .models import FoodItem, Station

MEAL_PERIOD_CHOICES = [
    ("breakfast", "Breakfast"),
    ("lunch", "Lunch"),
    ("dinner", "Dinner"),
    ("brunch", "Brunch"),
    ("lunch_dinner", "Lunch and Dinner"),
]
MEAL_PERIOD_SCHEDULES = {
    "breakfast": (time(7, 30), time(11)),
    "lunch": (time(11), time(16)),
    "dinner": (time(16), time(22)),
    "brunch": (time(7, 30), time(16)),
    "lunch_dinner": (time(11), time(22)),
}


class FoodItemForm(forms.ModelForm):
    station = forms.ModelChoiceField(
        queryset=Station.objects.order_by("name"),
        empty_label="Select a station",
        label="Station",
    )
    meal_period = forms.ChoiceField(
        choices=MEAL_PERIOD_CHOICES,
        widget=forms.RadioSelect,
        label="Meal period",
    )
    available_on = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date"}),
        label="Date",
    )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.tag_groups = get_tag_groups()
        selected_tags = self["tags"].value() or []
        selected_tag_ids = {str(tag_id) for tag_id in selected_tags}
        self.selected_tag_ids = {
            str(tag.pk)
            for group in self.tag_groups
            for tag in group["tags"]
            if str(tag.pk) in selected_tag_ids
        }

    class Meta:
        model = FoodItem
        fields = ["name", "description", "tags"]
        widgets = {
            "description": forms.Textarea(
                attrs={"rows": 3, "placeholder": "(optional)"}
            ),
            "tags": forms.CheckboxSelectMultiple,
        }
