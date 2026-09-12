# Catena Bible Amharic — Backend

FastAPI + SQLAlchemy 2.0 + PostgreSQL backend for the Catena Bible Amharic application.

## Stack

| Layer      | Tech                                    |
| ---------- | --------------------------------------- |
| Framework  | FastAPI 0.109                           |
| ORM        | SQLAlchemy 2.0                          |
| Migrations | Alembic                                 |
| DB         | PostgreSQL (UTF-8, `pg_trgm` extension) |
| Auth       | JWT (python-jose) + bcrypt (passlib)    |
| Cache      | In-memory / Redis (configurable)        |

## Roles

| Role          | Can                                                  |
| ------------- | ---------------------------------------------------- |
| `reader`      | Read, bookmark, (future: notes, highlights)          |
| `contributor` | + Create/update/delete verses, authors, commentaries |
| `admin`       | + Create/update/delete translations, books           |

Promote a user:

```bash
python -m scripts.make_admin user@example.com admin
```
