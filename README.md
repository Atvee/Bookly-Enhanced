# 📚 Bookly - Enhanced Library Management System

A comprehensive Django 6 library management application with **25+ models**, **50+ views**, and modern UI with dark mode support.

## ✨ Features

### Core Features
- 🔐 User authentication (Login, Register, Password Reset)
- 📚 Book catalog with search and filters
- 📖 Borrowing system with due dates
- 💳 QR code payment for fines
- ⭐ Book reviews and ratings

### Reading Features
- 📖 Currently Reading Tracker with progress bars
- 📋 Wishlist for books you want to read
- 🎯 Reading Goals with yearly targets
- 📝 Personal Book Notes
- 🔖 Bookmarks to save reading position
- 📊 User Statistics Dashboard
- 📚 Virtual Bookshelf visualization

### Social & Community
- 👥 Book Clubs with discussions
- 🏆 Reading Challenges with progress tracking
- 🏅 16 Achievements across 5 categories
- 🔥 Reading Streak tracking
- 📈 Community Leaderboard
- 👤 User Profiles and Following

### Discovery Features
- 🔍 Advanced Search with multiple filters
- 📚 Book Series tracking
- 🏆 Book Awards (Pulitzer, Booker, Hugo, etc.)
- 💡 Personalized Recommendations
- 💬 Quote Collection

### Admin Features
- 📥 Bulk CSV upload for books
- 🌐 Open Library API integration
- 📤 Export books (CSV/JSON)
- 📊 Admin dashboard with analytics

## 🚀 Quick Start

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/Bookly-Enhanced.git
cd Bookly-Enhanced

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: .\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run migrations
python manage.py migrate

# Seed sample data
python manage.py seed_library
python manage.py seed_sample_data
python manage.py seed_awards

# Start server
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser.

## 🔑 Test Accounts

| Role | Username | Password |
|------|----------|----------|
| Admin | `admin` | `AdminPass123!` |
| Librarian | `librarian` | `LibraryPass123!` |
| Member | `maya` | `MemberPass123!` |

## 📁 Project Structure

```
Bookly-Enhanced/
├── accounts/          # User profiles, roles, authentication
├── catalog/           # Books, reviews, clubs, challenges, achievements
├── circulation/       # Borrowing, returns, fines, payments
├── dashboards/        # Member and admin dashboards
├── templates/         # 40+ HTML templates
├── static/            # CSS (7000+ lines), JavaScript
├── library_management/# Django settings and middleware
├── manage.py
└── requirements.txt
```

## 🎨 UI Features

- 🌙 Dark mode with theme toggle
- ✨ Modern CSS with animations
- 📱 Responsive design
- 🎯 Glassmorphism effects
- 🏃 Smooth transitions

## 📊 Statistics

- **25+ Models**: Book, Author, Club, Challenge, Achievement, etc.
- **50+ Views**: Catalog, Reading, Social, Discovery
- **40+ Templates**: Responsive HTML templates
- **7000+ Lines of CSS**: Modern styling with animations
- **38 Passing Tests**: Comprehensive test coverage

## 🛠️ Management Commands

```bash
python manage.py seed_library      # Seed books and users
python manage.py seed_sample_data  # Seed clubs, challenges, achievements
python manage.py seed_awards       # Seed book awards
python manage.py fetch_covers      # Fetch book covers from Open Library
python manage.py test              # Run all tests
```

## 📝 License

MIT License - Feel free to use and modify!

---

Built with ❤️ using Django 6
