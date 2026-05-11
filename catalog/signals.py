"""
Django signals for automatic achievement awarding.

This module connects to various model signals to automatically
check and award achievements when users perform actions.
"""

from django.db.models.signals import post_save, m2m_changed
from django.dispatch import receiver
from django.contrib.auth import get_user_model

from catalog.models import (
    BookReview,
    Wishlist,
    BookClubMembership,
    BookClub,
    ChallengeParticipant,
    ReadingStreak,
    BookActivity,
    CurrentlyReading,
)
from catalog.achievement_utils import (
    check_and_award_borrow_achievements,
    check_and_award_review_achievements,
    check_and_award_genre_achievements,
    check_and_award_wishlist_achievements,
    check_and_award_club_achievements,
    check_and_award_challenge_achievements,
    check_and_award_streak_achievements,
    check_all_achievements,
)

User = get_user_model()


@receiver(post_save, sender=BookReview)
def award_review_achievements(sender, instance, created, **kwargs):
    """Award achievements when a user writes a review."""
    if created:
        check_and_award_review_achievements(instance.user)


@receiver(post_save, sender=Wishlist)
def award_wishlist_achievements(sender, instance, created, **kwargs):
    """Award achievements when a user adds to wishlist."""
    if created:
        check_and_award_wishlist_achievements(instance.user)


@receiver(post_save, sender=BookClubMembership)
def award_club_join_achievements(sender, instance, created, **kwargs):
    """Award achievements when a user joins a book club."""
    if created:
        check_and_award_club_achievements(instance.user)


@receiver(post_save, sender=BookClub)
def award_club_create_achievements(sender, instance, created, **kwargs):
    """Award achievements when a user creates a book club."""
    if created:
        check_and_award_club_achievements(instance.created_by)


@receiver(post_save, sender=ChallengeParticipant)
def award_challenge_achievements(sender, instance, created, **kwargs):
    """Award achievements when a user joins or completes a challenge."""
    user = instance.user
    if created:
        # Joined a challenge
        check_and_award_challenge_achievements(user)
    elif instance.completed:
        # Completed a challenge
        check_and_award_challenge_achievements(user)


@receiver(post_save, sender=ReadingStreak)
def award_streak_achievements(sender, instance, **kwargs):
    """Award achievements when a user's reading streak updates."""
    check_and_award_streak_achievements(instance.user)


@receiver(post_save, sender=BookActivity)
def check_activity_achievements(sender, instance, created, **kwargs):
    """
    Check for various achievements when book activity is logged.
    This handles borrow, view, and other activity types.
    """
    if created and instance.user:
        user = instance.user
        activity_type = instance.activity_type

        if activity_type == "BORROW":
            # Check borrow-related achievements
            check_and_award_borrow_achievements(user)
            check_and_award_genre_achievements(user)


@receiver(post_save, sender=CurrentlyReading)
def award_reading_achievements(sender, instance, created, **kwargs):
    """Award achievements related to reading progress."""
    if created:
        # User started reading a book
        check_all_achievements(instance.user)


# Connect signals to the app's ready() method
def connect_signals():
    """
    Explicitly connect all signals.
    Call this from apps.py ready() method.
    """
    # Signals are automatically connected via @receiver decorator
    # This function exists for explicit connection if needed
    pass
