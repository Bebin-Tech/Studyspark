# StudySpark

StudySpark is a local Flask application under development. The current foundation includes an application factory and a health endpoint.

## Local setup with PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m flask --app run run --host 127.0.0.1 --port 5000
```

Open [the health endpoint](http://127.0.0.1:5000/api/health) to check the server.

```powershell
.\.venv\Scripts\python.exe -m pytest
```
