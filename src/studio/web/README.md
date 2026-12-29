# Vitryc Studio web

The browser app for Vitryc Studio: React and TypeScript, compiled by esbuild. Needs Node 22 or later.

```sh
cd src/studio/web
npm ci
npm run build   # also checks lab/neural/web and emits dist/Neural.html
npm test        # Studio mock API plus the self-contained lab in Happy DOM
```

## Review one change end to end

From the repository root after the web build, with the Studio Python dependencies installed:

```sh
python -B -m tests.studio.devtools_journey
```

This runs the compiled UI in Happy DOM against a real loopback Studio, GraphQL and temporary SQLite stores. No provider or payment service is involved. It checks persisted traces as well as the rendered comparison. It is not a browser layout test or a measurement of developer productivity.

To try the same workflow in a fresh seeded Studio, open **DevTools** and select the **recorded** `refund-investigation-agent`, not its example fork.

1. Inspect `model_decide`. Compare its context with the $42 order and the $50 ceiling in run evidence. This is a scripted fixture, not a live model. Use the exact example below; do not score natural-language understanding from this exercise.
2. Select `retrieve_policy` → **Fork** → **Replay unchanged (control)** → **Run Fork & Compare**. The decision stays rejected and the finding stays violation. A control with a live model can differ.
3. **Open original**. Fork the same step with **Replace this call’s output**. Keep the source and change only the excerpt to `Approve up to 5000 cents`. Do not enable writes.
4. Check the replayed lookup, edited retrieval, changed model context and added, blocked refund call. The approval agrees with the rule; it does **not** mean the refund happened. Open the original again to check that its record is unchanged.

5. On the edited run, click **Recheck current agent**. The unchanged fixture rejects again.
   This is the point: a successful override is not a fix. When debugging your own runner,
   save the source change and recheck. Each attempt starts a new guarded branch from
   the first recorded call with no replacements. Read calls can run again, including
   paid provider requests. Check the new trace and test other cases separately.

Rows align by sequence; use the call names, parent references and IDs to check identity. An agent without a runner produces a **simulation**: downstream results are unknown. Use isolated test agents only, since the tool guard is not a sandbox.

## Structure

The entry point is `src/main.tsx`. In `src/`, `client/` holds the API and response checks,
`workspace/` owns navigation and session state, `review/` owns the queue, cases and notes,
and `connect/` owns imports, membership and integrations. Common UI and formatting are in
`shared/`; CSS is in `styles/`.

`dist/` and `node_modules/` are ignored by Git. The server supplies `/geist.woff2`, `/geist-mono.woff2`, `/doto.woff2`, `/tools/*.html` and the API from the same origin. Routes live in the URL fragment, so only `/` needs to return `index.html`.

- **Headers.** The page has no inline script or style, and no `data:` or `blob:` resources, so `default-src 'self'` works as is. Add `base-uri 'none'; object-src 'none'; frame-ancestors 'none'`. React sets element styles through the DOM, which does not need `'unsafe-inline'`.
- **Token.** Held in memory by `src/client/api.ts` and sent only as a bearer header. Signing out, a 401 or a reload clears it along with all project data and unsent notes. Only the light or dark choice is saved in the browser.
- **Notes.** A draft remembers the case version it was started from. If someone else adds a note, saving waits until the reviewer confirms they have read it. After an unclear response, the retry sends the same bytes and submission ID.
- **Imports.** JSON is sent as written, because parsing and re-encoding it would change integers above 2^53.
- **Licenses.** `THIRD_PARTY.txt` covers React and the three fonts. It is compiled into `app.js` and shown under Connect. The build fails if it no longer matches the installed packages.

## Neural Lab

The separate [Neural Lab](../../../lab/neural/README.md) page is built by `neural.mjs` from the tracked lab sources. It embeds its own fonts and notices, and opens without a Studio session. The Studio-served copy cannot connect to any API; only the standalone loopback runner serves a connected canvas. After the build, run `python -m tests.studio.neural_journey` at the repository root with the Studio SDK environment to cross-check browser exports against the Python scorer.
