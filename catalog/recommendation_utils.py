"""
Book recommendation algorithm for the Bookly Library System.

This module provides personalized book recommendations based on:
- User's borrowing history
- User's ratings and reviews
- User's wishlist
- Similar users' preferences
- Popular books in user's favorite genres
"""

from django.db.models import Count, Avg, Q, F
from django.contrib.auth.models import User

from catalog.models import (
    Book,
    BookReview,
    Wishlist,
    BookLike,
    BookTagging,
    BookRecommendation,
    BookActivity,
    BookCollection,
)


def get_user_favorite_genres(user, limit=3):
    """
    Get the user's favorite genres based on borrowing history and ratings.

    Args:
        user: The user to analyze
        limit: Maximum number of genres to return

    Returns:
        list: List of genre names sorted by preference
    """
    from circulation.models import BorrowRecord

    # Get genres from borrowed books, weighted by rating if available
    borrowed_books = BorrowRecord.objects.filter(user=user).values_list(
        'book__genre', flat=True
    )

    # Get genres from highly rated reviews
    reviewed_genres = BookReview.objects.filter(
        user=user, rating__gte=4
    ).values_list('book__genre', flat=True)

    # Get genres from wishlist
    wishlist_genres = Wishlist.objects.filter(user=user).values_list(
        'book__genre', flat=True
    )

    # Combine and count
    genre_scores = {}
    for genre in borrowed_books:
        genre_scores[genre] = genre_scores.get(genre, 0) + 2  # Borrowed = 2 points
    for genre in reviewed_genres:
        genre_scores[genre] = genre_scores.get(genre, 0) + 3  # Highly rated = 3 points
    for genre in wishlist_genres:
        genre_scores[genre] = genre_scores.get(genre, 0) + 1  # Wishlist = 1 point

    # Sort by score and return top genres
    sorted_genres = sorted(genre_scores.items(), key=lambda x: x[1], reverse=True)
    return [genre for genre, score in sorted_genres[:limit]]


def get_user_favorite_authors(user, limit=5):
    """
    Get the user's favorite authors based on borrowing and ratings.

    Args:
        user: The user to analyze
        limit: Maximum number of authors to return

    Returns:
        list: List of author names sorted by preference
    """
    from circulation.models import BorrowRecord

    # Get authors from borrowed books
    borrowed_authors = BorrowRecord.objects.filter(user=user).values_list(
        'book__author', flat=True
    )

    # Get authors from highly rated reviews
    reviewed_authors = BookReview.objects.filter(
        user=user, rating__gte=4
    ).values_list('book__author', flat=True)

    # Combine and count
    author_scores = {}
    for author in borrowed_authors:
        author_scores[author] = author_scores.get(author, 0) + 1
    for author in reviewed_authors:
        author_scores[author] = author_scores.get(author, 0) + 2

    sorted_authors = sorted(author_scores.items(), key=lambda x: x[1], reverse=True)
    return [author for author, score in sorted_authors[:limit]]


def get_similar_users(user, limit=10):
    """
    Find users with similar reading preferences.

    Args:
        user: The user to find similar users for
        limit: Maximum number of similar users to return

    Returns:
        list: List of similar user IDs
    """
    from circulation.models import BorrowRecord

    # Get books the user has borrowed
    user_books = set(BorrowRecord.objects.filter(user=user).values_list(
        'book_id', flat=True
    ))

    # Get books the user has liked
    user_liked = set(BookLike.objects.filter(user=user).values_list(
        'book_id', flat=True
    ))

    # Get books the user has rated highly
    user_rated = set(BookReview.objects.filter(
        user=user, rating__gte=4
    ).values_list('book_id', flat=True))

    user_preferences = user_books | user_liked | user_rated

    if not user_preferences:
        return []

    # Find other users with overlapping preferences
    other_users = User.objects.exclude(pk=user.pk)

    similar_users = []
    for other in other_users:
        other_books = set(BorrowRecord.objects.filter(user=other).values_list(
            'book_id', flat=True
        ))
        other_liked = set(BookLike.objects.filter(user=other).values_list(
            'book_id', flat=True
        ))
        other_rated = set(BookReview.objects.filter(
            user=other, rating__gte=4
        ).values_list('book_id', flat=True))

        other_preferences = other_books | other_liked | other_rated

        # Calculate Jaccard similarity
        intersection = len(user_preferences & other_preferences)
        union = len(user_preferences | other_preferences)

        if union > 0:
            similarity = intersection / union
            if similarity > 0.1:  # At least 10% similar
                similar_users.append((other.id, similarity))

    # Sort by similarity and return top users
    similar_users.sort(key=lambda x: x[1], reverse=True)
    return [uid for uid, sim in similar_users[:limit]]


