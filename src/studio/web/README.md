# Vitryc Studio web

The browser app for Vitryc Studio: React and TypeScript, compiled by esbuild. Needs Node 22 or later.

```sh
cd src/studio/web
npm ci
npm run build   # type-checks, then writes dist/{index.html,app.js,app.css}
npm test        # runs the compiled bundle in happy-dom against a mocked API
```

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
