import csv
import json
from urllib.parse import quote_plus

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from accounts.permissions import LibraryStaffRequiredMixin
from catalog.forms import BookForm, BookReviewForm, BookSearchForm, ReservationForm
from catalog.models import Book, BookActivity, BookCollection, BookReview, Reservation, Wishlist, ReadingGoal


class HomeView(TemplateView):
    template_name = "catalog/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        popular = Book.objects.with_popularity().order_by("-issue_count", "-created_at")
        context["featured_books"] = popular.filter(available_stock__gt=0)[:6]
        context["new_books"] = Book.objects.order_by("-created_at")[:6]
        context["genres"] = Book.objects.values("genre").annotate(total=Count("id")).order_by("genre")
        context["categories"] = (
            Book.objects.values("category").annotate(total=Count("id")).order_by("category")[:12]
        )
        # Get featured collections
        context["featured_collections"] = BookCollection.objects.filter(is_featured=True)[:3]
        # Get top rated books
        top_rated = (
            Book.objects.with_popularity()
            .annotate(avg_rating_calc=Avg("reviews__rating", filter=Q(reviews__is_public=True)))
            .filter(avg_rating_calc__isnull=False)
            .order_by("-avg_rating_calc")[:6]
        )
        context["top_rated"] = top_rated
        return context


class BookListView(ListView):
    model = Book
    template_name = "catalog/book_list.html"
    context_object_name = "books"
    paginate_by = 12

    def get_queryset(self):
        queryset = Book.objects.with_popularity()
        self.search_form = BookSearchForm(self.request.GET)
        if self.search_form.is_valid():
            data = self.search_form.cleaned_data
            query = data.get("q")
            if query:
                queryset = queryset.filter(
                    Q(title__icontains=query)
                    | Q(author__icontains=query)
                    | Q(genre__icontains=query)
                    | Q(isbn__icontains=query)
                    | Q(description__icontains=query)
                )
            if data.get("genre"):
                queryset = queryset.filter(genre=data["genre"])
            if data.get("category"):
                queryset = queryset.filter(category=data["category"])
            if data.get("availability") == "available":
                queryset = queryset.filter(available_stock__gt=0)
            if data.get("availability") == "waitlist":
                queryset = queryset.filter(available_stock=0)
            if data.get("year_from"):
                queryset = queryset.filter(publication_year__gte=data["year_from"])
            if data.get("year_to"):
                queryset = queryset.filter(publication_year__lte=data["year_to"])
            sort = data.get("sort") or "popular"
        else:
            sort = "popular"

        ordering = {
            "popular": ("-issue_count", "title"),
            "newest": ("-created_at", "title"),
            "title": ("title", "author"),
            "author": ("author", "title"),
            "rating": ("-avg_rating", "title"),
        }.get(sort, ("-issue_count", "title"))
        return queryset.order_by(*ordering)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query_params = self.request.GET.copy()
        query_params.pop("page", None)
        context["search_form"] = self.search_form
        context["querystring"] = query_params.urlencode()
        context["active_filters"] = {
            key: value
            for key, value in self.request.GET.items()
            if value and key in {"q", "genre", "category", "availability", "sort", "year_from", "year_to"}
        }
        context["genre_counts"] = Book.objects.values("genre").annotate(total=Count("id")).order_by("genre")
        context["total_results"] = context["page_obj"].paginator.count if context.get("page_obj") else 0
        return context


class BookDetailView(DetailView):
    model = Book
    template_name = "catalog/book_detail.html"
    context_object_name = "book"

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        # Log book view activity
        if request.user.is_authenticated:
            BookActivity.objects.create(
                user=request.user,
                book=self.object,
                activity_type=BookActivity.ActivityType.VIEW,
            )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["recommendations"] = (
            Book.objects.with_popularity()
            .filter(genre=self.object.genre)
            .exclude(pk=self.object.pk)
            .order_by("-issue_count", "title")[:4]
        )
        context["reviews"] = self.object.reviews.filter(is_public=True).select_related("user")[:8]
        context["review_form"] = BookReviewForm()
        context["user_review"] = None
        context["reservation_form"] = ReservationForm()
        context["in_wishlist"] = False
        context["wishlist_item_pk"] = None

        if self.request.user.is_authenticated:
            from circulation.forms import BorrowBookForm
            from circulation.models import BorrowRecord

            context["borrow_form"] = BorrowBookForm(user=self.request.user)
            context["review_form"] = BookReviewForm(
                instance=self.object.reviews.filter(user=self.request.user).first()
            )
            context["user_review"] = self.object.reviews.filter(user=self.request.user).first()
            context["active_borrow"] = BorrowRecord.objects.filter(
                book=self.object,
                user=self.request.user,
                status=BorrowRecord.Status.BORROWED,
                return_date__isnull=True,
            ).first()
            context["user_reservation"] = self.object.get_reservation_for_user(self.request.user)
            context["can_reserve"] = self.object.can_reserve(self.request.user)
            # Check if book is in user's wishlist
            wishlist_item = Wishlist.objects.filter(
                user=self.request.user, book=self.object
            ).first()
            if wishlist_item:
                context["in_wishlist"] = True
                context["wishlist_item_pk"] = wishlist_item.pk
        return context


class BookCreateView(LoginRequiredMixin, LibraryStaffRequiredMixin, CreateView):
    model = Book
    form_class = BookForm
    template_name = "catalog/book_form.html"

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        messages.success(self.request, "Book added to the catalog.")
        return super().form_valid(form)


class BookUpdateView(LoginRequiredMixin, LibraryStaffRequiredMixin, UpdateView):
    model = Book
    form_class = BookForm
    template_name = "catalog/book_form.html"

    def form_valid(self, form):
        messages.success(self.request, "Book updated.")
        return super().form_valid(form)


class BookDeleteView(LoginRequiredMixin, LibraryStaffRequiredMixin, DeleteView):
    model = Book
    template_name = "catalog/book_confirm_delete.html"
    success_url = reverse_lazy("catalog:book_list")

    def form_valid(self, form):
        messages.success(self.request, "Book removed from the catalog.")
        return super().form_valid(form)


class BookReviewCreateView(LoginRequiredMixin, View):
    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        instance = BookReview.objects.filter(book=book, user=request.user).first()
        form = BookReviewForm(request.POST, instance=instance)
        if form.is_valid():
            review = form.save(commit=False)
            review.book = book
            review.user = request.user
            review.is_public = True
            review.save()
            # Log activity
            BookActivity.objects.create(
                user=request.user,
                book=book,
                activity_type=BookActivity.ActivityType.REVIEW,
                metadata={"rating": review.rating},
            )
            messages.success(request, "Your review has been saved.")
        else:
            messages.error(request, "Please add a rating from 1 to 5 and a short review.")
        return redirect(book.get_absolute_url())


