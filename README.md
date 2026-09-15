# Catena Bible Amharic — Backend

FastAPI + SQLAlchemy 2.0 + PostgreSQL backend for the Catena Bible Amharic
platform. Bible reader, Church Fathers commentary, user content, liturgy.

## Quick start (Docker)

`````bash
git clone <repo>
cd catena-backend
cp .env.example .env       # then edit POSTGRES_PASSWORD and JWT_SECRET_KEY
docker compose up --build
Then:

API: http://localhost:8000

Docs: http://localhost:8000/apidocs

Metrics: http://localhost:8000/metrics

Optional DB UI: docker compose --profile tools up -d → http://localhost:8080

Seed the Docker DB:

bash
docker compose exec api python -m scripts.seed_books
Stop:

bash
docker compose down           # keep volumes (DB data persists)
docker compose down -v        # wipe everything (fresh start)
Quick start (local, no Docker)
Requires Python 3.12+, PostgreSQL 16+ with pg_trgm and unaccent.

bash
python -m venv venv
source venv/bin/activate         # or venv\Scripts\Activate.ps1 on Windows
pip install -r requirements.txt

# configure .env — point DATABASE_URL at your local Postgres
alembic upgrade head
python -m scripts.seed_books
python run.py                    # http://localhost:8000
Stack
Layer	Tech
Framework	FastAPI
ORM	SQLAlchemy 2.0
Migrations	Alembic
DB	PostgreSQL 16 + pg_trgm
Cache	Redis (or in-memory)
Auth	JWT + Argon2 (pwdlib)
Metrics	Prometheus
Container	Docker + Docker Compose
Roles
Role	Capabilities
reader	Read, bookmark, note, highlight, comment
contributor	+ create/update verses, authors, sources, commentaries, liturgy
admin	+ create/update translations, books; view audit log
Promote:

bash
docker compose exec api python -m scripts.make_admin user@example.com admin
Response envelope
Success:

json
{ "data": { ... } }
Paginated:

json
{ "data": [ ... ], "meta": { "page": 1, "per_page": 20, "total": 81, "pages": 5 } }
Error:

json
{
  "error": {
    "code": "http_error",
    "message_am": "…",
    "message_en": "…",
    "request_id": "…"
  }
}
Endpoint map
See /apidocs for the full list with examples. Groups:

Bible — books, chapters, verses, ranges, navigation, context

Commentaries — verse-centric, author-centric, source-centric

Comments — user comments + replies, moderation

Discovery — cross-references, topics, tags

Liturgy — daily readings, saints, feast days, fasting, prayers

Search — unified + scoped + autocomplete

Auth — register, login, refresh, me

Users — bookmarks, notes, highlights, history, stats

**Admin · *** — role-gated CRUD for every content type

Project layout
text
app/
├── main.py                 # FastAPI app factory
├── core/                   # config, security, cache, deps, middleware, errors
├── db/                     # Base, session, get_db
├── models/                 # SQLAlchemy models
├── schemas/                # Pydantic v2 schemas
├── services/               # audit writer
├── utils/                  # amharic, book_resolver, verse_ref, ethiopian_calendar
└── api/
    ├── router.py           # /api aggregator
    └── v1/
        ├── bible.py
        ├── commentaries.py
        ├── commentaries_discovery.py
        ├── comments.py
        ├── discovery.py
        ├── liturgy.py
        ├── search.py
        ├── auth.py
        ├── users.py
        └── admin/          # admin CRUD by resource
scripts/                    # seed_books, import_bible_am, import_catena_am, make_admin, docker-entrypoint.sh
alembic/                    # migrations
tests/                      # pytest suite
Migrations
bash
# after changing a model
docker compose exec api alembic revision --autogenerate -m "message"
docker compose exec api alembic upgrade head
Tests
bash
# inside Docker
docker compose exec api pytest tests/ -v

# or locally
pytest tests/ -v --cov=app
Backup
Host-side:

bash
docker compose exec db pg_dump -U postgres catenabible_am > backups/$(date +%Y%m%d).sql
Importing content
Bible (verse-by-verse JSON):

bash
docker compose exec api python -m scripts.import_bible_am data/amharic_bible_1954.json
Catena (authors + sources + commentaries):

bash
docker compose exec api python -m scripts.import_catena_am data/amharic_catena.json
Both scripts are idempotent — re-running them updates existing rows.

Roadmap
✅ Phase A — Foundation hardening

✅ Phase B — Admin CRUD + audit log

✅ Phase C — User features (notes, highlights, history, stats)

✅ Phase D — Community (votes, comments)

✅ Phase E — Discovery (cross-refs, topics, tags, search)

✅ Phase F — Liturgy (readings, saints, feasts, fasting, prayers)

✅ Phase G — Observability (metrics, tests)

✅ Phase H — Docker deployment

🟡 Phase I — Polish + content import

text

---

## 📄 5. `CONTRIBUTING.md`

Create at repo root:

```markdown
# Contributing

## Setup

1. Install Docker Desktop (Windows/macOS) or Docker Engine + Compose (Linux).
2. `cp .env.example .env` — set `POSTGRES_PASSWORD` and `JWT_SECRET_KEY`.
3. `docker compose up --build`.
4. `docker compose exec api python -m scripts.seed_books`.

## Daily workflow

| Task | Command |
|---|---|
| Start the stack | `docker compose up -d` |
| Stop | `docker compose down` |
| Tail logs | `docker compose logs -f api` |
| Rebuild after dependency change | `docker compose up -d --build api` |
| Shell into API | `docker compose exec api bash` |
| Run tests | `docker compose exec api pytest tests/ -v` |
| Apply migrations | `docker compose exec api alembic upgrade head` |

## Making changes

