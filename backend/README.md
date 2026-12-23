# Scholar backend

FastAPI, SQLAlchemy (async) and PostgreSQL with pgvector. Settings are read from `.env` in the folder you start it from; see [docs/configuration.md](../docs/configuration.md).

## Run it

You need Python 3.12, PostgreSQL with the `vector` extension, and the pinned PageIndex commit from the `Dockerfile`.

```bash
python3.12 -m venv venv && venv/bin/pip install -r backend/requirements.txt
git clone https://github.com/VectifyAI/PageIndex.git .pageindex_lib
git -C .pageindex_lib checkout <commit from backend/Dockerfile>
PYTHONPATH=.pageindex_lib venv/bin/uvicorn app.main:app --app-dir backend --port 8000
```

Tables are created at startup. If the embedding size changes, books are embedded again automatically.

**There is no login.** Keep the port on `127.0.0.1`, as `compose.yml` does.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/knowledge/upload` | Add a PDF or a public web page |
| GET | `/knowledge`, `/knowledge/{id}/status` | List books; indexing status and why one failed |
| DELETE | `/knowledge/{id}` | Remove a book (409 while a goal uses it) |
| GET, POST | `/goals` | List goals; create one with a plan |
| GET, DELETE | `/goals/{id}` | Goal with its sessions; delete it with its notes, chats and tests |
| POST | `/goals/{id}/adapt` | Add missing follow-ups for failed sessions |
| POST | `/goals/{id}/test/generate`, `/test/submit` | Final test |
| POST | `/goals/{id}/export/notion` | Export and return the page URL |
| GET | `/sessions/{id}` | One session |
| POST | `/sessions/{id}/start` | Stream notes (SSE) |
| GET, POST | `/sessions/{id}/chat` | Saved chat; stream an answer (SSE) |
| POST | `/sessions/{id}/quiz/generate`, `/quiz/submit` | Quiz |
| POST | `/super/chat/stream` | Stream an answer from all books (SSE) |
| GET, DELETE | `/super/threads`, `/super/threads/{id}` | Conversations |

Errors look like `{"error": {"status": 422, "detail": "a message for the user"}}`.

## Where things are

- `app/ingestion`: reading PDFs and web pages, embedding, the PageIndex outline
- `app/retrieval`: strategy router, vector and keyword search, section search, book outline for plans
- `app/agents`: planner, notes, chat (`grounded_chat.py`), quiz, follow-ups, final test, Notion
- `app/core/llm_factory.py`: the only place that creates model clients. Use `get_structured_llm` for typed replies

## Rules worth knowing

- A book is ready once its text is embedded. Its outline is built afterwards and can take minutes.
- Chat reads the whole pages that search found, plus the page after the top three, so lists and code aren't cut short.
- In a chat, pages cited by recent answers stay in view and old citations are renumbered to match, so follow-ups don't take back correct answers. Short follow-ups are searched both alone and with the previous question.
- Quiz options are shuffled in code, and only the best score is kept. Below 65% adds one follow-up session per topic.
- The final test asks two questions per session, or one on plans over 10 sessions. 70% completes the goal.
- Final test questions are written and answer-checked from each session's book pages. Quizzes are written from the notes and checked against those pages. Without planned pages, the test uses search and the quiz uses the notes.
- PDF text restores old TeX ligatures and drops printed page numbers, so citations give the PDF page. Books already uploaded keep their old search index until uploaded again.
- Chats are stored in LangGraph's checkpoint tables. The saver keeps only channels listed in `new_versions`.
