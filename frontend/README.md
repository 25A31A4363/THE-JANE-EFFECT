# THE JANE EFFECT — Frontend V1.0

Evidence-grounded investigative intelligence workspace built with React 18, TypeScript, Vite, TanStack Query, React Flow, and PDF.js.

## Configuration

Copy `.env.example` to `.env`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

## Commands

```powershell
# Install dependencies
npm install

# Run development server (http://localhost:5173)
npm run dev

# Typecheck and production build
npm run build

# Run Vitest unit & component tests
npm test

# Run Playwright E2E suite (requires backend on :8000 & frontend on :5173)
npx playwright test
```

## Unified Launch

From the project root (`Patrick Jane/`):

```powershell
.\start_project.ps1
```
