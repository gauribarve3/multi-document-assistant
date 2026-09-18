from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(settings.DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations():
    """
    Idempotent schema migration helper.
    Adds any new columns to existing tables without dropping data.
    New tables are created by create_all() in main.py.
    """
    with engine.connect() as conn:
        # Add user_id column to documents table if missing
        try:
            conn.execute(text("ALTER TABLE documents ADD COLUMN user_id VARCHAR(36)"))
            conn.commit()
            print("Migration: Added user_id to documents table.")
        except Exception:
            pass  # Column already exists

        # Add user_id + session_id columns to qa_citation_logs if missing
        for col in ["user_id VARCHAR(36)", "session_id VARCHAR(36)"]:
            try:
                conn.execute(text(f"ALTER TABLE qa_citation_logs ADD COLUMN {col}"))
                conn.commit()
                print(f"Migration: Added {col.split()[0]} to qa_citation_logs.")
            except Exception:
                pass

        # Add ingestion_status and ingestion_error columns to documents table
        for col_def in [
            "ingestion_status VARCHAR(20) DEFAULT 'COMPLETED'",
            "ingestion_error TEXT",
        ]:
            try:
                conn.execute(text(f"ALTER TABLE documents ADD COLUMN {col_def}"))
                conn.commit()
                col_name = col_def.split()[0]
                print(f"Migration: Added {col_name} to documents table.")
            except Exception:
                pass

        # Add password_hash column to users table (existing users created
        # before authentication was added will have no password set)
        try:
            conn.execute(text("ALTER TABLE users ADD COLUMN password_hash VARCHAR(255)"))
            conn.commit()
            print("Migration: Added password_hash to users table.")
        except Exception:
            pass

        # Add feedback column to chat_messages table
        try:
            conn.execute(text("ALTER TABLE chat_messages ADD COLUMN feedback VARCHAR(10)"))
            conn.commit()
            print("Migration: Added feedback to chat_messages table.")
        except Exception:
            pass

        # Add per-query analytics columns to qa_citation_logs
        for col_def in [
            "latency_ms FLOAT",
            "total_tokens INTEGER",
            "estimated_cost_usd FLOAT",
            "from_cache BOOLEAN DEFAULT 0",
            "llm_call_count INTEGER",
        ]:
            try:
                conn.execute(text(f"ALTER TABLE qa_citation_logs ADD COLUMN {col_def}"))
                conn.commit()
                print(f"Migration: Added {col_def.split()[0]} to qa_citation_logs table.")
            except Exception:
                pass
