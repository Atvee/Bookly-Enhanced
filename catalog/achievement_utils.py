"""
Achievement earning logic for the Bookly Library System.

This module contains functions to check and award achievements
automatically based on user actions.
"""

from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Count, Q

from catalog.models import (
    Achievement,
    UserAchievement,
    BookReview,
    Wishlist,
    BookClubMembership,
    ChallengeParticipant,
    ReadingStreak,
    BookActivity,
    CurrentlyReading,
)


def award_achievement(user, achievement_slug, request=None):
    """
    Award an achievement to a user if they don't already have it.

    Args:
        user: The user to award the achievement to
        achievement_slug: The slug of the achievement to award
        request: Optional request object for adding messages

    Returns:
        tuple: (awarded: bool, achievement: Achievement or None, new_points: int)
    """
    try:
        achievement = Achievement.objects.get(slug=achievement_slug, is_active=True)
    except Achievement.DoesNotExist:
        return False, None, 0

    # Check if user already has this achievement
    if UserAchievement.objects.filter(user=user, achievement=achievement).exists():
        return False, achievement, 0

    # Award the achievement
    user_achievement = UserAchievement.objects.create(
        user=user,
        achievement=achievement,
        metadata={"auto_awarded": True}
    )

    # Add success message if request is provided
    if request:
        messages.success(
            request,
            f"🏆 Achievement Unlocked: {achievement.name}! (+{achievement.points} points)"
        )

    return True, achievement, achievement.points


def check_and_award_borrow_achievements(user, request=None):
    """Check and award achievements related to borrowing books."""
    from circulation.models import BorrowRecord

    awarded = []
    total_borrows = BorrowRecord.objects.filter(user=user).count()

    # First Steps - Borrow first book
    if total_borrows >= 1:
        was_awarded, achievement, points = award_achievement(user, "first-steps", request)
        if was_awarded:
            awarded.append(achievement)

    # Bookworm - Borrow 10 books
    if total_borrows >= 10:
        was_awarded, achievement, points = award_achievement(user, "bookworm", request)
        if was_awarded:
            awarded.append(achievement)

    # Library Champion - Borrow 50 books
    if total_borrows >= 50:
        was_awarded, achievement, points = award_achievement(user, "library-champion", request)
        if was_awarded:
            awarded.append(achievement)

    # Century Club - Read 100 books (based on returned books)
    returned_books = BorrowRecord.objects.filter(user=user, status=BorrowRecord.Status.RETURNED).count()
    if returned_books >= 100:
        was_awarded, achievement, points = award_achievement(user, "century-club", request)
        if was_awarded:
            awarded.append(achievement)

    return awarded


def check_and_award_review_achievements(user, request=None):
    """Check and award achievements related to writing reviews."""
    awarded = []
    review_count = BookReview.objects.filter(user=user).count()

    # Reviewer - Write first review
    if review_count >= 1:
        was_awarded, achievement, points = award_achievement(user, "reviewer", request)
        if was_awarded:
            awarded.append(achievement)

    # Critic - Write 10 reviews
    if review_count >= 10:
        was_awarded, achievement, points = award_achievement(user, "critic", request)
        if was_awarded:
            awarded.append(achievement)

    return awarded


def check_and_award_genre_achievements(user, request=None):
    """Check and award achievements related to reading diverse genres."""
    from circulation.models import BorrowRecord

    awarded = []

    # Get distinct genres from user's borrowed books
    genres_read = BorrowRecord.objects.filter(user=user).values_list(
        'book__genre', flat=True
    ).distinct().count()

    # Genre Explorer - Read from 5 different genres
    if genres_read >= 5:
        was_awarded, achievement, points = award_achievement(user, "genre-explorer", request)
        if was_awarded:
            awarded.append(achievement)

    return awarded


def check_and_award_wishlist_achievements(user, request=None):
    """Check and award achievements related to wishlist."""
    awarded = []
    wishlist_count = Wishlist.objects.filter(user=user).count()

    # Wishlist Builder - Add 10 books to wishlist
    if wishlist_count >= 10:
        was_awarded, achievement, points = award_achievement(user, "wishlist-builder", request)
        if was_awarded:
            awarded.append(achievement)

    return awarded


def check_and_award_club_achievements(user, request=None):
    """Check and award achievements related to book clubs."""
    awarded = []

    # Check if user has joined any club
    club_count = BookClubMembership.objects.filter(user=user).count()

    # Social Butterfly - Join first club
    if club_count >= 1:
        was_awarded, achievement, points = award_achievement(user, "social-butterfly", request)
        if was_awarded:
            awarded.append(achievement)

    # Check if user has created any club
    from catalog.models import BookClub
    created_clubs = BookClub.objects.filter(created_by=user).count()

    # Club Leader - Create a book club
    if created_clubs >= 1:
        was_awarded, achievement, points = award_achievement(user, "club-leader", request)
        if was_awarded:
            awarded.append(achievement)

    return awarded


