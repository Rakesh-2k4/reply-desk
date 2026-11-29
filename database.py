import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


def get_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set in .env")
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def init_db():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS businesses (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    name TEXT NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    owner_email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS knowledge_chunks (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    source_type TEXT NOT NULL,
                    source_label TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding VECTOR(768),
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    customer_question TEXT NOT NULL,
                    ai_answer TEXT NOT NULL,
                    source_chunk_id UUID REFERENCES knowledge_chunks(id) ON DELETE SET NULL,
                    source_excerpt TEXT,
                    rating TEXT CHECK (rating IN ('good', 'bad')),
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS pending_questions (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    customer_question TEXT NOT NULL,
                    customer_email TEXT,
                    owner_reply TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    email_error TEXT,
                    retry_count INT DEFAULT 0,
                    promoted_to_brain BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS lessons (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    chat_message_id UUID UNIQUE NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
                    question_pattern TEXT NOT NULL,
                    question_embedding VECTOR(768),
                    bad_answer TEXT NOT NULL,
                    right_answer TEXT NOT NULL,
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                );
            """)
        conn.commit()
    finally:
        conn.close()
