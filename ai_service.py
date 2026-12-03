import os
import re
import difflib
import requests
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")

client = genai.Client(api_key=GEMINI_API_KEY)

FALLBACK_REPLY = "Thank you! The team will reply to you soon."


def get_embedding(text: str) -> list[float]:
    res = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=text,
        config=types.EmbedContentConfig(output_dimensionality=768),
    )
    return res.embeddings[0].values


def vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


def chunk_text(text: str, max_chars: int = 600, overlap: int = 80) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    chunks = []
    start = 0
    while start < len(cleaned):
        end = min(start + max_chars, len(cleaned))
        chunks.append(cleaned[start:end].strip())
        if end == len(cleaned):
            break
        start = end - overlap
    return chunks


def fetch_url_text(url: str) -> str:
    resp = requests.get(url, timeout=12, headers={"User-Agent": "ReplyDeskBot/1.0"})
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    return soup.get_text(separator=" ", strip=True)


def classify_topic(question: str) -> str:
    q = question.lower()
    if any(w in q for w in ["price", "cost", "fee", "fees", "pay", "plan", "membership", "discount"]):
        return "Pricing & Fees"
    if any(w in q for w in ["hour", "open", "close", "time", "sunday", "weekend", "schedule", "appointment", "book"]):
        return "Hours & Appointments"
    if any(w in q for w in ["location", "address", "where", "parking", "home visit", "branch"]):
        return "Location & Visits"
    return "General Support"


def compute_text_diff(old_text: str, new_text: str) -> str:
    if old_text.strip() == new_text.strip():
        return "No changes detected on weekly check."
    old_words = old_text.split()
    new_words = new_text.split()
    diff = list(difflib.unified_diff(old_words, new_words, lineterm="", n=2))
    added = [d[1:] for d in diff if d.startswith("+") and not d.startswith("+++")]
    removed = [d[1:] for d in diff if d.startswith("-") and not d.startswith("---")]
    parts = []
    if added:
        parts.append("Added: " + " ".join(added[:40]))
    if removed:
        parts.append("Removed: " + " ".join(removed[:40]))
    return " | ".join(parts) if parts else "Page content updated."


def generate_grounded_answer(question: str, chunks: list[dict]) -> tuple[str, dict | None]:
    if not chunks:
        return FALLBACK_REPLY, None

    context_block = "\n\n".join(
        f"[Piece {i+1} - {c['source_label']}]: {c['content']}"
        for i, c in enumerate(chunks)
    )
    prompt = f"""You are a helpful customer support assistant for a business.
Answer the customer's question using ONLY the Knowledge Brain pieces provided below.
- If the answer is clearly supported by the Knowledge Brain pieces, write a concise, friendly, accurate reply.
- If the Knowledge Brain pieces do NOT contain enough information to answer the question, output ONLY the exact phrase: NO_ANSWER
- Never invent facts, prices, policies, or hours not present in the pieces.

Knowledge Brain:
{context_block}

Customer Question: {question}
Answer:"""

    response = client.models.generate_content(
        model=LLM_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.1),
    )
    answer = (response.text or "").strip()
    if not answer or "NO_ANSWER" in answer:
        return FALLBACK_REPLY, None
    return answer, chunks[0]
