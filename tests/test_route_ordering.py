"""
Regression tests for route ordering.

These catch the class of bug where a generic `{param}` route shadows
a specific literal path (e.g. `/authors` being eaten by `/authors/{slug}`).
"""


def test_outline_not_shadowed(client):
    r = client.get("/api/bible/books/matthew/outline")
    # 200 if matthew exists; 404 is fine if it doesn't, but not 422
    assert r.status_code in (200, 404), r.text
    assert r.status_code != 422


def test_navigation_not_shadowed(client):
    r = client.get("/api/bible/matthew/1/navigation")
    assert r.status_code != 422
    # 200 (book found) or 404 (book missing) are both OK


def test_context_not_shadowed(client):
    r = client.get("/api/bible/matthew/1/1/context")
    assert r.status_code != 422


def test_commentaries_authors_literal(client):
    """`/api/commentaries/authors` must NOT be parsed as `/{commentary_id}`."""
    r = client.get("/api/commentaries/authors")
    assert r.status_code in (200, 404), r.text
    assert r.status_code != 422


def test_commentaries_sources_literal(client):
    r = client.get("/api/commentaries/sources")
    assert r.status_code in (200, 404)
    assert r.status_code != 422


def test_admin_audit_literal(client):
    """`/api/admin/audit-log` must NOT be parsed as `/{something_else}`."""
    r = client.get("/api/admin/audit-log")
    # 401/403 without auth is fine; 422 means route shadowing
    assert r.status_code != 422


def test_liturgy_calendar_literal(client):
    r = client.get("/api/liturgy/calendar/2019")
    assert r.status_code != 422


def test_liturgy_prayers_literal(client):
    r = client.get("/api/liturgy/prayers")
    assert r.status_code != 422
