"""Full-payload instrumentation for OpenAI, Anthropic, Google Gemini, open weights, and LangGraph.

Zero hard third-party dependencies: wraps live provider client instances in place
without altering their native return types (Pydantic / SDK objects remain intact),
propagates ``context`` overrides into actual provider request parameters
(``messages`` / ``input`` / ``contents``), and feeds recorded spans into
``vitryc.trace()`` / ``vitryc.fork_run()``.
"""

from __future__ import annotations

import json
import os
from typing import Any, Literal, overload

from vitryc.execution import current_session

ClaudeModel = Literal[
    "claude-opus-4-6",
    "claude-sonnet-4-6",
    "claude-haiku-4-5",
]
OpenAIModel = Literal[
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-4.1",
    "gpt-4o-mini",
    "o4-mini",
]
GeminiModel = Literal[
    "gemini-2.5-pro",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]
XaiModel = Literal[
    "grok-4",
    "grok-3",
    "grok-3-mini",
    "grok-3-fast",
]
DeepSeekModel = Literal[
    "deepseek-chat",
    "deepseek-reasoner",
]
HuggingFaceModel = Literal[
    "meta-llama/Llama-3.3-70B-Instruct",
    "mistralai/Mistral-Small-24B-Instruct-2501",
    "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
]
QwenModel = Literal[
    "qwen3-235b-a22b",
    "qwen3-32b",
    "qwen2.5-72b-instruct",
    "qwen2.5-coder-32b-instruct",
]

ProviderName = Literal[
    "claude",
    "anthropic",
    "openai",
    "gemini",
    "google",
    "xai",
    "grok",
    "deepseek",
    "huggingface",
    "qwen",
    "open_weights",
]

MODEL_CATALOG: dict[str, tuple[str, ...]] = {
    "claude": ("claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5"),
    "anthropic": ("claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5"),
    "openai": ("gpt-5.4", "gpt-5.4-mini", "gpt-4.1", "gpt-4o-mini", "o4-mini"),
    "gemini": ("gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"),
    "google": ("gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"),
    "xai": ("grok-4", "grok-3", "grok-3-mini", "grok-3-fast"),
    "grok": ("grok-4", "grok-3", "grok-3-mini", "grok-3-fast"),
    "deepseek": ("deepseek-chat", "deepseek-reasoner"),
    "huggingface": (
        "allenai/OLMo-2-1124-13B-Instruct",
        "meta-llama/Llama-3.3-70B-Instruct",
        "Qwen/Qwen3-32B",
        "mistralai/Mistral-Small-24B-Instruct-2501",
        "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
    ),
    "qwen": (
        "qwen3-235b-a22b",
        "qwen3-32b",
        "qwen2.5-72b-instruct",
        "qwen2.5-coder-32b-instruct",
    ),
    "open_weights": (
        "allenai/OLMo-2-1124-13B-Instruct",
        "Qwen/Qwen3-32B",
        "meta-llama/Llama-3.3-70B-Instruct",
        "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
    ),
}


def get_model_catalog() -> dict[str, tuple[str, ...]]:
    """Return the provider model catalog with optional VITRYC_MODEL_CATALOG_JSON overrides."""
    catalog = dict(MODEL_CATALOG)
    raw = os.getenv("VITRYC_MODEL_CATALOG_JSON", "").strip()
    if not raw:
        return catalog
    try:
        overrides = json.loads(raw)
    except json.JSONDecodeError:
        return catalog
    if isinstance(overrides, dict):
        for key, vals in overrides.items():
            if isinstance(key, str) and isinstance(vals, list) and all(isinstance(v, str) for v in vals):
                catalog[key] = tuple(vals)
    return catalog


class _AttrDict(dict):
    """Dual dict + attribute-access view used when replaying serialized SDK responses."""

    def __getattr__(self, key: str) -> Any:
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc


