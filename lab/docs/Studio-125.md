# Studio 125 · A private decision review loop

**Question:** Did evidence available at each cutoff support the same action? Reconstruct the finding without repeating the action or asking a model. Studio is a single offline HTML file, not a tenant service, signed attestation or authority to approve a payment. The PostgreSQL/Electric host pilot is separate; the browser never receives database credentials.

## Try the included examples

Open `Studio.html` locally. Select **Split refund**. At T10 the action is fixed. Change the earlier view to T11: the processor reported success, but approval is missing. At T14 approval is recorded. At T18 it was corrected to no. Select **Changes only** to isolate `approval`. The order total and processor outcome did not change. A success report is not proof of bank settlement.

The queue also contains a processor correction, a missing release review and a cold-chain reading that arrived later. Queue badges show each case's **latest included** finding, not the selected earlier finding. A completed evidence set can still violate the policy. Leaf checks include inactive alternatives and are not votes. Review notes are local drafts per packet and pair of cutoffs; closing or reloading loses them. Export before leaving. The example pin and packet are supplied together for convenience, not independent trust.

## End-to-end exercise with the installed wheel

Use a fresh private directory. No source checkout, model, SQLite file, PostgreSQL or Electric needed for this exercise. Python 3.13 recommended. For this demo the known contract pin is supplied below; do not reuse it for a different contract. Install `vitryc-0.27.0rc3-py3-none-any.whl` into an empty environment first.

```sh
python -c 'from vitryc import Vitryc; Vitryc.init("demo", use_case="refund-dispute")'
playback() {
  python -m vitryc.commands.playback --project demo --trace demo/trace.json \
    --run dispute-S17 --contract refund-dispute-v1 --at 10 --known 15 \
    --pin 15fe93545ae4e44d9520abc1af8fca29271c3179f37c405652bcd93cea05fe5f "$@"
}
playback export case.json
```

The printed SHA-256 packet pin should be `7f12812a054313f49f2cbed74be26a9b75c7ccffb0efb2d456a76e18da1c2152`. **Keep the original independently.** Export uses exclusive creation. The trace and packet limits are 4 MiB each. In Studio choose **Open packet**, select `case.json`, supply that pin and choose **Check and open**. Use a modern browser supporting local Web Crypto. A mismatch does not add a case. Import requires a trusted operator's Core export, not arbitrary JSON.

Compare T12 to T15: the receipt changes from 4200 to 2400 cents for the same order. The approval is unchanged. Write a note, choose **Escalate**, export and use the downloaded path below. The receipt contains the packet digest, two cutoffs and statuses, disposition and your text; no raw source facts unless you put them in the note. Leave out sensitive data.

```sh
playback verify review-7f12812a0543-12-15.json \
  --packet-pin 7f12812a054313f49f2cbed74be26a9b75c7ccffb0efb2d456a76e18da1c2152
```

This command **rebuilds from the original trace**, not the Studio file. Expect `T12 clear → T15 violation`. Exit 0 means the two recorded findings match; exit 2 means an input or comparison failure. It cannot authenticate a person, their notes or a disposition. A person can select other valid cutoffs and write another valid note. Neither command writes a review to the project or performs an external action.

## SDK

```python
import json
from pathlib import Path
from vitryc import Vitryc

client = Vitryc('demo')
packet = client.playback(
    'dispute-S17', source=json.loads(Path('demo/trace.json').read_bytes()),
    contract='refund-dispute-v1',
    pin='15fe93545ae4e44d9520abc1af8fca29271c3179f37c405652bcd93cea05fe5f',
    at=10, known=15,
)
assert packet.pin == '7f12812a054313f49f2cbed74be26a9b75c7ccffb0efb2d456a76e18da1c2152'
```

Use `source=3` (CLI `--version 3` instead of `--trace`) to review version 3 of an already saved contract run. The version contributes to the pin. Verify a receipt with `packet.verify_review(receipt_bytes, pin=retained_packet_pin)` on a **freshly generated** packet. Never construct a `Packet` directly from an uploaded file or accept an expected pin from its own receipt. `0 ≤ at ≤ known ≤ 2^53−1` for portable clock values. Fact values are presented as JSON text, preserving integers larger than the JavaScript exact range.

## Scope and safety

- A packet contains all selected **visible** facts, including context, historical values, corrections, agent names and policy checks. It is not redacted. Open only trusted builds, limit access to the full interval, store privately and delete according to the agreed retention policy. Moving the cutoff is not access control. Neither sample nor exported file is safe to publish by default.
- The pin binds the projected views, not a complete source history, source identity or ingestion coverage. An unrelated later change outside those views need not change the pin. Retain sources, independent contract approval, project identity, journal version and pin separately. CLI input is a minimal trace or selected contract journal version, not an untrusted policy definition or a raw observed tool transcript.
- No manual disposition changes the finding. For the optional server-side notes path and its limitations see [Electric](Electric.md). No browser upload, user auth, automatic sync, managed retention, production tenant access or recovery guarantee is included.

## Validation and rebuilding

`python -B -m unittest tests.test_playback_sdk` checks leakage outside the selected time window, version parity, review mismatch, wrong source or pin, exact monetary values and no implicit writes. To rebuild from the full source tree with `tsc` available (tested with TypeScript 7.1.2), run `python -B -m showcase.studio.build Studio.html` using a new destination. Only the four fixed synthetic fixtures are embedded. For this build a Node DOM smoke check ran the compiled code, including an incorrect pin, a real wheel export, cutoff changes, draft isolation and a captured JSON download. The [captured receipt](../engineering/electric/studio-example.json) is replayed in the live PostgreSQL/Electric check. This tests compatibility, not real reviewer outcomes, browser download permissions or customer time savings.
