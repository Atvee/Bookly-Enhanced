from django.core.management.base import BaseCommand
from catalog.models import BookAward, BookAwardEntry, Book


class Command(BaseCommand):
    help = 'Seed sample book awards data'

    def handle(self, *args, **options):
        awards_data = [
            {
                'name': 'Pulitzer Prize for Fiction',
                'slug': 'pulitzer-fiction',
                'description': 'One of the most prestigious awards for fiction in the United States.',
                'country': 'United States',
                'prestige_level': 5,
                'icon': '🏆',
            },
            {
                'name': 'Man Booker Prize',
                'slug': 'booker-prize',
                'description': 'A literary prize awarded each year for the best original novel written in English.',
                'country': 'United Kingdom',
                'prestige_level': 5,
                'icon': '📚',
            },
            {
                'name': 'Nobel Prize in Literature',
                'slug': 'nobel-literature',
                'description': 'Awarded annually to an author from any country who has produced outstanding literary work.',
                'country': 'International',
                'prestige_level': 5,
                'icon': '🌟',
            },
            {
                'name': 'National Book Award',
                'slug': 'national-book-award',
                'description': 'One of the most prestigious literary awards in the United States.',
                'country': 'United States',
                'prestige_level': 4,
                'icon': '📖',
            },
            {
                'name': 'Hugo Award',
                'slug': 'hugo-award',
                'description': 'Awarded for the best science fiction or fantasy works and achievements.',
                'country': 'International',
                'prestige_level': 4,
                'icon': '🚀',
            },
            {
                'name': 'Nebula Award',
                'slug': 'nebula-award',
                'description': 'Awarded each year by the Science Fiction and Fantasy Writers Association.',
                'country': 'United States',
                'prestige_level': 4,
                'icon': '✨',
            },
            {
                'name': 'Costa Book Award',
                'slug': 'costa-book-award',
                'description': 'A prestigious literary award given to authors in the UK and Ireland.',
                'country': 'United Kingdom',
                'prestige_level': 3,
                'icon': '🏅',
            },
            {
                'name': 'Goncourt Prize',
                'slug': 'goncourt-prize',
                'description': 'The most prestigious French literary award for prose.',
                'country': 'France',
                'prestige_level': 4,
                'icon': '🎨',
            },
            {
                'name': 'Edgar Award',
                'slug': 'edgar-award',
                'description': 'Presented by the Mystery Writers of America for the best mystery fiction.',
                'country': 'United States',
                'prestige_level': 3,
                'icon': '🔍',
            },
            {
                'name': 'Newbery Medal',
                'slug': 'newbery-medal',
                'description': 'Awarded to the most distinguished American children\'s book.',
                'country': 'United States',
                'prestige_level': 4,
                'icon': '🥇',
            },
        ]

        created_count = 0
        for award_data in awards_data:
            award, created = BookAward.objects.get_or_create(
                slug=award_data['slug'],
                defaults=award_data
            )
            if created:
                created_count += 1
                self.stdout.write(f"Created award: {award.name}")
            else:
                self.stdout.write(f"Award already exists: {award.name}")

        self.stdout.write(self.style.SUCCESS(f"Seeded {created_count} new awards"))