class ReservationCreateView(LoginRequiredMixin, View):
    """Create a reservation for a book."""

    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        form = ReservationForm(request.POST)

        if not book.can_reserve(request.user):
            messages.error(request, "You cannot reserve this book at this time.")
            return redirect(book.get_absolute_url())

        if form.is_valid():
            reservation = Reservation.objects.create(
                user=request.user,
                book=book,
                notes=form.cleaned_data.get("notes", ""),
            )
            BookActivity.objects.create(
                user=request.user,
                book=book,
                activity_type=BookActivity.ActivityType.RESERVE,
                metadata={"reservation_id": reservation.pk},
            )
            messages.success(
                request,
                f"Reservation created. You are #{reservation.position_in_queue} in the queue.",
            )
        return redirect(book.get_absolute_url())


class ReservationCancelView(LoginRequiredMixin, View):
    """Cancel a reservation."""

    def post(self, request, pk):
        reservation = get_object_or_404(Reservation, pk=pk, user=request.user)
        if reservation.cancel():
            messages.success(request, "Reservation cancelled.")
        else:
            messages.error(request, "Could not cancel this reservation.")
        return redirect("catalog:reservations")


class UserReservationsView(LoginRequiredMixin, ListView):
    """List all reservations for the current user."""

    model = Reservation
    template_name = "catalog/reservations.html"
    context_object_name = "reservations"
    paginate_by = 10

    def get_queryset(self):
        return Reservation.objects.filter(user=self.request.user).select_related("book")


class EbookSearchView(DetailView):
    model = Book
    template_name = "catalog/ebook_search.html"
    context_object_name = "book"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = quote_plus(f"{self.object.title} {self.object.author}")
        context["legal_sources"] = [
            ("Open Library", f"https://openlibrary.org/search?q={query}"),
            ("Project Gutenberg", f"https://www.gutenberg.org/ebooks/search/?query={query}"),
            ("Internet Archive", f"https://archive.org/search?query={query}"),
            ("WorldCat", f"https://search.worldcat.org/search?q={query}"),
        ]
        return context


class EbookRedirectView(DetailView):
    model = Book

    def get(self, request, *args, **kwargs):
        book = self.get_object()
        if book.ebook_url:
            return redirect(book.ebook_url)
        return redirect("catalog:ebook_search", pk=book.pk)


class CollectionDetailView(DetailView):
    """Display books in a collection."""

    model = BookCollection
    template_name = "catalog/collection_detail.html"
    context_object_name = "collection"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["books"] = self.object.books.with_popularity().all()
        return context


class BookExportView(LoginRequiredMixin, LibraryStaffRequiredMixin, View):
    """Export books to CSV or JSON."""

    def get(self, request):
        format_type = request.GET.get("format", "csv")
        genre = request.GET.get("genre")
        availability = request.GET.get("availability")

        queryset = Book.objects.with_popularity()
        if genre:
            queryset = queryset.filter(genre=genre)
        if availability == "available":
            queryset = queryset.filter(available_stock__gt=0)
        elif availability == "unavailable":
            queryset = queryset.filter(available_stock=0)

        if format_type == "json":
            data = [
                {
                    "id": book.pk,
                    "title": book.title,
                    "author": book.author,
                    "isbn": book.isbn,
                    "description": book.description,
                    "genre": book.genre,
                    "category": book.category,
                    "available_stock": book.available_stock,
                    "total_stock": book.total_stock,
                    "publication_year": book.publication_year,
                    "publisher": book.publisher,
                    "average_rating": book.average_rating_value,
                }
                for book in queryset
            ]
            response = JsonResponse({"books": data}, json_dumps_params={"indent": 2})
            response["Content-Disposition"] = 'attachment; filename="books_export.json"'
            return response

        # CSV export
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="books_export.csv"'
        writer = csv.writer(response)
        writer.writerow([
            "ID", "Title", "Author", "ISBN", "Genre", "Category",
            "Available", "Total", "Publisher", "Year", "Rating"
        ])
        for book in queryset:
            writer.writerow([
                book.pk,
                book.title,
                book.author,
                book.isbn,
                book.genre,
                book.category,
                book.available_stock,
                book.total_stock,
                book.publisher,
                book.publication_year,
                book.average_rating_value or "",
            ])
        return response


class BookBulkUploadView(LoginRequiredMixin, LibraryStaffRequiredMixin, TemplateView):
    """Bulk upload books from CSV."""

    template_name = "catalog/book_bulk_upload.html"

    def post(self, request):
        csv_file = request.FILES.get("csv_file")
        if not csv_file:
            messages.error(request, "Please select a CSV file.")
            return redirect(request.path)

        if not csv_file.name.endswith(".csv"):
            messages.error(request, "Please upload a CSV file.")
            return redirect(request.path)

        decoded_file = csv_file.read().decode("utf-8").splitlines()
        reader = csv.DictReader(decoded_file)

        created = 0
        updated = 0
        errors = []

        for row_num, row in enumerate(reader, start=2):
            try:
                with transaction.atomic():
                    isbn = row.get("isbn", "").strip()
                    book, was_created = Book.objects.update_or_create(
                        isbn=isbn,
                        defaults={
                            "title": row.get("title", "").strip(),
                            "author": row.get("author", "").strip(),
                            "description": row.get("description", "").strip(),
                            "genre": row.get("genre", "Other").strip(),
                            "total_stock": int(row.get("total_stock", 1)),
                            "available_stock": int(row.get("available_stock", row.get("total_stock", 1))),
                            "publication_year": int(row.get("publication_year")) if row.get("publication_year") else None,
                            "publisher": row.get("publisher", "").strip(),
                            "created_by": request.user,
                        },
                    )
                    if was_created:
                        created += 1
                    else:
                        updated += 1
            except Exception as e:
                errors.append(f"Row {row_num}: {str(e)}")

        if created:
            messages.success(request, f"{created} books created.")
        if updated:
            messages.success(request, f"{updated} books updated.")
        if errors:
            for error in errors[:5]:  # Show first 5 errors
                messages.warning(request, error)

        return redirect("catalog:book_list")


