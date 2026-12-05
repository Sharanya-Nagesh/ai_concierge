# AI Concierge Frontend starter
React + TypeScript + Vite + Tailwind v4 starter. Contains a responsive three-zone shell, navigation for Chat/Documents/Planner/Recommendations/Memory/Settings, demo chat composer, `/health` status check, and a small fetch API helper.

Run: `npm install`, copy `.env.example` to `.env` (`Copy-Item .env.example .env` in PowerShell), then `npm run dev`.

The chat reply is intentionally a UI preview, not an API-connected response. Connect it only after checking the live FastAPI routes and request/response schemas in `/docs` or the backend routers. Do not assume old API spec endpoints are implemented.
