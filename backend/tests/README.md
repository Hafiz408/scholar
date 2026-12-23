# Backend tests

The suite needs PostgreSQL with `vector`. **Point `DATABASE_URL` at a throwaway database, because tests write rows.**

```bash
docker run -d --name scholar-test-pg -e POSTGRES_PASSWORD=test -p 127.0.0.1:5544:5432 pgvector/pgvector:pg17
cd backend
export DATABASE_URL=postgresql://postgres:test@127.0.0.1:5544/postgres LLM_API_KEY=dummy OPENAI_API_KEY=dummy
pytest tests/test_api_integration.py   # first: starts the app, which creates the tables
pytest
```

Model calls are mocked. Tests marked `integration` call a real model and are skipped by default: `pytest -m integration`.

`test_safety.py` covers private web addresses and cross-site requests. `test_super_threads.py` covers saved chats.
