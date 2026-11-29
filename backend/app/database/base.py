import logging
from sqlalchemy.orm import declarative_base
from sqlalchemy import inspect, text

logger = logging.getLogger(__name__)

Base = declarative_base()

def auto_migrate_db(engine):
    """
    Auto-migration utility for SQLite and PostgreSQL.
    Ensures all newly declared columns in Base.metadata tables are added
    without crashing existing databases or dropping data.
    """
    try:
        Base.metadata.create_all(bind=engine)
        with engine.connect() as conn:
            inspector = inspect(conn)

            # Specific migration and column checks for farmer_profiles
            if inspector.has_table("farmer_profiles"):
                existing_cols = {c["name"] for c in inspector.get_columns("farmer_profiles")}
                farmer_cols = [
                    ("crops_data", "JSON DEFAULT '[]'"),
                    ("soil_type", "VARCHAR(50)"),
                    ("irrigation_source", "VARCHAR(50)"),
                    ("current_season", "VARCHAR(50)"),
                    ("completion_percentage", "INTEGER DEFAULT 30"),
                ]
                for col_name, col_type in farmer_cols:
                    if col_name not in existing_cols:
                        try:
                            logger.info(f"Auto-migrating: Adding column {col_name} to farmer_profiles")
                            conn.execute(text(f"ALTER TABLE farmer_profiles ADD COLUMN {col_name} {col_type}"))
                        except Exception as col_err:
                            logger.warning(f"Failed to add column {col_name} to farmer_profiles: {col_err}")

                # Backfill null values for farmer_profiles
                try:
                    conn.execute(text("""
                        UPDATE farmer_profiles SET
                            crops_data = COALESCE(crops_data, '[]'),
                            completion_percentage = COALESCE(completion_percentage, 30)
                        WHERE crops_data IS NULL OR completion_percentage IS NULL
                    """))
                except Exception as backfill_fp_err:
                    logger.warning(f"Failed to backfill farmer_profiles: {backfill_fp_err}")

            for table_name, table in Base.metadata.tables.items():
                if inspector.has_table(table_name):
                    existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
                    for col in table.columns:
                        if col.name not in existing_cols:
                            try:
                                col_type = col.type.compile(engine.dialect)
                                logger.info(f"Auto-migrating: Adding column {col.name} ({col_type}) to {table_name}")
                                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type}"))
                            except Exception as col_err:
                                logger.warning(f"Failed to add column {col.name} to {table_name}: {col_err}")

            # Specific backfill for extension_officers
            if inspector.has_table("extension_officers"):
                try:
                    conn.execute(text("""
                        UPDATE extension_officers SET
                            latitude = COALESCE(latitude, 17.9689),
                            longitude = COALESCE(longitude, 79.5941),
                            availability_status = COALESCE(availability_status, 'AVAILABLE'),
                            is_online = COALESCE(is_online, 1),
                            active_ticket_count = COALESCE(active_ticket_count, 0),
                            max_workload = COALESCE(max_workload, 20),
                            last_active_at = COALESCE(last_active_at, created_at, CURRENT_TIMESTAMP)
                        WHERE latitude IS NULL OR availability_status IS NULL OR active_ticket_count IS NULL
                    """))
                except Exception as backfill_err:
                    logger.warning(f"Failed to backfill extension_officers: {backfill_err}")

            conn.commit()
    except Exception as e:
        logger.error(f"Error during auto-migration: {e}")

