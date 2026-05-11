import string
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, Q
from django.urls import reverse
from django.utils import timezone


class BookQuerySet(models.QuerySet):
    def with_popularity(self):
        return self.annotate(
            issue_count=Count("borrow_records", distinct=True),
            avg_rating=Avg("reviews__rating", filter=Q(reviews__is_public=True)),
            review_count=Count("reviews", filter=Q(reviews__is_public=True), distinct=True),
        )


class Book(models.Model):
    """A physical or digital catalog item tracked by library stock."""

    class Genre(models.TextChoices):
        FICTION = "Fiction", "Fiction"
        SCI_FI = "Science Fiction", "Science Fiction"
        COMPUTER_SCIENCE = "Computer Science", "Computer Science"
        SCIENCE = "Science", "Science"
        HISTORY = "History", "History"
        TECHNOLOGY = "Technology", "Technology"
        BIOGRAPHY = "Biography", "Biography"
        PHILOSOPHY = "Philosophy", "Philosophy"
        ART = "Art", "Art"
        CHILDREN = "Children", "Children"
        REFERENCE = "Reference", "Reference"
        OTHER = "Other", "Other"

    CATEGORY_CHOICES = [(letter, letter) for letter in string.ascii_uppercase]

    title = models.CharField(max_length=255, db_index=True)
    author = models.CharField(max_length=255, db_index=True)
    isbn = models.CharField("ISBN", max_length=20, unique=True)
    description = models.TextField()
    genre = models.CharField(max_length=40, choices=Genre.choices, db_index=True)
    category = models.CharField(
        max_length=1,
        choices=CATEGORY_CHOICES,
        blank=True,
        db_index=True,
        help_text="A-Z classification, auto-filled from the title when blank.",
    )
    cover_image = models.ImageField(upload_to="covers/", blank=True, null=True)
    external_cover_url = models.URLField(blank=True)
    total_stock = models.PositiveIntegerField(default=1)
    available_stock = models.PositiveIntegerField(default=1)
    publication_year = models.PositiveIntegerField(blank=True, null=True)
    publisher = models.CharField(max_length=160, blank=True)
    ebook_url = models.URLField(blank=True)
    ebook_provider_label = models.CharField(max_length=120, blank=True)
    pdf_url = models.URLField(blank=True)
    source_url = models.URLField(blank=True)
    digital_copy_format = models.CharField(max_length=40, blank=True, default="Web")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="created_books",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = BookQuerySet.as_manager()

    class Meta:
        ordering = ["title", "author"]
        indexes = [
            models.Index(fields=["title", "author"]),
            models.Index(fields=["genre", "category"]),
        ]

    def __str__(self):
        return f"{self.title} by {self.author}"

    def clean(self):
        if self.available_stock > self.total_stock:
            raise ValidationError("Available stock cannot exceed total stock.")

    def save(self, *args, **kwargs):
        if not self.category:
            self.category = self._derive_category()
        if self.available_stock > self.total_stock:
            self.available_stock = self.total_stock
        super().save(*args, **kwargs)

    def _derive_category(self):
        for char in self.title.upper():
            if char in string.ascii_uppercase:
                return char
        return "A"

    def get_absolute_url(self):
        return reverse("catalog:book_detail", kwargs={"pk": self.pk})

    @property
    def is_available(self):
        return self.available_stock > 0

    @property
    def status_label(self):
        if self.is_available:
            return f"{self.available_stock} available"
        return "Waitlist open"

    @property
    def cover_url(self):
        if self.cover_image:
            return self.cover_image.url
        return self.external_cover_url

    @property
    def average_rating_value(self):
        if hasattr(self, "avg_rating") and self.avg_rating is not None:
            return round(self.avg_rating, 1)
        average = self.reviews.filter(is_public=True).aggregate(avg=Avg("rating"))["avg"]
        return round(average, 1) if average else None

    def issue_copy(self):
        if not self.is_available:
            raise ValidationError("No available copies for this book.")
        self.available_stock -= 1
        self.save(update_fields=["available_stock", "updated_at"])

    def return_copy(self):
        if self.available_stock < self.total_stock:
            self.available_stock += 1
            self.save(update_fields=["available_stock", "updated_at"])

    @property
    def reservation_count(self):
        """Get the number of pending reservations for this book."""
        return self.reservations.filter(status="PENDING").count()

    def get_reservation_for_user(self, user):
        """Get the active reservation for a specific user."""
        return self.reservations.filter(user=user, status__in=["PENDING", "READY"]).first()

    def can_reserve(self, user):
        """Check if a user can reserve this book."""
        if self.is_available:
            return False
        if self.reservations.filter(user=user, status__in=["PENDING", "READY"]).exists():
            return False
        return True

    def create_reservation(self, user, notes=""):
        """Create a reservation for this book."""
        if not self.can_reserve(user):
            raise ValidationError("Cannot reserve this book.")
        return Reservation.objects.create(user=user, book=self, notes=notes)

    @classmethod
    def search(cls, query, filters=None):
        """Advanced search for books."""
        queryset = cls.objects.with_popularity()
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(author__icontains=query)
                | Q(isbn__icontains=query)
                | Q(description__icontains=query)
            )
        if filters:
            if filters.get("genre"):
                queryset = queryset.filter(genre=filters["genre"])
            if filters.get("category"):
                queryset = queryset.filter(category=filters["category"])
            if filters.get("available_only"):
                queryset = queryset.filter(available_stock__gt=0)
            if filters.get("year_from"):
                queryset = queryset.filter(publication_year__gte=filters["year_from"])
            if filters.get("year_to"):
                queryset = queryset.filter(publication_year__lte=filters["year_to"])
        return queryset

    def log_activity(self, user, activity_type, metadata=None):
        """Log an activity for this book."""
        return BookActivity.objects.create(
            user=user,
            book=self,
            activity_type=activity_type,
            metadata=metadata or {},
        )