def _wrap_attr(value: Any) -> Any:
    if isinstance(value, dict):
        return _AttrDict({k: _wrap_attr(v) for k, v in value.items()})
    if isinstance(value, list):
        return [_wrap_attr(v) for v in value]
    return value


def _to_plain(obj: Any) -> Any:
    """Convert provider SDK response/Pydantic objects into JSON-serializable dicts."""
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _to_plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_plain(v) for v in obj]
    for method_name in ("model_dump", "to_dict"):
        serializer = getattr(obj, method_name, None)
        if callable(serializer):
            try:
                return _to_plain(serializer())
            except (AttributeError, TypeError, ValueError):
                continue
    if hasattr(obj, "__dict__"):
        return {
            k: _to_plain(v)
            for k, v in vars(obj).items()
            if not k.startswith("_") and not callable(v)
        }
    return repr(obj)


def _normalize_usage(plain: Any) -> dict[str, int]:
    if not isinstance(plain, dict):
        return {"input_tokens": 0, "output_tokens": 0}
    usage = plain.get("usage") or plain.get("usage_metadata")
    if not isinstance(usage, dict):
        return {"input_tokens": 0, "output_tokens": 0}
    in_tok = (
        usage.get("input_tokens")
        or usage.get("prompt_tokens")
        or usage.get("prompt_token_count")
        or 0
    )
    out_tok = (
        usage.get("output_tokens")
        or usage.get("completion_tokens")
        or usage.get("candidates_token_count")
        or 0
    )
    return {
        "input_tokens": int(in_tok) if type(in_tok) is int and in_tok >= 0 else 0,
        "output_tokens": int(out_tok) if type(out_tok) is int and out_tok >= 0 else 0,
    }


def _wrap_model_method(
    original_fn: Any,
    *,
    span_name: str,
    provider: str,
    context_key: str,
    default_model: str | None = None,
) -> Any:
    def _serialize(raw: Any) -> Any:
        plain = _to_plain(raw)
        if isinstance(plain, dict):
            return {**plain, "usage": _normalize_usage(plain), "_provider": provider}
        return plain

    def wrapped(*args: Any, **kwargs: Any) -> Any:
        session = current_session()
        if session is None:
            return original_fn(*args, **kwargs)
        context = kwargs.get(context_key)
        effective_model = kwargs.get("model") or default_model
        return session.step(
            span_name,
            original_fn,
            fn_args=args,
            fn_kwargs=kwargs,
            kind="model",
            effect="read",
            model=str(effective_model) if effective_model else None,
            context=context,
            context_key=context_key,
            serialize_output=_serialize,
            deserialize_output=_wrap_attr,
        )

    wrapped.__name__ = getattr(original_fn, "__name__", "create")
    wrapped._vitryc_wrapped = True  # type: ignore[attr-defined]
    return wrapped


def _wrap_openai_compat(
    client: Any,
    *,
    provider: str,
    name_prefix: str,
    default_model: str | None = None,
) -> bool:
    wrapped_any = False
    chat = getattr(client, "chat", None)
    completions = getattr(chat, "completions", None) if chat is not None else None
    if completions is not None and hasattr(completions, "create"):
        fn = completions.create
        if not getattr(fn, "_vitryc_wrapped", False):
            completions.create = _wrap_model_method(
                fn,
                span_name=f"{name_prefix}.chat.completions",
                provider=provider,
                context_key="messages",
                default_model=default_model,
            )
        wrapped_any = True
    responses = getattr(client, "responses", None)
    if responses is not None and hasattr(responses, "create"):
        fn = responses.create
        if not getattr(fn, "_vitryc_wrapped", False):
            responses.create = _wrap_model_method(
                fn,
                span_name=f"{name_prefix}.responses",
                provider=provider,
                context_key="input",
                default_model=default_model,
            )
        wrapped_any = True
    return wrapped_any


