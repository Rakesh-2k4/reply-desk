import os
import re
import uuid
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from passlib.context import CryptContext
from dotenv import load_dotenv

from database import get_conn, init_db
from ai_service import (
    get_embedding,
    vector_literal,
    chunk_text,
    fetch_url_text,
    generate_grounded_answer,
    FALLBACK_REPLY,
)
from email_service import send_customer_email

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY or not SECRET_KEY.strip():
    raise RuntimeError("SECRET_KEY environment variable is required and cannot be empty.")

app = FastAPI(title="Reply Desk")
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)
templates = Jinja2Templates(directory="templates")
pwd_ctx = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


@app.on_event("startup")
def on_startup():
    init_db()


def slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "business"
    return f"{base}-{uuid.uuid4().hex[:4]}"


def get_current_business(request: Request):
    biz_id = request.session.get("business_id")
    if not biz_id:
        return None
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, slug, owner_email FROM businesses WHERE id = %s;", (biz_id,))
            return cur.fetchone()
    finally:
        conn.close()


# -------------------- AUTH ROUTES --------------------

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    if get_current_business(request):
        return RedirectResponse("/dashboard", status_code=302)
    return templates.TemplateResponse(request, "login.html", {"error": None})


@app.post("/signup")
def signup(
    request: Request,
    business_name: str = Form(...),
    owner_email: str = Form(...),
    password: str = Form(...),
):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM businesses WHERE owner_email = %s;", (owner_email.strip().lower(),))
            if cur.fetchone():
                return templates.TemplateResponse(request, "login.html", {"error": "Email already registered. Please log in."})
            slug = slugify(business_name)
            pw_hash = pwd_ctx.hash(password)
            cur.execute(
                """
                INSERT INTO businesses (name, slug, owner_email, password_hash)
                VALUES (%s, %s, %s, %s)
                RETURNING id;
                """,
                (business_name.strip(), slug, owner_email.strip().lower(), pw_hash),
            )
            new_id = str(cur.fetchone()["id"])
        conn.commit()
        request.session["business_id"] = new_id
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/login")
def login(request: Request, owner_email: str = Form(...), password: str = Form(...)):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, password_hash FROM businesses WHERE owner_email = %s;",
                (owner_email.strip().lower(),),
            )
            biz = cur.fetchone()
        if not biz or not pwd_ctx.verify(password, biz["password_hash"]):
            return templates.TemplateResponse(request, "login.html", {"error": "Invalid email or password."})
        request.session["business_id"] = str(biz["id"])
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=302)


# -------------------- OWNER DASHBOARD & KNOWLEDGE BRAIN --------------------

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    biz = get_current_business(request)
    if not biz:
        return RedirectResponse("/", status_code=302)

    bid = str(biz["id"])
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, source_type, source_label, content, created_at FROM knowledge_chunks WHERE business_id = %s ORDER BY created_at DESC;",
                (bid,),
            )
            chunks = cur.fetchall()

            cur.execute(
                "SELECT * FROM pending_questions WHERE business_id = %s ORDER BY created_at DESC;",
                (bid,),
            )
            pending = cur.fetchall()

            cur.execute(
                """
                SELECT cm.*, l.right_answer AS lesson_right_answer
                FROM chat_messages cm
                LEFT JOIN lessons l ON l.chat_message_id = cm.id
                WHERE cm.business_id = %s
                ORDER BY cm.created_at DESC
                LIMIT 30;
                """,
                (bid,),
            )
            messages = cur.fetchall()

        base_url = str(request.base_url).rstrip("/")
        chat_link = f"{base_url}/chat/{biz['slug']}"
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "biz": biz,
                "chat_link": chat_link,
                "chunks": chunks,
                "pending": pending,
                "messages": messages,
            },
        )
    finally:
        conn.close()


@app.post("/brain/add-text")
def add_brain_text(request: Request, label: str = Form(...), content: str = Form(...)):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    pieces = chunk_text(content)
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for piece in pieces:
                emb = vector_literal(get_embedding(piece))
                cur.execute(
                    """
                    INSERT INTO knowledge_chunks (business_id, source_type, source_label, content, embedding)
                    VALUES (%s, 'text', %s, %s, %s::vector);
                    """,
                    (str(biz["id"]), label.strip(), piece, emb),
                )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/brain/add-url")