class BookReview(models.Model):
    """Member-submitted rating and review for a catalog item."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="book_reviews",
    )
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=120)
    body = models.TextField()
    is_public = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "book"], name="unique_review_per_book_user"),
        ]

    def __str__(self):
        return f"{self.rating}/5 for {self.book.title} by {self.user}"

    @property
    def star_display(self):
        return "★" * self.rating + "☆" * (5 - self.rating)


class Reservation(models.Model):
    """A book reservation placed by a member when no copies are available."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        READY = "READY", "Ready for Pickup"
        FULFILLED = "FULFILLED", "Fulfilled"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reservations",
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="reservations",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    notes = models.TextField(blank=True)
    expires_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["book", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "book"],
                condition=Q(status__in=["PENDING", "READY"]),
                name="unique_active_reservation_per_user_book",
            ),
        ]

    def __str__(self):
        return f"Reservation for {self.book.title} by {self.user}"

    def save(self, *args, **kwargs):
        if not self.pk and self.status == self.Status.PENDING:
            # Set expiry to 7 days from creation
            from datetime import timedelta

            self.expires_at = timezone.now() + timedelta(days=7)
        super().save(*args, **kwargs)

    @property
    def position_in_queue(self):
        """Get the position of this reservation in the book's queue."""
        return (
            Reservation.objects.filter(
                book=self.book,
                status=self.Status.PENDING,
                created_at__lt=self.created_at,
            ).count()
            + 1
        )

    def cancel(self):
        """Cancel this reservation."""
        if self.status in [self.Status.PENDING, self.Status.READY]:
            self.status = self.Status.CANCELLED
            self.save(update_fields=["status", "updated_at"])
            return True
        return False

    def mark_ready(self):
        """Mark reservation as ready for pickup."""
        if self.status == self.Status.PENDING:
            from datetime import timedelta

            self.status = self.Status.READY
            self.expires_at = timezone.now() + timedelta(days=3)  # 3 days to pick up
            self.save(update_fields=["status", "expires_at", "updated_at"])
            return True
        return False

    def fulfill(self):
        """Mark reservation as fulfilled."""
        if self.status == self.Status.READY:
            self.status = self.Status.FULFILLED
            self.save(update_fields=["status", "updated_at"])
            return True
        return False


