"""
Management command to seed sample data for achievements, book clubs, and reading challenges.
"""

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from catalog.models import (
    Achievement, BookClub, ReadingChallenge, Book, BookCollection
)
from datetime import date, timedelta


class Command(BaseCommand):
    help = 'Seed sample data for achievements, book clubs, and reading challenges'

    def handle(self, *args, **options):
        self.stdout.write('Seeding sample data...')
        
        # Create achievements
        self.create_achievements()
        
        # Create book clubs
        self.create_book_clubs()
        
        # Create reading challenges
        self.create_challenges()
        
        # Create collections
        self.create_collections()
        
        self.stdout.write(self.style.SUCCESS('Sample data seeded successfully!'))

    def create_achievements(self):
        achievements_data = [
            {
                'name': 'First Steps',
                'slug': 'first-steps',
                'description': 'Borrow your first book from the library',
                'icon': '📖',
                'category': 'READING',
                'points': 10,
                'requirement_type': 'books_borrowed',
                'requirement_value': 1,
            },
            {
                'name': 'Bookworm',
                'slug': 'bookworm',
                'description': 'Borrow 10 books from the library',
                'icon': '📚',
                'category': 'READING',
                'points': 50,
                'requirement_type': 'books_borrowed',
                'requirement_value': 10,
            },
            {
                'name': 'Library Champion',
                'slug': 'library-champion',
                'description': 'Borrow 50 books from the library',
                'icon': '🏆',
                'category': 'MILESTONE',
                'points': 200,
                'requirement_type': 'books_borrowed',
                'requirement_value': 50,
            },
            {
                'name': 'Reviewer',
                'slug': 'reviewer',
                'description': 'Write your first book review',
                'icon': '✍️',
                'category': 'SOCIAL',
                'points': 15,
                'requirement_type': 'reviews_written',
                'requirement_value': 1,
            },
            {
                'name': 'Critic',
                'slug': 'critic',
                'description': 'Write 10 book reviews',
                'icon': '🎯',
                'category': 'SOCIAL',
                'points': 75,
                'requirement_type': 'reviews_written',
                'requirement_value': 10,
            },
            {
                'name': 'Social Butterfly',
                'slug': 'social-butterfly',
                'description': 'Join your first book club',
                'icon': '🦋',
                'category': 'SOCIAL',
                'points': 20,
                'requirement_type': 'clubs_joined',
                'requirement_value': 1,
            },
            {
                'name': 'Club Leader',
                'slug': 'club-leader',
                'description': 'Create a book club',
                'icon': '👑',
                'category': 'SOCIAL',
                'points': 100,
                'requirement_type': 'clubs_created',
                'requirement_value': 1,
            },
            {
                'name': 'Reading Streak',
                'slug': 'reading-streak',
                'description': 'Read for 7 consecutive days',
                'icon': '🔥',
                'category': 'READING',
                'points': 30,
                'requirement_type': 'days_streak',
                'requirement_value': 7,
            },
            {
                'name': 'Marathon Reader',
                'slug': 'marathon-reader',
                'description': 'Read for 30 consecutive days',
                'icon': '🏃',
                'category': 'READING',
                'points': 150,
                'requirement_type': 'days_streak',
                'requirement_value': 30,
            },
            {
                'name': 'Century Club',
                'slug': 'century-club',
                'description': 'Read 100 books',
                'icon': '💯',
                'category': 'MILESTONE',
                'points': 500,
                'requirement_type': 'books_read',
                'requirement_value': 100,
            },
            {
                'name': 'Early Bird',
                'slug': 'early-bird',
                'description': 'Start reading before 7 AM',
                'icon': '🌅',
                'category': 'SPECIAL',
                'points': 25,
                'requirement_type': 'early_reading',
                'requirement_value': 1,
            },
            {
                'name': 'Night Owl',
                'slug': 'night-owl',
                'description': 'Read past midnight',
                'icon': '🦉',
                'category': 'SPECIAL',
                'points': 25,
                'requirement_type': 'late_reading',
                'requirement_value': 1,
            },
            {
                'name': 'Genre Explorer',
                'slug': 'genre-explorer',
                'description': 'Read books from 5 different genres',
                'icon': '🗺️',
                'category': 'EXPLORATION',
                'points': 50,
                'requirement_type': 'genres_read',
                'requirement_value': 5,
            },
            {
                'name': 'Wishlist Builder',
                'slug': 'wishlist-builder',
                'description': 'Add 10 books to your wishlist',
                'icon': '💝',
                'category': 'EXPLORATION',
                'points': 30,
                'requirement_type': 'wishlist_items',
                'requirement_value': 10,
            },
            {
                'name': 'Challenge Accepted',
                'slug': 'challenge-accepted',
                'description': 'Join your first reading challenge',
                'icon': '⚔️',
                'category': 'SOCIAL',
                'points': 20,
                'requirement_type': 'challenges_joined',
                'requirement_value': 1,
            },
            {
                'name': 'Challenge Champion',
                'slug': 'challenge-champion',
                'description': 'Complete a reading challenge',
                'icon': '🥇',
                'category': 'MILESTONE',
                'points': 100,
                'requirement_type': 'challenges_completed',
                'requirement_value': 1,
            },
        ]

        for data in achievements_data:
            Achievement.objects.get_or_create(
                slug=data['slug'],
                defaults=data
            )
        self.stdout.write(f'Created {len(achievements_data)} achievements')

    def create_book_clubs(self):
        # Get a staff user or create one
        user = User.objects.filter(is_staff=True).first()
        if not user:
            user = User.objects.first()

        clubs_data = [
            {
                'name': 'Classic Literature Lovers',
                'description': 'A club dedicated to exploring timeless classics from authors like Dickens, Austen, and Tolstoy. We read one classic novel each month and discuss themes, characters, and historical context.',
                'slug': 'classic-literature-lovers',
                'is_public': True,
            },
            {
                'name': 'Sci-Fi & Fantasy Book Club',
                'description': 'For fans of science fiction and fantasy! From epic space operas to magical worlds, we explore the best in speculative fiction. Monthly themes and author spotlights.',
                'slug': 'scifi-fantasy-book-club',
                'is_public': True,
            },
            {
                'name': 'Mystery & Thriller Readers',
                'description': 'Unravel mysteries and experience heart-pounding thrillers with fellow enthusiasts. We discuss plot twists, detective methods, and the art of suspense.',
                'slug': 'mystery-thriller-readers',
                'is_public': True,
            },
            {
                'name': 'Tech & Programming Books',
                'description': 'A club for developers, engineers, and tech enthusiasts. We read books on programming, software architecture, AI, and the tech industry.',
                'slug': 'tech-programming-books',
                'is_public': True,
            },
            {
                'name': 'Mindful Reading',
                'description': 'Explore books on mindfulness, personal development, and wellness. A supportive community for self-improvement and growth through reading.',
                'slug': 'mindful-reading',
                'is_public': True,
            },
            {
                'name': 'History Buffs United',
                'description': 'Dive into historical fiction, biographies, and non-fiction history. Explore different eras and civilizations through the pages of great books.',
                'slug': 'history-buffs-united',
                'is_public': True,
            },
        ]

        for data in clubs_data:
            club, created = BookClub.objects.get_or_create(
                slug=data['slug'],
                defaults={
                    'name': data['name'],
                    'description': data['description'],
                    'is_public': data['is_public'],
                    'created_by': user,
                }
            )
        self.stdout.write(f'Created {len(clubs_data)} book clubs')

    def create_challenges(self):
        # Get a staff user or create one
        user = User.objects.filter(is_staff=True).first()
        if not user:
            user = User.objects.first()

        challenges_data = [
            {
                'title': '2026 Reading Challenge',
                'description': 'Read 24 books in 2026! Thats 2 books per month. Track your progress and earn badges along the way.',
                'target_books': 24,
                'start_date': date(2026, 1, 1),
                'end_date': date(2026, 12, 31),
            },
            {
                'title': 'Summer Reading Sprint',
                'description': 'Read 10 books during summer (June-August). Perfect for beach reads and lazy afternoons!',
                'target_books': 10,
                'start_date': date(2026, 6, 1),
                'end_date': date(2026, 8, 31),
            },
            {
                'title': 'Classics Challenge',
                'description': 'Read 6 classic literature books this year. Discover timeless masterpieces and expand your literary horizons.',
                'target_books': 6,
                'start_date': date(2026, 1, 1),
                'end_date': date(2026, 12, 31),
            },
            {
                'title': 'Genre Explorer',
                'description': 'Read books from 12 different genres this year. Step out of your comfort zone and discover new favorites!',
                'target_books': 12,
                'start_date': date(2026, 1, 1),
                'end_date': date(2026, 12, 31),
            },
            {
                'title': 'Page Turner Challenge',
                'description': 'Read 10,000 pages this year! Great for readers who love to track their progress by page count.',
                'target_books': 50,
                'start_date': date(2026, 1, 1),
                'end_date': date(2026, 12, 31),
            },
            {
                'title': 'Non-Fiction November',
                'description': 'Read 3 non-fiction books in November. From memoirs to science, expand your knowledge!',
                'target_books': 3,
                'start_date': date(2026, 11, 1),
                'end_date': date(2026, 11, 30),
            },
        ]

        for data in challenges_data:
            challenge, created = ReadingChallenge.objects.get_or_create(
                title=data['title'],
                defaults={
                    'description': data['description'],
                    'target_books': data['target_books'],
                    'start_date': data['start_date'],
                    'end_date': data['end_date'],
                    'created_by': user,
                }
            )
        self.stdout.write(f'Created {len(challenges_data)} reading challenges')

    def create_collections(self):
        collections_data = [
            {
                'name': 'Staff Picks',
                'description': 'Hand-selected favorites from our library staff. These books have touched our hearts and minds.',
                'slug': 'staff-picks',
            },
            {
                'name': 'Award Winners',
                'description': 'Books that have won prestigious literary awards including the Pulitzer, Booker Prize, and Nobel Prize in Literature.',
                'slug': 'award-winners',
            },
            {
                'name': 'Page to Screen',
                'description': 'Books that have been adapted into movies and TV shows. Read the original before or after watching!',
                'slug': 'page-to-screen',
            },
            {
                'name': 'Quick Reads',
                'description': 'Short books under 200 pages. Perfect for busy readers or when you want a quick literary fix.',
                'slug': 'quick-reads',
            },
            {
                'name': 'Banned Books',
                'description': 'Books that have been challenged or banned. Celebrate the freedom to read with these important works.',
                'slug': 'banned-books',
            },
        ]

        for data in collections_data:
            collection, created = BookCollection.objects.get_or_create(
                slug=data['slug'],
                defaults={
                    'name': data['name'],
                    'description': data['description'],
                }
            )
        self.stdout.write(f'Created {len(collections_data)} collections')
