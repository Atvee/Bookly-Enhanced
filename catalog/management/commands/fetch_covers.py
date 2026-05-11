"""Management command to fetch book covers from Open Library."""

from django.core.management.base import BaseCommand
from django.db import transaction
from catalog.models import Book
from catalog.utils import fetch_cover_from_open_library


class Command(BaseCommand):
    help = 'Fetch book covers from Open Library API for books without covers'

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Refetch covers even for books that already have one',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=None,
            help='Limit the number of books to process',
        )

    def handle(self, *args, **options):
        force = options['force']
        limit = options['limit']
        
        queryset = Book.objects.all()
        if not force:
            queryset = queryset.filter(cover_image__isnull=True, external_cover_url='')
        
        if limit:
            queryset = queryset[:limit]
        
        total = queryset.count()
        self.stdout.write(f"Processing {total} books...")
        
        success_count = 0
        fail_count = 0
        
        for i, book in enumerate(queryset, 1):
            self.stdout.write(f"[{i}/{total}] Processing '{book.title}'...", ending='')
            
            if fetch_cover_from_open_library(book):
                success_count += 1
                self.stdout.write(self.style.SUCCESS(" ✓"))
            else:
                fail_count += 1
                self.stdout.write(" -")
        
        self.stdout.write(
            self.style.SUCCESS(
                f"\nComplete! Fetched {success_count} covers, {fail_count} failed."
            )
        )