class BookCollection(models.Model):
    """A curated collection of books (e.g., Staff Picks, Summer Reading)."""

    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    books = models.ManyToManyField(Book, related_name="collections")
    is_featured = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="collections",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:collection_detail", kwargs={"slug": self.slug})


class Author(models.Model):
    """Author information for better cataloging."""

    name = models.CharField(max_length=255, unique=True)
    bio = models.TextField(blank=True)
    birth_year = models.PositiveIntegerField(blank=True, null=True)
    death_year = models.PositiveIntegerField(blank=True, null=True)
    website = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def book_count(self):
        return self.books.count()


class BookActivity(models.Model):
    """Track book-related activities for analytics."""

    class ActivityType(models.TextChoices):
        VIEW = "VIEW", "View"
        BORROW = "BORROW", "Borrow"
        RETURN = "RETURN", "Return"
        REVIEW = "REVIEW", "Review"
        RESERVE = "RESERVE", "Reserve"
        WISHLIST = "WISHLIST", "Wishlist"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="book_activities",
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="activities",
    )
    activity_type = models.CharField(max_length=20, choices=ActivityType.choices)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["book", "activity_type"]),
            models.Index(fields=["user", "activity_type"]),
        ]

    def __str__(self):
        return f"{self.activity_type} on {self.book.title} by {self.user}"


class Wishlist(models.Model):
    """User's personal reading wishlist."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wishlist_items",
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="wishlist_entries",
    )
    priority = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="1-5 priority level",
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-priority", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "book"],
                name="unique_wishlist_item",
            ),
        ]

    def __str__(self):
        return f"{self.book.title} in {self.user}'s wishlist"


class ReadingGoal(models.Model):
    """Track user reading goals."""

    class Period(models.TextChoices):
        YEARLY = "YEARLY", "Yearly"
        MONTHLY = "MONTHLY", "Monthly"
        WEEKLY = "WEEKLY", "Weekly"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reading_goals",
    )
    period = models.CharField(max_length=20, choices=Period.choices, default=Period.YEARLY)
    target_books = models.PositiveIntegerField(default=12)
    year = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "period", "year"],
                name="unique_reading_goal_per_period",
            ),
        ]

    def __str__(self):
        return f"{self.user}'s {self.year} goal: {self.target_books} books"

    @property
    def progress(self):
        """Calculate progress towards the goal."""
        from circulation.models import BorrowRecord
        completed = BorrowRecord.objects.filter(
            user=self.user,
            status=BorrowRecord.Status.RETURNED,
            return_date__year=self.year,
        ).count()
        return {
            "completed": completed,
            "target": self.target_books,
            "percentage": min(100, round((completed / self.target_books) * 100)) if self.target_books > 0 else 0,
        }


class BookNote(models.Model):
    """Personal notes for a book (private to user)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="book_notes",
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="notes",
    )
    content = models.TextField()
    page_number = models.PositiveIntegerField(blank=True, null=True, help_text="Page reference (optional)")
    chapter = models.CharField(max_length=100, blank=True, help_text="Chapter reference (optional)")
    is_private = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "book"]),
        ]

    def __str__(self):
        return f"Note by {self.user} on {self.book.title}"