def check_and_award_challenge_achievements(user, request=None):
    """Check and award achievements related to reading challenges."""
    awarded = []

    # Check if user has joined any challenge
    challenge_count = ChallengeParticipant.objects.filter(user=user).count()

    # Challenge Accepted - Join first challenge
    if challenge_count >= 1:
        was_awarded, achievement, points = award_achievement(user, "challenge-accepted", request)
        if was_awarded:
            awarded.append(achievement)

    # Check if user has completed any challenge
    completed_count = ChallengeParticipant.objects.filter(user=user, completed=True).count()

    # Challenge Champion - Complete a reading challenge
    if completed_count >= 1:
        was_awarded, achievement, points = award_achievement(user, "challenge-champion", request)
        if was_awarded:
            awarded.append(achievement)

    return awarded


def check_and_award_streak_achievements(user, request=None):
    """Check and award achievements related to reading streaks."""
    awarded = []

    try:
        streak = user.reading_streak
    except ReadingStreak.DoesNotExist:
        return awarded

    # Reading Streak - 7 consecutive days
    if streak.current_streak >= 7:
        was_awarded, achievement, points = award_achievement(user, "reading-streak", request)
        if was_awarded:
            awarded.append(achievement)

    # Marathon Reader - 30 consecutive days
    if streak.current_streak >= 30:
        was_awarded, achievement, points = award_achievement(user, "marathon-reader", request)
        if was_awarded:
            awarded.append(achievement)

    return awarded


def check_and_award_time_based_achievements(user, request=None):
    """Check and award time-based achievements (Early Bird, Night Owl)."""
    from datetime import datetime
    from django.utils import timezone

    awarded = []

    # Check recent reading sessions or activities
    recent_activities = BookActivity.objects.filter(
        user=user,
        activity_type__in=["BORROW", "VIEW"]
    ).order_by('-created_at')[:10]

    for activity in recent_activities:
        hour = activity.created_at.hour

        # Early Bird - Activity before 7 AM
        if hour < 7:
            was_awarded, achievement, points = award_achievement(user, "early-bird", request)
            if was_awarded:
                awarded.append(achievement)
                break

        # Night Owl - Activity past midnight
        if hour >= 0 and hour < 5:
            was_awarded, achievement, points = award_achievement(user, "night-owl", request)
            if was_awarded:
                awarded.append(achievement)
                break

    return awarded


def check_all_achievements(user, request=None):
    """
    Check all possible achievements for a user.
    Called after any user action that might trigger achievements.

    Returns:
        list: List of newly awarded achievements
    """
    all_awarded = []

    all_awarded.extend(check_and_award_borrow_achievements(user, request))
    all_awarded.extend(check_and_award_review_achievements(user, request))
    all_awarded.extend(check_and_award_genre_achievements(user, request))
    all_awarded.extend(check_and_award_wishlist_achievements(user, request))
    all_awarded.extend(check_and_award_club_achievements(user, request))
    all_awarded.extend(check_and_award_challenge_achievements(user, request))
    all_awarded.extend(check_and_award_streak_achievements(user, request))
    all_awarded.extend(check_and_award_time_based_achievements(user, request))

    return all_awarded


def get_user_total_points(user):
    """Get the total achievement points for a user."""
    from django.db.models import Sum

    result = UserAchievement.objects.filter(user=user).aggregate(
        total=Sum('achievement__points')
    )
    return result['total'] or 0


def get_leaderboard(limit=10):
    """
    Get the leaderboard with top users by achievement points.

    Returns:
        list: List of tuples (user, total_points, achievements_count)
    """
    leaderboard = []

    users = User.objects.filter(
        achievements__isnull=False
    ).distinct()

    for user in users:
        points = get_user_total_points(user)
        count = UserAchievement.objects.filter(user=user).count()
        leaderboard.append((user, points, count))

    # Sort by points descending
    leaderboard.sort(key=lambda x: x[1], reverse=True)

    return leaderboard[:limit]


def get_streak_leaderboard(limit=10):
    """
    Get the leaderboard with top users by reading streak.

    Returns:
        list: List of tuples (user, current_streak, longest_streak)
    """
    streaks = ReadingStreak.objects.select_related('user').order_by('-current_streak')[:limit]

    return [
        (streak.user, streak.current_streak, streak.longest_streak)
        for streak in streaks
    ]
