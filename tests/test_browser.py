import base64
import os

import pytest
from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.contrib.sessions.backends.db import SessionStore
from django.test import override_settings
from django.urls import reverse
from django.utils.crypto import get_random_string
from playwright.sync_api import expect, sync_playwright

from accounts.models import User
from announcements.models import Announcement
from catalog.models import FoodItem, MenuItem, Station
from core.models import ImageAsset
from reviews.models import Report, Review, Tag, TagCategory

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

        page.get_by_role("link", name="Continue to sign in").click()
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
def test_homepage_renders_in_chromium(live_server, client) -> None:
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
    menu_item = MenuItem.objects.create(
        food_item=FoodItem.objects.create(name="Mushroom ramen")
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
        expect(
            page.get_by_role("heading", name="Welcome to Campus Cuisines")
        ).to_be_visible()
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
        page.get_by_role("link", name="Reviews", exact=True).click()
        page.wait_for_load_state("networkidle")
        page.get_by_role("button", name="Make a review").click()
        page.get_by_label("Dish name").fill("Mushroom ramen")
        expect(page.locator("#menu-item-suggestions option")).to_have_count(1)
        page.get_by_label("Your name").fill("Avery")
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
        tag_dropdown = page.locator(".review-form .tag-dropdown")
        tag_dropdown.locator("summary").click()
        vegetarian_tag = tag_dropdown.get_by_label("Vegetarian")
        spicy_tag = tag_dropdown.get_by_label("Spicy")
        vegetarian_tag.check()
        spicy_tag.check()
        expect(tag_dropdown.locator("[data-tags-summary]")).to_have_text(
            "2 tags selected"
        )
        tag_dropdown.locator("summary").click()
        expect(tag_dropdown).not_to_have_attribute("open", "")
        tag_dropdown.locator("summary").click()
        expect(vegetarian_tag).to_be_checked()
        expect(spicy_tag).to_be_checked()
        page.get_by_role("button", name="Close review form").click()
        review_filter = page.locator(".review-filter__dropdown")
        filter_box = review_filter.bounding_box()
        filter_actions_box = page.locator(".review-filter__actions").bounding_box()
        assert filter_box is not None
        assert filter_actions_box is not None
        assert filter_actions_box["y"] < filter_box["y"] + filter_box["height"]
        expect(review_filter.locator("summary")).to_contain_text("0 tags selected")
        review_filter.locator("summary").click()
        expect(review_filter.get_by_label("Vegetarian")).to_be_visible()
        review_filter.locator("summary").click()
        page.get_by_role("button", name="Make a review").click()
        page.get_by_role("button", name="Publish review").click()
        expect(page.get_by_role("heading", name="Mushroom ramen")).to_be_visible()
        expect(page.locator(".review__rating")).to_contain_text("4 out of 5 stars")
        expect(page.locator(".review__rating")).not_to_contain_text("Good")
        expect(page.locator(".review time")).to_be_visible()
        expect(page.locator("link[href*='core/site.css']")).to_have_count(1)
        assert not console_errors
        context.close()
        browser.close()

    review = Review.objects.get()  # type: ignore[reportAttributeAccessIssue]
    assert list(review.tags.all()) == [spicy, vegetarian]
    assert review.menu_item == menu_item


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
        reviewer_name="Avery",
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
@override_settings(DEBUG=True, STORAGES=TEST_STORAGES)
def test_review_form_uploads_and_renders_an_image_in_chromium(
    live_server, client, monkeypatch: pytest.MonkeyPatch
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
        page.get_by_label("Dish name").fill("Mushroom ramen")
        page.get_by_label("Your name").fill("Avery")
        page.get_by_label("4 out of 5 stars — Good").click()
        page.get_by_label("Your review").fill("Warm, savory, and excellent.")
        page.get_by_label("Add an image (optional)").set_input_files(
            {
                "name": "ramen.png",
                "mimeType": "image/png",
                "buffer": ONE_PIXEL_PNG,
            }
        )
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
        reviewer_name="Avery",
        rating=5,
        text="Charred and flavorful.",
    )
    Review.objects.create(
        menu_item=wok_item,
        dish_name="Tofu stir fry",
        reviewer_name="Jordan",
        rating=4,
        text="Crisp vegetables and rich sauce.",
    )
    Review.objects.create(
        dish_name="Pop-up cookie",
        reviewer_name="Sam",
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


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "true",
    reason="Set RUN_BROWSER_TESTS=true after installing Chromium.",
)
def test_review_form_station_selector_appears_above_dish_name_and_groups_submission(
    live_server, client
) -> None:
    wok = Station.objects.create(name="Wok Bar")
    user = User.objects.create_user(
        username="station-form-student",
        email="station-form-student@csuchico.edu",
        password="unused",
    )
    client.force_login(user)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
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
        console_errors: list[str] = []
        page.on(
            "console",
            lambda message: (
                console_errors.append(message.text) if message.type == "error" else None
            ),
        )

        page.goto(f"{live_server.url}/reviews/", wait_until="networkidle")
        page.get_by_role("button", name="Make a review").click()
        station_box = page.get_by_label("Station", exact=True).bounding_box()
        dish_box = page.get_by_label("Dish name").bounding_box()
        assert station_box is not None
        assert dish_box is not None
        assert station_box["y"] < dish_box["y"]

        page.get_by_label("Station", exact=True).select_option(str(wok.pk))
        page.get_by_label("Dish name").fill("Sesame noodles")
        page.get_by_label("Your name").fill("Avery")
        page.get_by_label("5 out of 5 stars — Amazing").click()
        page.get_by_label("Your review").fill("Great sauce and noodles.")
        page.get_by_role("button", name="Publish review").click()

        expect(page.get_by_role("heading", name="Wok Bar", exact=True)).to_be_visible()
        expect(page.get_by_role("heading", name="Sesame noodles")).to_be_visible()
        assert not console_errors
        context.close()
        browser.close()

    review = Review.objects.get()
    assert review.station == wok
