# Author a draft without writing JSON

Open the [Contract builder](http://127.0.0.1:8765/builder) on the [local service](Developer-quickstart.md). Use fictional data only. The builder loads `/starter` and sends simulations to `/draft`. It does not install contracts, save traces or write to the journal. Reloading discards edits.

## Try a second rule

1. Keep the `publish-v2` example and **Occurred by** 20. The **Known by** shortcuts 21, 25 and 30 should show `unknown`, `clear` and `violation` respectively. The review arrives at 25; a correction arrives at 30.
2. Under `artifact-v1`, choose **+ Add constant**. Name it `allowed`, choose **Text list** and put `build-99` and `build-100` on separate lines.
3. Choose **+ Add rule**. Label it `Artifact is on the release list`, select **Is in list (in)** and use `artifact` on the left and `allowed` on the right. Keep **All must pass**.
4. Test at 25. Expect `violation`: `build-42` matches the approved build but is absent from the list. Add `build-42` on a third line and test again. Expect `clear`.

## Build your own policy

Choose **+ Add policy** and give it a unique ID. Use that ID in **Required records** for each record that needs it. Changing a policy ID does not rewrite record bindings or observations. For a new contract, set a new contract ID, question and target. Every required record must be the target or a direct or indirect parent of it.

Each rule compares **two different field names**. For example, compare `total` with `cap` and define `cap` as an integer constant; typing `500` in the right field would request a field named `500`. Constants apply to every record using the policy. A trace cannot override them. Reference every constant and observed fact in a rule.

| Operator | Left | Right |
| --- | --- | --- |
| `eq`, `ne` | Text or integer | Same type as left |
| `lt`, `le` | Integer | Integer |
| `in` | Text | Text list |
| `subset` | Text list | Text list |
| `sum_le` | Integer list | Integer limit |

Text is nonblank without outer spaces. Use integers from 0 through 9,007,199,254,740,991. Lists take one value per line; blank means an empty list. Choose **All must pass**, **Any can pass** or **If / then / else** (exactly three rules in that order). A contract takes 1–32 policies with 1–64 checks each.

**Use an empty trace** temporarily ignores the example without deleting it. This lets you validate a new definition with no matching events; expect `unknown`, not proof of a pass. To simulate custom evidence, uncheck the box and supply **Trace JSON** separately.

## Advanced editing and download

**Advanced JSON** opens the current policies. After editing JSON, **Test draft** before returning to **Guided rows**. Nested groups and values that cannot round-trip through rows stay in JSON; you can still test and download them there. Duplicate JSON keys are rejected, not silently merged.

Edits and mode changes invalidate the previous result. **Download draft JSON** becomes available only after the current draft validates. It exports the definition, not the trace or finding. `unknown` and `violation` are valid simulation results, not approvals. Review the file before [merging it under a new ID](Developer-quickstart.md); never overwrite an installed definition.