class CurrentlyReading(models.Model):
    """Track books a user is currently reading."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="currently_reading",
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="active_readers",
    )
    start_date = models.DateField(auto_now_add=True)
    current_page = models.PositiveIntegerField(default=0)
    total_pages = models.PositiveIntegerField(blank=True, null=True)
    notes = models.TextField(blank=True)
    is_public = models.BooleanField(default=False, help_text="Show on profile")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "book"],
                name="unique_currently_reading",
            ),
        ]

    def __str__(self):
        return f"{self.user} reading {self.book.title}"

    @property
    def progress_percentage(self):
        """Calculate reading progress percentage."""
        if self.total_pages and self.total_pages > 0:
            return min(100, round((self.current_page / self.total_pages) * 100))
        return 0


class BookRecommendation(models.Model):
    """Book recommendations (algorithm or staff generated)."""

    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="recommendations_for",
    )
    recommended_book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="recommended_by",
    )
    reason = models.CharField(max_length=255, blank=True)
    score = models.FloatField(default=0.0, help_text="Recommendation relevance score")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-score"]
        constraints = [
            models.UniqueConstraint(
                fields=["book", "recommended_book"],
                name="unique_recommendation_pair",
            ),
        ]

    def __str__(self):
        return f"{self.recommended_book.title} recommended for readers of {self.book.title}"


class BookClub(models.Model):
    """A reading group/club for discussing books."""

    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField()
    cover_image = models.ImageField(upload_to="club_covers/", blank=True, null=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_clubs",
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="BookClubMembership",
        related_name="book_clubs",
    )
    current_book = models.ForeignKey(
        Book,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="active_in_clubs",
    )
    is_public = models.BooleanField(default=True)
    max_members = models.PositiveIntegerField(default=50)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:book_club_detail", kwargs={"slug": self.slug})

    @property
    def member_count(self):
        return self.members.count()

    def is_member(self, user):
        return self.members.filter(pk=user.pk).exists()

    def can_join(self, user):
        if self.is_member(user):
            return False
        return self.members.count() < self.max_members


class BookClubMembership(models.Model):
    """Membership in a book club."""

    class Role(models.TextChoices):
        OWNER = "OWNER", "Owner"
        MODERATOR = "MODERATOR", "Moderator"
        MEMBER = "MEMBER", "Member"

    club = models.ForeignKey(BookClub, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="club_memberships")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["club", "user"], name="unique_club_membership"),
        ]

    def __str__(self):
        return f"{self.user} in {self.club.name}"


class BookClubDiscussion(models.Model):
    """A discussion thread in a book club."""

    club = models.ForeignKey(BookClub, on_delete=models.CASCADE, related_name="discussions")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="club_discussions", null=True, blank=True)
    title = models.CharField(max_length=200)
    content = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="club_discussions")
    is_pinned = models.BooleanField(default=False)
    is_locked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_pinned", "-created_at"]

    def __str__(self):
        return f"{self.title} in {self.club.name}"


class BookClubReply(models.Model):
    """A reply to a discussion thread."""

    discussion = models.ForeignKey(BookClubDiscussion, on_delete=models.CASCADE, related_name="replies")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="club_replies")
    content = models.TextField()
    parent_reply = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="children")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name_plural = "Book club replies"

    def __str__(self):
        return f"Reply by {self.author} in {self.discussion.title}"


class Bookmark(models.Model):
    """A bookmark to save reading position in a book."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookmarks")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="bookmarks")
    page_number = models.PositiveIntegerField()
    chapter = models.CharField(max_length=100, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "book"], name="unique_bookmark_per_book"),
        ]

    def __str__(self):
        return f"Bookmark by {self.user} in {self.book.title} at page {self.page_number}"


class UserFollow(models.Model):
    """Follow relationship between users."""

    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="following",
    )
    following = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="followers",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["follower", "following"], name="unique_follow"),
        ]

    def __str__(self):
        return f"{self.follower} follows {self.following}"

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.follower == self.following:
            raise ValidationError("Users cannot follow themselves.")


