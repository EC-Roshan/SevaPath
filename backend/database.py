import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool
from config import DATABASE_URL

db_url = DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

connect_args = {}
engine_kwargs = {}
if db_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    engine_kwargs["pool_pre_ping"] = True
    if "psycopg" in db_url and ":6543" in db_url:
        # Disable server-side prepared statements for Supabase Transaction Pooler (port 6543)
        connect_args["prepare_threshold"] = None
    if os.getenv("VERCEL"):
        # Close connections immediately on serverless to avoid Supabase session limits
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs["pool_size"] = 2
        engine_kwargs["max_overflow"] = 3

engine = create_engine(db_url, connect_args=connect_args, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

