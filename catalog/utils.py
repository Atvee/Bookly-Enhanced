"""Utility functions for the catalog app."""

import logging
import urllib.request
import os
from django.conf import settings
from django.core.files import File
from django.core.files.temp import NamedTemporaryFile

logger = logging.getLogger(__name__)


def fetch_cover_from_open_library(book):
    """
    Fetch book cover from Open Library API.
    
    Open Library provides cover images via ISBN.
    URL format: https://covers.openlibrary.org/b/isbn/{ISBN}-L.jpg
    
    Returns True if cover was fetched successfully, False otherwise.
    """
    if not book.isbn:
        logger.warning(f"Book '{book.title}' has no ISBN, cannot fetch cover.")
        return False
    
    if book.cover_image:
        logger.info(f"Book '{book.title}' already has a cover image.")
        return False
    
    # Try Open Library covers API
    cover_url = f"https://covers.openlibrary.org/b/isbn/{book.isbn}-L.jpg"
    
    try:
        result = urllib.request.urlopen(cover_url, timeout=10)
        if result.status == 200:
            # Check if the image is valid (not the 1x1 placeholder)
            content = result.read()
            if len(content) < 1000:  # Likely a placeholder or error
                logger.warning(f"Book '{book.title}': Received placeholder image from Open Library")
                return False
            
            # Save to temporary file
            img_temp = NamedTemporaryFile(delete=True)
            img_temp.write(content)
            img_temp.flush()
            
            # Save to book's cover_image field
            book.cover_image.save(
                f"cover_{book.isbn}.jpg",
                File(img_temp),
                save=True
            )
            logger.info(f"Successfully fetched cover for '{book.title}' from Open Library")
            return True
    except urllib.error.HTTPError as e:
        logger.warning(f"HTTP error fetching cover for '{book.title}': {e.code}")
    except urllib.error.URLError as e:
        logger.error(f"URL error fetching cover for '{book.title}': {e.reason}")
    except Exception as e:
        logger.error(f"Error fetching cover for '{book.title}': {str(e)}")
    
    return False


def fetch_book_info_from_open_library(isbn):
    """
    Fetch book information from Open Library API.
    
    Returns a dict with book info or None if not found.
    """
    import json
    
    if not isbn:
        return None
    
    url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
    
    try:
        result = urllib.request.urlopen(url, timeout=10)
        if result.status == 200:
            data = json.loads(result.read().decode('utf-8'))
            key = f"ISBN:{isbn}"
            if key in data:
                book_data = data[key]
                info = {
                    'title': book_data.get('title'),
                    'authors': [a.get('name') for a in book_data.get('authors', [])],
                    'publisher': book_data.get('publishers', [{}])[0].get('name') if book_data.get('publishers') else None,
                    'publication_year': book_data.get('publish_date', '')[:4] if book_data.get('publish_date') else None,
                    'cover_url': book_data.get('cover', {}).get('large'),
                    'pages': book_data.get('number_of_pages'),
                    'url': book_data.get('url'),
                }
                return info
    except Exception as e:
        logger.error(f"Error fetching book info for ISBN {isbn}: {str(e)}")
    
    return None


def search_open_library(query, limit=10):
    """
    Search Open Library for books.
    
    Returns a list of book dicts.
    """
    import json
    from urllib.parse import quote
    
    if not query:
        return []
    
    url = f"https://openlibrary.org/search.json?q={quote(query)}&limit={limit}"
    
    try:
        result = urllib.request.urlopen(url, timeout=10)
        if result.status == 200:
            data = json.loads(result.read().decode('utf-8'))
            books = []
            for doc in data.get('docs', []):
                book = {
                    'title': doc.get('title'),
                    'authors': doc.get('author_name', []),
                    'isbn': doc.get('isbn', [None])[0] if doc.get('isbn') else None,
                    'publisher': doc.get('publisher', [None])[0] if doc.get('publisher') else None,
                    'publication_year': doc.get('first_publish_year'),
                    'cover_id': doc.get('cover_i'),
                    'cover_url': f"https://covers.openlibrary.org/b/id/{doc.get('cover_i')}-L.jpg" if doc.get('cover_i') else None,
                    'open_library_id': doc.get('key'),
                }
                books.append(book)
            return books
    except Exception as e:
        logger.error(f"Error searching Open Library: {str(e)}")
    
    return []
