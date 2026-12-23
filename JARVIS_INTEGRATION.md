# Jarvis local integration

The local desktop companion signs into the fictional demo administrator account and fetches
GET /api/admin/jarvis-report. The endpoint requires the existing demo session, returns
aggregate class attendance, current fee balances, the trailing seven-day summary and office
queue, and has no write routes. It never returns student names, guardians, payment references
or contact details. Money is represented in pesewas. The default day follows the EduOS
dashboard's latest school day; weekly attendance uses only marked rows. Results reflect the
demo database, not a real institution or a production AI.

Start EduOS using python -B serve.py (port 4173). Open the existing Jarvis for Schools
Electron project and click Connect EduOS demo. It obtains a fresh session via the demo-only
public credentials, stores the cookie only in the Electron main process, and fetches reports
on demand. On disconnect the application clears and revokes its session. The desktop renderer
uses a narrow IPC bridge, no Node access, and no direct web requests.

Production handoff: the backend must provide authenticated, tenant-scoped reporting,
administrator entitlement/subscription checks, secure session storage and expiry, TLS, a
server-side assistant with restricted tools, and authorization/audit for any mutations.
Do not ship the public demo sign-in, localhost address, or sample database for real schools.

## Central AI credential and school access
The local demo uses a single centrally managed Gemini key. NexBridge operator:
run python -B configure_jarvis_gemini.py in the EduOS project, verify the AI Studio
project is Free tier without billing, and enter the API key in the hidden prompt.
The script verifies one non-sensitive connection test before storing DPAPI-encrypted
ciphertext under the operator's LocalAppData. The server retrieves it without
revealing it to schools, source control or the installer.

GET /api/admin/jarvis-ai returns only configuration status/model to a signed-in demo
administrator. POST /api/admin/jarvis-intent requires the same admin session and
correct origin, accepts only up to 32 known generic report keywords, and returns
one allowlisted report intent. No raw transcripts, records, keys, or model-generated
commands leave/enter school storage. The demo-wide limiter permits at most five
attempts per minute and thirty per hour, two concurrent requests, and no paid
fallback. Local reports continue if AI is unconfigured or quota is exhausted.

Production backend handoff: use the hosting provider's encrypted secret manager
and inject GEMINI_API_KEY, not DPAPI on client devices. GEMINI_FREE_PROJECT=1 is
required for this free-tier fictional-data gateway. Replace demo sign-in with
real school/administrator authentication, enforce tenant and paid-plan entitlements
per request, persist per-school and shared rate limits, monitor costs, and use HTTPS.
Google free-tier inputs may be used to improve products; never send real school
records or audio to the free tier. Provider quota is shared, not unlimited; a
production commercial rollout requires privacy review and an appropriate plan.
The current local server is not deployed or a production multi-tenant service.

## Embedded School Administration assistant

Use the Jarvis icon in the shared admin top bar. The panel uses the existing authenticated session, not demo credentials embedded in the browser; no new tab or desktop installation is needed for schools. Local reports, contextual follow-ups and managed AI use the existing server endpoints. Browser microphone capture is opt-in, up to 12 seconds, encoded to PCM in memory and sent only to the same-origin authenticated local /api/admin/jarvis-voice endpoint. The demo reuses the locally installed Whisper model and dependency environment, with one concurrent transcription and bounded rate limits. Browser speech playback uses installed local English voices only. Production needs a provisioned server speech runtime, HTTPS, verified school subscription and administrator authorization, privacy and retention review, tenant-scoped endpoints, and per-school rate limits. No audio is sent to Gemini. Never expose the centrally managed key to school browsers.