1. Branch: `git checkout -b feature/my-change`
2. Edit code.
3. If you changed a model, generate a migration:
   ```bash
   docker compose exec api alembic revision --autogenerate -m "my change"
   docker compose exec api alembic upgrade head
Run tests: docker compose exec api pytest tests/ -v

Commit and push.

Open a PR.

Coding conventions
Python 3.12, FastAPI, SQLAlchemy 2.0 style (typed), Pydantic v2.

Line length 100 (ruff + black).

Shell scripts must have LF endings (see .gitattributes).

Never commit .env, backups/, or anything in .gitignore.

Tests
Add a test whenever you:

Fix a bug (regression test)

Add an endpoint (contract test)

Touch anything in app/utils/ (unit test)

Coverage target: 70%+.

Database changes
Every model change requires a migration.

Migrations must be reversible (downgrade() implemented).

Never edit a migration that's already been applied anywhere but your local DB.

text

---

## 📄 6. `docs/API_EXAMPLES.md`

Create the folder `docs/` and this file:

````markdown
# API Examples

Copy-paste examples for the most common flows.

Base URL: `http://localhost:8000`

## Register and log in

```bash
curl -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"me@example.com","username":"me","password":"secret123"}'
Response:

json
{ "data": { "user": { ... }, "access_token": "...", "refresh_token": "..." } }
Save the token:

bash
TOKEN="<paste access_token here>"
Read a chapter
bash
curl "http://localhost:8000/api/bible/matthew/1"
curl "http://localhost:8000/api/bible/ማቴዎስ/1"    # Amharic name works too
curl "http://localhost:8000/api/bible/matthew/1/1-5"
Commentaries
bash
# by numeric id
curl "http://localhost:8000/api/commentaries/verse/1"

# by human-readable reference
curl "http://localhost:8000/api/commentaries/matthew/1/1"
Search
bash
curl "http://localhost:8000/api/search?q=ኢየሱስ&highlight=true"
curl "http://localhost:8000/api/search/verses?q=ኢየሱስ&testament=NT"
curl "http://localhost:8000/api/search/suggest?q=ማ"
Bookmarks (authenticated)
bash
curl -X POST http://localhost:8000/api/users/me/bookmarks \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"verse_id":1,"note_am":"my favorite verse"}'
Notes
bash
curl -X POST http://localhost:8000/api/users/me/notes \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"verse_id":1,"content_am":"ይህ ጥቅስ ስለ ኢየሱስ ይናገራል።"}'
Liturgy
bash
curl "http://localhost:8000/api/liturgy/daily"
curl "http://localhost:8000/api/liturgy/saints/today"
curl "http://localhost:8000/api/liturgy/fasting/today"
curl "http://localhost:8000/api/liturgy/prayers"
Admin (as admin)
bash
curl -X POST http://localhost:8000/api/admin/translations \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -d '{"code":"TEST","name_am":"የሙከራ","name_en":"Test"}'
Audit log
bash
curl -H "Authorization: Bearer $ADMIN_TOKEN" \
  "http://localhost:8000/api/admin/audit-log?per_page=20"
text

---

## 📄 7. `CHANGELOG.md`

```markdown
# Changelog

## [1.0.0] — 2026-09-14

First complete release.

### Added
- Bible reader: books, chapters, verses, ranges, navigation, context
- Amharic-aware search (FTS + trigram, with autocomplete)
- Catena: authors, sources, commentaries, votes
- User content: bookmarks, notes, highlights, reading history, stats
- Community: verse comments + replies, moderation queue
- Discovery: cross-references, topics, tags
- Liturgy: daily readings, saints, feast days, fasting, prayers
- Ethiopian calendar utility (custom, no external deps)
- Role-based auth (`reader` / `contributor` / `admin`)
- Admin CRUD for every content type + audit log
- Response envelope + bilingual error messages
- Request IDs, structured JSON logging, security headers, rate limiting
- Prometheus metrics at `/metrics`
- Docker + Docker Compose (self-contained stack)
- Pytest suite + GitHub Actions CI

### Notes
- Ethiopian calendar utility is custom; verified by round-trip tests.
- Docker stack is fully isolated — no dependency on the host Postgres.
`````

---

## ✅ Final verification

Restart everything:

```powershell
docker compose down
docker compose up --build
```

Then check:

```powershell
curl.exe http://localhost:8000/
```

You should see the landing page HTML with the four links.

```powershell
curl.exe http://localhost:8000/apidocs
```

Swagger UI should now show rich descriptions for every tag and most endpoints.

```powershell
curl.exe http://localhost:8000/redoc
```

ReDoc should render the same spec in a different layout.

```powershell
curl.exe http://localhost:8000/api/bible/books
```

Should still work as before.

```powershell
curl.exe http://localhost:8000/metrics
```

Metrics still flowing.

---

## 📋 Report back with

1. Output of:

   ```powershell
   curl.exe -s http://localhost:8000/ | Select-Object -First 5
   ```

   (Just a couple of lines from the landing page.)

2. Confirmation that `http://localhost:8000/apidocs` shows your new tag descriptions.

3. Output of:

   ```powershell
   docker compose exec api pytest tests/ -v
   ```

   (Summary line.)

4. Any error — paste the traceback.

Once those are green, you have a **complete, documented, containerized, tested, self-contained Amharic Bible study platform**. That's the finish line for the roadmap we set out.

If you want to keep going after this, here's what's next on the horizon — not required, but worth thinking about:

- **Real content** — importing the full Amharic Bible and a meaningful slice of the catena (this is the highest-leverage work left)
- **Frontend** — the React app that actually consumes all of this
- **Deployment** — pushing to a real server (Fly.io, Railway, a VPS with Coolify, etc.)
- **Search upgrades** — phonetic Amharic search, highlighting in results
- **Mobile** — a thin native wrapper or PWA
