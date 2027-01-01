# Django over FastAPI for the backend

The original project notes suggested FastAPI. We chose Django, with Django Ninja for the public API, because Products and their specs are curated by hand and every Match that is not clear-cut is made by a person, so private admin screens are a core part of the system. Django provides most of those screens, plus login, database models and migrations; with FastAPI we would have to build or assemble them.

## Considered Options

- **FastAPI**: well suited to API-only services, but the API is a small part of this project.
- **Laravel + Filament**: strong admin screens, but PHP would separate the backend from the Python tools we expect to use (Scrapy for crawling, OR-Tools for the recommender).
- **Next.js + Supabase**: quick to launch, but the crawlers and recommender would still need a second, Python codebase.

## Consequences

The compatibility engine stays plain Python with no Django imports, so it can be tested on its own and reused by the recommender.
