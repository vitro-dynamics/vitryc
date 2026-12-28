# Vitryc — The thesis

> **Vitryc determines what can be established about an AI execution, identifies what cannot yet be established, and determines what additional evidence is required to resolve the uncertainty.**

I think this is the central thesis worth building around.

As AI moves from generating information to executing consequential actions, organizations need to answer a fundamentally different set of questions:

- What did the intelligence propose?
- What was it authorized to do?
- What actually happened?
- Did the outcome comply with the authorization?
- Can we independently establish that conclusion?
- If not, what evidence would resolve the uncertainty?

Vitryc is intended to sit between AI execution and independent verification.

It is not another intelligence model. It is a proposed **independent verification and forensic investigation layer for machine intelligence.**

## 1. Where we are today

According to your latest supplied development report:

| Milestone | Status |
|---|---|
| Proof of concept | 🟢 v1.1 |
| Technical documentation | 🟢 v14 |
| Research experiments | 🟢 Through Experiment 21 |
| Provider-independent verification | 🟢 Implemented |
| Local Qwen3-4B inference | 🟢 Integrated |
| Synthetic acceptance scenarios | 🟢 33 passed |
| Simulated execution histories | 🟢 64 evaluated |
| Historical model compatibility | 🟢 Regression tested |
| Comparative evaluation | 🟢 Initial round completed |
| Evidence Sufficiency Engine | 🟡 Proposed |
| Commercial AI integration | ⚪ Pending |
| Independent enterprise evidence infrastructure | ⚪ Pending |

**Last reported commit:** `d69b9c4`

## 2. What we learned

The most significant result in Experiment 21 wasn't that Vitryc worked. It was that **a correct AI response does not establish a correct execution.**

| Available information | Minimum unavoidable errors in the constructed cases |
|---|---:|
| AI proposal alone | 24/48 |
| AI proposal + authorization | 16/48 |
| AI proposal + authorization + destination evidence | 0/48 |

This illustrates why the information available to a verifier matters as much as the sophistication of the verifier itself.

However, the equally important finding was that a simple reconciliation rule matched Vitryc when provided with identical evidence.

That should shape our entire strategy going forward.

**Our competitive advantage has not yet been demonstrated.** It needs to come from solving the larger investigation problem, not simply from calculating a result that conventional software can already calculate.

## 3. Where we're going

I would organize the next development phase around five capabilities.

| Capability | Purpose |
|---|---|
| **Observation** | Establish what occurred across otherwise disconnected systems. |
| **Verification** | Determine whether the observed execution satisfied the applicable rules. |
| **Evidence sufficiency** | Determine whether the available information supports a definitive conclusion. |
| **Evidence acquisition** | Identify and retrieve the minimum additional authorized evidence necessary. |
| **Reconstruction** | Reproduce historical investigations independently of subsequent model changes. |

### Our next research milestone

**Experiment 22 — The Evidence Sufficiency Engine**

| Experiment | Research objective |
|---|---|
| 22A | Automatically identify missing evidence. |
| 22B | Determine which observations distinguish competing histories. |
| 22C | Calculate the least expensive sufficient evidence set. |
| 22D | Retrieve permitted evidence and repeat verification. |
| 22E | Compare against conventional logging and reconciliation. |
| 22F | Quantify accuracy, investigation time, evidence cost and operational effort. |

I've included 12 proposed acceptance scenarios for 22A in the downloadable package so you can begin working on this immediately.

## 4. The larger opportunity

My recommendation is to position Vitryc around a progression of increasingly valuable questions:

| Category | Fundamental question |
|---|---|
| AI monitoring | What did the AI say? |
| AI observability | What happened during execution? |
| AI evaluation | Did the AI produce the expected response? |
| AI governance | Was the action permitted? |
| **Vitryc's intended differentiation** | **What can we independently establish, and what additional evidence would resolve what we cannot?** |

Existing platforms may already address portions of these questions. Our research needs to establish whether Vitryc can combine them more effectively, economically and reliably.

That is the commercial and scientific hypothesis to test.

---

## 5. Recovering the actual application

Your conversation confirms the repository exists on Chris's machine at:

`/home/chris/code/vitryc/`

And the complete integrated application was reportedly saved at:

`/home/chris/.local/state/vitryc/private/argus-integrated-1.1.zip`

We need to get those files shared with your `sal` account. Once we have them, we can reconcile the implementation against this working thesis, identify any developments beyond v1.1 and continue from the actual engineering checkpoint.

**My recommendation is to preserve two parallel tracks going forward:**

- **Vitryc Research:** mathematical foundations, experimental methodology, evidence sufficiency and scientific differentiation.
- **Vitryc Engineering:** verification infrastructure, integrations, investigation workflows and commercial product development.

Neither should outrun the other.

The guiding principle I would keep at the center of both is:

> **Vitryc should never claim to know more than its evidence permits. Its value is knowing what can be proven, what remains unknown, and how to close the gap.**
