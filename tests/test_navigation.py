import pytest
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from catalog.models import FoodItem, MenuItem, Station
from core.models import ImageAsset
from reviews.models import Review, Tag, TagCategory


@pytest.mark.django_db
def test_primary_navigation_has_four_tabs_and_no_images_or_account_tab(client) -> None:
    response = client.get(reverse("home"))

    assert response.status_code == 200
    navigation = response.content.decode().split(
        '<nav aria-label="Primary navigation">', 1
    )[1]
    labels = [
        "Home",
        "Reviews",
        "Menu",
        "About Us",
    ]
    assert [navigation.index(label) for label in labels] == sorted(
        navigation.index(label) for label in labels
    )
    assert "Images" not in navigation
    assert "Account" not in navigation
    assert navigation.count('aria-current="page"') == 1


@pytest.mark.django_db
def test_nested_image_upload_route_does_not_add_an_images_tab(client) -> None:
    client.force_login(
        User.objects.create_user(
            username="navigation-uploader", email="navigation-uploader@csuchico.edu"
        )
    )
    with override_settings(DEBUG=True):
        response = client.get(reverse("image-upload"))

    assert response.status_code == 200
    navigation = response.content.decode().split(
        '<nav aria-label="Primary navigation">', 1
    )[1]
    assert "Images" not in navigation


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["reviews", "images", "map", "about", "account"])
def test_navigation_pages_render(client, url_name: str) -> None:
    response = client.get(reverse(url_name))

    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("url_name", "active_label"),
    [
        ("home", "Home"),
        ("reviews", "Reviews"),
        ("map", "Menu"),
        ("about", "About Us"),
    ],
)
def test_navigation_marks_only_the_current_tab(
    client, url_name: str, active_label: str
) -> None:
    response = client.get(reverse(url_name))
    content = response.content.decode()
    navigation = content.split('<nav aria-label="Primary navigation">', 1)[1].split(
        "</nav>", 1
    )[0]

    assert navigation.count('aria-current="page"') == 1
    assert f'aria-current="page">{active_label}</a>' in navigation


@pytest.mark.django_db
def test_home_does_not_contain_the_removed_visit_planning_section(client) -> None:
    response = client.get(reverse("home"))

    content = response.content.decode()
    assert "Plan your visit" not in content
    assert "Estom Jamston Hall" not in content


@pytest.mark.django_db
def test_reviews_page_owns_review_form_and_home_is_a_landing_page(client) -> None:
    home = client.get(reverse("home"))
    reviews = client.get(reverse("reviews"))

    home_content = home.content.decode()
    assert 'class="review-form"' not in home_content
    assert 'name="dish_name"' not in home_content
    reviews_content = reviews.content.decode()
    assert 'name="dish_name"' in reviews_content
    assert 'src="/static/core/review-dialog.js"' in reviews_content


@pytest.mark.django_db
def test_images_page_lists_only_published_images(client, monkeypatch) -> None:
    published = ImageAsset.objects.create(
        file="images/published.png",
        alt_text="Published meal",
        published_at=timezone.now(),
    )
    ImageAsset.objects.create(file="images/draft.png", alt_text="Draft meal")
    monkeypatch.setattr(
        "core.views.signed_image_url",
        lambda asset, _viewer: f"https://images.test/{asset.pk}",
    )

    response = client.get(reverse("images"))

    content = response.content.decode()
    assert response.status_code == 200
    assert "Published meal" in content
    assert f"https://images.test/{published.pk}" in content
    assert "Draft meal" not in content


@pytest.mark.django_db
def test_images_page_omits_deleted_images_and_shows_empty_state(client) -> None:
    deleted = ImageAsset.objects.create(
        file="images/deleted.png", alt_text="Deleted meal"
    )
    deleted.soft_delete()

    response = client.get(reverse("images"))

    content = response.content.decode()
    assert response.status_code == 200
    assert "No published images yet." in content
    assert "Deleted meal" not in content


@pytest.mark.django_db
def test_menu_alias_shows_empty_state_for_each_meal(client) -> None:
    response = client.get(reverse("map"))

    assert response.status_code == 200
    assert response.content.decode().count("No items scheduled") == 3


