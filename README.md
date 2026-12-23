# StudySpark

StudySpark is a local Flask application under development. Students can register, sign in, edit their profile, and sign out. Flask-Migrate manages the SQLite schema.

## Local setup with PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
$studySparkSecret = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
(Get-Content .env) -replace '^SECRET_KEY=$', "SECRET_KEY=$studySparkSecret" | Set-Content -Encoding ascii .env
.\.venv\Scripts\python.exe -m flask --app run db upgrade
.\.venv\Scripts\python.exe -m flask --app run run --host 127.0.0.1 --port 5000
```

Open [the health endpoint](http://127.0.0.1:5000/api/health) to check the server.
Open [StudySpark](http://127.0.0.1:5000) to create an account.

Password reset tokens expire after 30 minutes. A successful reset invalidates the token and existing sessions. A future email integration can issue links using `issue_reset_token`.

```powershell
.\.venv\Scripts\python.exe -m pytest
```
