/**
 * Provider-discriminated model catalog for strict IDE autocomplete & type safety.
 *
 * Choosing `provider: "claude"` narrows `model` strictly to Claude models (plus a
 * `(string & {})` escape hatch for custom fine-tunes or newly released checkpoints).
 */

export const MODEL_CATALOG = {
  claude: ["claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5"],
  anthropic: ["claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5"],
  openai: ["gpt-5.4", "gpt-5.4-mini", "gpt-4.1", "gpt-4o-mini", "o4-mini"],
  gemini: ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"],
  google: ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"],
  xai: ["grok-4", "grok-3", "grok-3-mini", "grok-3-fast"],
  grok: ["grok-4", "grok-3", "grok-3-mini", "grok-3-fast"],
  deepseek: ["deepseek-chat", "deepseek-reasoner"],
  huggingface: [
    "allenai/OLMo-2-1124-13B-Instruct",
    "meta-llama/Llama-3.3-70B-Instruct",
    "Qwen/Qwen3-32B",
    "mistralai/Mistral-Small-24B-Instruct-2501",
    "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
  ],
  qwen: [
    "qwen3-235b-a22b",
    "qwen3-32b",
    "qwen2.5-72b-instruct",
    "qwen2.5-coder-32b-instruct",
  ],
} as const;

export type ProviderId = keyof typeof MODEL_CATALOG;

/** Exact union of curated models for provider `P`, with string autocomplete escape hatch. */
export type ModelFor<P extends ProviderId> =
  | (typeof MODEL_CATALOG)[P][number]
  | (string & {});

/** Discriminated union tying `provider` -> `model` autocomplete together. */
export type InstrumentConfig<TClient = unknown> = {
  [P in ProviderId]: {
    provider: P;
    model?: ModelFor<P>;
    client: TClient;
    namePrefix?: string;
  };
}[ProviderId];
