from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

is_sqlite = settings.DATABASE_URL.startswith("sqlite")

engine_kwargs = {
    "future": True,
    "pool_pre_ping": not is_sqlite,
}
if is_sqlite:
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.DATABASE_URL, **engine_kwargs)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


POSTGIS_AVAILABLE = False


def _migrate_location_columns() -> None:
    """
    Idempotently add the `locality` column to existing SQLite/PostgreSQL databases
    and migrate legacy single-field `area` locality values into (broad district `area`, exact `locality`).
    """
    from sqlalchemy import inspect
    from app.core.geo import lookup_district_for_locality, normalize_district_name

    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    for table in ("incidents", "tanker_requests"):
        if table not in table_names:
            continue
        cols = {c["name"] for c in inspector.get_columns(table)}
        if "locality" not in cols:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN locality VARCHAR(160)"))
                try:
                    conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_locality ON {table} (locality)"))
                except Exception:
                    pass

        # Backfill legacy rows where locality is NULL/empty
        with engine.begin() as conn:
            rows = conn.execute(
                text(f"SELECT id, area, locality FROM {table} WHERE locality IS NULL OR TRIM(locality) = ''")
            ).fetchall()
            for row_id, old_area, _old_loc in rows:
                area_str = (old_area or "").strip()
                if not area_str:
                    continue
                if normalize_district_name(area_str):
                    conn.execute(
                        text(f"UPDATE {table} SET locality = :loc WHERE id = :id"),
                        {"loc": area_str, "id": row_id},
                    )
                else:
                    district = lookup_district_for_locality(area_str) or area_str
                    conn.execute(
                        text(f"UPDATE {table} SET area = :area, locality = :loc WHERE id = :id"),
                        {"area": district, "loc": area_str, "id": row_id},
                    )

    # Add place_name and category mismatch audit columns to incidents if missing
    if "incidents" in table_names:
        inc_cols = {c["name"] for c in inspector.get_columns("incidents")}
        if "place_name" not in inc_cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN place_name VARCHAR(200)"))
                try:
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_incidents_place_name ON incidents (place_name)"))
                except Exception:
                    pass

        mismatch_specs = [
            ("citizen_category", "VARCHAR(40)"),
            ("category_mismatch", "BOOLEAN DEFAULT 0"),
            ("category_mismatch_status", "VARCHAR(32) DEFAULT 'not_evaluated'"),
            ("category_review_decision", "VARCHAR(32)"),
            ("category_reviewed_by", "VARCHAR(120)"),
            ("category_reviewed_at", "DATETIME"),
            ("category_review_note", "TEXT"),
        ]
        for col_name, col_type in mismatch_specs:
            if col_name not in inc_cols:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE incidents ADD COLUMN {col_name} {col_type}"))

        # Backfill citizen_category for existing rows so legacy records preserve original category
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE incidents SET citizen_category = category "
                    "WHERE citizen_category IS NULL OR TRIM(citizen_category) = ''"
                )
            )
            # Compute mismatch flag for existing rows that already have a Gemini Vision analysis
            if "ai_analyses" in table_names:
                existing = conn.execute(
                    text(
                        """
                        SELECT i.id, i.citizen_category, a.ai_source, a.analysis_mode, a.detected_category
                        FROM incidents i
                        JOIN ai_analyses a ON a.incident_id = i.id
                        WHERE i.category_review_decision IS NULL
                          AND (i.category_mismatch_status IS NULL OR i.category_mismatch_status = 'not_evaluated')
                        """
                    )
                ).fetchall()
                for inc_id, cit_cat, ai_src, a_mode, ai_cat in existing:
                    if ai_src == "gemini" and (a_mode or "image") != "text_only":
                        is_mm = (cit_cat or "").strip().lower() != (ai_cat or "").strip().lower()
                        conn.execute(
                            text(
                                "UPDATE incidents SET category_mismatch = :mm, category_mismatch_status = :st WHERE id = :id"
                            ),
                            {
                                "mm": 1 if is_mm else 0,
                                "st": "mismatch_pending" if is_mm else "matched",
                                "id": inc_id,
                            },
                        )

    # Add video/multimodal metadata columns to ai_analyses if missing
    if "ai_analyses" in table_names:
        ai_cols = {c["name"] for c in inspector.get_columns("ai_analyses")}
        add_specs = [
            ("analysis_mode", "VARCHAR(32) DEFAULT 'image'"),
            ("analysis_status", "VARCHAR(24) DEFAULT 'succeeded'"),
            ("subcategory", "VARCHAR(80)"),
            ("frames_analyzed", "INTEGER"),
            ("video_duration_seconds", "FLOAT"),
        ]
        for col_name, col_type in add_specs:
            if col_name not in ai_cols:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE ai_analyses ADD COLUMN {col_name} {col_type}"))

    # Backfill existing single photo_filename entries into incident_attachments (idempotent)
    inspector = inspect(engine)
    if "incidents" in inspector.get_table_names() and "incident_attachments" in inspector.get_table_names():
        from app.core.config import get_settings
        upload_dir = get_settings().upload_path
        with engine.begin() as conn:
            legacy_rows = conn.execute(
                text(
                    """
                    SELECT i.id, i.photo_filename, i.photo_mime_type, i.created_at
                    FROM incidents i
                    WHERE i.photo_filename IS NOT NULL AND TRIM(i.photo_filename) != ''
                      AND NOT EXISTS (
                          SELECT 1 FROM incident_attachments a WHERE a.incident_id = i.id
                      )
                    """
                )
            ).fetchall()
            for inc_id, fname, mime, created_at in legacy_rows:
                fpath = upload_dir / fname
                fsize = fpath.stat().st_size if fpath.exists() else 0
                conn.execute(
                    text(
                        """
                        INSERT INTO incident_attachments
                            (incident_id, attachment_type, file_path, original_filename, file_size_bytes, mime_type, created_at)
                        VALUES
                            (:incident_id, 'image', :file_path, :orig, :fsize, :mime, :created_at)
                        """
                    ),
                    {
                        "incident_id": inc_id,
                        "file_path": fname,
                        "orig": fname,
                        "fsize": fsize,
                        "mime": mime or "image/jpeg",
                        "created_at": created_at,
                    },
                )


def init_db() -> None:
    """Create tables and enable PostGIS geospatial column/index when running on PostgreSQL+PostGIS."""
    global POSTGIS_AVAILABLE
    from app.db import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_location_columns()

    if not is_sqlite and settings.DATABASE_URL.startswith("postgresql"):
        try:
            with engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
                conn.execute(
                    text(
                        """
                        DO $$
                        BEGIN
                            IF NOT EXISTS (
                                SELECT 1 FROM information_schema.columns
                                WHERE table_name='incidents' AND column_name='geom'
                            ) THEN
                                ALTER TABLE incidents ADD COLUMN geom geography(POINT, 4326);
                            END IF;
                        END $$;
                        """
                    )
                )
                conn.execute(
                    text(
                        "UPDATE incidents SET geom = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography "
                        "WHERE geom IS NULL"
                    )
                )
                conn.execute(
                    text("CREATE INDEX IF NOT EXISTS idx_incidents_geom ON incidents USING GIST (geom)")
                )
            POSTGIS_AVAILABLE = True
        except Exception:
            POSTGIS_AVAILABLE = False


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
