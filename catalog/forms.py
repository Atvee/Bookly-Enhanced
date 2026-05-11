from django import forms
from django.core.exceptions import ValidationError

from catalog.models import Book, BookCollection, BookReview, Reservation


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = (
            "title",
            "author",
            "isbn",
            "description",
            "genre",
            "category",
            "cover_image",
            "external_cover_url",
            "total_stock",
            "available_stock",
            "publication_year",
            "publisher",
            "ebook_url",
            "ebook_provider_label",
            "pdf_url",
            "source_url",
            "digital_copy_format",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
        }

    def clean(self):
        cleaned_data = super().clean()
        total_stock = cleaned_data.get("total_stock", 0)
        available_stock = cleaned_data.get("available_stock", 0)
        if available_stock > total_stock:
            raise ValidationError("Available stock cannot exceed total stock.")
        return cleaned_data


class BookSearchForm(forms.Form):
    SORT_CHOICES = (
        ("popular", "Most borrowed"),
        ("newest", "Newest"),
        ("title", "Title A-Z"),
        ("author", "Author A-Z"),
        ("rating", "Highest rated"),
    )
    AVAILABILITY_CHOICES = (
        ("", "Any availability"),
        ("available", "Available now"),
        ("waitlist", "Waitlist only"),
    )

    q = forms.CharField(required=False, label="Search")
    genre = forms.ChoiceField(required=False, choices=[("", "All genres")] + list(Book.Genre.choices))
    category = forms.ChoiceField(
        required=False,
        choices=[("", "A-Z")] + Book.CATEGORY_CHOICES,
    )
    availability = forms.ChoiceField(required=False, choices=AVAILABILITY_CHOICES)
    sort = forms.ChoiceField(required=False, choices=SORT_CHOICES)
    year_from = forms.IntegerField(required=False, min_value=1000, max_value=2100)
    year_to = forms.IntegerField(required=False, min_value=1000, max_value=2100)

    def clean(self):
        cleaned_data = super().clean()
        year_from = cleaned_data.get("year_from")
        year_to = cleaned_data.get("year_to")
        if year_from and year_to and year_from > year_to:
            raise ValidationError("Year from must be less than or equal to year to.")
        return cleaned_data


class BookReviewForm(forms.ModelForm):
    class Meta:
        model = BookReview
        fields = ("rating", "title", "body")
        widgets = {
            "rating": forms.NumberInput(attrs={"min": 1, "max": 5, "class": "rating-input"}),
            "body": forms.Textarea(attrs={"rows": 4}),
        }


class ReservationForm(forms.ModelForm):
    class Meta:
        model = Reservation
        fields = ("notes",)
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Optional notes for the library staff..."}),
        }


class BookCollectionForm(forms.ModelForm):
    class Meta:
        model = BookCollection
        fields = ("name", "slug", "description", "books", "is_featured")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "books": forms.SelectMultiple(attrs={"size": 10}),
        }


class BulkBookUploadForm(forms.Form):
    """Form for bulk uploading books via CSV."""

    csv_file = forms.FileField(
        label="CSV File",
        help_text="Upload a CSV file with columns: title, author, isbn, description, genre, total_stock, publication_year, publisher",
    )
    update_existing = forms.BooleanField(
        required=False,
        initial=False,
        help_text="Update existing books if ISBN matches",
    )

    def clean_csv_file(self):
        file = self.cleaned_data["csv_file"]
        if not file.name.endswith(".csv"):
            raise ValidationError("Please upload a CSV file.")
        return file


class BookExportForm(forms.Form):
    """Form for exporting books."""

    FORMAT_CHOICES = (
        ("csv", "CSV"),
        ("json", "JSON"),
    )

    format = forms.ChoiceField(choices=FORMAT_CHOICES, initial="csv")
    include_reviews = forms.BooleanField(required=False, initial=False, help_text="Include book reviews in export")
    genre = forms.ChoiceField(required=False, choices=[("", "All genres")] + list(Book.Genre.choices))
    availability = forms.ChoiceField(
        required=False,
        choices=[
            ("", "All books"),
            ("available", "Available only"),
            ("unavailable", "Unavailable only"),
        ],
    )
