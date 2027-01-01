/**
 * Assembled Pothos GraphQL Schema — composed from focused SRP domain modules.
 */
import { printSchema } from "graphql";
import { builder } from "./builder.ts";
import "./runs.ts";
import "./org.ts";
import "./alerts.ts";
import "./ci_neural.ts";

export type { StudioContext } from "./builder.ts";
export type {
  EngineAutoLocalizeResult,
  EngineAutoLocalizeTrial,
  EngineFixSuggestion,
} from "./runs.ts";

export const schema = builder.toSchema();
export const schemaSdl = printSchema(schema) + "\n";