class ReadingSession(models.Model):
    """Track reading sessions with time spent."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reading_sessions")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="reading_sessions")
    start_time = models.DateTimeField()
    end_time = models.DateTimeField(null=True, blank=True)
    pages_read = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_time"]

    def __str__(self):
        return f"{self.user} reading {self.book.title}"

    @property
    def duration_minutes(self):
        if self.end_time:
            delta = self.end_time - self.start_time
            return int(delta.total_seconds() / 60)
        return None

    def end_session(self, pages_read=0, notes=""):
        self.end_time = timezone.now()
        self.pages_read = pages_read
        self.notes = notes
        self.save()


class BookComment(models.Model):
    """Public comments on books."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="book_comments")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="replies")
    content = models.TextField()
    is_edited = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment by {self.user} on {self.book.title}"


class ReadingChallenge(models.Model):
    """Community reading challenges."""

    title = models.CharField(max_length=200)
    description = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="created_challenges")
    start_date = models.DateField()
    end_date = models.DateField()
    target_books = models.PositiveIntegerField(default=10)
    badge_image = models.ImageField(upload_to="challenge_badges/", blank=True, null=True)
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="ChallengeParticipant",
        related_name="reading_challenges",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return self.title

    @property
    def days_remaining(self):
        from datetime import date
        delta = self.end_date - date.today()
        return max(0, delta.days)


class ChallengeParticipant(models.Model):
    """Participation in a reading challenge."""

    challenge = models.ForeignKey(ReadingChallenge, on_delete=models.CASCADE, related_name="challenge_participants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="challenge_participations")
    books_read = models.PositiveIntegerField(default=0)
    completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["challenge", "user"], name="unique_challenge_participation"),
        ]

    def __str__(self):
        return f"{self.user} in {self.challenge.title}"

    def update_progress(self):
        if self.books_read >= self.challenge.target_books and not self.completed:
            self.completed = True
            self.completed_at = timezone.now()


class ReadingStreak(models.Model):
    """Track user reading streaks for gamification."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reading_streak",
    )
    current_streak = models.PositiveIntegerField(default=0)
    longest_streak = models.PositiveIntegerField(default=0)
    last_activity_date = models.DateField(null=True, blank=True)
    total_days_read = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-current_streak"]

    def __str__(self):
        return f"{self.user}'s reading streak: {self.current_streak} days"

    def update_streak(self, activity_date=None):
        """Update streak based on new activity."""
        from datetime import date, timedelta

        if activity_date is None:
            activity_date = date.today()

        if self.last_activity_date == activity_date:
            # Already logged for today
            return False

        if self.last_activity_date == activity_date - timedelta(days=1):
            # Consecutive day
            self.current_streak += 1
        elif self.last_activity_date and self.last_activity_date < activity_date - timedelta(days=1):
            # Streak broken
            self.current_streak = 1
        else:
            # First activity
            self.current_streak = 1

        self.last_activity_date = activity_date
        self.total_days_read += 1

        if self.current_streak > self.longest_streak:
            self.longest_streak = self.current_streak

        self.save()
        return True

    @property
    def streak_status(self):
        """Get streak status for display."""
        if self.current_streak >= 30:
            return "legendary"
        elif self.current_streak >= 14:
            return "amazing"
        elif self.current_streak >= 7:
            return "great"
        elif self.current_streak >= 3:
            return "good"
        return "starting"


class Achievement(models.Model):
    """Achievement/Badge definitions."""

    class Category(models.TextChoices):
        READING = "READING", "Reading"
        SOCIAL = "SOCIAL", "Social"
        EXPLORATION = "EXPLORATION", "Exploration"
        MILESTONE = "MILESTONE", "Milestone"
        SPECIAL = "SPECIAL", "Special"

    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField()
    icon = models.CharField(max_length=50, default="🏆", help_text="Emoji icon for the achievement")
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.READING)
    points = models.PositiveIntegerField(default=10)
    requirement_type = models.CharField(max_length=50, help_text="Type of requirement (books_read, days_streak, etc.)")
    requirement_value = models.PositiveIntegerField(help_text="Value needed to earn")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "requirement_value"]

    def __str__(self):
        return self.name


class UserAchievement(models.Model):
    """Achievement earned by a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="achievements",
    )
    achievement = models.ForeignKey(
        Achievement,
        on_delete=models.CASCADE,
        related_name="earned_by",
    )
    earned_at = models.DateTimeField(auto_now_add=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-earned_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "achievement"], name="unique_user_achievement"),
        ]

    def __str__(self):
        return f"{self.user} earned {self.achievement.name}"


