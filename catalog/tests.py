from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from catalog.models import Book, BookActivity, BookCollection, BookReview, Reservation


class BookModelTests(TestCase):
    """Tests for the Book model."""

    def test_category_is_derived_from_title(self):
        """Test that category is auto-derived from the first letter of the title."""
        book = Book.objects.create(
            title="  42 Stories",
            author="Reader",
            isbn="123",
            description="A test book.",
            genre=Book.Genre.FICTION,
        )
        self.assertEqual(book.category, "S")

    def test_is_available_property(self):
        """Test the is_available property."""
        book = Book.objects.create(
            title="Available Book",
            author="Author",
            isbn="AVAIL-1",
            description="Test",
            genre=Book.Genre.FICTION,
            total_stock=2,
            available_stock=1,
        )
        self.assertTrue(book.is_available)

        book.available_stock = 0
        book.save()
        self.assertFalse(book.is_available)

    def test_status_label(self):
        """Test the status_label property."""
        book = Book.objects.create(
            title="Status Book",
            author="Author",
            isbn="STATUS-1",
            description="Test",
            genre=Book.Genre.FICTION,
            total_stock=2,
            available_stock=2,
        )
        self.assertEqual(book.status_label, "2 available")

        book.available_stock = 0
        book.save()
        self.assertEqual(book.status_label, "Waitlist open")

    def test_issue_copy_reduces_available_stock(self):
        """Test that issuing a copy reduces available stock."""
        book = Book.objects.create(
            title="Issue Book",
            author="Author",
            isbn="ISSUE-1",
            description="Test",
            genre=Book.Genre.FICTION,
            total_stock=2,
            available_stock=2,
        )
        book.issue_copy()
        self.assertEqual(book.available_stock, 1)

    def test_issue_copy_raises_error_when_unavailable(self):
        """Test that issuing an unavailable book raises an error."""
        book = Book.objects.create(
            title="Unavailable Book",
            author="Author",
            isbn="UNAVAIL-1",
            description="Test",
            genre=Book.Genre.FICTION,
            total_stock=1,
            available_stock=0,
        )
        with self.assertRaises(ValidationError):
            book.issue_copy()

    def test_return_copy_increases_available_stock(self):
        """Test that returning a copy increases available stock."""
        book = Book.objects.create(
            title="Return Book",
            author="Author",
            isbn="RETURN-1",
            description="Test",
            genre=Book.Genre.FICTION,
            total_stock=2,
            available_stock=1,
        )
        book.return_copy()
        self.assertEqual(book.available_stock, 2)

    def test_available_stock_cannot_exceed_total_stock(self):
        """Test that available stock is capped at total stock."""
        book = Book.objects.create(
            title="Stock Book",
            author="Author",
            isbn="STOCK-1",
            description="Test",
            genre=Book.Genre.FICTION,
            total_stock=2,
            available_stock=5,  # Try to set higher
        )
        self.assertEqual(book.available_stock, 2)