@pytest.mark.django_db
def test_authenticated_menu_page_places_food_item_form_in_a_dialog(client) -> None:
    user = User.objects.create_user(
        username="menu-viewer",
        email="menu-viewer@csuchico.edu",
        password="unused",
    )
    client.force_login(user)

    response = client.get(reverse("menu"))

    content = response.content.decode()
    assert "Help grow the catalog" not in content
    assert 'id="food-item-heading"' not in content
    assert 'class="reviews-section__action"' in content
    assert "data-food-item-dialog-open" in content
    assert 'id="food-item-dialog"' in content
    assert 'class="review-dialog"' in content
    assert 'class="review-form"' in content
    assert 'src="/static/core/food-item-dialog.js"' in content
    assert content.index('id="food-item-dialog"') < content.index('class="review-form"')


@pytest.mark.django_db
def test_food_item_form_shows_station_meal_and_current_date(client) -> None:
    station = Station.objects.create(name="Main Grill")
    user = User.objects.create_user(
        username="menu-form-fields",
        email="menu-form-fields@csuchico.edu",
        password="unused",
    )
    client.force_login(user)

    response = client.get(reverse("menu"))

    content = response.content.decode()
    assert f'<option value="{station.pk}">{station.name}</option>' in content
    assert 'name="meal_period"' in content
    assert 'value="breakfast"' in content
    assert 'value="lunch"' in content
    assert 'value="dinner"' in content
    assert 'value="brunch"' in content
    assert 'value="lunch_dinner"' in content
    assert f'value="{timezone.localdate():%Y-%m-%d}"' in content
    assert 'placeholder="(optional)"' in content


@pytest.mark.django_db
def test_menu_food_item_form_uses_grouped_tag_selector(client) -> None:
    category = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=category, name="Vegetarian")
    user = User.objects.create_user(
        username="menu-tag-viewer",
        email="menu-tag-viewer@csuchico.edu",
        password="unused",
    )
    client.force_login(user)

    response = client.get(reverse("menu"))

    content = response.content.decode()
    assert '<details class="tag-dropdown"' in content
    assert 'data-tags-summary="0 tags selected"' in content
    assert (
        'class="tag-dropdown__category" id="food-item-tag-category-1">Dietary</h3>'
        in content
    )
    assert f'id="id_tags_{vegetarian.pk}"' in content
    assert 'src="/static/core/tag-dropdown.js"' in content


@pytest.mark.django_db
def test_invalid_food_item_submission_reopens_the_dialog(client) -> None:
    category = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=category, name="Vegetarian")
    user = User.objects.create_user(
        username="menu-validator",
        email="menu-validator@csuchico.edu",
        password="unused",
    )
    client.force_login(user)

    response = client.post(reverse("menu"), {"name": "", "tags": [str(vegetarian.pk)]})

    content = response.content.decode()
    assert response.status_code == 200
    assert 'id="food-item-dialog"' in content
    assert "data-open-on-load" in content
    assert "This field is required." in content
    assert '<details class="tag-dropdown" open>' in content
    SimpleTestCase().assertContains(
        response,
        f'<input id="id_tags_{vegetarian.pk}" name="tags" type="checkbox" '
        f'value="{vegetarian.pk}" checked>',
        html=True,
    )