def get_recommendations_by_genre(user, limit=5):
    """
    Get book recommendations based on user's favorite genres.

    Args:
        user: The user to get recommendations for
        limit: Maximum number of recommendations

    Returns:
        QuerySet: Recommended books
    """
    from circulation.models import BorrowRecord

    favorite_genres = get_user_favorite_genres(user)

    if not favorite_genres:
        return Book.objects.none()

    # Get books user has already borrowed
    borrowed_ids = BorrowRecord.objects.filter(user=user).values_list(
        'book_id', flat=True
    )

    # Get books in favorite genres that user hasn't borrowed
    recommendations = Book.objects.filter(
        genre__in=favorite_genres,
        available_stock__gt=0,
    ).exclude(
        pk__in=borrowed_ids
    ).annotate(
        borrow_count=Count('borrow_records'),
        avg_rating=Avg('reviews__rating', filter=Q(reviews__is_public=True))
    ).order_by('-avg_rating', '-borrow_count')[:limit]

    return recommendations


def get_recommendations_by_author(user, limit=5):
    """
    Get book recommendations based on user's favorite authors.

    Args:
        user: The user to get recommendations for
        limit: Maximum number of recommendations

    Returns:
        QuerySet: Recommended books
    """
    from circulation.models import BorrowRecord

    favorite_authors = get_user_favorite_authors(user)

    if not favorite_authors:
        return Book.objects.none()

    # Get books user has already borrowed
    borrowed_ids = BorrowRecord.objects.filter(user=user).values_list(
        'book_id', flat=True
    )

    # Get books by favorite authors that user hasn't borrowed
    recommendations = Book.objects.filter(
        author__in=favorite_authors,
        available_stock__gt=0,
    ).exclude(
        pk__in=borrowed_ids
    ).annotate(
        borrow_count=Count('borrow_records'),
        avg_rating=Avg('reviews__rating', filter=Q(reviews__is_public=True))
    ).order_by('-avg_rating', '-borrow_count')[:limit]

    return recommendations


def get_recommendations_by_similar_users(user, limit=5):
    """
    Get book recommendations based on what similar users have read.

    Args:
        user: The user to get recommendations for
        limit: Maximum number of recommendations

    Returns:
        QuerySet: Recommended books
    """
    from circulation.models import BorrowRecord

    similar_user_ids = get_similar_users(user)

    if not similar_user_ids:
        return Book.objects.none()

    # Get books user has already borrowed
    borrowed_ids = set(BorrowRecord.objects.filter(user=user).values_list(
        'book_id', flat=True
    ))

    # Get popular books among similar users
    similar_books = BorrowRecord.objects.filter(
        user_id__in=similar_user_ids
    ).values('book').annotate(
        read_count=Count('book')
    ).order_by('-read_count')[:limit * 2]

    # Filter out already borrowed books
    recommended_ids = [
        item['book'] for item in similar_books
        if item['book'] not in borrowed_ids
    ][:limit]

    if not recommended_ids:
        return Book.objects.none()

    return Book.objects.filter(pk__in=recommended_ids).annotate(
        avg_rating=Avg('reviews__rating', filter=Q(reviews__is_public=True))
    )


def get_trending_books(limit=10):
    """
    Get trending books based on recent borrowing activity.

    Args:
        limit: Maximum number of books to return

    Returns:
        QuerySet: Trending books
    """
    from datetime import timedelta
    from django.utils import timezone

    # Get books borrowed in the last 30 days
    recent_date = timezone.now() - timedelta(days=30)

    trending = Book.objects.filter(
        borrow_records__borrow_date__gte=recent_date,
        available_stock__gt=0,
    ).annotate(
        recent_borrows=Count('borrow_records', filter=Q(
            borrow_records__borrow_date__gte=recent_date
        ))
    ).order_by('-recent_borrows')[:limit]

    return trending


