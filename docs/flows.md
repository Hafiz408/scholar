# Flows

Every important Scholar flow as a diagram. For component context, see [architecture.md](architecture.md).

---

## 1 — Document Ingestion

Upload returns a `source_id` immediately; the rest runs in the background. The book is usable as soon as its text is embedded, usually within seconds. The PageIndex outline takes minutes for a long book, so it is added afterwards.

```mermaid
sequenceDiagram
    participant U as User
    participant API as FastAPI /knowledge
    participant P as Pipeline
    participant PG as Postgres/pgvector
    participant FS as Disk

    U->>API: POST /knowledge/upload (PDF or public URL)
    API->>PG: INSERT source (status=pending)
    API-->>U: { source_id }
    API->>P: run_ingestion()
    P->>P: extract text (private addresses refused)
    alt no readable text
        P->>PG: status = failed, with the reason
    else
        P->>PG: status = indexing_vectors, embed chunks
        P->>PG: status = ready
        P->>FS: build and save the PageIndex outline
        P->>PG: save pageindex_doc_id
    end
```

Sources left unfinished by a restart are picked up again at startup.

---

## 2 — Retrieval Routing (the grounded-answer path)

Every note and chat message runs through the router, which picks a strategy and dispatches to the retrievers.

```mermaid
sequenceDiagram
    participant API as FastAPI
    participant RO as Router
    participant PI as PageIndex Retriever
    participant VE as Vector Retriever
    participant HY as Hybrid Merger
    participant FS as tree.json
    participant PG as pgvector
    participant LLM as LLM

    API->>RO: classify_query(query, source_ids)
    RO->>LLM: classify → pageindex | vector | hybrid, plus key terms
    RO-->>API: strategy (always "vector" if no PageIndex tree) + key terms

    alt pageindex
        API->>PI: fetch_pageindex_chunks()
        PI->>FS: load tree → flatten to skeleton (node_id + title + summary)
        PI->>LLM: "Which node_ids answer: {query}?"
        LLM-->>PI: ["2.1", "3", "1.4"]
        PI->>FS: extract full text of those nodes
        PI-->>API: chunks
    else vector
        API->>VE: vector_search(top_k=5)
        VE->>LLM: embed query
        VE->>PG: cosine similarity WHERE source_id IN (...)
        VE-->>API: chunks
    else hybrid
        par concurrent
            API->>PI: fetch_pageindex_chunks()
        and
            API->>VE: vector_search()
        end
        PI-->>HY: pageindex chunks
        VE-->>HY: vector chunks
        HY->>HY: merge 0.6·PI + 0.4·vec, dedupe by content hash
        HY-->>API: ranked chunks
    end

    API->>LLM: system prompt + context + history + question
    LLM-->>API: streamed, cited answer (SSE)
```

---

## 3 — Study Session Lifecycle

```mermaid
stateDiagram-v2
    [*] --> GoalCreated: POST /goals
    GoalCreated --> PlanGenerated: Planner agent
    note right of PlanGenerated
        N sessions sized to the deadline,
        each with title · topic · estimated_minutes
    end note
    PlanGenerated --> SessionPending: sessions inserted (pending)

    SessionPending --> NotesStreaming: POST /sessions/{id}/start
    note right of NotesStreaming
        retrieve() → Note Generator → SSE markdown
        notes persisted, status → in_progress
    end note
    NotesStreaming --> SessionActive

    SessionActive --> ChatActive: user asks questions
    ChatActive --> SessionActive: grounded SSE answer

    SessionActive --> QuizGenerated: quiz/generate (MCQs from notes, checked against book pages)
    QuizGenerated --> QuizSubmitted: quiz/submit (pure-Python scoring)
    QuizSubmitted --> SessionComplete: score saved, status → complete
    QuizSubmitted --> AdaptiveInserted: score < 65%
    AdaptiveInserted --> SessionComplete
    SessionComplete --> [*]
```

---

## 4 — Adaptive Follow-up (score < 65%)

When a quiz is failed, the adaptive planner adds one **optional** practice session beside the current one. It shares that session's number and shows as "+" in the plan, so planned sessions never change number.

```mermaid
sequenceDiagram
    participant U as User
    participant API as /sessions/{id}/quiz/submit
    participant EV as evaluate_quiz()
    participant AD as Adaptive Planner
    participant DB as Postgres

    U->>API: submit answers
    API->>EV: score (pure Python)
    EV-->>API: score = 0.4
    API->>DB: UPDATE session: quiz_score, status=complete
    alt score below 0.65
        API->>AD: handle_quiz_failure(session_id)
        AD->>DB: fetch session by UUID; skip if it already has practice
        AD->>AD: generate a targeted remedial session
        AD->>DB: INSERT practice session (same session_number, followup_for set)
        AD-->>API: { followup_session }
    end
    API-->>U: { score, followup_session_added, followup_session }
    Note over U: Frontend shows an "Optional practice added" banner
```

---

## 5 — Final Cumulative Test

Available once every session is complete. Questions are drawn across sessions; passing marks the whole goal complete.

```mermaid
stateDiagram-v2
    [*] --> Idle: all sessions complete → TestPanel appears
    Idle --> Generating: POST /goals/{id}/test/generate
    note right of Generating
        Final-Test agent pulls 1–2 MCQs per session
        (capped at 20), written and checked against
        the book pages that session teaches
    end note
    Generating --> Active: questions rendered
    Active --> Scored: POST /goals/{id}/test/submit
    note right of Scored
        ≥ 70% → goal marked complete (confetti 🎉)
        weak sessions (50% or less) surfaced for review
    end note
    Scored --> [*]
```

---

## 6 — Super Agent (cross-knowledge-base chat)

A single chat grounded across **all** ready sources, with history keyed by a client-owned `thread_id` (created by the browser) so it persists across visits.

```mermaid
sequenceDiagram
    participant U as User (/super)
    participant API as /super/chat/stream
    participant CP as LangGraph checkpointer
    participant RE as Retrieval Engine
    participant LLM as LLM

    U->>API: { message, thread_id }
    API->>CP: load history for thread_id
    alt no ready sources
        API-->>U: SSE error: "No books indexed yet"
    else
        API->>RE: hybrid retrieve across ALL ready source_ids (top_k=8)
        RE-->>API: cross-book chunks
        API->>LLM: system prompt + context + history + message
        LLM-->>U: streamed tokens (SSE)
        API->>API: emit citations, then done
        API->>CP: append turn to history
    end
```