def _wrap_huggingface_client(
    client: Any,
    *,
    provider: str = "huggingface",
    name_prefix: str = "huggingface",
    default_model: str | None = None,
) -> bool:
    wrapped_any = _wrap_openai_compat(
        client,
        provider=provider,
        name_prefix=name_prefix,
        default_model=default_model,
    )
    if hasattr(client, "chat_completion"):
        fn = client.chat_completion
        if not getattr(fn, "_vitryc_wrapped", False):
            client.chat_completion = _wrap_model_method(
                fn,
                span_name=f"{name_prefix}.chat_completion",
                provider=provider,
                context_key="messages",
                default_model=default_model,
            )
        wrapped_any = True
    if hasattr(client, "text_generation"):
        fn = client.text_generation
        if not getattr(fn, "_vitryc_wrapped", False):
            client.text_generation = _wrap_model_method(
                fn,
                span_name=f"{name_prefix}.text_generation",
                provider=provider,
                context_key="prompt",
                default_model=default_model,
            )
        wrapped_any = True
    return wrapped_any


def _detect_provider(client: Any) -> str:
    messages = getattr(client, "messages", None)
    if messages is not None and hasattr(messages, "create"):
        return "claude"
    models = getattr(client, "models", None)
    if (models is not None and hasattr(models, "generate_content")) or hasattr(client, "generate_content"):
        return "gemini"
    if hasattr(client, "chat_completion") or hasattr(client, "text_generation"):
        return "huggingface"
    chat = getattr(client, "chat", None)
    completions = getattr(chat, "completions", None) if chat is not None else None
    responses = getattr(client, "responses", None)
    if (completions is not None and hasattr(completions, "create")) or (
        responses is not None and hasattr(responses, "create")
    ):
        base_url = str(getattr(client, "base_url", "") or "").lower()
        if "x.ai" in base_url:
            return "xai"
        if "deepseek" in base_url:
            return "deepseek"
        if "dashscope" in base_url or "qwen" in base_url:
            return "qwen"
        if "huggingface" in base_url or "hf.co" in base_url:
            return "huggingface"
        return "openai"
    if callable(client):
        return "open_weights"
    raise TypeError(
        "Unable to auto-detect provider for client; pass provider='claude' | 'openai' | 'gemini' | 'xai' | 'grok' | 'deepseek' | 'huggingface' | 'qwen'"
    )


@overload
def instrument(
    client: Any,
    *,
    provider: Literal["claude", "anthropic"],
    model: ClaudeModel | str | None = None,
    name_prefix: str | None = None,
) -> Any: ...


@overload
def instrument(
    client: Any,
    *,
    provider: Literal["openai"],
    model: OpenAIModel | str | None = None,
    name_prefix: str | None = None,
) -> Any: ...


@overload
def instrument(
    client: Any,
    *,
    provider: Literal["gemini", "google"],
    model: GeminiModel | str | None = None,
    name_prefix: str | None = None,
) -> Any: ...


@overload
def instrument(
    client: Any,
    *,
    provider: Literal["xai", "grok"],
    model: XaiModel | str | None = None,
    name_prefix: str | None = None,
) -> Any: ...


@overload
def instrument(
    client: Any,
    *,
    provider: Literal["deepseek"],
    model: DeepSeekModel | str | None = None,
    name_prefix: str | None = None,
) -> Any: ...


@overload
def instrument(
    client: Any,
    *,
    provider: Literal["huggingface"],
    model: HuggingFaceModel | str | None = None,
    name_prefix: str | None = None,
) -> Any: ...


@overload
def instrument(
    client: Any,
    *,
    provider: Literal["qwen"],
    model: QwenModel | str | None = None,
    name_prefix: str | None = None,
) -> Any: ...


@overload
def instrument(
    client: Any,
    *,
    provider: Literal["open_weights"] | None = None,
    model: str | None = None,
    name_prefix: str | None = None,
) -> Any: ...


