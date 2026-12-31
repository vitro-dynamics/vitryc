/**
 * Centralized environment-driven configuration for Vitryc Studio Server.
 *
 * Avoids scattered magic URLs, email senders, model defaults, and SSRF blocklists
 * across server modules. Every operational value can be overridden via environment
 * variables without changing code.
 */

export const BLOCKED_METADATA_HOSTS = new Set([
  "169.254.169.254",
  "metadata.google.internal",
  "metadata.azure.internal",
]);

export const SUPPORTED_OPEN_WEIGHT_PROVIDERS = ["huggingface", "vllm", "ollama"] as const;

export const MODEL_LAYER_COUNTS: Record<string, number> = {
  "allenai/OLMo-2-1124-13B-Instruct": 40,
  "meta-llama/Llama-3.3-70B-Instruct": 80,
  "Qwen/Qwen3-32B": 64,
  "mistralai/Mistral-Small-24B-Instruct-2501": 40,
  "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B": 64,
};

export function getStudioOrigin(): string {
  return (
    process.env.VITRYC_STUDIO_URL?.trim() ||
    process.env.BETTER_AUTH_URL?.trim() ||
    "https://studio.vitryc.app"
  ).replace(/\/+$/, "");
}

export function getHfRouterUrl(): string {
  return (
    process.env.VITRYC_HF_ROUTER_URL?.trim() || "https://router.huggingface.co/v1"
  ).replace(/\/+$/, "");
}

export function getEmailFrom(): string {
  return (
    process.env.VITRYC_EMAIL_FROM?.trim() ||
    "Vitryc by Vitro Dynamics <hello@vitrodynamics.io>"
  );
}

export function getEmailReplyTo(): string {
  return process.env.VITRYC_EMAIL_REPLY_TO?.trim() || "hello@vitrodynamics.io";
}

export function getModelLayerCount(modelId: string, fallback = 40): number {
  return MODEL_LAYER_COUNTS[modelId] ?? fallback;
}

export function isBlockedMetadataHost(hostname: string): boolean {
  const host = hostname.toLowerCase();
  return BLOCKED_METADATA_HOSTS.has(host) || host.endsWith(".internal");
}
