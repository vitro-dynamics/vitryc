/**
 * `@vitryc/sdk/providers` — Provider-typed LLM client instrumentation and Vercel AI SDK middleware.
 *
 * For everyday use, pass your LLM client straight into `guard(client)` from `@vitryc/sdk`.
 * Import from `@vitryc/sdk/providers` for explicit provider-narrowed `instrument()`,
 * `vitrycMiddleware()`, or `MODEL_CATALOG`.
 */
export {
  MODEL_CATALOG,
  type InstrumentConfig,
  type ModelFor,
  type ProviderId,
} from "./providers.ts";
export { instrument, vitrycMiddleware } from "./index.ts";
