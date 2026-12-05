from collections.abc import AsyncGenerator

from pymongo import AsyncMongoClient

from app.core.config import settings

client: AsyncMongoClient | None = None


def get_client() -> AsyncMongoClient:
    global client
    if client is None:
        client = AsyncMongoClient(settings.mongodb_uri)
    return client


def get_database():
    return get_client()[settings.mongodb_db_name]


async def get_db() -> AsyncGenerator:
    # Yield the database handle. PyMongo async client manages pooling internally.
    yield get_database()


async def close_db() -> None:
    global client
    if client is not None:
        await client.close()
        client = None


async def ensure_indexes(db) -> None:
    await db.users.create_index("email", unique=True)
    await db.users.create_index("username", unique=True)
    await db.refresh_tokens.create_index("token_hash", unique=True)
    await db.refresh_tokens.create_index("user_id")
    await db.user_profiles.create_index("user_id", unique=True)
    await db.interview_sessions.create_index([("user_id", 1), ("started_at", -1)])
    await db.interview_turns.create_index([("session_id", 1), ("turn_index", 1)])
    await db.evidence_files.create_index("session_id")
    await db.vision_findings.create_index("evidence_file_id", unique=True)
    await db.interview_summaries.create_index("session_id", unique=True)
    await db.proposal_forms.create_index([("user_id", 1), ("created_at", -1)])
    await db.proposal_questions.create_index([("proposal_id", 1), ("order", 1)])
    await db.form_extractions.create_index("sha256")