class ReservationModelTests(TestCase):
    """Tests for the Reservation model."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="reserver", password="TestPass123!"
        )
        self.book = Book.objects.create(
            title="Reserved Book",
            author="Author",
            isbn="RES-1",
            description="Test",
            genre=Book.Genre.FICTION,
            total_stock=1,
            available_stock=0,
        )

    def test_create_reservation(self):
        """Test creating a reservation."""
        reservation = Reservation.objects.create(
            user=self.user,
            book=self.book,
        )
        self.assertEqual(reservation.status, Reservation.Status.PENDING)
        self.assertIsNotNone(reservation.expires_at)

    def test_position_in_queue(self):
        """Test the position in queue property."""
        user2 = get_user_model().objects.create_user(
            username="reserver2", password="TestPass123!"
        )
        user3 = get_user_model().objects.create_user(
            username="reserver3", password="TestPass123!"
        )

        res1 = Reservation.objects.create(user=self.user, book=self.book)
        res2 = Reservation.objects.create(user=user2, book=self.book)
        res3 = Reservation.objects.create(user=user3, book=self.book)

        self.assertEqual(res1.position_in_queue, 1)
        self.assertEqual(res2.position_in_queue, 2)
        self.assertEqual(res3.position_in_queue, 3)

    def test_cancel_reservation(self):
        """Test cancelling a reservation."""
        reservation = Reservation.objects.create(user=self.user, book=self.book)
        self.assertTrue(reservation.cancel())
        self.assertEqual(reservation.status, Reservation.Status.CANCELLED)

    def test_mark_ready(self):
        """Test marking a reservation as ready for pickup."""
        reservation = Reservation.objects.create(user=self.user, book=self.book)
        self.assertTrue(reservation.mark_ready())
        self.assertEqual(reservation.status, Reservation.Status.READY)


class BookReviewModelTests(TestCase):
    """Tests for the BookReview model."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="reviewer", password="TestPass123!"
        )
        self.book = Book.objects.create(
            title="Review Book",
            author="Author",
            isbn="REV-1",
            description="Test",
            genre=Book.Genre.FICTION,
        )

    def test_create_review(self):
        """Test creating a book review."""
        review = BookReview.objects.create(
            user=self.user,
            book=self.book,
            rating=4,
            title="Good read",
            body="I enjoyed this book.",
        )
        self.assertEqual(review.rating, 4)
        self.assertTrue(review.is_public)

    def test_star_display(self):
        """Test the star display property."""
        review = BookReview.objects.create(
            user=self.user,
            book=self.book,
            rating=3,
            title="Average",
            body="It was okay.",
        )
        self.assertEqual(review.star_display, "★★★☆☆")

    def test_unique_review_per_user_per_book(self):
        """Test that a user can only have one review per book."""
        BookReview.objects.create(
            user=self.user,
            book=self.book,
            rating=4,
            title="First review",
            body="First",
        )
        with self.assertRaises(Exception):  # IntegrityError
            BookReview.objects.create(
                user=self.user,
                book=self.book,
                rating=5,
                title="Second review",
                body="Second",
            )