def instrument(
    client: Any,
    *,
    provider: ProviderName | None = None,
    model: str | None = None,
    name_prefix: str | None = None,
) -> Any:
    """Unified, provider-typed instrumentation entry point for Frontier & Open-Weight SDKs.

    Examples:
        vitryc.instrument(client, provider="claude", model="claude-sonnet-4-6")
        vitryc.instrument(client, provider="openai", model="gpt-5.4")
        vitryc.instrument(client, provider="gemini", model="gemini-2.5-pro")
        vitryc.instrument(client, provider="xai", model="grok-4")
        vitryc.instrument(client, provider="deepseek", model="deepseek-reasoner")
        vitryc.instrument(client, provider="huggingface", model="meta-llama/Llama-3.3-70B-Instruct")
        vitryc.instrument(client, provider="qwen", model="qwen3-32b")
        vitryc.instrument(client)  # auto-detect provider
    """
    resolved = _detect_provider(client) if provider is None else provider
    if resolved not in MODEL_CATALOG:
        supported = ", ".join(sorted(MODEL_CATALOG))
        raise ValueError(f"Unsupported provider {resolved!r}. Supported providers: {supported}")

    if resolved in ("claude", "anthropic"):
        return instrument_anthropic(client, name_prefix=name_prefix or resolved, model=model)
    if resolved == "openai":
        return instrument_openai(client, name_prefix=name_prefix or "openai", model=model)
    if resolved in ("gemini", "google"):
        return instrument_google(client, name_prefix=name_prefix or resolved, model=model)
    if resolved in ("xai", "grok"):
        return instrument_xai(client, name_prefix=name_prefix or resolved, model=model)
    if resolved == "deepseek":
        prefix = name_prefix or "deepseek"
        if _wrap_openai_compat(client, provider="deepseek", name_prefix=prefix, default_model=model):
            return client
        if callable(client):
            return instrument_open_weights(client, model=model, name_prefix=prefix, provider="deepseek")
        raise TypeError("DeepSeek instrumentation expects an OpenAI-compatible client or callable")
    if resolved == "huggingface":
        prefix = name_prefix or "huggingface"
        if _wrap_huggingface_client(client, provider="huggingface", name_prefix=prefix, default_model=model):
            return client
        if callable(client):
            return instrument_open_weights(client, model=model, name_prefix=prefix, provider="huggingface")
        raise TypeError("HuggingFace instrumentation expects an InferenceClient, OpenAI-compatible client, or callable")
    if resolved == "qwen":
        prefix = name_prefix or "qwen"
        if _wrap_openai_compat(client, provider="qwen", name_prefix=prefix, default_model=model):
            return client
        if hasattr(client, "call"):
            fn = client.call
            if not getattr(fn, "_vitryc_wrapped", False):
                client.call = _wrap_model_method(
                    fn,
                    span_name=f"{prefix}.call",
                    provider="qwen",
                    context_key="messages",
                    default_model=model,
                )
            return client
        if callable(client):
            return instrument_open_weights(client, model=model, name_prefix=prefix, provider="qwen")
        raise TypeError("Qwen instrumentation expects an OpenAI-compatible/DashScope client or callable")
    return instrument_open_weights(client, model=model, name_prefix=name_prefix or "open_weights")


def instrument_openai(client: Any, *, name_prefix: str = "openai", model: str | None = None) -> Any:
    """Instrument an OpenAI client (``chat.completions.create`` and ``responses.create``)."""
    _wrap_openai_compat(client, provider="openai", name_prefix=name_prefix, default_model=model)
    return client


def instrument_anthropic(client: Any, *, name_prefix: str = "anthropic", model: str | None = None) -> Any:
    """Instrument an Anthropic client (``messages.create``)."""
    messages = getattr(client, "messages", None)
    if messages is not None and hasattr(messages, "create"):
        fn = messages.create
        if not getattr(fn, "_vitryc_wrapped", False):
            messages.create = _wrap_model_method(
                fn,
                span_name=f"{name_prefix}.messages",
                provider="anthropic",
                context_key="messages",
                default_model=model,
            )
    return client


