import base64
import os
from datetime import time

import pytest
from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.contrib.sessions.backends.db import SessionStore
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.utils.formats import date_format
from playwright.sync_api import FilePayload, expect, sync_playwright

from accounts.models import User
from announcements.models import Announcement
from catalog.models import FoodItem, MenuItem, Station, Tag, TagCategory
from core.models import ImageAsset
from reviews.models import Report, Review

TEST_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": settings.STORAGES["staticfiles"],
}

ONE_PIXEL_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4f50BAASvAdfA"
    "0BA+AAAAAElFTkSuQmCC"
)


@pytest.fixture
def test_announcement() -> Announcement:
    Announcement.objects.create(
        title="Read-only announcement",
        author_name="Admin",
        body="This announcement must remain visible.",
        is_dismissable=False,
    )
    return Announcement.objects.create(
        title="Test announcement",
        author_name="Admin",
        body="This is a test announcement.",
    )


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_menu_layout_and_food_suggestion(client, live_server) -> None:
    user = User.objects.create_user(username="menu", email="menu@csuchico.edu")
    client.force_login(user)
    today = timezone.localdate()
    station = Station.objects.create(name="Grill")
    serving = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Campus bowl"),
        station=station,
        available_on=today,
        available_from=time(10),
        available_until=time(20),
    )
    Review.objects.create(
        menu_item=serving,
        dish_name="Campus bowl",
        reviewer=user,
        rating=4,
        text="Great lunch.",
    )
    menu_url = live_server.url + reverse("menu")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 800})
        page.goto(menu_url)
        heading = page.locator(".menu-page__heading")
        expect(
            heading.get_by_text("Explore Campuses Cuisines!", exact=True)
        ).to_be_visible()
        title_divider = heading.evaluate("el => getComputedStyle(el).borderBottom")
        expect(
            page.get_by_role("heading", level=1, name="Today’s Menu", exact=True)
        ).to_be_visible()
        meals = [
            page.get_by_role("region", name=name, exact=True)
            for name in ("Breakfast", "Lunch", "Dinner")
        ]
        jump_links = page.get_by_role("navigation", name="Jump to a meal")
        for width in (768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 800})
            desktop_positions = [
                meal.evaluate("el => [el.offsetLeft, el.offsetTop]") for meal in meals
            ]
            assert (
                desktop_positions[0][0]
                < desktop_positions[1][0]
                < desktop_positions[2][0]
            )
            assert len({position[1] for position in desktop_positions}) == 1
            for meal in meals[1:]:
                assert (
                    meal.evaluate(
                        "el => getComputedStyle(el, '::before').borderInlineStart"
                    )
                    == title_divider
                )
            expect(jump_links).to_be_hidden()
        expect(page.get_by_text("4.0/5 (1)", exact=True)).to_have_count(3)
        assert "4.0 out of 5 stars from 1 review" in meals[1].aria_snapshot()
        assert "4.0/5 (1)" not in meals[1].aria_snapshot()

        page.set_viewport_size({"width": 320, "height": 720})
        for meal in meals[1:]:
            assert (
                meal.evaluate("el => getComputedStyle(el, '::before').borderBlockStart")
                == title_divider
            )
        mobile_positions = [
            meal.evaluate("el => [el.offsetLeft, el.offsetTop]") for meal in meals
        ]
        assert len({position[0] for position in mobile_positions}) == 1
        assert mobile_positions[0][1] < mobile_positions[1][1] < mobile_positions[2][1]
        for name, target in zip(
            ("Dinner", "Lunch", "Breakfast"), reversed(meals), strict=True
        ):
            link = jump_links.get_by_role("link", name=name, exact=True)
            expect(link).to_be_visible()
            link.press("Enter")
            expect(page).to_have_url(f"{menu_url}#{name.lower()}")
            expect(target).to_be_focused()

        page.context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": client.cookies["sessionid"].value,
                    "url": live_server.url,
                }
            ]
        )
        page.goto(menu_url)
        page.get_by_role("button", name="Suggest a food item").click()
        dialog = page.get_by_role("dialog", name="Suggest a food item")
        expect(dialog).to_be_visible()
        dialog.get_by_label("Name").fill("Suggested soup")
        dialog.get_by_label("Station").select_option(label="Grill")
        dialog.get_by_label("Date").fill(today.isoformat())
        dialog.get_by_text("Lunch and Dinner", exact=True).click()
        expect(dialog.get_by_role("radio", name="Lunch and Dinner")).to_be_checked()
        dialog.get_by_role("button", name="Submit food item").click()
        expect(dialog).to_be_hidden()
        expect(page.get_by_role("heading", name="Suggested soup")).to_have_count(0)
        browser.close()

    draft = MenuItem.objects.get(food_item__name="Suggested soup")
    assert draft.available_on == today
    assert draft.available_from == time(11)
    assert draft.available_until == time(22)
    assert draft.station == station
    assert draft.is_active is False


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_sign_in_opens_a_dialog_and_preserves_the_page(live_server) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(live_server.url, wait_until="networkidle")

        sign_in = page.get_by_role("link", name="Sign in", exact=True)
        sign_in.click()

        dialog = page.get_by_role("dialog", name="Sign in to Campus Cuisines")
        expect(dialog).to_be_visible()
        expect(
            dialog.get_by_role("button", name="Continue with Google")
        ).to_be_visible()
        expect(
            dialog.locator('form[action="/accounts/google/login/"]')
        ).to_have_attribute("method", "post")
        expect(dialog.locator('input[name="next"]')).to_have_value("/")
        expect(dialog.locator('input[name="csrfmiddlewaretoken"]')).to_have_count(1)
        assert page.url == live_server.url + "/"

        page.mouse.click(1, 1)
        expect(dialog).not_to_be_visible()
        expect(sign_in).to_be_focused()

        sign_in.click()
        expect(dialog).to_be_visible()
        page.keyboard.press("Escape")
        expect(dialog).not_to_be_visible()
        expect(sign_in).to_be_focused()

        sign_in.click()
        expect(dialog).to_be_visible()
        page.set_viewport_size({"width": 320, "height": 720})
        assert dialog.evaluate(
            "element => element.getBoundingClientRect().right <= window.innerWidth"
        )
        dialog.get_by_role("button", name="Close sign-in dialog").click()
        expect(dialog).not_to_be_visible()

        no_script = browser.new_context(java_script_enabled=False)
        fallback_page = no_script.new_page()
        fallback_page.goto(live_server.url, wait_until="networkidle")
        fallback_page.get_by_role("link", name="Sign in", exact=True).click()
        expect(
            fallback_page.get_by_role("heading", name="Sign in to Campus Cuisines")
        ).to_be_visible()
        assert fallback_page.url == live_server.url + "/accounts/login/"
        no_script.close()
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_homepage_renders_in_chromium(live_server, client, todays_menu_item) -> None:
    user = User.objects.create_user(
        username="browser-student",
        email="browser-student@csuchico.edu",
        password="unused",
    )
    client.force_login(user)
    meat_type_category = TagCategory.objects.create(  # type: ignore[reportAttributeAccessIssue]
        name="Meat type"
    )
    vegetarian = Tag.objects.create(  # type: ignore[reportAttributeAccessIssue]
        category=meat_type_category, name="Vegetarian"
    )
    dietary_category = TagCategory.objects.create(  # type: ignore[reportAttributeAccessIssue]
        name="Dietary"
    )
    spicy = Tag.objects.create(  # type: ignore[reportAttributeAccessIssue]
        category=dietary_category, name="Spicy"
    )
    todays_menu_item.food_item.tags.add(vegetarian, spicy)
    dinner_serving = MenuItem.objects.create(
        food_item=todays_menu_item.food_item,
        available_on=todays_menu_item.available_on,
        available_from=time(16),
        available_until=time(20),
        station=Station.objects.create(name="Grill"),
    )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        console_errors: list[str] = []
        page.on(
            "console",
            lambda message: (
                console_errors.append(message.text) if message.type == "error" else None
            ),
        )

        page.goto(live_server.url, wait_until="networkidle")
        hours = page.get_by_role("region", name="Hours", exact=True)
        expect(hours).to_be_visible()
        expect(page.get_by_role("heading", name="Recent Reviews")).to_be_visible()
        primary = page.get_by_role("navigation", name="Primary navigation")
        expect(primary.get_by_role("link", name="Home", exact=True)).to_have_attribute(
            "aria-current", "page"
        )
        shortcuts = page.get_by_role("navigation", name="Campus dining")
        menu_shortcut = shortcuts.get_by_role("link", name="View menu", exact=True)
        title = page.get_by_role("heading", level=1)
        for width in (320, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 800})
            expect(menu_shortcut).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth") == width
            if width == 320:
                assert hours.evaluate("el => el.getBoundingClientRect().top") > (
                    shortcuts.evaluate("el => el.getBoundingClientRect().bottom")
                )
            elif width == 1440:
                assert hours.evaluate("el => el.getBoundingClientRect().left") > (
                    title.evaluate("el => el.getBoundingClientRect().right")
                )
        menu_shortcut.press("Enter")
        expect(page).to_have_url(live_server.url + reverse("menu"))
        page.get_by_role("link", name="Campus Cuisines", exact=True).click()
        expect(page).to_have_url(live_server.url + "/")
        page.close()

        context = browser.new_context()
        context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": client.cookies["sessionid"].value,
                    "url": live_server.url,
                }
            ]
        )
        page = context.new_page()
        page.goto(live_server.url, wait_until="networkidle")
        expect(
            page.get_by_role("dialog", name="Sign in to Campus Cuisines")
        ).to_have_count(0)
        expect(page.get_by_role("heading", name="Review tools")).to_have_count(0)
        expect(page.locator(".rating-picker__star")).to_have_count(0)
        expect(page.locator(".tag-dropdown")).to_have_count(0)
        expect(page.get_by_role("link", name="Account", exact=True)).to_have_attribute(
            "href", reverse("account")
        )
        page.get_by_role("navigation", name="Campus dining").get_by_role(
            "link", name="Read reviews", exact=True
        ).click()
        page.wait_for_load_state("networkidle")
        page.get_by_role("button", name="Make a review").click()
        dish = page.get_by_role("combobox", name="Dish")
        serving_date = date_format(todays_menu_item.available_on, "M j, Y")
        dinner_label = f"Mushroom ramen — {serving_date}, 4:00 PM–8:00 PM · Grill"
        expect(dish.get_by_role("option")).to_have_count(3)
        dish.select_option(label=dinner_label)
        expect(page.get_by_label("Your name")).to_have_count(0)
        expect(page.locator(".review-form .tag-dropdown")).to_have_count(0)
        expect(page.get_by_role("radio")).to_have_count(5)
        stars = page.locator(".rating-picker__star")
        expect(stars).to_have_count(5)
        assert all(star.is_visible() for star in stars.all())
        assert (
            stars.first.evaluate("star => getComputedStyle(star).color")
            == "rgb(82, 96, 109)"
        )
        page.get_by_label("4 out of 5 stars — Good").click()
        expect(page.locator("[data-rating-picker-value]")).to_have_text(
            "4 out of 5 stars — Good"
        )
        expect(page.locator(".rating-picker__star--filled")).to_have_count(4)
        page.get_by_label("Your review").fill("Warm, savory, and excellent.")
        page.get_by_role("button", name="Publish review").click()
        expect(page.get_by_role("heading", name="Mushroom ramen")).to_be_visible()
        review_filter = page.locator(".review-filter__dropdown")
        filter_box = review_filter.bounding_box()
        filter_actions_box = page.locator(".review-filter__actions").bounding_box()
        assert filter_box is not None
        assert filter_actions_box is not None
        assert filter_actions_box["y"] < filter_box["y"] + filter_box["height"]
        expect(review_filter.locator("summary")).to_contain_text("0 tags selected")
        review_filter.locator("summary").click()
        review_filter.get_by_label("Vegetarian").check()
        review_filter.get_by_label("Spicy").check()
        expect(review_filter.locator("summary")).to_contain_text("2 tags selected")
        page.get_by_role("button", name="Apply filters").click()
        expect(page.get_by_role("heading", name="Mushroom ramen")).to_be_visible()
        expect(
            page.get_by_text("Reviewed by browser-student", exact=True)
        ).to_be_visible()
        expect(page.locator(".review__rating")).to_contain_text("4 out of 5 stars")
        expect(page.locator(".review__rating")).not_to_contain_text("Good")
        expect(page.locator(".review time")).to_be_visible()
        expect(page.locator("link[href*='core/site.css']")).to_have_count(1)
        assert not console_errors
        context.close()
        browser.close()

    review = Review.objects.get()  # type: ignore[reportAttributeAccessIssue]
    assert review.menu_item == dinner_serving


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_announcement_modal_opens_and_closes_without_navigation(
    live_server, test_announcement
) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 320, "height": 720})
        console_errors: list[str] = []
        page.on(
            "console",
            lambda message: (
                console_errors.append(message.text) if message.type == "error" else None
            ),
        )
        page.goto(live_server.url, wait_until="networkidle")
        starting_url = page.url

        trigger = page.get_by_role("button", name="Announcements")
        trigger.click()

        dialog = page.get_by_role("dialog", name="Announcements")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("heading", name="Test announcement")).to_be_visible()
        expect(dialog.get_by_text("Posted by Admin")).to_have_count(2)
        expect(dialog.locator("[data-announcement-item]")).to_have_count(2)
        assert page.url == starting_url

        dialog.get_by_role("button", name="Close announcements").click()
        expect(dialog).to_be_hidden()
        expect(trigger).to_be_focused()

        trigger.click()
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        expect(trigger).to_be_focused()

        trigger.click()
        page.mouse.click(4, 4)
        expect(dialog).to_be_hidden()
        expect(trigger).to_be_focused()

        assert page.url == starting_url
        assert not console_errors
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_announcement_can_be_dismissed_from_the_heading(
    live_server, test_announcement
) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(live_server.url, wait_until="networkidle")

        trigger = page.get_by_role("button", name="Announcements")
        trigger.click()
        dialog = page.get_by_role("dialog", name="Announcements")
        expect(dialog.get_by_role("heading", name="Test announcement")).to_be_visible()

        dismiss_button = dialog.get_by_role("button", name="Dismiss Test announcement")
        expect(dismiss_button).to_have_text("×")
        dismiss_button.click()
        expect(page.locator(".announcements-trigger__count")).to_have_text("1")

        trigger.click()
        expect(
            dialog.get_by_role("heading", name="Read-only announcement")
        ).to_be_visible()
        page.get_by_role("link", name="View announcement history").click()
        expect(page.get_by_role("heading", name="Announcement history")).to_be_visible()
        expect(page.get_by_role("heading", name="Test announcement")).to_be_visible()
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_report_dialog_requires_confirmation_and_is_hidden_when_logged_out(
    live_server, client
) -> None:
    review = Review.objects.create(
        dish_name="Mushroom ramen",
        rating=4,
        text="Warm, savory, and excellent.",
    )
    user = User.objects.create_user(
        username="report-browser-student",
        email="report-browser-student@csuchico.edu",
        password="unused",
    )
    client.force_login(user)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        anonymous_page = browser.new_page()
        anonymous_page.goto(live_server.url, wait_until="networkidle")
        expect(anonymous_page.get_by_role("button", name="Report")).to_have_count(0)
        anonymous_page.get_by_role("link", name="Reviews", exact=True).click()
        anonymous_page.wait_for_load_state("networkidle")
        expect(anonymous_page.get_by_role("button", name="Report")).to_have_count(0)
        anonymous_page.close()

        context = browser.new_context()
        context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": client.cookies["sessionid"].value,
                    "url": live_server.url,
                }
            ]
        )
        page = context.new_page()
        page.goto(live_server.url, wait_until="networkidle")
        page.get_by_role("button", name="Report").click()
        dialog = page.get_by_role("dialog", name="Report this review?")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("radio", name="Review")).to_be_checked()
        expect(dialog.get_by_role("radio", name="Image")).to_have_count(1)
        expect(dialog.get_by_role("radio", name="Account")).to_have_count(1)
        expect(dialog.get_by_role("radio", name="Spam/scam")).not_to_be_checked()
        expect(dialog.locator("[data-report-custom-reason-container]")).to_be_hidden()
        expect(dialog.get_by_label("Custom reason")).to_be_hidden()
        expect(dialog.get_by_label("Custom reason")).to_be_disabled()
        dialog.get_by_role("button", name="Cancel").click()
        expect(dialog).not_to_be_visible()

        page.get_by_role("button", name="Report").click()
        dialog.get_by_role("button", name="Close report dialog").click()
        expect(dialog).not_to_be_visible()

        page.get_by_role("button", name="Report").click()
        dialog.get_by_role("radio", name="Other").check()
        expect(dialog.locator("[data-report-custom-reason-container]")).to_be_visible()
        expect(dialog.get_by_label("Custom reason")).to_be_visible()
        expect(dialog.get_by_label("Custom reason")).to_have_attribute("required", "")
        expect(dialog.get_by_label("Custom reason")).not_to_be_disabled()
        dialog.get_by_role("radio", name="Spam/scam").check()
        expect(dialog.locator("[data-report-custom-reason-container]")).to_be_hidden()
        expect(dialog.get_by_label("Custom reason")).to_be_hidden()
        expect(dialog.get_by_label("Custom reason")).to_be_disabled()
        expect(dialog.get_by_label("Custom reason")).not_to_have_attribute(
            "required", ""
        )
        dialog.get_by_role("radio", name="Other").check()
        expect(dialog.locator("[data-report-custom-reason-container]")).to_be_visible()
        expect(dialog.get_by_label("Custom reason")).to_be_visible()
        expect(dialog.get_by_label("Custom reason")).to_have_attribute("required", "")
        dialog.get_by_label("Custom reason").fill("A custom browser reason")
        dialog.get_by_role("button", name="Confirm").click()
        page.wait_for_load_state("networkidle")
        expect(page.get_by_role("heading", name="Reviews", exact=True)).to_be_visible()
        context.close()
        browser.close()

    assert Report.objects.filter(reporter=user, review=review).count() == 1


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
@override_settings(
    DEBUG=True, REVIEW_IMAGE_UPLOADS_ENABLED=True, STORAGES=TEST_STORAGES
)
def test_review_form_uploads_and_renders_an_image_in_chromium(
    live_server, client, monkeypatch: pytest.MonkeyPatch, todays_menu_item
) -> None:
    user = User.objects.create_user(
        username="browser-image-student",
        email="browser-image-student@csuchico.edu",
        password="unused",
    )
    client.force_login(user)
    monkeypatch.setattr(
        "core.views.signed_image_url",
        lambda _asset, _viewer: (
            "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="
        ),
    )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 320, "height": 720})
        page.context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": client.cookies["sessionid"].value,
                    "url": live_server.url,
                }
            ]
        )
        console_errors: list[str] = []
        page.on(
            "console",
            lambda message: (
                console_errors.append(message.text) if message.type == "error" else None
            ),
        )

        page.goto(f"{live_server.url}/reviews/", wait_until="networkidle")
        page.get_by_role("button", name="Make a review").click()
        page.get_by_role("combobox", name="Dish").select_option(
            str(todays_menu_item.pk)
        )
        page.get_by_label("4 out of 5 stars — Good").click()
        page.get_by_label("Your review").fill("Warm, savory, and excellent.")
        photo_picker = page.get_by_role("group", name="Add a photo (optional)")
        upload = photo_picker.get_by_label("Browse", exact=True)
        camera = photo_picker.get_by_label("Camera", exact=True)
        filename = photo_picker.get_by_role("status")
        expect(filename).to_have_text("No photo selected")
        for photo_input in (upload, camera):
            expect(photo_input).to_be_visible()
            expect(photo_input).to_have_attribute(
                "accept", "image/jpeg,image/png,image/webp"
            )
            assert photo_input.get_attribute("hidden") is None
        assert upload.get_attribute("capture") is None
        expect(camera).to_have_attribute("capture", "environment")
        expect(photo_picker).to_have_accessible_description(
            "JPEG, PNG, or WebP. The image will appear with your review."
        )
        page.set_viewport_size({"width": 1024, "height": 720})
        upload_box = upload.bounding_box()
        camera_box = camera.bounding_box()
        assert upload_box is not None and camera_box is not None
        assert upload_box["y"] == camera_box["y"]
        assert upload_box["x"] < camera_box["x"]
        page.set_viewport_size({"width": 320, "height": 720})

        photo: FilePayload = {
            "name": "ramen.png",
            "mimeType": "image/png",
            "buffer": ONE_PIXEL_PNG,
        }
        with page.expect_file_chooser() as browse_chooser:
            photo_picker.get_by_text("Browse", exact=True).click()
        browse_chooser.value.set_files(photo)
        expect(filename).to_have_text("ramen.png")

        with page.expect_file_chooser() as camera_chooser:
            camera.press("Space")
        camera_chooser.value.set_files({**photo, "name": "camera-photo.png"})
        expect(filename).to_have_text("camera-photo.png")
        expect(upload).to_have_value("")
        page.get_by_role("button", name="Publish review").click()

        image = page.get_by_role("img", name="Photo of Mushroom ramen")
        expect(image).to_be_visible()
        assert (
            image.evaluate("element => getComputedStyle(element).objectFit") == "cover"
        )
        assert (
            image.evaluate("element => getComputedStyle(element).maxHeight") == "320px"
        )
        assert not console_errors
        browser.close()


