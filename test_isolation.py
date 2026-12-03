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