class BookListViewTests(TestCase):
    """Tests for the book list view."""

    def setUp(self):
        self.book1 = Book.objects.create(
            title="Alpha Book",
            author="Author A",
            isbn="ALPHA-1",
            description="First book",
            genre=Book.Genre.FICTION,
            total_stock=1,
            available_stock=1,
        )
        self.book2 = Book.objects.create(
            title="Beta Book",
            author="Author B",
            isbn="BETA-1",
            description="Second book",
            genre=Book.Genre.SCIENCE,
            total_stock=1,
            available_stock=0,
        )

    def test_book_list_loads(self):
        """Test that the book list page loads successfully."""
        response = self.client.get(reverse("catalog:book_list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/book_list.html")

    def test_search_by_title(self):
        """Test searching books by title."""
        response = self.client.get(reverse("catalog:book_list"), {"q": "Alpha"})
        self.assertContains(response, "Alpha Book")
        self.assertNotContains(response, "Beta Book")

    def test_filter_by_genre(self):
        """Test filtering books by genre."""
        response = self.client.get(
            reverse("catalog:book_list"), {"genre": Book.Genre.SCIENCE}
        )
        self.assertContains(response, "Beta Book")
        self.assertNotContains(response, "Alpha Book")

    def test_filter_by_availability(self):
        """Test filtering by availability."""
        response = self.client.get(
            reverse("catalog:book_list"), {"availability": "available"}
        )
        self.assertContains(response, "Alpha Book")
        self.assertNotContains(response, "Beta Book")


class BookDetailViewTests(TestCase):
    """Tests for the book detail view."""

    def setUp(self):
        self.book = Book.objects.create(
            title="Detail Book",
            author="Author",
            isbn="DETAIL-1",
            description="A detailed description of this book.",
            genre=Book.Genre.FICTION,
            total_stock=2,
            available_stock=1,
        )
        self.user = get_user_model().objects.create_user(
            username="member", password="TestPass123!"
        )

    def test_book_detail_loads(self):
        """Test that the book detail page loads successfully."""
        response = self.client.get(
            reverse("catalog:book_detail", args=[self.book.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Detail Book")
        self.assertContains(response, "A detailed description")

    def test_book_detail_shows_recommendations(self):
        """Test that recommendations are shown on book detail."""
        similar_book = Book.objects.create(
            title="Similar Book",
            author="Another Author",
            isbn="SIMILAR-1",
            description="Similar genre",
            genre=Book.Genre.FICTION,
        )
        response = self.client.get(
            reverse("catalog:book_detail", args=[self.book.pk])
        )
        self.assertContains(response, "Similar Book")


class BookApiTests(TestCase):
    """Tests for the book API endpoints."""

    def setUp(self):
        self.book = Book.objects.create(
            title="API Book",
            author="API Author",
            isbn="API-1",
            description="API test book",
            genre=Book.Genre.TECHNOLOGY,
        )

    def test_api_book_list(self):
        """Test the book list API endpoint."""
        response = self.client.get(reverse("catalog:api_book_list"))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("results", data)
        self.assertEqual(len(data["results"]), 1)

    def test_api_book_detail(self):
        """Test the book detail API endpoint."""
        response = self.client.get(
            reverse("catalog:api_book_detail", args=[self.book.pk])
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["title"], "API Book")
        self.assertEqual(data["author"], "API Author")

    def test_api_book_search(self):
        """Test the book search API endpoint."""
        response = self.client.get(
            reverse("catalog:api_book_search"), {"q": "API"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("results", data)


class ReservationViewTests(TestCase):
    """Tests for the reservation views."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="reserver", password="TestPass123!"
        )
        self.book = Book.objects.create(
            title="Reservation Book",
            author="Author",
            isbn="RESVIEW-1",
            description="Test",
            genre=Book.Genre.FICTION,
            total_stock=1,
            available_stock=0,
        )

    def test_create_reservation_requires_login(self):
        """Test that creating a reservation requires login."""
        response = self.client.post(
            reverse("catalog:book_reserve", args=[self.book.pk])
        )
        self.assertNotEqual(response.status_code, 200)

    def test_authenticated_user_can_reserve(self):
        """Test that authenticated users can reserve books."""
        self.client.login(username="reserver", password="TestPass123!")
        response = self.client.post(
            reverse("catalog:book_reserve", args=[self.book.pk])
        )
        self.assertRedirects(response, self.book.get_absolute_url())
        self.assertEqual(Reservation.objects.count(), 1)

    def test_user_reservations_list(self):
        """Test the user reservations list view."""
        Reservation.objects.create(user=self.user, book=self.book)
        self.client.login(username="reserver", password="TestPass123!")
        response = self.client.get(reverse("catalog:reservations"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reservation Book")

    def test_cancel_reservation(self):
        """Test cancelling a reservation."""
        reservation = Reservation.objects.create(user=self.user, book=self.book)
        self.client.login(username="reserver", password="TestPass123!")
        response = self.client.post(
            reverse("catalog:reservation_cancel", args=[reservation.pk])
        )
        self.assertRedirects(response, reverse("catalog:reservations"))
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.CANCELLED)


class BookCollectionTests(TestCase):
    """Tests for the BookCollection model."""

    def setUp(self):
        self.book1 = Book.objects.create(
            title="Collection Book 1",
            author="Author",
            isbn="COLL-1",
            description="Test",
            genre=Book.Genre.FICTION,
        )
        self.book2 = Book.objects.create(
            title="Collection Book 2",
            author="Author",
            isbn="COLL-2",
            description="Test",
            genre=Book.Genre.SCIENCE,
        )

    def test_create_collection(self):
        """Test creating a book collection."""
        collection = BookCollection.objects.create(
            name="Staff Picks",
            slug="staff-picks",
            description="Our favorite books",
        )
        collection.books.add(self.book1, self.book2)
        self.assertEqual(collection.books.count(), 2)

    def test_collection_absolute_url(self):
        """Test the collection absolute URL."""
        collection = BookCollection.objects.create(
            name="Summer Reading",
            slug="summer-reading",
        )
        self.assertEqual(
            collection.get_absolute_url(),
            reverse("catalog:collection_detail", args=[collection.slug]),
        )


class BookActivityTests(TestCase):
    """Tests for the BookActivity model."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="activity_user", password="TestPass123!"
        )
        self.book = Book.objects.create(
            title="Activity Book",
            author="Author",
            isbn="ACT-1",
            description="Test",
            genre=Book.Genre.FICTION,
        )

    def test_log_book_view(self):
        """Test logging a book view activity."""
        activity = BookActivity.objects.create(
            user=self.user,
            book=self.book,
            activity_type=BookActivity.ActivityType.VIEW,
        )
        self.assertEqual(activity.activity_type, BookActivity.ActivityType.VIEW)

    def test_activity_str(self):
        """Test the string representation of an activity."""
        activity = BookActivity.objects.create(
            user=self.user,
            book=self.book,
            activity_type=BookActivity.ActivityType.BORROW,
        )
        self.assertIn("BORROW", str(activity))
        self.assertIn("Activity Book", str(activity))
