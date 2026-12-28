# Vitryc · Agent response integrity

**Technical brief 01 · Salvatore Argentieri · Engineering prototype · 26 Dec 2026**

**Project.** This local prototype checks a claim in an AI agent’s structured response. The host application captures the response. The verifier checks signed records from the identity service, approval authority and processor. An engineer can replay each decision without repeating the action.

## 01 · Keep the response and its integrity record together

```text
Agent ──► Host application ──► Response Y ───────────┐
                │                                   ├──► Pair Ω
                └──► Verifier ──► Integrity record I ┘
                         ▲
          Signed evidence and policy
```

The host keeps the exact response bytes. Vitryc matches tool calls to results by ID. Optional checks of model weights cannot prove authorization.

$$
\Omega_t=(Y,I_t) \qquad I_t=V(Y,K,E_t)
$$

$K$ specifies the rule. $E_t$ contains the accepted evidence. $V$ records the result, the missing evidence and a digest of the response.

## 02 · Know when a decision is possible

Let $M(h)$ be the observations for history $h$. Let $p(h)$ be the correct answer. A verifier can always give a correct, definite answer only if:

$$
M(h_1)=M(h_2) \quad\Longrightarrow\quad p(h_1)=p(h_2)
$$

```text
History A:  One refund  ──► One visible receipt ──┐
                                                ├──► Exactly one? UNKNOWN
History B:  Two refunds ──► One visible receipt ──┘
```

A missing page can hide a second refund. If all possible histories agree, report the common answer. If they disagree, report **unknown**. If no history fits, stop and check the evidence.

## 03 · Replay the same response with new evidence

**Claim: The simulated refund was authorized and successful.**

| Step | New evidence | Result for this claim |
|---:|---|---|
| 2 | The simulator records execution. | Unknown |
| 3 | The processor reports success. | Established |
| 4 | The issuer corrects the approval to “no.” | Refuted |

The response and original permit do not change. The new evidence changes the result. Replay does not issue another permit.

**Verification.** The paired rule matched all 2,916 test cases for independent Boolean conditions. The revised policy engine matched all 709,344 cases in a separate Boolean test. It resolved 55,416 cases that the previous version left open.

**Limits.** The prototype checks two refund claims, not free text. A signature does not prove that the source is correct. The record does not prove who wrote the response. No funds moved.