class BookTag(models.Model):
    """User-created tags for books."""

    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(unique=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_tags",
    )
    usage_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-usage_count", "name"]

    def __str__(self):
        return self.name


class BookTagging(models.Model):
    """Association between books and tags."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="taggings")
    tag = models.ForeignKey(BookTag, on_delete=models.CASCADE, related_name="taggings")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="book_taggings",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["book", "tag", "user"], name="unique_book_tag_user"),
        ]

    def __str__(self):
        return f"{self.book.title} tagged as {self.tag.name}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Update usage count
        self.tag.usage_count = self.tag.taggings.count()
        self.tag.save(update_fields=["usage_count"])


class BookLike(models.Model):
    """Like/favorite for a book."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="book_likes",
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="likes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "book"], name="unique_book_like"),
        ]

    def __str__(self):
        return f"{self.user} likes {self.book.title}"


class ReadingReminder(models.Model):
    """Reading reminders for users."""

    class Frequency(models.TextChoices):
        DAILY = "DAILY", "Daily"
        WEEKLY = "WEEKLY", "Weekly"
        CUSTOM = "CUSTOM", "Custom"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reading_reminders",
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="reminders",
        null=True,
        blank=True,
    )
    frequency = models.CharField(max_length=20, choices=Frequency.choices, default=Frequency.DAILY)
    reminder_time = models.TimeField()
    days_of_week = models.CharField(max_length=20, blank=True, help_text="Comma-separated: 0-6 (Sun-Sat)")
    message = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    last_sent = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["reminder_time"]

    def __str__(self):
        return f"Reminder for {self.user} at {self.reminder_time}"



class BookSeries(models.Model):
    """A book series (e.g., Harry Potter, Lord of the Rings)."""

    name = models.CharField(max_length=200, unique=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    author = models.CharField(max_length=255, blank=True)
    total_books = models.PositiveIntegerField(default=0, help_text="Total books in the series")
    is_completed = models.BooleanField(default=False, help_text="Is the series complete?")
    cover_image = models.ImageField(upload_to="series_covers/", blank=True, null=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_series",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Book series"

    def __str__(self):
        return self.name

    @property
    def books_in_series(self):
        return self.series_books.count()



    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("catalog:series_detail", kwargs={"slug": self.slug})

class BookSeriesEntry(models.Model):
    """A book's position in a series."""

    series = models.ForeignKey(BookSeries, on_delete=models.CASCADE, related_name="series_books")
    book = models.OneToOneField(Book, on_delete=models.CASCADE, related_name="series_entry")
    position = models.PositiveIntegerField(help_text="Book number in the series")
    is_main_entry = models.BooleanField(default=True, help_text="Main storyline vs. spinoff/novella")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["series", "position"], name="unique_series_position"),
            models.UniqueConstraint(fields=["series", "book"], name="unique_series_book"),
        ]

    def __str__(self):
        return f"{self.book.title} (Book {self.position}) in {self.series.name}"