def add_brain_url(request: Request, url: str = Form(...)):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    raw_text = fetch_url_text(url.strip())
    pieces = chunk_text(raw_text)[:15]
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            for piece in pieces:
                emb = vector_literal(get_embedding(piece))
                cur.execute(
                    """
                    INSERT INTO knowledge_chunks (business_id, source_type, source_label, content, embedding)
                    VALUES (%s, 'url', %s, %s, %s::vector);
                    """,
                    (str(biz["id"]), url.strip(), piece, emb),
                )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/brain/edit/{chunk_id}")
def edit_brain_chunk(request: Request, chunk_id: str, content: str = Form(...)):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    emb = vector_literal(get_embedding(content.strip()))
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE knowledge_chunks
                SET content = %s, embedding = %s::vector
                WHERE id = %s AND business_id = %s;
                """,
                (content.strip(), emb, chunk_id, str(biz["id"])),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/brain/delete/{chunk_id}")
def delete_brain_chunk(request: Request, chunk_id: str):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM knowledge_chunks WHERE id = %s AND business_id = %s;",
                (chunk_id, str(biz["id"])),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


# -------------------- PUBLIC CUSTOMER CHAT --------------------

@app.get("/chat/{slug}", response_class=HTMLResponse)
def public_chat_page(request: Request, slug: str):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, slug FROM businesses WHERE slug = %s;", (slug,))
            biz = cur.fetchone()
        if not biz:
            raise HTTPException(status_code=404, detail="Business chat link not found.")
        return templates.TemplateResponse(request, "chat.html", {"biz": biz})
    finally:
        conn.close()


def run_chat_pipeline(business_id: str, question: str) -> dict:
    q_emb = vector_literal(get_embedding(question))
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            # 1. Check owner-verified lessons FIRST (strictly scoped to business_id)
            cur.execute(
                """
                SELECT id, right_answer, 1 - (question_embedding <=> %s::vector) AS sim
                FROM lessons
                WHERE business_id = %s
                ORDER BY question_embedding <=> %s::vector ASC
                LIMIT 1;
                """,
                (q_emb, business_id, q_emb),
            )
            lesson = cur.fetchone()
            if lesson and lesson["sim"] is not None and float(lesson["sim"]) >= 0.82:
                answer = lesson["right_answer"]
                source_excerpt = "Owner-Verified Lesson"
                cur.execute(
                    """
                    INSERT INTO chat_messages (business_id, customer_question, ai_answer, source_excerpt)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id;
                    """,
                    (business_id, question, answer, source_excerpt),
                )
                msg_id = str(cur.fetchone()["id"])
                conn.commit()
                return {
                    "message_id": msg_id,
                    "answer": answer,
                    "source": source_excerpt,
                    "needs_escalation": False,
                }

            # 2. Search Knowledge Brain chunks (strictly scoped to business_id)
            cur.execute(
                """
                SELECT id, source_label, content, 1 - (embedding <=> %s::vector) AS sim
                FROM knowledge_chunks
                WHERE business_id = %s
                ORDER BY embedding <=> %s::vector ASC
                LIMIT 3;
                """,
                (q_emb, business_id, q_emb),
            )
            rows = cur.fetchall()
            relevant = [r for r in rows if r["sim"] is not None and float(r["sim"]) >= 0.42]

            answer, top_chunk = generate_grounded_answer(question, relevant)
            if top_chunk:
                excerpt = f"{top_chunk['source_label']}: \"{top_chunk['content'][:160]}...\""
                cur.execute(
                    """
                    INSERT INTO chat_messages (business_id, customer_question, ai_answer, source_chunk_id, source_excerpt)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id;
                    """,
                    (business_id, question, answer, str(top_chunk["id"]), excerpt),
                )
                msg_id = str(cur.fetchone()["id"])
                conn.commit()
                return {
                    "message_id": msg_id,
                    "answer": answer,
                    "source": excerpt,
                    "needs_escalation": False,
                }

            # 3. Fallback -> Pending queue
            cur.execute(
                """
                INSERT INTO pending_questions (business_id, customer_question, status)
                VALUES (%s, %s, 'pending')
                RETURNING id;
                """,
                (business_id, question),
            )
            pending_id = str(cur.fetchone()["id"])
            cur.execute(
                """
                INSERT INTO chat_messages (business_id, customer_question, ai_answer, source_excerpt)
                VALUES (%s, %s, %s, 'No Brain match - sent to Pending');
                """,
                (business_id, question, FALLBACK_REPLY),
            )
            conn.commit()
            return {
                "pending_id": pending_id,
                "answer": FALLBACK_REPLY,
                "source": None,
                "needs_escalation": True,
            }
    finally:
        conn.close()


@app.post("/api/chat/{slug}")
async def api_chat(slug: str, request: Request):
    body = await request.json()
    question = (body.get("question") or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required.")

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM businesses WHERE slug = %s;", (slug,))
            biz = cur.fetchone()
        if not biz:
            raise HTTPException(status_code=404, detail="Business not found.")
        result = run_chat_pipeline(str(biz["id"]), question)
        return JSONResponse(result)
    finally:
        conn.close()


@app.post("/api/pending/{pending_id}/email")
async def save_customer_email(pending_id: str, request: Request):
    body = await request.json()
    email = (body.get("email") or "").strip()
    slug = (body.get("slug") or "").strip()
    biz = get_current_business(request)

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if biz:
                cur.execute(
                    "UPDATE pending_questions SET customer_email = %s WHERE id = %s AND business_id = %s;",
                    (email, pending_id, str(biz["id"])),
                )
            elif slug:
                cur.execute(
                    """
                    UPDATE pending_questions pq
                    SET customer_email = %s
                    FROM businesses b
                    WHERE pq.id = %s AND pq.business_id = b.id AND b.slug = %s;
                    """,
                    (email, pending_id, slug),
                )
            else:
                raise HTTPException(status_code=403, detail="Business context required.")

            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Pending question not found for this business.")
        conn.commit()
        return JSONResponse({"ok": True})
    finally:
        conn.close()


# -------------------- PENDING QUESTIONS & EMAIL DELIVERY --------------------

@app.post("/pending/reply/{pending_id}")
def reply_pending(request: Request, pending_id: str, owner_reply: str = Form(...)):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    bid = str(biz["id"])

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM pending_questions WHERE id = %s AND business_id = %s;",
                (pending_id, bid),
            )
            item = cur.fetchone()
            if not item:
                raise HTTPException(status_code=404)

            if item["customer_email"]:
                ok, err = send_customer_email(
                    item["customer_email"], biz["name"], item["customer_question"], owner_reply.strip()
                )
                status = "sent" if ok else "failed"
            else:
                ok, err = False, "No customer email provided."
                status = "failed"

            cur.execute(
                """
                UPDATE pending_questions
                SET owner_reply = %s, status = %s, email_error = %s, retry_count = retry_count + 1
                WHERE id = %s AND business_id = %s;
                """,
                (owner_reply.strip(), status, err, pending_id, bid),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/pending/retry/{pending_id}")
def retry_pending_email(request: Request, pending_id: str):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    bid = str(biz["id"])

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM pending_questions WHERE id = %s AND business_id = %s;",
                (pending_id, bid),
            )
            item = cur.fetchone()
            if not item or not item["customer_email"] or not item["owner_reply"]:
                return RedirectResponse("/dashboard", status_code=302)

            ok, err = send_customer_email(
                item["customer_email"], biz["name"], item["customer_question"], item["owner_reply"]
            )
            status = "sent" if ok else "failed"
            cur.execute(
                """
                UPDATE pending_questions
                SET status = %s, email_error = %s, retry_count = retry_count + 1
                WHERE id = %s AND business_id = %s;
                """,
                (status, err, pending_id, bid),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/pending/promote/{pending_id}")
def promote_pending_to_brain(request: Request, pending_id: str):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    bid = str(biz["id"])

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM pending_questions WHERE id = %s AND business_id = %s;",
                (pending_id, bid),
            )
            item = cur.fetchone()
            if not item or not item["owner_reply"]:
                return RedirectResponse("/dashboard", status_code=302)

            combined = f"Q: {item['customer_question']} A: {item['owner_reply']}"
            emb = vector_literal(get_embedding(combined))
            cur.execute(
                """
                INSERT INTO knowledge_chunks (business_id, source_type, source_label, content, embedding)
                VALUES (%s, 'pending_promoted', 'Owner Reply (Promoted)', %s, %s::vector);
                """,
                (bid, combined, emb),
            )
            cur.execute(
                "UPDATE pending_questions SET promoted_to_brain = TRUE WHERE id = %s AND business_id = %s;",
                (pending_id, bid),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()

@app.post("/pending/delete/{pending_id}")
def delete_pending(request: Request, pending_id: str):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM pending_questions WHERE id = %s AND business_id = %s;",
                (pending_id, str(biz["id"])),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


# -------------------- RATE ANSWERS & LESSONS LOOP --------------------

@app.post("/messages/rate/{message_id}")
def rate_message(
    request: Request,
    message_id: str,
    rating: str = Form(...),
    right_answer: str = Form(""),
):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    bid = str(biz["id"])

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM chat_messages WHERE id = %s AND business_id = %s;",
                (message_id, bid),
            )
            msg = cur.fetchone()
            if not msg:
                raise HTTPException(status_code=404)

            cur.execute(
                "UPDATE chat_messages SET rating = %s WHERE id = %s AND business_id = %s;",
                (rating, message_id, bid),
            )

            if rating == "bad" and right_answer.strip():
                q_emb = vector_literal(get_embedding(msg["customer_question"]))
                cur.execute(
                    """
                    INSERT INTO lessons (business_id, chat_message_id, question_pattern, question_embedding, bad_answer, right_answer, updated_at)
                    VALUES (%s, %s, %s, %s::vector, %s, %s, NOW())
                    ON CONFLICT (chat_message_id)
                    DO UPDATE SET
                        right_answer = EXCLUDED.right_answer,
                        bad_answer = EXCLUDED.bad_answer,
                        updated_at = NOW();
                    """,
                    (bid, message_id, msg["customer_question"], q_emb, msg["ai_answer"], right_answer.strip()),
                )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/api/messages/reask/{message_id}")
def reask_message(request: Request, message_id: str):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    bid = str(biz["id"])

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT customer_question, ai_answer FROM chat_messages WHERE id = %s AND business_id = %s;",
                (message_id, bid),
            )
            old_msg = cur.fetchone()
        if not old_msg:
            raise HTTPException(status_code=404)

        new_result = run_chat_pipeline(bid, old_msg["customer_question"])
        return JSONResponse(
            {
                "question": old_msg["customer_question"],
                "old_answer": old_msg["ai_answer"],
                "new_answer": new_result["answer"],
                "new_source": new_result["source"],
            }
        )
    finally:
        conn.close()


import csv
import io
from fastapi import Response
from ai_service import classify_topic, compute_text_diff


@app.post("/settings/match-score")
def update_match_score(request: Request, min_match_score: float = Form(...)):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    clamped = max(0.0, min(1.0, float(min_match_score)))
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE businesses SET min_match_score = %s WHERE id = %s;",
                (clamped, str(biz["id"])),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/brain/watch-url")
def watch_brain_url(request: Request, url: str = Form(...)):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    clean_url = url.strip()
    raw_text = fetch_url_text(clean_url)
    pieces = chunk_text(raw_text)[:15]
    bid = str(biz["id"])
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM knowledge_chunks WHERE business_id = %s AND source_label = %s;", (bid, clean_url))
            for piece in pieces:
                emb = vector_literal(get_embedding(piece))
                cur.execute(
                    """
                    INSERT INTO knowledge_chunks (business_id, source_type, source_label, content, embedding)
                    VALUES (%s, 'watched_url', %s, %s, %s::vector);
                    """,
                    (bid, clean_url, piece, emb),
                )
            cur.execute(
                """
                INSERT INTO watched_urls (business_id, url, last_content, last_diff, last_checked_at)
                VALUES (%s, %s, %s, 'Imported web page into Brain', NOW())
                ON CONFLICT (business_id, url)
                DO UPDATE SET
                    last_diff = CASE
                        WHEN watched_urls.last_content = EXCLUDED.last_content THEN 'No changes detected.'
                        ELSE 'Updated page content imported.'
                    END,
                    last_content = EXCLUDED.last_content,
                    last_checked_at = NOW();
                """,
                (bid, clean_url, raw_text[:12000]),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.post("/brain/watch-url/check/{watch_id}")
def check_watched_url(request: Request, watch_id: str):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    bid = str(biz["id"])
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM watched_urls WHERE id = %s AND business_id = %s;", (watch_id, bid))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404)
            new_text = fetch_url_text(row["url"])[:12000]
            diff_summary = compute_text_diff(row["last_content"], new_text)
            if new_text.strip() != row["last_content"].strip():
                pieces = chunk_text(new_text)[:15]
                cur.execute("DELETE FROM knowledge_chunks WHERE business_id = %s AND source_label = %s;", (bid, row["url"]))
                for piece in pieces:
                    emb = vector_literal(get_embedding(piece))
                    cur.execute(
                        """
                        INSERT INTO knowledge_chunks (business_id, source_type, source_label, content, embedding)
                        VALUES (%s, 'watched_url', %s, %s, %s::vector);
                        """,
                        (bid, row["url"], piece, emb),
                    )
            cur.execute(
                """
                UPDATE watched_urls
                SET last_content = %s, last_diff = %s, last_checked_at = NOW()
                WHERE id = %s AND business_id = %s;
                """,
                (new_text, diff_summary, watch_id, bid),
            )
        conn.commit()
        return RedirectResponse("/dashboard", status_code=302)
    finally:
        conn.close()


@app.get("/embed/{slug}.js")
def embed_widget_js(request: Request, slug: str):
    base_url = str(request.base_url).rstrip("/")
    js = f"""(function() {{
  if (document.getElementById('replydesk-widget-btn')) return;
  const chatUrl = '{base_url}/chat/{slug}';
  const btn = document.createElement('a');
  btn.id = 'replydesk-widget-btn';
  btn.href = chatUrl;
  btn.target = '_blank';
  btn.rel = 'noopener noreferrer';
  btn.textContent = 'Chat with Support';
  btn.style.cssText = 'position:fixed;bottom:20px;right:20px;z-index:99999;background:#4f46e5;color:#fff;padding:12px 18px;border-radius:999px;font-family:sans-serif;font-size:14px;font-weight:600;text-decoration:none;box-shadow:0 8px 24px rgba(0,0,0,0.18);';
  document.body.appendChild(btn);
}})();
"""
    return Response(content=js, media_type="application/javascript")


@app.get("/chats/export.csv")
def export_chats_csv(
    request: Request,
    q: str = "",
    date_from: str = "",
    date_to: str = "",
):
    biz = get_current_business(request)
    if not biz:
        raise HTTPException(status_code=401)
    bid = str(biz["id"])

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            sql = """
                SELECT id, customer_question, ai_answer, rating, source_excerpt, created_at
                FROM chat_messages
                WHERE business_id = %s
            """
            params = [bid]
            if q.strip():
                sql += " AND (customer_question ILIKE %s OR ai_answer ILIKE %s)"
                like_q = f"%{q.strip()}%"
                params.extend([like_q, like_q])
            if date_from.strip():
                sql += " AND created_at >= %s::timestamptz"
                params.append(f"{date_from.strip()}T00:00:00Z")
            if date_to.strip():
                sql += " AND created_at <= %s::timestamptz"
                params.append(f"{date_to.strip()}T23:59:59Z")
            sql += " ORDER BY created_at DESC;"
            cur.execute(sql, params)
            rows = cur.fetchall()

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "customer_question", "ai_answer", "rating", "source_excerpt", "created_at"])
        for r in rows:
            writer.writerow([
                str(r["id"]),
                r["customer_question"],
                r["ai_answer"],
                r["rating"] or "",
                r["source_excerpt"] or "",
                r["created_at"].isoformat() if r["created_at"] else "",
            ])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{biz["slug"]}-chats.csv"'},
        )
    finally:
        conn.close()