@pytest.mark.browser
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
@override_settings(DEBUG=True)
def test_image_upload_requires_sign_in_in_chromium(live_server) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        console_errors: list[str] = []
        page.on(
            "console",
            lambda message: (
                console_errors.append(message.text) if message.type == "error" else None
            ),
        )

        page.goto(f"{live_server.url}/images/upload/", wait_until="networkidle")

        expect(
            page.get_by_role("heading", name="Sign in to Campus Cuisines")
        ).to_be_visible()
        assert not console_errors
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_owner_can_render_an_unpublished_image_in_chromium(
    live_server, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = User.objects.create_user(
        username="image-owner",
        email="image-owner@csuchico.edu",
        password=get_random_string(32),
    )
    asset = ImageAsset.objects.create(
        file="images/campus-meal.png",
        alt_text="A campus meal",
        uploaded_by=user,
    )
    monkeypatch.setattr(
        "core.views.signed_image_url",
        lambda _asset, _viewer: (
            "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="
        ),
    )
    session = SessionStore()
    session[SESSION_KEY] = str(user.pk)
    session[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
    session[HASH_SESSION_KEY] = user.get_session_auth_hash()
    session.save()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": session.session_key,
                    "url": live_server.url,
                }
            ]
        )
        page = context.new_page()
        console_errors: list[str] = []
        page.on(
            "console",
            lambda message: (
                console_errors.append(message.text) if message.type == "error" else None
            ),
        )

        page.goto(
            f"{live_server.url}{reverse('image-detail', kwargs={'pk': asset.pk})}",
            wait_until="networkidle",
        )

        expect(page.get_by_role("heading", name="Uploaded image")).to_be_visible()
        expect(page.get_by_role("img", name="A campus meal")).to_be_visible()
        assert not console_errors
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_reviews_page_separates_and_filters_reviews_by_station(live_server) -> None:
    grill = Station.objects.create(name="Grill")
    wok = Station.objects.create(name="Wok Bar")
    grill_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Black bean burger"), station=grill
    )
    wok_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Tofu stir fry"), station=wok
    )
    Review.objects.create(
        menu_item=grill_item,
        dish_name="Black bean burger",
        rating=5,
        text="Charred and flavorful.",
    )
    Review.objects.create(
        menu_item=wok_item,
        dish_name="Tofu stir fry",
        rating=4,
        text="Crisp vegetables and rich sauce.",
    )
    Review.objects.create(
        dish_name="Pop-up cookie",
        rating=4,
        text="Warm out of the oven.",
    )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        console_errors: list[str] = []
        page.on(
            "console",
            lambda message: (
                console_errors.append(message.text) if message.type == "error" else None
            ),
        )

        page.goto(f"{live_server.url}/reviews/", wait_until="networkidle")
        expect(page.get_by_role("heading", name="Grill", exact=True)).to_be_visible()
        expect(page.get_by_role("heading", name="Wok Bar", exact=True)).to_be_visible()
        expect(page.get_by_role("heading", name="Other", exact=True)).to_be_visible()

        page.get_by_label("Filter reviews by station").select_option(str(grill.pk))
        page.get_by_role("button", name="Apply filters").click()
        page.wait_for_load_state("networkidle")

        expect(page.get_by_role("heading", name="Grill", exact=True)).to_be_visible()
        expect(page.get_by_role("heading", name="Black bean burger")).to_be_visible()
        expect(page.get_by_role("heading", name="Wok Bar", exact=True)).to_have_count(0)
        expect(page.get_by_role("heading", name="Other", exact=True)).to_have_count(0)

        page.set_viewport_size({"width": 320, "height": 720})
        assert page.locator(".review-filter__select").evaluate(
            "el => el.getBoundingClientRect().right <= window.innerWidth"
        )

        page.get_by_role("link", name="Clear filters").click()
        page.wait_for_load_state("networkidle")
        expect(page.get_by_role("heading", name="Wok Bar", exact=True)).to_be_visible()
        assert not console_errors
        browser.close()
