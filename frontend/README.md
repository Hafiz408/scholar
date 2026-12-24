# Scholar frontend

Next.js 16 (App Router), React 19, TypeScript and Tailwind. Every page is a client component that calls the backend through the `/api` rewrite in `next.config.mjs`.

```bash
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev   # http://localhost:3000
npm run lint && npx tsc --noEmit && npm run build
```

| Route | Page |
|---|---|
| `/` | Goals in progress and shortcuts |
| `/knowledge` | Add and remove books |
| `/goals`, `/goals/new`, `/goals/[id]` | Goals, new goal, study plan and final test |
| `/study/[sessionId]` | Notes, chat and quiz |
| `/super` | Super Agent: chat across all books |

## Conventions

- Use the components in `src/components/ui` and the `page` and `field` classes in `globals.css`. Use `LinkButton` for links that look like buttons.
- Show failures with `ErrorState` and `errorMessage(err)`. Never let a failed load look like an empty list.
- `src/lib/sse.ts` handles all streams and always finishes or reports an error.
- Model output is rendered only through `Markdown`, which blocks images.
- `compress: false` is needed: gzip holds back the streams.
- The proxy allows 180 seconds, because long plans and final tests need more than the default 30.
