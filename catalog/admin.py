from django.contrib import admin, messages
from django.utils.html import format_html
from django.urls import reverse

from catalog.models import (
    Achievement,
    Author,
    Book,
    BookActivity,
    BookAward,
    BookAwardEntry,
    BookClub,
    BookClubDiscussion,
    BookClubMembership,
    BookClubReply,
    BookCollection,
    BookComment,
    Bookmark,
    BookLike,
    BookNote,
    BookQuote,
    BookRecommendation,
    BookReview,
    BookSeries,
    BookSeriesEntry,
    BookTag,
    BookTagging,
    ChallengeParticipant,
    CurrentlyReading,
    GenreRecommendation,
    QuoteLike,
    ReadingChallenge,
    ReadingGoal,
    ReadingList,
    ReadingListEntry,
    ReadingListFollow,
    ReadingReminder,
    ReadingSession,
    ReadingStreak,
    Reservation,
    UserAchievement,
    UserFollow,
    Wishlist,
)


class BookReviewInline(admin.TabularInline):
    model = BookReview
    extra = 0
    readonly_fields = ("user", "rating", "title", "body", "created_at")


class ReservationInline(admin.TabularInline):
    model = Reservation
    extra = 0
    readonly_fields = ("user", "status", "created_at", "expires_at")
    fields = ("user", "status", "created_at", "expires_at")


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "author",
        "isbn",
        "genre",
        "category",
        "available_stock",
        "total_stock",
        "reservation_count_display",
        "average_rating_value",
        "updated_at",
    )
    list_filter = ("genre", "category", "created_at", "publisher")
    search_fields = ("title", "author", "isbn", "publisher", "description")
    readonly_fields = ("created_at", "updated_at", "reservation_count_display")
    list_editable = ("available_stock", "total_stock")
    inlines = [ReservationInline, BookReviewInline]
    actions = ["make_available", "make_unavailable", "export_csv"]

    fieldsets = (
        ("Book details", {"fields": ("title", "author", "isbn", "description", "publisher", "publication_year")}),
        ("Classification", {"fields": ("genre", "category")}),
        ("Inventory", {"fields": ("total_stock", "available_stock", "reservation_count_display")}),
        ("Digital access", {"fields": ("ebook_url", "ebook_provider_label", "pdf_url", "source_url", "digital_copy_format")}),
        ("Media", {"fields": ("cover_image", "external_cover_url")}),
        ("Audit", {"fields": ("created_by", "created_at", "updated_at")}),
    )

    def reservation_count_display(self, obj):
        return obj.reservation_count
    reservation_count_display.short_description = "Reservations"

    def make_available(self, request, queryset):
        count = queryset.update(available_stock=1)
        self.message_user(request, f"{count} books marked as available.", messages.SUCCESS)
    make_available.short_description = "Mark selected books as available"

    def make_unavailable(self, request, queryset):
        count = queryset.update(available_stock=0)
        self.message_user(request, f"{count} books marked as unavailable.", messages.SUCCESS)
    make_unavailable.short_description = "Mark selected books as unavailable"

    def export_csv(self, request, queryset):
        import csv
        from django.http import HttpResponse

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="books_export.csv"'
        writer = csv.writer(response)
        writer.writerow(["Title", "Author", "ISBN", "Genre", "Category", "Available", "Total", "Publisher", "Year"])
        for book in queryset:
            writer.writerow([
                book.title,
                book.author,
                book.isbn,
                book.genre,
                book.category,
                book.available_stock,
                book.total_stock,
                book.publisher,
                book.publication_year,
            ])
        return response
    export_csv.short_description = "Export selected books to CSV"