def get_personalized_recommendations(user, limit=10):
    """
    Get personalized book recommendations for a user.
    Combines multiple recommendation strategies.

    Args:
        user: The user to get recommendations for
        limit: Maximum number of recommendations

    Returns:
        list: List of recommended books with reasons
    """
    from circulation.models import BorrowRecord

    recommendations = []
    added_ids = set()

    # Get already borrowed books
    borrowed_ids = set(BorrowRecord.objects.filter(user=user).values_list(
        'book_id', flat=True
    ))

    # 1. Recommendations by favorite authors (highest priority)
    author_recs = get_recommendations_by_author(user, limit=3)
    for book in author_recs:
        if book.id not in added_ids and book.id not in borrowed_ids:
            recommendations.append({
                'book': book,
                'reason': f"Because you enjoyed books by {book.author}",
                'score': 90
            })
            added_ids.add(book.id)

    # 2. Recommendations by favorite genres
    genre_recs = get_recommendations_by_genre(user, limit=3)
    for book in genre_recs:
        if book.id not in added_ids and book.id not in borrowed_ids:
            recommendations.append({
                'book': book,
                'reason': f"Popular in {book.genre}",
                'score': 80
            })
            added_ids.add(book.id)

    # 3. Recommendations by similar users
    similar_recs = get_recommendations_by_similar_users(user, limit=3)
    for book in similar_recs:
        if book.id not in added_ids and book.id not in borrowed_ids:
            recommendations.append({
                'book': book,
                'reason': "Readers with similar taste enjoyed this",
                'score': 70
            })
            added_ids.add(book.id)

    # 4. Fill remaining with trending books
    if len(recommendations) < limit:
        trending = get_trending_books(limit)
        for book in trending:
            if book.id not in added_ids and book.id not in borrowed_ids:
                recommendations.append({
                    'book': book,
                    'reason': "Trending now",
                    'score': 50
                })
                added_ids.add(book.id)

    # Sort by score and return top recommendations
    recommendations.sort(key=lambda x: x['score'], reverse=True)
    return recommendations[:limit]


def update_book_recommendations(book, limit=10):
    """
    Update book recommendations for a specific book.
    Called when book data changes.

    Args:
        book: The book to update recommendations for
        limit: Maximum number of recommendations to generate
    """
    # Clear existing recommendations
    BookRecommendation.objects.filter(book=book).delete()

    # Find similar books based on:
    # 1. Same genre
    # 2. Same author
    # 3. Borrowed by same users

    recommendations = []

    # Same genre books
    same_genre = Book.objects.filter(
        genre=book.genre,
        available_stock__gt=0,
    ).exclude(pk=book.pk).annotate(
        borrow_count=Count('borrow_records'),
        avg_rating=Avg('reviews__rating', filter=Q(reviews__is_public=True))
    ).order_by('-avg_rating', '-borrow_count')[:limit // 2]

    for similar in same_genre:
        recommendations.append({
            'book': similar,
            'score': 60,
            'reason': f"Same genre: {book.genre}"
        })

    # Same author books
    same_author = Book.objects.filter(
        author=book.author,
        available_stock__gt=0,
    ).exclude(pk=book.pk).annotate(
        borrow_count=Count('borrow_records'),
        avg_rating=Avg('reviews__rating', filter=Q(reviews__is_public=True))
    ).order_by('-avg_rating', '-borrow_count')[:limit // 2]

    for similar in same_author:
        recommendations.append({
            'book': similar,
            'score': 80,
            'reason': f"By the same author: {book.author}"
        })

    # Create recommendation records
    for rec in recommendations:
        BookRecommendation.objects.create(
            book=book,
            recommended_book=rec['book'],
            reason=rec['reason'],
            score=rec['score']
        )


def get_book_recommendations_for_display(book, limit=5):
    """
    Get recommended books for display on a book detail page.

    Args:
        book: The book to get recommendations for
        limit: Maximum number of recommendations

    Returns:
        QuerySet: Recommended books
    """
    # Check if we have pre-computed recommendations
    existing = BookRecommendation.objects.filter(
        book=book
    ).select_related('recommended_book').order_by('-score')[:limit]

    if existing.exists():
        return [rec.recommended_book for rec in existing]

    # Generate on-the-fly recommendations
    recommendations = []

    # Same genre
    same_genre = Book.objects.filter(
        genre=book.genre,
        available_stock__gt=0,
    ).exclude(pk=book.pk).annotate(
        avg_rating=Avg('reviews__rating', filter=Q(reviews__is_public=True))
    ).order_by('-avg_rating')[:limit]

    return list(same_genre)
