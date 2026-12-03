import uuid
from fastapi.testclient import TestClient
from main import app
from database import get_conn

client = TestClient(app)


def _create_temp_business(tag: str) -> tuple[str, str]:
    slug = f"test-{tag}-{uuid.uuid4().hex[:6]}"
    email = f"{slug}@example.com"
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO businesses (name, slug, owner_email, password_hash, min_match_score)
                VALUES (%s, %s, %s, 'test-hash', 0.42)
                RETURNING id;
                """,
                (f"Biz {tag}", slug, email),
            )
            bid = str(cur.fetchone()["id"])
        conn.commit()
        return bid, slug
    finally:
        conn.close()


def _cleanup_business(bid: str):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id = %s;", (bid,))
        conn.commit()
    finally:
        conn.close()


def test_bonus_a_embed_script():
    _, slug = _create_temp_business("embed")
    try:
        resp = client.get(f"/embed/{slug}.js")
        assert resp.status_code == 200
        assert f"/chat/{slug}" in resp.text
    finally:
        _cleanup_business_by_slug = slug
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE slug = %s;", (_cleanup_business_by_slug,))
        conn.commit()
        conn.close()


def test_bonus_b_match_score_threshold_column():
    bid, _ = _create_temp_business("score")
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("UPDATE businesses SET min_match_score = 0.85 WHERE id = %s;", (bid,))
            cur.execute("SELECT min_match_score FROM businesses WHERE id = %s;", (bid,))
            row = cur.fetchone()
        conn.commit()
        conn.close()
        assert float(row["min_match_score"]) == 0.85
    finally:
        _cleanup_business(bid)


def test_bonus_c_watched_url_diff_helper():
    from ai_service import compute_text_diff
    diff = compute_text_diff("Hours: 9am to 5pm", "Hours: 9am to 8pm")
    assert "8pm" in diff and "5pm" in diff


def test_bonus_d_topic_classification():
    from ai_service import classify_topic
    assert classify_topic("What is the consultation fee?") == "Pricing & Fees"
    assert classify_topic("What are your opening hours on Sunday?") == "Hours & Appointments"


def test_bonus_e_csv_export_requires_auth():
    resp = client.get("/chats/export.csv")
    assert resp.status_code == 401