class BookQuote(models.Model):
    """Memorable quotes from books."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="quotes")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="book_quotes",
    )
    quote_text = models.TextField()
    page_number = models.PositiveIntegerField(blank=True, null=True)
    chapter = models.CharField(max_length=100, blank=True)
    context = models.TextField(blank=True, help_text="Context or notes about the quote")
    is_favorite = models.BooleanField(default=False)
    is_public = models.BooleanField(default=True)
    likes_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f'"{self.quote_text[:50]}..." from {self.book.title}'


class QuoteLike(models.Model):
    """Like for a book quote."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quote_likes")
    quote = models.ForeignKey(BookQuote, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "quote"], name="unique_quote_like"),
        ]

    def __str__(self):
        return f"{self.user} liked quote from {self.quote.book.title}"


class ReadingList(models.Model):
    """Custom reading lists created by users."""

    class Visibility(models.TextChoices):
        PRIVATE = "PRIVATE", "Private"
        PUBLIC = "PUBLIC", "Public"
        SHARED = "SHARED", "Shared Link"

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reading_lists",
    )
    books = models.ManyToManyField(Book, through="ReadingListEntry", related_name="in_reading_lists")
    visibility = models.CharField(max_length=20, choices=Visibility.choices, default=Visibility.PRIVATE)
    cover_image = models.ImageField(upload_to="list_covers/", blank=True, null=True)
    is_featured = models.BooleanField(default=False)
    followers_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} by {self.user}"

    @property
    def book_count(self):
        return self.books.count()


class ReadingListEntry(models.Model):
    """A book's entry in a reading list."""

    reading_list = models.ForeignKey(ReadingList, on_delete=models.CASCADE, related_name="entries")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="list_entries")
    position = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["reading_list", "book"], name="unique_list_book"),
        ]

    def __str__(self):
        return f"{self.book.title} in {self.reading_list.name}"


class ReadingListFollow(models.Model):
    """Follow a reading list."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="followed_lists")
    reading_list = models.ForeignKey(ReadingList, on_delete=models.CASCADE, related_name="followers")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "reading_list"], name="unique_list_follow"),
        ]

    def __str__(self):
        return f"{self.user} follows {self.reading_list.name}"


class BookAward(models.Model):
    """Book awards and prizes (e.g., Pulitzer, Booker, Nobel)."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    country = models.CharField(max_length=50, blank=True)
    website = models.URLField(blank=True)
    prestige_level = models.PositiveSmallIntegerField(
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="1-5 prestige level (5 being highest)"
    )
    icon = models.CharField(max_length=50, blank=True, default="🏆")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-prestige_level", "name"]

    def __str__(self):
        return self.name


class BookAwardEntry(models.Model):
    """A book's award entry (winner, nominee, shortlist)."""

    class Status(models.TextChoices):
        WINNER = "WINNER", "Winner"
        RUNNER_UP = "RUNNER_UP", "Runner-up"
        SHORTLIST = "SHORTLIST", "Shortlist"
        NOMINEE = "NOMINEE", "Nominee"
        LONGLIST = "LONGLIST", "Longlist"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="award_entries")
    award = models.ForeignKey(BookAward, on_delete=models.CASCADE, related_name="entries")
    year = models.PositiveIntegerField()
    category = models.CharField(max_length=100, blank=True, help_text="Award category if applicable")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOMINEE)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-year", "award__prestige_level"]
        constraints = [
            models.UniqueConstraint(fields=["book", "award", "year"], name="unique_award_entry")
        ]

    def __str__(self):
        return f"{self.book.title} - {self.award.name} {self.year} ({self.get_status_display()})"


class GenreRecommendation(models.Model):
    """Pre-defined genre-based book recommendations."""

    source_genre = models.CharField(max_length=40)
    recommended_genre = models.CharField(max_length=40)
    reason = models.CharField(max_length=255, blank=True)
    similarity_score = models.FloatField(default=0.5, help_text="0-1 similarity score")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-similarity_score"]
        constraints = [
            models.UniqueConstraint(fields=["source_genre", "recommended_genre"], name="unique_genre_rec")
        ]

    def __str__(self):
        return f"{self.source_genre} → {self.recommended_genre}"
