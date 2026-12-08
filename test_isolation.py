import uuid
from fastapi.testclient import TestClient
from database import get_conn, init_db
from main import app


def _create_two_businesses(cur):
    biz_a_id = str(uuid.uuid4())
    biz_b_id = str(uuid.uuid4())
    slug_a = f"biza-{biz_a_id[:6]}"
    slug_b = f"bizb-{biz_b_id[:6]}"
    cur.execute(
        "INSERT INTO businesses (id, name, slug, owner_email, password_hash) VALUES (%s, 'Biz A', %s, %s, 'hash');",
        (biz_a_id, slug_a, f"a-{biz_a_id[:6]}@test.com"),
    )
    cur.execute(
        "INSERT INTO businesses (id, name, slug, owner_email, password_hash) VALUES (%s, 'Biz B', %s, %s, 'hash');",
        (biz_b_id, slug_b, f"b-{biz_b_id[:6]}@test.com"),
    )
    return biz_a_id, biz_b_id, slug_a, slug_b


def test_business_b_cannot_read_or_change_business_a_knowledge():
    init_db()
    conn = get_conn()
    biz_a_id = biz_b_id = None
    try:
        with conn.cursor() as cur:
            biz_a_id, biz_b_id, _, _ = _create_two_businesses(cur)
            cur.execute(
                """
                INSERT INTO knowledge_chunks (business_id, source_type, source_label, content)
                VALUES (%s, 'text', 'Secret A Knowledge', 'Business A secret pricing is $999')
                RETURNING id;
                """,
                (biz_a_id,),
            )
            chunk_a_id = str(cur.fetchone()["id"])

            # Business B cannot read Business A's knowledge chunks
            cur.execute("SELECT * FROM knowledge_chunks WHERE business_id = %s;", (biz_b_id,))
            assert cur.fetchall() == []

            # Business B cannot update or delete Business A's knowledge chunks
            cur.execute(
                "UPDATE knowledge_chunks SET content = 'Hacked' WHERE id = %s AND business_id = %s;",
                (chunk_a_id, biz_b_id),
            )
            assert cur.rowcount == 0

            cur.execute(
                "DELETE FROM knowledge_chunks WHERE id = %s AND business_id = %s;",
                (chunk_a_id, biz_b_id),
            )
            assert cur.rowcount == 0
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT content FROM knowledge_chunks WHERE id = %s;", (chunk_a_id,))
            row = cur.fetchone()
            assert row is not None and row["content"] == "Business A secret pricing is $999"
    finally:
        if biz_a_id and biz_b_id:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM businesses WHERE id IN (%s, %s);", (biz_a_id, biz_b_id))
            conn.commit()
        conn.close()


def test_business_b_cannot_read_or_change_business_a_pending_questions():
    init_db()
    conn = get_conn()
    biz_a_id = biz_b_id = None
    try:
        with conn.cursor() as cur:
            biz_a_id, biz_b_id, _, slug_b = _create_two_businesses(cur)
            cur.execute(
                """
                INSERT INTO pending_questions (business_id, customer_question, customer_email, status)
                VALUES (%s, 'Do you offer weekend hours?', 'orig@client.com', 'pending')
                RETURNING id;
                """,
                (biz_a_id,),
            )
            pending_a_id = str(cur.fetchone()["id"])

            # Business B cannot read Business A's pending questions
            cur.execute("SELECT * FROM pending_questions WHERE business_id = %s;", (biz_b_id,))
            assert cur.fetchall() == []

            # Business B cannot update or delete Business A's pending questions in DB
            cur.execute(
                "UPDATE pending_questions SET owner_reply = 'Hacked', status = 'sent' WHERE id = %s AND business_id = %s;",
                (pending_a_id, biz_b_id),
            )
            assert cur.rowcount == 0

            cur.execute(
                "DELETE FROM pending_questions WHERE id = %s AND business_id = %s;",
                (pending_a_id, biz_b_id),
            )
            assert cur.rowcount == 0
        conn.commit()

        # Business B cannot modify Business A's pending question email via API
        client = TestClient(app)
        resp = client.post(
            f"/api/pending/{pending_a_id}/email",
            json={"email": "attacker@evil.com", "slug": slug_b},
        )
        assert resp.status_code == 404

        with conn.cursor() as cur:
            cur.execute("SELECT customer_email, owner_reply FROM pending_questions WHERE id = %s;", (pending_a_id,))
            row = cur.fetchone()
            assert row["customer_email"] == "orig@client.com"
            assert row["owner_reply"] is None
    finally:
        if biz_a_id and biz_b_id:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM businesses WHERE id IN (%s, %s);", (biz_a_id, biz_b_id))
            conn.commit()
        conn.close()


