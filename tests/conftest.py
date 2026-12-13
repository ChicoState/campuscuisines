from datetime import time

import pytest
from django.utils import timezone

from catalog.models import FoodItem, MenuItem


@pytest.fixture
def todays_menu_item(db) -> MenuItem:
    return MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Mushroom ramen"),
        available_on=timezone.localdate(),
        available_from=time(11),
        available_until=time(16),
    )