@admin.register(BookReview)
class BookReviewAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "rating", "star_display", "title", "is_public", "created_at")
    list_filter = ("rating", "is_public", "created_at")
    search_fields = ("book__title", "user__username", "title", "body")
    autocomplete_fields = ("book", "user")
    list_editable = ("is_public",)
    actions = ["approve_reviews", "hide_reviews"]

    def approve_reviews(self, request, queryset):
        count = queryset.update(is_public=True)
        self.message_user(request, f"{count} reviews approved.", messages.SUCCESS)
    approve_reviews.short_description = "Approve selected reviews"

    def hide_reviews(self, request, queryset):
        count = queryset.update(is_public=False)
        self.message_user(request, f"{count} reviews hidden.", messages.SUCCESS)
    hide_reviews.short_description = "Hide selected reviews"


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "status", "position_in_queue", "created_at", "expires_at")
    list_filter = ("status", "created_at")
    search_fields = ("book__title", "user__username", "notes")
    autocomplete_fields = ("book", "user")
    list_editable = ("status",)
    actions = ["mark_ready", "cancel_reservations", "expire_reservations"]

    def mark_ready(self, request, queryset):
        count = 0
        for reservation in queryset.filter(status="PENDING"):
            if reservation.mark_ready():
                count += 1
        self.message_user(request, f"{count} reservations marked as ready for pickup.", messages.SUCCESS)
    mark_ready.short_description = "Mark selected reservations as ready"

    def cancel_reservations(self, request, queryset):
        count = queryset.filter(status__in=["PENDING", "READY"]).update(status="CANCELLED")
        self.message_user(request, f"{count} reservations cancelled.", messages.SUCCESS)
    cancel_reservations.short_description = "Cancel selected reservations"

    def expire_reservations(self, request, queryset):
        count = queryset.filter(status__in=["PENDING", "READY"]).update(status="EXPIRED")
        self.message_user(request, f"{count} reservations expired.", messages.SUCCESS)
    expire_reservations.short_description = "Mark selected reservations as expired"


@admin.register(BookCollection)
class BookCollectionAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_featured", "book_count", "created_at")
    list_filter = ("is_featured", "created_at")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("books",)

    def book_count(self, obj):
        return obj.books.count()
    book_count.short_description = "Books"


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ("name", "birth_year", "death_year", "book_count", "website")
    search_fields = ("name", "bio")


@admin.register(BookActivity)
class BookActivityAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "activity_type", "created_at")
    list_filter = ("activity_type", "created_at")
    search_fields = ("book__title", "user__username")
    readonly_fields = ("book", "user", "activity_type", "metadata", "created_at")


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "priority", "created_at")
    list_filter = ("priority", "created_at")
    search_fields = ("book__title", "user__username", "notes")
    autocomplete_fields = ("book", "user")
    list_editable = ("priority",)


@admin.register(ReadingGoal)
class ReadingGoalAdmin(admin.ModelAdmin):
    list_display = ("user", "period", "year", "target_books", "progress_display")
    list_filter = ("period", "year")
    search_fields = ("user__username",)

    def progress_display(self, obj):
        progress = obj.progress
        return f"{progress['completed']}/{progress['target']} ({progress['percentage']}%)"
    progress_display.short_description = "Progress"


@admin.register(BookNote)
class BookNoteAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "page_number", "chapter", "is_private", "created_at")
    list_filter = ("is_private", "created_at")
    search_fields = ("book__title", "user__username", "content", "chapter")
    autocomplete_fields = ("book", "user")


@admin.register(CurrentlyReading)
class CurrentlyReadingAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "start_date", "current_page", "total_pages", "progress_display", "is_public")
    list_filter = ("is_public", "start_date")
    search_fields = ("book__title", "user__username", "notes")
    autocomplete_fields = ("book", "user")

    def progress_display(self, obj):
        return f"{obj.progress_percentage}%"
    progress_display.short_description = "Progress"


@admin.register(BookRecommendation)
class BookRecommendationAdmin(admin.ModelAdmin):
    list_display = ("book", "recommended_book", "reason", "score", "created_at")
    list_filter = ("created_at",)
    search_fields = ("book__title", "recommended_book__title", "reason")
    autocomplete_fields = ("book", "recommended_book")
    list_editable = ("score", "reason")


@admin.register(BookClub)
class BookClubAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "created_by", "is_public", "max_members", "member_count", "current_book", "created_at")
    list_filter = ("is_public", "created_at")
    search_fields = ("name", "description", "slug")
    prepopulated_fields = {"slug": ("name",)}
    autocomplete_fields = ("created_by", "current_book")

    def member_count(self, obj):
        return obj.members.count()
    member_count.short_description = "Members"


