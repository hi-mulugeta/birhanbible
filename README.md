# Catena Bible Amharic — Backend

FastAPI + SQLAlchemy 2.0 + PostgreSQL backend for the Catena Bible Amharic platform.

## Stack

| Layer      | Tech                                        |
| ---------- | ------------------------------------------- |
| Framework  | FastAPI                                     |
| ORM        | SQLAlchemy 2.0 (typed)                      |
| Migrations | Alembic                                     |
| DB         | PostgreSQL (UTF-8) + `pg_trgm` + `unaccent` |
| Auth       | JWT (python-jose) + Argon2 (pwdlib)         |
| Cache      | In-memory (Redis optional)                  |
| Python     | 3.13 (requires SQLAlchemy ≥ 2.0.31)         |

## Quick start

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.lock.txt
alembic upgrade head
python -m scripts.seed_books
python run.py
```
