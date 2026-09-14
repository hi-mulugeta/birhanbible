@pytest.fixture(autouse=True)
def _clean_tables(engine):
    yield
    # After each test, truncate all tables
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE "
                "verse_tags, topic_verses, cross_references, "
                "commentaries, commentary_sources, authors, "
                "verses, books, translations, "
                "lectionary_readings, verses_of_day, saints, prayers, feast_days, "
                "verse_notes, highlights, reading_history, verse_comments, "
                "bookmarks, commentary_votes, audit_log, users "
                "RESTART IDENTITY CASCADE"
            )
        )