def instrument_google(client: Any, *, name_prefix: str = "google", model: str | None = None) -> Any:
    """Instrument a Google Gemini client (``google-genai`` or ``google.generativeai``).

    Supports ``client.models.generate_content(...)`` (``google.genai.Client``) as well
    as legacy ``model.generate_content(...)`` objects while preserving native return
    types and normalizing ``usage_metadata`` token counts.
    """
    models = getattr(client, "models", None)
    if models is not None and hasattr(models, "generate_content"):
        fn = models.generate_content
        if not getattr(fn, "_vitryc_wrapped", False):
            models.generate_content = _wrap_model_method(
                fn,
                span_name=f"{name_prefix}.models.generate_content",
                provider="google",
                context_key="contents",
                default_model=model,
            )
    elif hasattr(client, "generate_content"):
        fn = client.generate_content
        if not getattr(fn, "_vitryc_wrapped", False):
            client.generate_content = _wrap_model_method(
                fn,
                span_name=f"{name_prefix}.generate_content",
                provider="google",
                context_key="contents",
                default_model=model,
            )
    return client


instrument_gemini = instrument_google


def instrument_xai(client: Any, *, name_prefix: str = "xai", model: str | None = None) -> Any:
    """Instrument an xAI Grok client (OpenAI-compatible ``base_url='https://api.x.ai/v1'``)."""
    _wrap_openai_compat(client, provider="xai", name_prefix=name_prefix, default_model=model)
    return client


instrument_grok = instrument_xai


def instrument_open_weights(
    client_or_fn: Any,
    *,
    model: str | None = None,
    name_prefix: str = "open_weights",
    context_key: str = "messages",
    provider: str = "open_weights",
) -> Any:
    """Instrument local/self-hosted open-weight inference (Ollama, vLLM, SGLang, llama.cpp, HF).

    - If passed an OpenAI-compatible client (``chat.completions.create`` / ``responses.create``),
      wraps it in place under ``provider`` so native SDK objects stay intact.
    - If passed a Python callable (e.g., a local HuggingFace ``transformers`` generator),
      returns a wrapped callable recorded as a ``kind="model"`` span with full context
      override propagation, bridging seamlessly to ``src/neural/`` for lower-level inspection.
    """
    if _wrap_openai_compat(client_or_fn, provider=provider, name_prefix=name_prefix, default_model=model):
        return client_or_fn

    if callable(client_or_fn):
        if getattr(client_or_fn, "_vitryc_wrapped", False):
            return client_or_fn

        def _serialize(raw: Any) -> Any:
            plain = _to_plain(raw)
            if isinstance(plain, dict):
                return {**plain, "usage": _normalize_usage(plain), "_provider": provider}
            return plain

        def wrapped(*args: Any, **kwargs: Any) -> Any:
            session = current_session()
            if session is None:
                return client_or_fn(*args, **kwargs)
            effective_model = kwargs.get("model") or model
            context = kwargs.get(context_key)
            return session.step(
                f"{name_prefix}.generate",
                client_or_fn,
                fn_args=args,
                fn_kwargs=kwargs,
                kind="model",
                effect="read",
                model=str(effective_model) if effective_model else None,
                context=context,
                context_key=context_key,
                serialize_output=_serialize,
                deserialize_output=_wrap_attr,
            )

        wrapped.__name__ = getattr(client_or_fn, "__name__", "generate")
        wrapped._vitryc_wrapped = True  # type: ignore[attr-defined]
        return wrapped

    raise TypeError(
        "instrument_open_weights expects an OpenAI-compatible client or a callable generator"
    )


from vitryc.integrations.langchain_recorder import DevToolsLangChainRecorder  # noqa: E402, F401
