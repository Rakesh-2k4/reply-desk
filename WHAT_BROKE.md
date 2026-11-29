# What Broke and How I Fixed It

1. **Starlette TemplateResponse Signature Mismatch (`TypeError: unhashable type: 'dict'`)**
   - **What broke:** FastAPI threw a `500 Internal Server Error` on page load because the installed Starlette version requires `request` as the first positional argument rather than inside the context dictionary.
   - **How I fixed it:** Updated all `templates.TemplateResponse` calls across `main.py` to pass `request` first (`templates.TemplateResponse(request, "template.html", {...})`).

2. **Windows Notepad UTF-16 Encoding Causing Blank White HTML Pages**
   - **What broke:** Saving HTML templates via Notepad defaulted to UTF-16 encoding, causing FastAPI to return `200 OK` with a blank white page in the browser.
   - **How I fixed it:** Re-saved all Jinja2 templates explicitly in UTF-8 encoding so the Tailwind UI renders properly.

3. **Render Deployment Environment & Deprecated Embedding Model (`404 NOT_FOUND`)**
   - **What broke:** Render initially booted without `.env` secrets (`ValueError: No API key was provided`), and once linked, `text-embedding-004` returned `404 NOT_FOUND` on the Gemini API.
   - **How I fixed it:** Created a Render Environment Group (`reply-desk-env`), updated `EMBEDDING_MODEL` to `gemini-embedding-001`, linked it to the web service, and redeployed.