# API Views
class BookApiListView(View):
    def get(self, request):
        queryset = Book.objects.with_popularity()

        # Apply filters
        query = request.GET.get("q")
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(author__icontains=query)
                | Q(isbn__icontains=query)
            )

        genre = request.GET.get("genre")
        if genre:
            queryset = queryset.filter(genre=genre)

        available = request.GET.get("available")
        if available == "true":
            queryset = queryset.filter(available_stock__gt=0)

        limit = min(int(request.GET.get("limit", 50)), 100)
        queryset = queryset[:limit]

        return JsonResponse(
            {
                "count": queryset.count(),
                "results": [
                    {
                        "id": book.pk,
                        "title": book.title,
                        "author": book.author,
                        "isbn": book.isbn,
                        "genre": book.genre,
                        "category": book.category,
                        "available_stock": book.available_stock,
                        "total_stock": book.total_stock,
                        "average_rating": book.average_rating_value,
                        "pdf_url": book.pdf_url,
                        "source_url": book.source_url,
                        "cover_url": book.cover_url,
                        "detail_url": request.build_absolute_uri(book.get_absolute_url()),
                    }
                    for book in queryset
                ]
            }
        )


class BookApiDetailView(View):
    def get(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        reviews = book.reviews.filter(is_public=True).select_related("user")[:10]

        return JsonResponse(
            {
                "id": book.pk,
                "title": book.title,
                "author": book.author,
                "isbn": book.isbn,
                "description": book.description,
                "genre": book.genre,
                "category": book.category,
                "available_stock": book.available_stock,
                "total_stock": book.total_stock,
                "publication_year": book.publication_year,
                "publisher": book.publisher,
                "average_rating": book.average_rating_value,
                "pdf_url": book.pdf_url,
                "source_url": book.source_url,
                "cover_url": book.cover_url,
                "reviews": [
                    {
                        "user": review.user.username,
                        "rating": review.rating,
                        "title": review.title,
                        "body": review.body,
                        "created_at": review.created_at.isoformat(),
                    }
                    for review in reviews
                ],
            }
        )


class BookSearchApiView(View):
    """API endpoint for autocomplete search."""

    def get(self, request):
        query = request.GET.get("q", "")
        if len(query) < 2:
            return JsonResponse({"results": []})

        books = Book.objects.filter(
            Q(title__icontains=query) | Q(author__icontains=query)
        ).values("id", "title", "author", "genre")[:10]

        return JsonResponse({
            "results": list(books)
        })


class WishlistView(LoginRequiredMixin, ListView):
    """Display user's wishlist."""

    model = Wishlist
    template_name = "catalog/wishlist.html"
    context_object_name = "wishlist_items"
    paginate_by = 12

    def get_queryset(self):
        return Wishlist.objects.filter(user=self.request.user).select_related("book")


class WishlistAddView(LoginRequiredMixin, View):
    """Add a book to user's wishlist."""

    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        _, created = Wishlist.objects.get_or_create(
            user=request.user,
            book=book,
            defaults={"priority": 3},
        )
        if created:
            messages.success(request, f"{book.title} added to your wishlist.")
        else:
            messages.info(request, f"{book.title} is already in your wishlist.")
        return redirect(book.get_absolute_url())


class WishlistRemoveView(LoginRequiredMixin, View):
    """Remove a book from user's wishlist."""

    def post(self, request, pk):
        wishlist_item = get_object_or_404(Wishlist, pk=pk, user=request.user)
        book_title = wishlist_item.book.title
        wishlist_item.delete()
        messages.success(request, f"{book_title} removed from your wishlist.")
        return redirect("catalog:wishlist")


class WishlistToggleView(LoginRequiredMixin, View):
    """Toggle a book in user's wishlist (API endpoint)."""

    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        item, created = Wishlist.objects.get_or_create(
            user=request.user,
            book=book,
            defaults={"priority": 3},
        )
        if not created:
            item.delete()
            return JsonResponse({"status": "removed", "message": "Removed from wishlist"})
        return JsonResponse({"status": "added", "message": "Added to wishlist"})


class ReadingGoalView(LoginRequiredMixin, TemplateView):
    """Display and manage reading goals."""

    template_name = "catalog/reading_goal.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from datetime import datetime
        current_year = datetime.now().year

        goal, _ = ReadingGoal.objects.get_or_create(
            user=self.request.user,
            period=ReadingGoal.Period.YEARLY,
            year=current_year,
            defaults={"target_books": 12},
        )
        context["goal"] = goal
        context["progress"] = goal.progress
        return context

    def post(self, request):
        from datetime import datetime
        current_year = datetime.now().year
        target = int(request.POST.get("target_books", 12))

        goal, _ = ReadingGoal.objects.update_or_create(
            user=request.user,
            period=ReadingGoal.Period.YEARLY,
            year=current_year,
            defaults={"target_books": target},
        )
        messages.success(request, f"Reading goal updated to {target} books.")
        return redirect("catalog:reading_goal")


class OpenLibrarySearchView(LoginRequiredMixin, LibraryStaffRequiredMixin, TemplateView):
    """Search Open Library for books to import."""

    template_name = "catalog/openlibrary_search.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "")
        if query:
            from catalog.utils import search_open_library
            context["results"] = search_open_library(query, limit=20)
            context["query"] = query
        return context


class OpenLibraryImportView(LoginRequiredMixin, LibraryStaffRequiredMixin, View):
    """Import a book from Open Library search results."""

    def post(self, request):
        title = request.POST.get("title")
        author = request.POST.get("author", "")
        isbn = request.POST.get("isbn", "")
        publisher = request.POST.get("publisher", "")
        year = request.POST.get("publication_year")
        cover_url = request.POST.get("cover_url", "")
        description = request.POST.get("description", f"Imported from Open Library: {title}")
        genre = request.POST.get("genre", Book.Genre.OTHER)

        if not title or not isbn:
            messages.error(request, "Title and ISBN are required.")
            return redirect("catalog:openlibrary_search")

        # Check if book already exists
        if Book.objects.filter(isbn=isbn).exists():
            messages.warning(request, f"Book with ISBN {isbn} already exists in the catalog.")
            return redirect("catalog:openlibrary_search")

        # Create the book
        book = Book.objects.create(
            title=title,
            author=author,
            isbn=isbn,
            description=description,
            genre=genre,
            publisher=publisher,
            publication_year=int(year) if year else None,
            external_cover_url=cover_url,
            total_stock=1,
            available_stock=1,
            created_by=request.user,
        )

        # Try to fetch the cover
        from catalog.utils import fetch_cover_from_open_library
        fetch_cover_from_open_library(book)

        messages.success(request, f"'{title}' has been added to the catalog.")
        return redirect(book.get_absolute_url())


class OpenLibrarySearchApiView(View):
    """API endpoint for searching Open Library."""

    def get(self, request):
        query = request.GET.get("q", "")
        if len(query) < 2:
            return JsonResponse({"results": []})

        from catalog.utils import search_open_library
        results = search_open_library(query, limit=10)
        return JsonResponse({"results": results})


# Book Notes Views
class BookNoteCreateView(LoginRequiredMixin, View):
    """Add a personal note to a book."""

    def post(self, request, pk):
        from catalog.models import BookNote
        book = get_object_or_404(Book, pk=pk)
        content = request.POST.get("content", "").strip()
        page_number = request.POST.get("page_number")
        chapter = request.POST.get("chapter", "").strip()

        if content:
            BookNote.objects.create(
                user=request.user,
                book=book,
                content=content,
                page_number=int(page_number) if page_number else None,
                chapter=chapter,
            )
            messages.success(request, "Note added successfully.")
        else:
            messages.error(request, "Note content is required.")
        return redirect(book.get_absolute_url())


class BookNoteListView(LoginRequiredMixin, ListView):
    """List all notes for the current user."""

    template_name = "catalog/book_notes.html"
    context_object_name = "notes"
    paginate_by = 20

    def get_queryset(self):
        from catalog.models import BookNote
        return BookNote.objects.filter(user=self.request.user).select_related("book")


class BookNoteDeleteView(LoginRequiredMixin, View):
    """Delete a book note."""

    def post(self, request, pk):
        from catalog.models import BookNote
        note = get_object_or_404(BookNote, pk=pk, user=request.user)
        book = note.book
        note.delete()
        messages.success(request, "Note deleted.")
        return redirect(book.get_absolute_url())


# Currently Reading Views
class CurrentlyReadingView(LoginRequiredMixin, ListView):
    """Display books currently being read by the user."""

    template_name = "catalog/currently_reading.html"
    context_object_name = "reading_list"

    def get_queryset(self):
        from catalog.models import CurrentlyReading
        return CurrentlyReading.objects.filter(user=self.request.user).select_related("book")


class StartReadingView(LoginRequiredMixin, View):
    """Mark a book as currently being read."""

    def post(self, request, pk):
        from catalog.models import CurrentlyReading
        book = get_object_or_404(Book, pk=pk)
        _, created = CurrentlyReading.objects.get_or_create(
            user=request.user,
            book=book,
            defaults={"total_pages": request.POST.get("total_pages") or None},
        )
        if created:
            messages.success(request, f"Started reading {book.title}.")
        else:
            messages.info(request, f"You're already reading {book.title}.")
        return redirect(book.get_absolute_url())


class UpdateProgressView(LoginRequiredMixin, View):
    """Update reading progress."""

    def post(self, request, pk):
        from catalog.models import CurrentlyReading
        reading = get_object_or_404(CurrentlyReading, pk=pk, user=request.user)
        current_page = request.POST.get("current_page")
        total_pages = request.POST.get("total_pages")

        if current_page:
            reading.current_page = int(current_page)
        if total_pages:
            reading.total_pages = int(total_pages)
        reading.save()
        messages.success(request, "Progress updated.")
        return redirect("catalog:currently_reading")


class FinishReadingView(LoginRequiredMixin, View):
    """Mark a book as finished reading."""

    def post(self, request, pk):
        from catalog.models import CurrentlyReading
        reading = get_object_or_404(CurrentlyReading, pk=pk, user=request.user)
        book = reading.book
        reading.delete()
        messages.success(request, f"Finished reading {book.title}!")
        return redirect("catalog:currently_reading")


# User Statistics View
class UserStatsView(LoginRequiredMixin, TemplateView):
    """Display user reading statistics."""

    template_name = "catalog/user_stats.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        from catalog.models import BookNote, CurrentlyReading
        from circulation.models import BorrowRecord
        from datetime import datetime

        current_year = datetime.now().year

        # Reading stats
        total_borrowed = BorrowRecord.objects.filter(user=user).count()
        currently_reading = CurrentlyReading.objects.filter(user=user).count()
        books_read_this_year = BorrowRecord.objects.filter(
            user=user,
            status=BorrowRecord.Status.RETURNED,
            return_date__year=current_year,
        ).count()

        # Wishlist stats
        wishlist_count = Wishlist.objects.filter(user=user).count()

        # Notes count
        notes_count = BookNote.objects.filter(user=user).count()

        # Reservation stats
        active_reservations = Reservation.objects.filter(
            user=user, status__in=["PENDING", "READY"]
        ).count()

        # Reading goal
        try:
            goal = ReadingGoal.objects.get(
                user=user, period=ReadingGoal.Period.YEARLY, year=current_year
            )
            goal_progress = goal.progress
        except ReadingGoal.DoesNotExist:
            goal = None
            goal_progress = None

        # Recent activity
        recent_activities = BookActivity.objects.filter(user=user).select_related("book")[:10]

        context.update({
            "total_borrowed": total_borrowed,
            "currently_reading": currently_reading,
            "books_read_this_year": books_read_this_year,
            "wishlist_count": wishlist_count,
            "notes_count": notes_count,
            "active_reservations": active_reservations,
            "goal": goal,
            "goal_progress": goal_progress,
            "recent_activities": recent_activities,
            "current_year": current_year,
        })
        return context


# ========================================
# Book Club Views
# ========================================

class BookClubListView(ListView):
    """List all public book clubs."""

    model = None
    template_name = "catalog/book_club_list.html"
    context_object_name = "clubs"
    paginate_by = 12

    def get_queryset(self):
        from catalog.models import BookClub
        return BookClub.objects.filter(is_public=True).select_related("created_by", "current_book")

    def get_context_data(self, **kwargs):
        from catalog.models import BookClub
        context = super().get_context_data(**kwargs)
        if self.request.user.is_authenticated:
            context["my_clubs"] = BookClub.objects.filter(members=self.request.user)
        return context


class BookClubDetailView(DetailView):
    """Detail view for a book club."""

    model = None
    template_name = "catalog/book_club_detail.html"
    context_object_name = "club"

    def get_object(self):
        from catalog.models import BookClub
        return get_object_or_404(BookClub, slug=self.kwargs["slug"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        club = self.get_object()
        context["discussions"] = club.discussions.all()[:10]
        context["members"] = club.members.all()
        if self.request.user.is_authenticated:
            context["is_member"] = club.is_member(self.request.user)
        return context


class BookClubCreateView(LoginRequiredMixin, LibraryStaffRequiredMixin, CreateView):
    """Create a new book club."""

    model = None
    template_name = "catalog/book_club_form.html"
    fields = ["name", "slug", "description", "cover_image", "current_book", "is_public", "max_members"]

    def form_valid(self, form):
        from catalog.models import BookClubMembership
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        # Add creator as owner
        BookClubMembership.objects.create(
            club=self.object, user=self.request.user, role=BookClubMembership.Role.OWNER
        )
        messages.success(self.request, f"Book club '{self.object.name}' created!")
        return response


class BookClubJoinView(LoginRequiredMixin, View):
    """Join a book club."""

    def post(self, request, slug):
        from catalog.models import BookClub, BookClubMembership
        club = get_object_or_404(BookClub, slug=slug, is_public=True)
        if club.is_member(request.user):
            messages.warning(request, "You're already a member.")
        elif not club.can_join(request.user):
            messages.error(request, "This club is full.")
        else:
            BookClubMembership.objects.create(club=club, user=request.user)
            messages.success(request, f"You joined {club.name}!")
        return redirect(club.get_absolute_url())


class BookClubLeaveView(LoginRequiredMixin, View):
    """Leave a book club."""

    def post(self, request, slug):
        from catalog.models import BookClub, BookClubMembership
        club = get_object_or_404(BookClub, slug=slug)
        membership = BookClubMembership.objects.filter(club=club, user=request.user).first()
        if membership and membership.role != BookClubMembership.Role.OWNER:
            membership.delete()
            messages.success(request, f"You left {club.name}.")
        return redirect("catalog:book_club_list")


class DiscussionCreateView(LoginRequiredMixin, View):
    """Create a discussion in a book club."""

    def post(self, request, slug):
        from catalog.models import BookClub, BookClubDiscussion
        club = get_object_or_404(BookClub, slug=slug)
        if not club.is_member(request.user):
            messages.error(request, "You must be a member to create discussions.")
            return redirect(club.get_absolute_url())

        title = request.POST.get("title", "").strip()
        content = request.POST.get("content", "").strip()
        book_id = request.POST.get("book_id")

        if title and content:
            discussion = BookClubDiscussion.objects.create(
                club=club,
                book_id=book_id if book_id else None,
                title=title,
                content=content,
                created_by=request.user,
            )
            messages.success(request, "Discussion started!")
            return redirect("catalog:discussion_detail", slug=club.slug, pk=discussion.pk)
        messages.error(request, "Title and content are required.")
        return redirect(club.get_absolute_url())


class DiscussionDetailView(DetailView):
    """Detail view for a discussion."""

    model = None
    template_name = "catalog/discussion_detail.html"
    context_object_name = "discussion"

    def get_object(self):
        from catalog.models import BookClubDiscussion
        return get_object_or_404(BookClubDiscussion, pk=self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["replies"] = self.object.replies.filter(parent_reply__isnull=True).select_related("author")
        return context


class DiscussionReplyView(LoginRequiredMixin, View):
    """Reply to a discussion."""

    def post(self, request, slug, pk):
        from catalog.models import BookClubDiscussion, BookClubReply
        discussion = get_object_or_404(BookClubDiscussion, pk=pk)
        content = request.POST.get("content", "").strip()
        parent_id = request.POST.get("parent_id")

        if content:
            parent = BookClubReply.objects.filter(pk=parent_id).first() if parent_id else None
            BookClubReply.objects.create(
                discussion=discussion,
                author=request.user,
                content=content,
                parent_reply=parent,
            )
            messages.success(request, "Reply posted!")
        return redirect("catalog:discussion_detail", slug=slug, pk=pk)


# ========================================
# Bookmark Views
# ========================================

class BookmarkCreateView(LoginRequiredMixin, View):
    """Create or update a bookmark."""

    def post(self, request, pk):
        from catalog.models import Bookmark
        book = get_object_or_404(Book, pk=pk)
        page_number = request.POST.get("page_number")
        chapter = request.POST.get("chapter", "")
        note = request.POST.get("note", "")

        if page_number:
            bookmark, created = Bookmark.objects.update_or_create(
                user=request.user,
                book=book,
                defaults={
                    "page_number": int(page_number),
                    "chapter": chapter,
                    "note": note,
                }
            )
            messages.success(request, "Bookmark saved!")
        return redirect(book.get_absolute_url())


class BookmarkListView(LoginRequiredMixin, ListView):
    """List user's bookmarks."""

    template_name = "catalog/bookmarks.html"
    context_object_name = "bookmarks"
    paginate_by = 20

    def get_queryset(self):
        from catalog.models import Bookmark
        return Bookmark.objects.filter(user=self.request.user).select_related("book")


class BookmarkDeleteView(LoginRequiredMixin, View):
    """Delete a bookmark."""

    def post(self, request, pk):
        from catalog.models import Bookmark
        bookmark = get_object_or_404(Bookmark, pk=pk, user=request.user)
        book = bookmark.book
        bookmark.delete()
        messages.success(request, "Bookmark removed.")
        return redirect(book.get_absolute_url())


# ========================================
# User Follow Views
# ========================================

class UserProfileView(DetailView):
    """View a user's public profile."""

    model = None
    template_name = "catalog/user_profile.html"
    context_object_name = "profile_user"

    def get_object(self):
        User = get_user_model()
        return get_object_or_404(User, pk=self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile_user = self.get_object()
        from catalog.models import CurrentlyReading, BookNote, UserFollow

        # Public reading list
        context["currently_reading"] = CurrentlyReading.objects.filter(
            user=profile_user, is_public=True
        ).select_related("book")[:5]

        # Public notes
        context["public_notes"] = BookNote.objects.filter(
            user=profile_user, is_private=False
        ).select_related("book")[:5]

        # Followers/Following counts
        context["followers_count"] = UserFollow.objects.filter(following=profile_user).count()
        context["following_count"] = UserFollow.objects.filter(follower=profile_user).count()

        # Is current user following?
        if self.request.user.is_authenticated and self.request.user != profile_user:
            context["is_following"] = UserFollow.objects.filter(
                follower=self.request.user, following=profile_user
            ).exists()

        return context


class FollowUserView(LoginRequiredMixin, View):
    """Follow a user."""

    def post(self, request, pk):
        from catalog.models import UserFollow
        User = get_user_model()
        user_to_follow = get_object_or_404(User, pk=pk)
        if user_to_follow != request.user:
            _, created = UserFollow.objects.get_or_create(
                follower=request.user, following=user_to_follow
            )
            if created:
                messages.success(request, f"You are now following {user_to_follow.get_full_name() or user_to_follow.username}.")
            else:
                messages.info(request, "You're already following this user.")
        return redirect("catalog:user_profile", pk=pk)


class UnfollowUserView(LoginRequiredMixin, View):
    """Unfollow a user."""

    def post(self, request, pk):
        from catalog.models import UserFollow
        User = get_user_model()
        user_to_unfollow = get_object_or_404(User, pk=pk)
        UserFollow.objects.filter(follower=request.user, following=user_to_unfollow).delete()
        messages.success(request, f"You unfollowed {user_to_unfollow.get_full_name() or user_to_unfollow.username}.")
        return redirect("catalog:user_profile", pk=pk)


class FollowingListView(LoginRequiredMixin, ListView):
    """List users that the current user follows."""

    template_name = "catalog/following.html"
    context_object_name = "users"
    paginate_by = 20

    def get_queryset(self):
        from catalog.models import UserFollow
        return get_user_model().objects.filter(
            pk__in=UserFollow.objects.filter(follower=self.request.user).values("following")
        )


# ========================================
# Book Comment Views
# ========================================

class BookCommentCreateView(LoginRequiredMixin, View):
    """Add a comment to a book."""

    def post(self, request, pk):
        from catalog.models import BookComment
        book = get_object_or_404(Book, pk=pk)
        content = request.POST.get("content", "").strip()
        parent_id = request.POST.get("parent_id")

        if content:
            parent = BookComment.objects.filter(pk=parent_id).first() if parent_id else None
            BookComment.objects.create(
                user=request.user,
                book=book,
                content=content,
                parent=parent,
            )
            messages.success(request, "Comment added!")
        return redirect(book.get_absolute_url())


class BookCommentDeleteView(LoginRequiredMixin, View):
    """Delete a comment."""

    def post(self, request, pk):
        from catalog.models import BookComment
        comment = get_object_or_404(BookComment, pk=pk, user=request.user)
        book = comment.book
        comment.delete()
        messages.success(request, "Comment deleted.")
        return redirect(book.get_absolute_url())


# ========================================
# Reading Challenge Views
# ========================================

class ChallengeListView(ListView):
    """List active reading challenges."""

    template_name = "catalog/challenge_list.html"
    context_object_name = "challenges"
    paginate_by = 12

    def get_queryset(self):
        from catalog.models import ReadingChallenge
        return ReadingChallenge.objects.filter(is_active=True).select_related("created_by")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.user.is_authenticated:
            from catalog.models import ChallengeParticipant
            context["my_challenges"] = ChallengeParticipant.objects.filter(
                user=self.request.user
            ).select_related("challenge")
        return context


class ChallengeDetailView(DetailView):
    """Detail view for a reading challenge."""

    template_name = "catalog/challenge_detail.html"
    context_object_name = "challenge"

    def get_object(self):
        from catalog.models import ReadingChallenge
        return get_object_or_404(ReadingChallenge, pk=self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        challenge = self.get_object()
        if self.request.user.is_authenticated:
            from catalog.models import ChallengeParticipant
            context["participation"] = ChallengeParticipant.objects.filter(
                challenge=challenge, user=self.request.user
            ).first()
        context["leaderboard"] = challenge.challenge_participants.filter(
            completed=True
        ).order_by("-completed_at")[:10]
        return context


class ChallengeJoinView(LoginRequiredMixin, View):
    """Join a reading challenge."""

    def post(self, request, pk):
        from catalog.models import ReadingChallenge, ChallengeParticipant
        challenge = get_object_or_404(ReadingChallenge, pk=pk, is_active=True)
        participation, created = ChallengeParticipant.objects.get_or_create(
            challenge=challenge, user=request.user
        )
        if created:
            messages.success(request, f"You joined '{challenge.title}'!")
        else:
            messages.info(request, "You're already participating in this challenge.")
        return redirect("catalog:challenge_detail", pk=pk)


class ChallengeProgressView(LoginRequiredMixin, View):
    """Update challenge progress."""

    def post(self, request, pk):
        from catalog.models import ChallengeParticipant
        participation = get_object_or_404(ChallengeParticipant, pk=pk, user=request.user)
        books_read = request.POST.get("books_read")
        if books_read:
            participation.books_read = int(books_read)
            participation.update_progress()
            messages.success(request, "Progress updated!")
        return redirect("catalog:challenge_detail", pk=participation.challenge.pk)


# ========================================
# Reading Streak Views
# ========================================

class ReadingStreakView(LoginRequiredMixin, TemplateView):
    """Display user's reading streak."""

    template_name = "catalog/reading_streak.html"

    def get_context_data(self, **kwargs):
        from catalog.models import ReadingStreak
        context = super().get_context_data(**kwargs)
        streak, _ = ReadingStreak.objects.get_or_create(user=self.request.user)
        context["streak"] = streak
        context["streak_status_class"] = {
            "legendary": "legendary",
            "amazing": "amazing",
            "great": "great",
            "good": "good",
            "starting": "starting",
        }.get(streak.streak_status, "starting")
        return context


# ========================================
# Achievement Views
# ========================================

class AchievementListView(ListView):
    """List all achievements with user's earned status."""

    template_name = "catalog/achievements.html"
    context_object_name = "achievements"

    def get_queryset(self):
        from catalog.models import Achievement
        return Achievement.objects.filter(is_active=True).order_by("category", "requirement_value")

    def get_context_data(self, **kwargs):
        from catalog.models import UserAchievement
        context = super().get_context_data(**kwargs)
        if self.request.user.is_authenticated:
            earned = UserAchievement.objects.filter(user=self.request.user).values_list("achievement_id", flat=True)
            context["earned_ids"] = list(earned)
            context["total_points"] = UserAchievement.objects.filter(user=self.request.user).aggregate(
                total=Sum("achievement__points")
            )["total"] or 0
        else:
            context["earned_ids"] = []
            context["total_points"] = 0
        return context


# ========================================
# Book Like Views
# ========================================

class BookLikeView(LoginRequiredMixin, View):
    """Toggle like on a book."""

    def post(self, request, pk):
        from catalog.models import BookLike
        book = get_object_or_404(Book, pk=pk)
        like, created = BookLike.objects.get_or_create(user=request.user, book=book)
        if not created:
            like.delete()
            messages.info(request, "Like removed.")
        else:
            messages.success(request, "You liked this book!")
        return redirect(book.get_absolute_url())


# ========================================
# Book Tag Views
# ========================================

class BookTagView(LoginRequiredMixin, View):
    """Add a tag to a book."""

    def post(self, request, pk):
        from catalog.models import BookTag, BookTagging
        from django.utils.text import slugify

        book = get_object_or_404(Book, pk=pk)
        tag_name = request.POST.get("tag", "").strip().lower()

        if tag_name:
            tag, _ = BookTag.objects.get_or_create(
                slug=slugify(tag_name),
                defaults={"name": tag_name, "created_by": request.user}
            )
            tagging, created = BookTagging.objects.get_or_create(
                book=book, tag=tag, user=request.user
            )
            if created:
                messages.success(request, f"Tag '{tag_name}' added!")
            else:
                messages.info(request, "You already added this tag.")

        return redirect(book.get_absolute_url())


class BookUntagView(LoginRequiredMixin, View):
    """Remove a tag from a book."""

    def post(self, request, pk, tag_slug):
        from catalog.models import BookTagging

        book = get_object_or_404(Book, pk=pk)
        deleted = BookTagging.objects.filter(
            book=book, tag__slug=tag_slug, user=request.user
        ).delete()[0]

        if deleted:
            messages.success(request, "Tag removed.")
        return redirect(book.get_absolute_url())


# ========================================
# Leaderboard View
# ========================================

class LeaderboardView(TemplateView):
    """Display reading leaderboard."""

    template_name = "catalog/leaderboard.html"

    def get_context_data(self, **kwargs):
        from django.contrib.auth import get_user_model
        from catalog.models import ReadingStreak, UserAchievement

        context = super().get_context_data(**kwargs)

        # Top reading streaks
        context["top_streaks"] = ReadingStreak.objects.select_related("user").order_by("-current_streak")[:20]

        # Top achievement points
        User = get_user_model()
        top_points = (
            UserAchievement.objects
            .values("user__username", "user__first_name", "user__last_name")
            .annotate(total_points=Sum("achievement__points"))
            .order_by("-total_points")[:20]
        )
        context["top_points"] = top_points

        return context


# ========================================
# Recommendations View
# ========================================

class RecommendationsView(LoginRequiredMixin, TemplateView):
    """Display personalized book recommendations."""

    template_name = "catalog/recommendations.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from catalog.recommendation_utils import (
            get_personalized_recommendations,
            get_user_favorite_genres,
            get_user_favorite_authors,
            get_trending_books,
        )

        user = self.request.user

        # Get personalized recommendations
        context["recommendations"] = get_personalized_recommendations(user, limit=12)

        # Get user preferences for display
        context["favorite_genres"] = get_user_favorite_genres(user)
        context["favorite_authors"] = get_user_favorite_authors(user)

        # Get trending books
        context["trending"] = get_trending_books(limit=6)

        return context


# ========================================
# Book Awards Views
# ========================================

class AwardListView(ListView):
    """List all book awards."""

    template_name = "catalog/award_list.html"
    context_object_name = "awards"

    def get_queryset(self):
        from catalog.models import BookAward
        return BookAward.objects.all()


class AwardDetailView(DetailView):
    """Detail view for an award with winning books."""

    template_name = "catalog/award_detail.html"
    context_object_name = "award"

    def get_object(self):
        from catalog.models import BookAward
        return get_object_or_404(BookAward, slug=self.kwargs["slug"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from catalog.models import BookAwardEntry
        award = self.get_object()
        
        # Get entries grouped by year
        entries = BookAwardEntry.objects.filter(award=award).select_related("book")
        years = entries.values_list("year", flat=True).distinct().order_by("-year")
        
        entries_by_year = {}
        for year in years:
            entries_by_year[year] = entries.filter(year=year).order_by("status")
        
        context["entries_by_year"] = entries_by_year
        return context


class AwardWinnersView(ListView):
    """List all award-winning books."""

    template_name = "catalog/award_winners.html"
    context_object_name = "books"
    paginate_by = 12

    def get_queryset(self):
        from catalog.models import BookAwardEntry
        winner_ids = BookAwardEntry.objects.filter(
            status=BookAwardEntry.Status.WINNER
        ).values_list("book_id", flat=True)
        return Book.objects.filter(id__in=winner_ids).with_popularity()


# ========================================
# Book Series Views
# ========================================

class SeriesListView(ListView):
    """List all book series."""

    template_name = "catalog/series_list.html"
    context_object_name = "series_list"
    paginate_by = 12

    def get_queryset(self):
        from catalog.models import BookSeries
        return BookSeries.objects.all()


class SeriesDetailView(DetailView):
    """Detail view for a book series."""

    template_name = "catalog/series_detail.html"
    context_object_name = "series"

    def get_object(self):
        from catalog.models import BookSeries
        return get_object_or_404(BookSeries, slug=self.kwargs["slug"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from catalog.models import BookSeriesEntry
        series = self.get_object()
        
        entries = BookSeriesEntry.objects.filter(series=series).select_related("book")
        context["entries"] = entries
        
        if self.request.user.is_authenticated:
            from catalog.models import CurrentlyReading, BorrowRecord
            # Get books user has read
            read_book_ids = BorrowRecord.objects.filter(
                user=self.request.user,
                status=BorrowRecord.Status.RETURNED
            ).values_list("book_id", flat=True)
            context["read_book_ids"] = set(read_book_ids)
            
            # Get books currently reading
            reading_book_ids = CurrentlyReading.objects.filter(
                user=self.request.user
            ).values_list("book_id", flat=True)
            context["reading_book_ids"] = set(reading_book_ids)
        
        return context


# ========================================
# Reading Lists Views
# ========================================

class ReadingListListView(ListView):
    """List public reading lists."""

    template_name = "catalog/reading_list_list.html"
    context_object_name = "reading_lists"
    paginate_by = 12

    def get_queryset(self):
        from catalog.models import ReadingList
        return ReadingList.objects.filter(visibility=ReadingList.Visibility.PUBLIC).select_related("user")


class ReadingListDetailView(DetailView):
    """Detail view for a reading list."""

    template_name = "catalog/reading_list_detail.html"
    context_object_name = "reading_list"

    def get_object(self):
        from catalog.models import ReadingList
        return get_object_or_404(ReadingList, pk=self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from catalog.models import ReadingListEntry
        reading_list = self.get_object()
        
        context["entries"] = ReadingListEntry.objects.filter(
            reading_list=reading_list
        ).select_related("book").order_by("position")
        
        if self.request.user.is_authenticated:
            context["is_following"] = reading_list.followers.filter(
                user=self.request.user
            ).exists()
        
        return context


class ReadingListCreateView(LoginRequiredMixin, CreateView):
    """Create a new reading list."""

    from catalog.models import ReadingList
    model = ReadingList
    template_name = "catalog/reading_list_form.html"
    fields = ["name", "description", "visibility", "cover_image"]

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, "Reading list created!")
        return super().form_valid(form)

    def get_success_url(self):
        from django.urls import reverse
        return reverse("catalog:reading_list_detail", kwargs={"pk": self.object.pk})


class ReadingListAddBookView(LoginRequiredMixin, View):
    """Add a book to a reading list."""

    def post(self, request, pk, book_pk):
        from catalog.models import ReadingList, ReadingListEntry
        
        reading_list = get_object_or_404(ReadingList, pk=pk, user=request.user)
        book = get_object_or_404(Book, pk=book_pk)
        
        entry, created = ReadingListEntry.objects.get_or_create(
            reading_list=reading_list,
            book=book,
            defaults={"position": reading_list.entries.count() + 1}
        )
        
        if created:
            messages.success(request, f"{book.title} added to {reading_list.name}")
        else:
            messages.info(request, f"{book.title} is already in {reading_list.name}")
        
        return redirect(book.get_absolute_url())


# ========================================
# Quotes Views
# ========================================

class QuoteListView(ListView):
    """List public book quotes."""

    template_name = "catalog/quote_list.html"
    context_object_name = "quotes"
    paginate_by = 20

    def get_queryset(self):
        from catalog.models import BookQuote
        return BookQuote.objects.filter(is_public=True).select_related("book", "user")


class QuoteCreateView(LoginRequiredMixin, View):
    """Add a quote to a book."""

    def post(self, request, pk):
        from catalog.models import BookQuote
        
        book = get_object_or_404(Book, pk=pk)
        quote_text = request.POST.get("quote_text", "").strip()
        page_number = request.POST.get("page_number")
        chapter = request.POST.get("chapter", "").strip()
        context_note = request.POST.get("context", "").strip()
        is_public = request.POST.get("is_public") == "on"
        
        if quote_text:
            BookQuote.objects.create(
                book=book,
                user=request.user,
                quote_text=quote_text,
                page_number=int(page_number) if page_number else None,
                chapter=chapter,
                context=context_note,
                is_public=is_public,
            )
            messages.success(request, "Quote added!")
        else:
            messages.error(request, "Quote text is required.")
        
        return redirect(book.get_absolute_url())


class QuoteLikeView(LoginRequiredMixin, View):
    """Like a quote."""

    def post(self, request, pk):
        from catalog.models import BookQuote, QuoteLike
        
        quote = get_object_or_404(BookQuote, pk=pk)
        like, created = QuoteLike.objects.get_or_create(
            user=request.user,
            quote=quote
        )
        
        if created:
            quote.likes_count += 1
            quote.save(update_fields=["likes_count"])
            return JsonResponse({"status": "liked", "count": quote.likes_count})
        else:
            like.delete()
            quote.likes_count = max(0, quote.likes_count - 1)
            quote.save(update_fields=["likes_count"])
            return JsonResponse({"status": "unliked", "count": quote.likes_count})


# ========================================
# Virtual Bookshelf View
# ========================================

class VirtualBookshelfView(LoginRequiredMixin, TemplateView):
    """Display user's virtual bookshelf with books they've read."""

    template_name = "catalog/virtual_bookshelf.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from circulation.models import BorrowRecord
        from catalog.models import CurrentlyReading, Wishlist
        
        user = self.request.user
        
        # Books read (returned)
        read_records = BorrowRecord.objects.filter(
            user=user,
            status=BorrowRecord.Status.RETURNED
        ).select_related("book").order_by("-return_date")[:50]
        context["read_books"] = [r.book for r in read_records]
        
        # Currently reading
        context["reading_books"] = [
            cr.book for cr in CurrentlyReading.objects.filter(user=user).select_related("book")
        ]
        
        # Wishlist
        context["wishlist_books"] = [
            w.book for w in Wishlist.objects.filter(user=user).select_related("book")[:20]
        ]
        
        # Statistics
        context["total_read"] = len(context["read_books"])
        context["currently_reading"] = len(context["reading_books"])
        
        return context


# ========================================
# Advanced Search View
# ========================================

class AdvancedSearchView(TemplateView):
    """Advanced search with multiple filters."""

    template_name = "catalog/advanced_search.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Get all genres for filter
        context["genres"] = Book.Genre.choices
        
        # Get year range
        years = Book.objects.filter(publication_year__isnull=False).values_list(
            "publication_year", flat=True
        ).distinct().order_by("-publication_year")
        context["years"] = list(years)
        
        # Process search if query params present
        query = self.request.GET.get("q", "")
        genre = self.request.GET.get("genre", "")
        year_from = self.request.GET.get("year_from", "")
        year_to = self.request.GET.get("year_to", "")
        available_only = self.request.GET.get("available_only", "")
        min_rating = self.request.GET.get("min_rating", "")
        sort = self.request.GET.get("sort", "relevance")
        
        if any([query, genre, year_from, year_to, available_only, min_rating]):
            queryset = Book.objects.with_popularity()
            
            if query:
                queryset = queryset.filter(
                    Q(title__icontains=query) |
                    Q(author__icontains=query) |
                    Q(description__icontains=query) |
                    Q(isbn__icontains=query)
                )
            
            if genre:
                queryset = queryset.filter(genre=genre)
            
            if year_from:
                queryset = queryset.filter(publication_year__gte=int(year_from))
            
            if year_to:
                queryset = queryset.filter(publication_year__lte=int(year_to))
            
            if available_only == "on":
                queryset = queryset.filter(available_stock__gt=0)
            
            if min_rating:
                queryset = queryset.annotate(
                    calc_rating=Avg("reviews__rating", filter=Q(reviews__is_public=True))
                ).filter(calc_rating__gte=float(min_rating))
            
            # Sorting
            if sort == "newest":
                queryset = queryset.order_by("-publication_year", "title")
            elif sort == "rating":
                queryset = queryset.order_by("-avg_rating", "title")
            elif sort == "popular":
                queryset = queryset.order_by("-issue_count", "title")
            else:
                queryset = queryset.order_by("title")
            
            context["results"] = queryset[:50]
            context["search_performed"] = True
            context["query"] = query
            context["selected_genre"] = genre
            context["year_from"] = year_from
            context["year_to"] = year_to
            context["available_only"] = available_only
            context["min_rating"] = min_rating
            context["sort"] = sort
        
        return context