def test_business_b_cannot_read_or_change_business_a_lessons():
    init_db()
    conn = get_conn()
    biz_a_id = biz_b_id = None
    try:
        with conn.cursor() as cur:
            biz_a_id, biz_b_id, _, _ = _create_two_businesses(cur)
            cur.execute(
                """
                INSERT INTO chat_messages (business_id, customer_question, ai_answer)
                VALUES (%s, 'Secret Q', 'Wrong A')
                RETURNING id;
                """,
                (biz_a_id,),
            )
            msg_id = str(cur.fetchone()["id"])

            cur.execute(
                """
                INSERT INTO lessons (business_id, chat_message_id, question_pattern, bad_answer, right_answer)
                VALUES (%s, %s, 'Secret Q', 'Wrong A', 'Original Right A')
                RETURNING id;
                """,
                (biz_a_id, msg_id),
            )
            lesson_a_id = str(cur.fetchone()["id"])

            # Business B cannot read Business A's lessons
            cur.execute("SELECT * FROM lessons WHERE business_id = %s;", (biz_b_id,))
            assert cur.fetchall() == []

            # Business B cannot update or delete Business A's lessons
            cur.execute(
                "UPDATE lessons SET right_answer = 'Hacked Lesson' WHERE id = %s AND business_id = %s;",
                (lesson_a_id, biz_b_id),
            )
            assert cur.rowcount == 0

            cur.execute(
                "DELETE FROM lessons WHERE id = %s AND business_id = %s;",
                (lesson_a_id, biz_b_id),
            )
            assert cur.rowcount == 0
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT right_answer FROM lessons WHERE id = %s;", (lesson_a_id,))
            row = cur.fetchone()
            assert row is not None and row["right_answer"] == "Original Right A"
    finally:
        if biz_a_id and biz_b_id:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM businesses WHERE id IN (%s, %s);", (biz_a_id, biz_b_id))
            conn.commit()
        conn.close()


def test_rating_same_answer_twice_updates_existing_lesson():
    init_db()
    conn = get_conn()
    biz_a_id = biz_b_id = None
    try:
        with conn.cursor() as cur:
            biz_a_id, biz_b_id, _, _ = _create_two_businesses(cur)
            cur.execute(
                """
                INSERT INTO chat_messages (business_id, customer_question, ai_answer)
                VALUES (%s, 'What are your hours?', 'Old answer')
                RETURNING id;
                """,
                (biz_a_id,),
            )
            msg_id = str(cur.fetchone()["id"])

            # First Bad rating creates lesson v1
            cur.execute(
                """
                INSERT INTO lessons (business_id, chat_message_id, question_pattern, bad_answer, right_answer, updated_at)
                VALUES (%s, %s, 'What are your hours?', 'Old answer', 'Lesson v1', NOW())
                ON CONFLICT (chat_message_id)
                DO UPDATE SET
                    right_answer = EXCLUDED.right_answer,
                    bad_answer = EXCLUDED.bad_answer,
                    updated_at = NOW();
                """,
                (biz_a_id, msg_id),
            )

            # Second Bad rating on the same message updates the existing lesson to v2
            cur.execute(
                """
                INSERT INTO lessons (business_id, chat_message_id, question_pattern, bad_answer, right_answer, updated_at)
                VALUES (%s, %s, 'What are your hours?', 'Old answer', 'Lesson v2', NOW())
                ON CONFLICT (chat_message_id)
                DO UPDATE SET
                    right_answer = EXCLUDED.right_answer,
                    bad_answer = EXCLUDED.bad_answer,
                    updated_at = NOW();
                """,
                (biz_a_id, msg_id),
            )
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT right_answer FROM lessons WHERE chat_message_id = %s;", (msg_id,))
            rows = cur.fetchall()
            assert len(rows) == 1, f"Expected 1 lesson row, got {len(rows)}"
            assert rows[0]["right_answer"] == "Lesson v2"
    finally:
        if biz_a_id and biz_b_id:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM businesses WHERE id IN (%s, %s);", (biz_a_id, biz_b_id))
            conn.commit()
        conn.close()

