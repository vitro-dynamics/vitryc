"""Exercise the real synchronous provider SDKs without sockets, credentials or model calls."""

from contextlib import closing
import json

import anthropic
import httpx
import openai

from vitryc import ExecutionStore, trace
from vitryc.integrations.providers import instrument_anthropic, instrument_openai
from vitryc.sdk.localization import _comparison_output


def exercise(provider, store):
    sent = []

    def reply(request):
        body = json.loads(request.content)
        sent.append(body)
        text = body["messages"][0]["content"] if "messages" in body else body["input"]
        common = dict(id=f"answer-{len(sent)}", model=body["model"])
        if request.url.path == "/v1/chat/completions":
            payload = dict(
                **common,
                object="chat.completion",
                created=len(sent),
                choices=[
                    dict(
                        index=0, finish_reason="stop", message=dict(role="assistant", content=text)
                    )
                ],
                usage=dict(prompt_tokens=7, completion_tokens=2, total_tokens=9),
            )
        elif request.url.path == "/v1/messages":
            payload = dict(
                **common,
                type="message",
                role="assistant",
                content=[dict(type="text", text=text)],
                stop_reason="end_turn",
                stop_sequence=None,
                usage=dict(input_tokens=7, output_tokens=2),
            )
        elif request.url.path == "/v1/responses":
            payload = dict(
                **common,
                object="response",
                created_at=len(sent),
                status="completed",
                output=[
                    dict(
                        type="message",
                        role="assistant",
                        id=f"msg-{len(sent)}",
                        status="completed",
                        content=[dict(type="output_text", text=text, annotations=[])],
                    )
                ],
                usage=dict(input_tokens=7, output_tokens=2, total_tokens=9),
            )
        else:
            raise ValueError("Unexpected SDK endpoint")
        return httpx.Response(200, json=payload)

    http = httpx.Client(transport=httpx.MockTransport(reply), trust_env=False)
    config = dict(api_key="offline", http_client=http, max_retries=0)
    if provider == "anthropic":
        client = instrument_anthropic(
            anthropic.Anthropic(base_url="https://example.invalid", **config)
        )
    else:
        client = instrument_openai(openai.OpenAI(base_url="https://example.invalid/v1", **config))
    outputs = []
    with client:
        for prompt in ("hold", "hold", "promote"):
            messages = [dict(role="user", content=prompt)]
            with trace(provider, store=store) as session:
                if provider == "anthropic":
                    text = (
                        client.messages.create(model="offline", messages=messages, max_tokens=12)
                        .content[0]
                        .text
                    )
                elif provider == "chat":
                    text = (
                        client.chat.completions.create(model="offline", messages=messages)
                        .choices[0]
                        .message.content
                    )
                else:
                    text = client.responses.create(model="offline", input=prompt).output_text
                session.set_decision(text)
            run = store.get_run(session.run.id)
            (span,) = run.spans
            if (
                text != prompt
                or run.decision != prompt
                or span.output["id"] != f"answer-{len(sent)}"
                or span.context != (prompt if provider == "responses" else messages)
                or (span.input_tokens, span.output_tokens) != (7, 2)
            ):
                raise RuntimeError(f"{provider}: client, usage or trace mismatch")
            outputs.append(_comparison_output(span))
    if len(sent) != 3 or outputs[0] != outputs[1] or outputs[1] == outputs[2]:
        raise RuntimeError(f"{provider}: failed drift control")
    print(f"{provider}: native response, persisted usage and changed content verified")


if __name__ == "__main__":
    print(f"Offline transport only: openai {openai.__version__}, anthropic {anthropic.__version__}")
    with closing(ExecutionStore()) as store:
        for endpoint in ("chat", "responses", "anthropic"):
            exercise(endpoint, store)
