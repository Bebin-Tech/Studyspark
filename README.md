# StudySpark

StudySpark is a Flask study application. Students can register, sign in, edit their profile, and sign out. Flask-Migrate manages the schema for local SQLite and hosted PostgreSQL.

The [production StudySpark app](https://studyspark-dusky-six.vercel.app) runs on Vercel with PostgreSQL, Redis rate limiting, and OpenRouter free inference. Exam study plans fall back to a schedule based on the student's notes and exam date when the free AI provider misses its deadline.

The 70-page project report is available as a [PDF](output/pdf/StudySpark%20Project%20Report%2070%20Pages.pdf) and an [editable Word document](output/docx/StudySpark%20Project%20Report%2070%20Pages.docx). Pages 1–65 cover the documentation and references. Pages 66–70 contain selected project code.

The dashboard shows the signed-in student's uploaded document count and recent notes. The document library supports PDF, DOCX, and UTF-8 TXT uploads, search by title or subject, extracted text preview, original downloads, and deletion. Originals and extracted text are stored together in the database.

Set `OPENAI_API_KEY` in `.env` to enable summaries and optionally set `OPENAI_MODEL`. Use **PDF Summarizer** to upload a PDF and generate a summary in one submission, or open a saved document to generate a summary from it. Both paths offer English and Tamil and three lengths. Generating another summary keeps previous versions. Each saved summary can be edited and downloaded as a PDF. If PDF summarisation fails after upload, retry from the saved document.

## Local setup with PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
$studySparkSecret = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
(Get-Content .env) -replace '^SECRET_KEY=$', "SECRET_KEY=$studySparkSecret" | Set-Content -Encoding ascii .env
.\.venv\Scripts\python.exe -m flask --app run db upgrade
.\.venv\Scripts\python.exe run.py
```

Open [StudySpark](http://127.0.0.1:5000) or check [the health endpoint](http://127.0.0.1:5000/api/health). The launcher reserves the loopback port exclusively on Windows. If another process owns it, stop the old StudySpark process or set `STUDYSPARK_PORT` in `.env` to use another port.

### Password reset email

Set these values in `.env` and restart StudySpark. Use the sender and connection settings supplied by your SMTP provider.

```dotenv
RESET_BASE_URL=http://127.0.0.1:5000
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=
```

Set `RESET_BASE_URL` to the origin students use to reach StudySpark. Use HTTPS outside local development. Use `SMTP_SECURITY=tls` for implicit TLS, commonly on port 465. For a local SMTP capture server, use `plain` with a loopback host and leave the credentials blank.

On the sign-in page, choose **Forgot password?** and enter the account email. The email link expires after 30 minutes and requires JavaScript to open. A successful reset invalidates older links and existing sign-in sessions, then sends a confirmation email. Delivery runs in a bounded background queue in the app process. If the app stops before delivery, request another link after restarting it.

StudySpark includes [English Tesseract language data](https://github.com/tesseract-ocr/tessdata_fast/blob/main/eng.traineddata) for OCR on scanned PDFs. Set `TESSDATA_PREFIX` to use another trained-data directory.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Generate practice quizzes from a document with the same OpenAI configuration. StudySpark grades answers on the server and saves each submitted attempt.

Open the study assistant from any document to ask follow-up questions about its extracted text. Conversations are stored locally and can be cleared. Voice input and read-aloud appear when the browser supports them.

Use the planner to add tasks with due dates, priorities, and statuses. The day, week, and calendar filters show tasks for the selected date.

Open **Study tools** on a document to generate flashcards, find gaps in notes, compare two of your documents, get feedback on a practice answer, see real-world examples, or create an exam study plan. Generated material is saved with the source document. The same OpenAI configuration supports English and Tamil for these tools.

**Schedule reviews** adds three planner tasks for days 1, 3, and 7 after the selected study date. The dashboard suggests a document to revisit based on the latest quiz scores, awards 10 points for each distinct completed quiz, and shows badges and a consecutive-day quiz streak. **Listen to notes** uses browser speech synthesis when available.

For an existing installation, run `.\.venv\Scripts\python.exe -m flask --app run db upgrade` before starting the updated app.

The dashboard and Analytics page calculate progress from saved documents, summaries, quiz attempts, and planner tasks. The Analytics page provides a downloadable A4 report and chart data tables. Chart rendering uses Chart.js.

## Vercel production

Production uses a separate PostgreSQL database and a separate Redis rate-limit namespace. Apply database migrations to the production database before deploying a build with schema changes. Stage the production deployment with `vercel deploy --prod --skip-domain`, verify it at the deployment URL, and use `vercel promote <deployment>` to switch the production domain.

Set `RESET_BASE_URL` to `https://studyspark-dusky-six.vercel.app` and scope `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_FROM`, `SMTP_USERNAME`, and `SMTP_PASSWORD` to Production. Redeploy after SMTP changes. Verify both the password reset and confirmation emails with a separate account and inbox before handing off the site. The Preview SMTP sandbox is for testing.

## Vercel preview

Use the Flask preset and the included WSGI entrypoint. Configure a dedicated PostgreSQL database through `DATABASE_URL` and shared rate-limit storage through `RATELIMIT_STORAGE_URI`, `REDIS_URL`, or `KV_URL`. Generate a separate `SECRET_KEY` for the preview and set `OPENAI_API_KEY` and the SMTP settings in the Vercel project environment. The reset email worker uses Vercel Queues and requires the project's Vercel OIDC identity. [Vercel Flask deployment](https://vercel.com/docs/frameworks/backend/flask) · [Vercel Queues](https://vercel.com/docs/queues)

Run the database migration against the dedicated PostgreSQL database before deploying. Preview reset links use the Vercel deployment URL by default. Set `RESET_BASE_URL` to a stable HTTPS origin if you use a custom domain. Use SMTP port 587 with STARTTLS or 465 with implicit TLS. [Vercel email delivery](https://vercel.com/kb/guide/sending-emails-from-an-application-on-vercel)

Vercel previews accept uploads up to 4 MiB and include the English OCR data. The CLI upload excludes local environment files, databases, and test data. [Vercel function limits](https://vercel.com/docs/functions/limitations#request-body-size)

To use free inference on the protected preview, set `AI_PROVIDER=openrouter-free` and add a secret `OPENROUTER_API_KEY` in the Preview environment. Redeploy to apply the settings. StudySpark sends these requests to the fixed `openrouter/free` router without a paid fallback. Use synthetic notes for preview checks. Free models are rate limited, and the generation forms identify the provider before sending notes. [OpenRouter free models](https://openrouter.ai/collections/free-models)

## Verification

**Live microphone transcription (user-verified).** In the StudySpark assistant, the user clicked **Dictate** and spoke “StudySpark microphone test.” The **Question** field displayed that phrase and the status showed “Dictation added to your question.” The user left the question unsubmitted.

**Live OpenAI integration (user-verified).** The user ran the verification script from PowerShell with synthetic notes, a separate Flask session, and a temporary SQLite database. All three checks passed. The summary was generated and saved, the quiz was generated and graded with a saved score, and the study assistant answered a question and a follow-up using the notes and conversation context.

**Live Study tools generation (user-verified).** The user ran the six checks from PowerShell against the isolated preview on port 5001, using a separate test account and synthetic notes. Flashcards, missing-point detection, notes comparison, answer feedback, real-world examples, and exam study plans all passed.

**Live password reset email (user-verified).** The user ran the SMTP verification script from PowerShell against the isolated preview on port 5001 with a separate test account. Both the password reset email and the confirmation email arrived. The reset link worked once, and the new password worked at sign-in.

**Main app upgrade and smoke test (user-verified).** The user ran the guarded upgrade script from PowerShell and restarted the main app on port 5000. The separate HTTP session passed the health, sign-in page, password reset form, updated notes-audio script, and protected dashboard redirect checks.

**Redesigned main app smoke test (user-verified).** The user ran the updated guarded upgrade script from PowerShell on port 5000. The separate HTTP session passed the health check, redesigned sign-in, registration, and password reset pages, styling and password visibility script checks, and the protected dashboard redirect.

**Vercel production navigation smoke test.** Separate Chrome sessions verified the white and sky-blue redesign on the staged deployment and the public production URL. On desktop, the sidebar expanded on pointer entry and keyboard focus, collapsed on pointer exit, and kept the main content in place. At a 390 px mobile viewport with touch emulation, tapping Documents opened the page and highlighted the active link.

**Vercel preview smoke test.** A separate HTTP session verified account registration and sign-in, access isolation, TXT and DOCX uploads, scanned PDF OCR, original downloads, revision scheduling, and PDF reports. Saved flashcards, Tamil PDF text, and quiz grading were verified with synthetic records in the preview PostgreSQL database.

**Vercel preview live AI generation.** Separate HTTP sessions with synthetic notes verified all nine generation flows through OpenRouter’s free router. Summary, quiz, study assistant, flashcards, missing-point detection, notes comparison, answer feedback, real-world examples, and exam study plan all passed. The quiz passed on retry after an initial timeout.

**Vercel SMTP sandbox test.** Both password reset emails arrived in a temporary Ethereal inbox through the deployed Vercel Queues worker. The reset link worked once, revoked the old session, and allowed sign-in with the new password. The sandbox captures test messages. For delivery to student inboxes, configure a transactional SMTP provider and a verified sending address. [Ethereal testing guide](https://nodemailer.com/guides/testing-with-ethereal)

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m flask --app run db check
.\.venv\Scripts\python.exe -m pytest -q
```

Automated tests use isolated SQLite databases and mock the AI calls. For an end-to-end OpenAI check, configure a working API key and generate a summary or quiz from a short test document. Chart rendering requires access to the Chart.js CDN. The underlying data tables are available offline.