@admin.register(BookClubMembership)
class BookClubMembershipAdmin(admin.ModelAdmin):
    list_display = ("club", "user", "role", "joined_at")
    list_filter = ("role", "joined_at")
    search_fields = ("club__name", "user__username")
    autocomplete_fields = ("club", "user")


@admin.register(BookClubDiscussion)
class BookClubDiscussionAdmin(admin.ModelAdmin):
    list_display = ("title", "club", "book", "created_by", "is_pinned", "is_locked", "created_at")
    list_filter = ("is_pinned", "is_locked", "created_at")
    search_fields = ("title", "content", "club__name")
    autocomplete_fields = ("club", "book", "created_by")


@admin.register(BookClubReply)
class BookClubReplyAdmin(admin.ModelAdmin):
    list_display = ("discussion", "author", "content_preview", "created_at")
    list_filter = ("created_at",)
    search_fields = ("content", "discussion__title", "author__username")
    autocomplete_fields = ("discussion", "author", "parent_reply")

    def content_preview(self, obj):
        return obj.content[:50] + "..." if len(obj.content) > 50 else obj.content
    content_preview.short_description = "Content"


@admin.register(Bookmark)
class BookmarkAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "page_number", "chapter", "created_at")
    list_filter = ("created_at",)
    search_fields = ("book__title", "user__username", "note")
    autocomplete_fields = ("book", "user")


@admin.register(UserFollow)
class UserFollowAdmin(admin.ModelAdmin):
    list_display = ("follower", "following", "created_at")
    list_filter = ("created_at",)
    search_fields = ("follower__username", "following__username")
    autocomplete_fields = ("follower", "following")


@admin.register(ReadingSession)
class ReadingSessionAdmin(admin.ModelAdmin):
    list_display = ("user", "book", "start_time", "end_time", "duration_display", "pages_read")
    list_filter = ("start_time",)
    search_fields = ("book__title", "user__username", "notes")
    autocomplete_fields = ("book", "user")

    def duration_display(self, obj):
        return f"{obj.duration_minutes} min" if obj.duration_minutes else "-"
    duration_display.short_description = "Duration"


@admin.register(BookComment)
class BookCommentAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "content_preview", "is_edited", "created_at")
    list_filter = ("is_edited", "created_at")
    search_fields = ("book__title", "user__username", "content")
    autocomplete_fields = ("book", "user", "parent")

    def content_preview(self, obj):
        return obj.content[:50] + "..." if len(obj.content) > 50 else obj.content
    content_preview.short_description = "Content"


@admin.register(ReadingChallenge)
class ReadingChallengeAdmin(admin.ModelAdmin):
    list_display = ("title", "created_by", "start_date", "end_date", "target_books", "is_active", "days_remaining")
    list_filter = ("is_active", "start_date", "end_date")
    search_fields = ("title", "description")
    autocomplete_fields = ("created_by",)


@admin.register(ChallengeParticipant)
class ChallengeParticipantAdmin(admin.ModelAdmin):
    list_display = ("challenge", "user", "books_read", "completed", "joined_at", "completed_at")
    list_filter = ("completed", "joined_at")
    search_fields = ("challenge__title", "user__username")
    autocomplete_fields = ("challenge", "user")
    list_editable = ("books_read",)


@admin.register(ReadingStreak)
class ReadingStreakAdmin(admin.ModelAdmin):
    list_display = ("user", "current_streak", "longest_streak", "total_days_read", "last_activity_date")
    list_filter = ("current_streak",)
    search_fields = ("user__username",)
    ordering = ("-current_streak",)


@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon", "category", "points", "requirement_type", "requirement_value", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}
    list_editable = ("points", "is_active")


@admin.register(UserAchievement)
class UserAchievementAdmin(admin.ModelAdmin):
    list_display = ("user", "achievement", "earned_at")
    list_filter = ("achievement__category", "earned_at")
    search_fields = ("user__username", "achievement__name")
    autocomplete_fields = ("user", "achievement")


@admin.register(BookTag)
class BookTagAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "usage_count", "created_at")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("-usage_count",)


