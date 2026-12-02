# Roger web UI

The web front end for Roger, the flight assistant. React 19, TypeScript, Tailwind CSS 4 and Vite.

The conversation with Roger is the whole interface: a single "Where to?" field, then a chat where Roger
replies with text and, when it has them, flight options you can open and book. Everything else (seats,
confirmations, follow-ups) happens in the dialogue.

## Run it

```shell
cd web
npm install
npm run dev        # http://localhost:5173
```

Other scripts: `npm run build` (type-check and production build), `npm run typecheck`, `npm run lint`
(oxlint) and `npm run preview`.

By default the UI talks to an in-browser **mock** of the dialogue system (`src/api/mockClient.ts`), so it
works without the model. To use the real backend, create `web/.env.local`:

```shell
VITE_API_BASE_URL=http://localhost:8000/api
```

## Layout

```
src/
  api/          the only place that knows about the backend
    types.ts      the request/response contract
    client.ts     picks the HTTP client or the mock from the environment
    httpClient.ts POST {base}/chat
    mockClient.ts placeholder dialogue for UI work, not the dialogue system
  hooks/        useConversation (transcript, session, retries), useCyclingHint
  components/   Hero, ChatView, FlightCard, FlightTimes, PromptField, StatusLine, View
  lib/format.ts time, duration and money formatting
  index.css     Tailwind theme tokens and the few custom utilities
```

## API contract

One endpoint. The UI sends what the user said; the dialogue system answers with a reply and, optionally,
structured data to render. See `src/api/types.ts` for the full types.

`POST /chat`

```jsonc
// request
{
  "sessionId": "b1f…",          // omitted on the first turn
  "message": "Tokyo, landing in the morning",
  "action": { "type": "select_flight", "flightId": "tokyo-0" }  // optional, when a button was used
}

// response
{
  "sessionId": "b1f…",
  "reply": "Three good ways to Tokyo on Sat, Dec 5.",
  "flights": [ /* Flight[], best first */ ],
  "suggestions": ["Something earlier", "Only direct flights"]
}
```

- Flight times are ISO 8601 local times with offset (`2026-12-05T11:00:00-08:00`); the UI shows them as
  written, in each airport's local time.
- `suggestions` become the example prompts cycling in the input.
- Confirmations live in `reply`: Roger confirms a booking in the conversation, often with a follow-up
  question (mixed initiative), so the UI has no separate confirmation screen.
