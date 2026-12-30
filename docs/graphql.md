# Studio GraphQL

Use `POST /api/projects/{project-uuid}/graphql` at the exact loopback address
shown by `make self-host`. This is part of Studio, not a second server. Send
`Authorization: Bearer …`, `Content-Type: application/json`, and a JSON object
with `query` (string), optional `variables` (object) and optional `operationName`
(string). The URL selects the project; operations can't switch projects.

| Operation | Roles | Result |
| --- | --- | --- |
| `overview` | viewer, reviewer, owner | Project revision and cases, most recently changed first |
| `case(id: ID!)` | viewer, reviewer, owner | One case's summary, content pin and review history in version order |
| `activity` | viewer, reviewer, owner | Recent ingestion and review events |
| `members` | owner | Project members and assigned roles |
| `electricStatus` | viewer, reviewer, owner | Electric Postgres Sync availability and published tables |
| `runs` | viewer, reviewer, owner | Recorded DevTools agent executions and forked replays |
| `run(id: ID!)` | viewer, reviewer, owner | Full execution run with recorded span payloads and evidence status |
| `compareRuns(original: ID!, experiment: ID!)` | viewer, reviewer, owner | Side-by-side comparison between an original run and a forked replay |
| `forkRun(runId: ID!, input: ForkRunInput!)` | reviewer, owner | Fork a recorded run from a step with cassette replay & write-tool guardrails |
| `submitReview(caseId: ID!, input: ReviewInput!)` | reviewer, owner | Append an idempotent reviewer note/disposition |
| `manageMember(input: MemberMutationInput!)` | owner | Issue a non-owner token or remove a member |
| `submitCapture(input: CaptureInput!)` | writer, owner | The same case UUID and SHA-256 pin as `POST …/captures` |
| `submitPlayback(requestJson: String!)` | owner | Check evidence against a configured policy and save the case |

Fetch the embedded documented GraphQL SDL at `GET /api/projects/{project-uuid}/graphql/schema` with any authenticated project token.

## Try it

With Studio running, run this in a second terminal at the checkout. Enter the
port, project UUID and a **read-capable** token when prompted. The token isn't
placed in shell history, the URL or the GraphQL document.

```sh
.venv/bin/python - <<'PY'
from getpass import getpass
from uuid import UUID
import httpx

port = int(getpass('Studio port: '))
project = UUID(getpass('Project UUID: '))
url = f'http://127.0.0.1:{port}/api/projects/{project}/graphql'
headers = {'Authorization': 'Bearer ' + getpass('Studio token: ')}
with httpx.Client(trust_env=False, headers=headers) as client:
    def request(query, **variables):
        result = client.post(url, json={'query': query, 'variables': variables})
        result.raise_for_status()
        body = result.json()
        if 'errors' in body:
            raise ValueError(body['errors'])
        return body['data']

    overview = request('{ overview { revision items { id title status } } }')['overview']
    print(overview)
    if overview['items']:
        print(request('query($id: ID!) { case(id: $id) { pin item { run version } } }',
                      id=overview['items'][0]['id']))
PY
```

To submit metadata instead, use a writer or owner token and replace the lines
starting at `overview =` with the following, still inside the `with` block:

```python
    from vitryc.capture import observe
    from uuid import uuid4
    with observe(str(uuid4()), source='graphql-example') as run:
        with run.span('lookup', kind='tool'):
            sum(range(100))
    print(request('mutation($c: CaptureInput!) { submitCapture(input: $c) { id pin } }',
                  c=run.export()))
```

Retry with the **same exported object** to get the same receipt. Reusing the run
label with different data conflicts. Send only metadata, not credentials,
prompts or tool results. The normal capture validator runs before ingestion:
use `format: "vitryc-capture-1"`, 1–256 spans, and include both token fields in
each span, with `null` for unavailable counts. Use variables for large inputs.

To check a playback instead, use an owner token and pass the **original text**
of a full Studio request (such as a file in `demo/` in the ZIP). Sending it
as a string avoids truncating evidence integers to GraphQL's 32-bit Int type.
The server chooses the rules, not the request.

```python
    from pathlib import Path
    print(request('mutation($raw:String!) { submitPlayback(requestJson:$raw) { id pin } }',
                  raw=Path('demo/support.json').read_text(encoding='utf-8')))
```

## Complete schema

```graphql
type Query {
  overview: Overview!
  case(id: ID!): Case!
}
type Overview { revision: Int!, items: [Item!]! }
type Item {
  id: ID!
  title: String!
  run: String!
  kind: String!
  status: String!
  source: String!
  disposition: String!
  version: Int!
  created: String!
  updated: String!
}
type Case { item: Item!, pin: String!, reviews: [Review!]! }
type Review { version: Int!, actor: String!, created: String!, disposition: String! }
type Mutation {
  submitCapture(input: CaptureInput!): Receipt!
  submitPlayback(requestJson: String!): Receipt!
}
type Receipt { id: ID!, pin: String! }
input CaptureInput {
  format: String!
  run: String!
  source: String!
  status: CaptureStatus!
  duration_ms: Int!
  spans: [SpanInput!]!
}
input SpanInput {
  name: String!
  kind: SpanKind!
  status: CaptureStatus!
  duration_ms: Int!
  input_tokens: Int
  output_tokens: Int
}
enum CaptureStatus { ok error }
enum SpanKind { model tool step }
```

Timestamps are UTC ISO 8601 strings. Lists reflect Studio's project and review
quotas. This schema doesn't expose raw payloads, review notes or credentials.

## Limits and errors

- One JSON object, one operation, one root field. No batching, subscriptions,
  fragments, `__` fields or repeated sibling fields (even with different aliases).
  Maximum depth 3, counting the root field. The schema is built locally.
- Maximum body 128 KiB; query text at most 4,096 characters and 256 GraphQL tokens.
- Check both HTTP status and the JSON body. HTTP 200 contains `data` on success
  or `errors` for syntax, schema, selection or variable errors. Error messages
  omit the submitted values. Studio uses its normal HTTP errors for malformed
  requests or invalid captures (400), authentication (401), access (403),
  missing cases (404), conflicts (409), oversized bodies (413) and storage
  failures (503).