@admin.register(BookTagging)
class BookTaggingAdmin(admin.ModelAdmin):
    list_display = ("book", "tag", "user", "created_at")
    list_filter = ("tag", "created_at")
    search_fields = ("book__title", "tag__name", "user__username")
    autocomplete_fields = ("book", "tag", "user")


@admin.register(BookLike)
class BookLikeAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "created_at")
    list_filter = ("created_at",)
    search_fields = ("book__title", "user__username")
    autocomplete_fields = ("book", "user")


@admin.register(ReadingReminder)
class ReadingReminderAdmin(admin.ModelAdmin):
    list_display = ("user", "book", "frequency", "reminder_time", "is_active", "last_sent")
    list_filter = ("frequency", "is_active", "reminder_time")
    search_fields = ("user__username", "book__title", "message")
    autocomplete_fields = ("user", "book")
    list_editable = ("is_active",)


@admin.register(BookSeries)
class BookSeriesAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "author", "total_books", "is_completed", "books_in_series", "created_at")
    list_filter = ("is_completed", "created_at")
    search_fields = ("name", "author", "description")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(BookSeriesEntry)
class BookSeriesEntryAdmin(admin.ModelAdmin):
    list_display = ("series", "book", "position", "is_main_entry")
    list_filter = ("is_main_entry", "series")
    search_fields = ("series__name", "book__title")
    autocomplete_fields = ("series", "book")
    list_editable = ("position", "is_main_entry")


@admin.register(BookQuote)
class BookQuoteAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "quote_preview", "page_number", "is_public", "is_favorite", "likes_count", "created_at")
    list_filter = ("is_public", "is_favorite", "created_at")
    search_fields = ("book__title", "user__username", "quote_text", "context")
    autocomplete_fields = ("book", "user")

    def quote_preview(self, obj):
        return obj.quote_text[:50] + "..." if len(obj.quote_text) > 50 else obj.quote_text
    quote_preview.short_description = "Quote"


@admin.register(QuoteLike)
class QuoteLikeAdmin(admin.ModelAdmin):
    list_display = ("quote", "user", "created_at")
    list_filter = ("created_at",)
    search_fields = ("quote__quote_text", "user__username")
    autocomplete_fields = ("quote", "user")


class ReadingListEntryInline(admin.TabularInline):
    model = ReadingListEntry
    extra = 1
    autocomplete_fields = ("book",)


@admin.register(ReadingList)
class ReadingListAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "visibility", "book_count", "is_featured", "followers_count", "created_at")
    list_filter = ("visibility", "is_featured", "created_at")
    search_fields = ("name", "description", "user__username")
    autocomplete_fields = ("user",)
    inlines = [ReadingListEntryInline]

    def book_count(self, obj):
        return obj.books.count()
    book_count.short_description = "Books"


@admin.register(ReadingListEntry)
class ReadingListEntryAdmin(admin.ModelAdmin):
    list_display = ("reading_list", "book", "position", "added_at")
    list_filter = ("reading_list", "added_at")
    search_fields = ("reading_list__name", "book__title", "notes")
    autocomplete_fields = ("reading_list", "book")


@admin.register(ReadingListFollow)
class ReadingListFollowAdmin(admin.ModelAdmin):
    list_display = ("user", "reading_list", "created_at")
    list_filter = ("created_at",)
    search_fields = ("user__username", "reading_list__name")
    autocomplete_fields = ("user", "reading_list")


@admin.register(BookAward)
class BookAwardAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "country", "prestige_level", "icon", "created_at")
    list_filter = ("prestige_level", "country")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}
    list_editable = ("prestige_level",)


@admin.register(BookAwardEntry)
class BookAwardEntryAdmin(admin.ModelAdmin):
    list_display = ("book", "award", "year", "category", "status", "created_at")
    list_filter = ("status", "award", "year")
    search_fields = ("book__title", "award__name", "category", "notes")
    autocomplete_fields = ("book", "award")
    list_editable = ("year", "status")


@admin.register(GenreRecommendation)
class GenreRecommendationAdmin(admin.ModelAdmin):
    list_display = ("source_genre", "recommended_genre", "similarity_score", "reason", "created_at")
    list_filter = ("source_genre", "recommended_genre")
    search_fields = ("reason",)
    list_editable = ("similarity_score", "reason")
