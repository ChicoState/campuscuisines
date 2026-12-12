from django.contrib import admin

from .models import Report, Review, ReviewImage


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = (
        "report_type",
        "reason",
        "review",
        "image",
        "account",
        "reporter",
        "created_at",
    )
    list_select_related = ("review", "image", "account", "reporter")
    search_fields = ("review__dish_name", "reporter__email", "account__email")
    ordering = ("-created_at", "-id")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = (
        "dish_name",
        "station",
        "menu_item",
        "reviewer_name",
        "rating_label",
        "created_at",
    )
    list_filter = ("station", "menu_item", "created_at")
    search_fields = ("dish_name", "reviewer_name", "text")
    list_select_related = ("station", "menu_item")
    ordering = ("-created_at", "-id")


@admin.register(ReviewImage)
class ReviewImageAdmin(admin.ModelAdmin):
    list_display = ("review", "image")
    list_select_related = ("review", "image")
