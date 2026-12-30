# Vitryc / Private pilot

**Internal preparation:** [Market positioning](Vitryc-Market-Positioning.pdf) · [Technical reference](Vitryc-Internal-Math-to-Logic-Guide.pdf). Use the buyer brief and films for the working session.

## Landing page

**For engineering teams building agents that take action**

# Fork the run. Change one read. Test the fix.

Vitryc is a local-first debugger for AI agents. Fork a recorded run, replace a suspect tool result and see what the agent tries next. In a default Python fork, Vitryc blocks wrapped write tools before they run.

**[Request a 30-minute working session](https://vitrodynamics.io)** · [Download the two-page brief](Vitryc-Sales-Brochure.pdf)

### The $42 refund

The payment was confirmed. The policy lookup returned a $20 limit. The agent rejected the refund.

Suppose the limit should have been $50. Would you change the prompt, or would fixing the policy lookup be enough?

- **Keep the order.** Replay the recorded lookup for order S17 instead of querying the database again.
- **Change the policy.** Return the $50 policy and run the agent forward. It calls `issue_refund`. Vitryc blocks the wrapped write.
- **Remove the override.** Recheck the current agent. The original limit comes back. Fix the lookup, then test again. The separate Python SDK example also shows how an explicit mock lets the agent finish without issuing a refund.

That’s the result for this scripted offline example. Your policy owner still decides which limit was correct.

### What a fresh run can miss

Today’s order status might differ from yesterday’s. Recreating the old state by hand means deciding which values to stub before you know which ones matter. With Vitryc, start from matching reads in the recording. Review what replayed, what changed and which action the agent attempted.

The same question comes up in deployments. Would an agent still promote a canary if it saw the global error rate? In the rollout example, a regional probe reports 0.02%. The global reading is 0.47%, above the 0.10% limit. With that change, the agent recommends rollback. No traffic moves. Before the global observation arrives, the review stays open.

### Try one disputed decision

Bring a synthetic version of one workflow. Name the suspect read, the write to guard and the behavior you expect. We’ll compare the original and the fork, then give a second engineer the case to reproduce. Can they explain the difference and identify where the write stopped?

Use trusted code in an isolated test environment. The write guard covers wrapped tools, not arbitrary code. Studio needs a registered runner to recompute downstream behavior.

**[Plan a private pilot with Vitro Dynamics](https://vitrodynamics.io)**

---

## Cold email

*Illustrative recipient: Maya, the engineering lead for a returns agent that hands exceptions to human reviewers. Use this opening only when the recipient’s workflow matches.*

**Subject: Before a refund goes to manual review**

Maya,

When your returns agent hands a refund to a reviewer, can your team tell whether a different policy lookup would have kept it in the automated flow?

In our $42 demo, the agent rejects the request under a $20 limit. We replay the recorded order and substitute a $50 policy. This time the agent tries to issue the refund. Vitryc blocks that wrapped call, so we can inspect the attempt before mocking the response.

Would you have 30 minutes to try one synthetic handoff case? A made-up order and two versions of the rule are enough.

Sal · Vitro Dynamics

---

## Founder post

I like debugging questions you can answer with a $42 order.

A payment is confirmed. The agent rejects the refund. The trace shows it read a $20 limit.

Now suppose the limit should have been $50. Would the agent still reject it?

That’s the question we built Vitryc to test. In our offline demo we reuse the recorded order, change the policy result and run the agent forward.

The most useful moment is when the run stops.

The agent tried to issue a refund. Vitryc blocked the wrapped write. We can inspect the attempt before deciding whether to go further. On a second fork we explicitly mock the refund response, and the agent finishes with “approved.”

That tells us what changed the behavior in this example. We still need the policy owner to tell us which rule was right.

If you lead an agent team, what’s the one read you’d want to change? We’re opening private working sessions around synthetic cases. Message me with the type of workflow, not a production trace.

---

## Demo follow-up

**Subject: The blocked refund and a pilot for your review queue**

Maya,

Here’s the [two-page brief](Vitryc-Sales-Brochure.pdf). The Studio walkthrough shows a blocked refund **attempt**. The separate Python SDK example goes one step further: a second fork finishes with **approved** because we supply a mock response. Neither example issues a refund.

For your returns queue, I’d pick one handoff the team disagrees about. Could you bring a fictional order, the two policy excerpts and the action your policy owner expects? Please leave customer data, credentials and production traces out of the example.

We’ll use an isolated test runner, mark the write boundary and compare both versions. Let’s call the pilot useful if a second engineer can reproduce the result, show where the write stopped and explain whether the policy change affected the handoff.

Would Tuesday or Thursday work for a 30-minute session with the engineer who owns that tool?

Sal · Vitro Dynamics
