import uuid
from database import get_conn, init_db


def test_business_isolation():
    init_db()
    conn = get_conn()
    biz_a_id = str(uuid.uuid4())
    biz_b_id = str(uuid.uuid4())
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO businesses (id, name, slug, owner_email, password_hash) VALUES (%s, 'Biz A', %s, %s, 'hash');",
                (biz_a_id, f"biza-{biz_a_id[:6]}", f"a-{biz_a_id[:6]}@test.com"),
            )
            cur.execute(
                "INSERT INTO businesses (id, name, slug, owner_email, password_hash) VALUES (%s, 'Biz B', %s, %s, 'hash');",
                (biz_b_id, f"bizb-{biz_b_id[:6]}", f"b-{biz_b_id[:6]}@test.com"),
            )

            cur.execute(
                "INSERT INTO knowledge_chunks (business_id, source_type, source_label, content) VALUES (%s, 'text', 'Secret A', 'Business A secret pricing is $999');",
                (biz_a_id,),
            )
            cur.execute(
                "INSERT INTO chat_messages (business_id, customer_question, ai_answer) VALUES (%s, 'Secret Q', 'Wrong A') RETURNING id;",
                (biz_a_id,),
            )
            msg_id = str(cur.fetchone()["id"])
            cur.execute(
                "INSERT INTO lessons (business_id, chat_message_id, question_pattern, bad_answer, right_answer) VALUES (%s, %s, 'Secret Q', 'Wrong A', 'Right A');",
                (biz_a_id, msg_id),
            )

            cur.execute("SELECT * FROM knowledge_chunks WHERE business_id = %s;", (biz_b_id,))
            assert cur.fetchall() == [], "Business B leaked Business A knowledge chunks!"

            cur.execute("SELECT * FROM lessons WHERE business_id = %s;", (biz_b_id,))
            assert cur.fetchall() == [], "Business B leaked Business A lessons!"

            cur.execute(
                "DELETE FROM knowledge_chunks WHERE business_id = %s AND source_label = 'Secret A';",
                (biz_b_id,),
            )
            assert cur.rowcount == 0, "Business B was able to delete Business A data!"
        conn.commit()
    finally:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id IN (%s, %s);", (biz_a_id, biz_b_id))
        conn.commit()
        conn.close()