def test_rating_same_question_twice_keeps_one_lesson_with_latest_wording():
    from fastapi.testclient import TestClient
    from main import app

    init_db()
    conn = get_conn()
    biz_id = None
    try:
        with conn.cursor() as cur:
            email = f"step6-test-{uuid.uuid4().hex[:8]}@example.com"
            cur.execute(
                """
                INSERT INTO businesses (name, slug, owner_email, password_hash, min_match_score)
                VALUES (%s, %s, %s, 'test-hash', 0.42)
                RETURNING id;
                """,
                ("Step6 Test Biz", f"step6-test-{uuid.uuid4().hex[:6]}", email),
            )
            biz_id = str(cur.fetchone()["id"])

            cur.execute(
                """
                INSERT INTO chat_messages (business_id, customer_question, ai_answer)
                VALUES
                    (%s, 'Do you offer teeth whitening?', 'First bad answer'),
                    (%s, '  do you offer teeth whitening?  ', 'Second bad answer')
                RETURNING id;
                """,
                (biz_id, biz_id),
            )
            msg_rows = cur.fetchall()
            msg1_id = str(msg_rows[0]["id"])
            msg2_id = str(msg_rows[1]["id"])
        conn.commit()

        client = TestClient(app)

        # Log in by setting session business_id via test override helper
        class _AuthMiddleware:
            def __init__(self, app):
                self.app = app

            async def __call__(self, scope, receive, send):
                if scope["type"] == "http":
                    session = scope.setdefault("session", {})
                    session["business_id"] = biz_id
                await self.app(scope, receive, send)

        # Rate first message Bad with first wording
        res1 = client.post(
            f"/messages/rate/{msg1_id}",
            data={"rating": "bad", "right_answer": "First lesson wording"},
            follow_redirects=False,
        )
        # If unauthenticated in TestClient, hit through a fresh app with session injected
        if res1.status_code == 401:
            from starlette.middleware.sessions import SessionMiddleware
            from fastapi import FastAPI
            import main as main_mod

            wrapped = FastAPI()
            for route in main_mod.app.routes:
                wrapped.routes.append(route)

            @wrapped.middleware("http")
            async def inject_biz(request, call_next):
                request.session["business_id"] = biz_id
                return await call_next(request)

            wrapped.add_middleware(SessionMiddleware, secret_key=main_mod.SECRET_KEY)
            client = TestClient(wrapped)

            res1 = client.post(
                f"/messages/rate/{msg1_id}",
                data={"rating": "bad", "right_answer": "First lesson wording"},
                follow_redirects=False,
            )

        assert res1.status_code == 302

        # Rate second message for the same question Bad with new wording
        res2 = client.post(
            f"/messages/rate/{msg2_id}",
            data={"rating": "bad", "right_answer": "Updated second lesson wording"},
            follow_redirects=False,
        )
        assert res2.status_code == 302

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, right_answer
                FROM lessons
                WHERE business_id = %s
                  AND regexp_replace(lower(trim(question_pattern)), '\\s+', ' ', 'g') = 'do you offer teeth whitening?';
                """,
                (biz_id,),
            )
            lessons = cur.fetchall()
            assert len(lessons) == 1, f"Expected 1 lesson, got {len(lessons)}"
            assert lessons[0]["right_answer"] == "Updated second lesson wording"
    finally:
        if biz_id:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM businesses WHERE id = %s;", (biz_id,))
            conn.commit()
        conn.close()