@pytest.mark.django_db
def test_eligible_user_can_submit_a_food_item_from_menu(client) -> None:
    station = Station.objects.create(name="Main Grill")
    user = User.objects.create_user(
        username="menu-contributor",
        email="menu-contributor@csuchico.edu",
        password="unused",
    )
    client.force_login(user)

    response = client.post(
        reverse("menu"),
        {
            "name": "Coconut curry",
            "description": "A bright vegetable curry.",
            "station": station.pk,
            "meal_period": "lunch",
            "available_on": timezone.localdate().isoformat(),
        },
    )

    assert response.status_code == 302
    assert response.url == reverse("menu")
    food_item = FoodItem.objects.get()
    assert food_item.name == "Coconut curry"
    assert food_item.submitted_by == user
    menu_item = MenuItem.objects.get()
    assert menu_item.food_item == food_item
    assert menu_item.station == station
    assert menu_item.available_on == timezone.localdate()
    assert menu_item.available_from.isoformat() == "11:00:00"
    assert menu_item.available_until.isoformat() == "16:00:00"
    assert menu_item.is_active is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("meal_period", "available_from", "available_until"),
    [
        ("breakfast", "07:30:00", "11:00:00"),
        ("lunch", "11:00:00", "16:00:00"),
        ("dinner", "16:00:00", "22:00:00"),
        ("brunch", "07:30:00", "16:00:00"),
        ("lunch_dinner", "11:00:00", "22:00:00"),
    ],
)
def test_food_item_submission_schedules_the_selected_meal_period(
    client, meal_period: str, available_from: str, available_until: str
) -> None:
    station = Station.objects.create(name=f"{meal_period} station")
    user = User.objects.create_user(
        username=f"{meal_period}-contributor",
        email=f"{meal_period}-contributor@csuchico.edu",
        password="unused",
    )
    client.force_login(user)

    response = client.post(
        reverse("menu"),
        {
            "name": f"{meal_period} special",
            "station": station.pk,
            "meal_period": meal_period,
            "available_on": timezone.localdate().isoformat(),
        },
    )

    assert response.status_code == 302
    menu_item = MenuItem.objects.get()
    assert menu_item.available_from.isoformat() == available_from
    assert menu_item.available_until.isoformat() == available_until
    assert menu_item.is_active is False


@pytest.mark.django_db
def test_ineligible_user_cannot_submit_a_food_item(client) -> None:
    user = User.objects.create_user(
        username="external-contributor",
        email="external-contributor@example.com",
        password="unused",
    )
    client.force_login(user)

    response = client.post(reverse("menu"), {"name": "Unauthorized dish"})

    assert response.status_code == 302
    assert response.url.startswith(reverse("account-login"))
    assert not FoodItem.objects.exists()


@pytest.mark.django_db
def test_legacy_home_review_submission_redirects_to_reviews(client) -> None:
    response = client.post(
        reverse("home"),
        {
            "dish_name": "Mushroom ramen",
            "reviewer_name": "Avery",
            "rating": 4,
            "text": "Warm, savory, and excellent.",
        },
    )

    assert response.status_code == 302
    assert response.url.startswith(reverse("account-login"))


@pytest.mark.django_db
def test_reviews_page_offers_grouped_tags_and_saves_selected_tags(client) -> None:
    client.force_login(
        User.objects.create_user(
            username="navigation-student",
            email="navigation-student@csuchico.edu",
            password="unused",
        )
    )
    category = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=category, name="Vegetarian")

    response = client.get(reverse("reviews"))

    content = response.content.decode()
    assert '<details class="tag-dropdown"' in content
    assert 'data-tags-summary="0 tags selected"' in content
    assert 'class="tag-dropdown__category" id="tag-category-1">Dietary</h3>' in content
    assert f'id="id_tags_{vegetarian.pk}"' in content

    response = client.post(
        reverse("reviews"),
        {
            "dish_name": "Mushroom ramen",
            "reviewer_name": "Avery",
            "rating": 4,
            "text": "Warm, savory, and excellent.",
            "tags": [str(vegetarian.pk)],
        },
    )

    review = Review.objects.get()
    assert response.status_code == 302
    assert list(review.tags.all()) == [vegetarian]


@pytest.mark.django_db
def test_invalid_review_preserves_selected_tags_and_opens_dropdown(client) -> None:
    client.force_login(
        User.objects.create_user(
            username="navigation-invalid-student",
            email="navigation-invalid-student@csuchico.edu",
            password="unused",
        )
    )
    category = TagCategory.objects.create(name="Dietary")
    vegetarian = Tag.objects.create(category=category, name="Vegetarian")

    response = client.post(
        reverse("reviews"),
        {
            "dish_name": "Mushroom ramen",
            "reviewer_name": "Avery",
            "rating": 0,
            "text": "Warm, savory, and excellent.",
            "tags": [str(vegetarian.pk)],
        },
    )

    content = response.content.decode()
    assert response.status_code == 200
    assert '<details class="tag-dropdown" open>' in content
    SimpleTestCase().assertContains(
        response,
        f'<input id="id_tags_{vegetarian.pk}" name="tags" type="checkbox" '
        f'value="{vegetarian.pk}" checked>',
        html=True,
    )
    assert 'data-tags-summary="1 tag selected"' in content
