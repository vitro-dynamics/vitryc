import { useEffect, useState } from "react";

export type OpenWeightProvider = "huggingface";

export interface OpenWeightModelConfig {
  provider: OpenWeightProvider;
  modelId: string;
  label: string;
  endpointUrl: string;
  connectedAt: string;
}

export const HF_ROUTER_ENDPOINT = "https://router.huggingface.co/v1";

export const OPEN_WEIGHT_PRESETS: ReadonlyArray<{
  id: string;
  label: string;
  family: string;
  modelId: string;
  endpointUrl: string;
}> = [
  {
    id: "olmo-2-13b",
    label: "Allen AI OLMo 2 13B Instruct",
    family: "Hugging Face Inference Router",
    modelId: "allenai/OLMo-2-1124-13B-Instruct",
    endpointUrl: HF_ROUTER_ENDPOINT,
  },
  {
    id: "llama-3.3-70b",
    label: "Meta Llama 3.3 70B Instruct",
    family: "Hugging Face Inference Router",
    modelId: "meta-llama/Llama-3.3-70B-Instruct",
    endpointUrl: HF_ROUTER_ENDPOINT,
  },
  {
    id: "qwen3-32b",
    label: "Qwen 3 32B",
    family: "Hugging Face Inference Router",
    modelId: "Qwen/Qwen3-32B",
    endpointUrl: HF_ROUTER_ENDPOINT,
  },
];

const MODEL_EVENT = "vitryc:open-weight-model-changed";

function storageKey(projectId: string): string {
  return `vitryc:open-weight-model:${projectId}`;
}

export function readOpenWeightModel(
  projectId: string,
): OpenWeightModelConfig | null {
  try {
    const raw = localStorage.getItem(storageKey(projectId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<OpenWeightModelConfig>;
    if (
      parsed &&
      parsed.provider === "huggingface" &&
      typeof parsed.modelId === "string" &&
      parsed.modelId.trim() !== ""
    ) {
      return {
        provider: "huggingface",
        modelId: parsed.modelId.trim(),
        label: (parsed.label || parsed.modelId).trim(),
        endpointUrl: (parsed.endpointUrl || HF_ROUTER_ENDPOINT).trim(),
        connectedAt: parsed.connectedAt || new Date().toISOString(),
      };
    }
  } catch {
    // Ignore storage errors
  }
  return null;
}

export function saveOpenWeightModel(
  projectId: string,
  config: OpenWeightModelConfig | null,
): void {
  try {
    if (config) {
      localStorage.setItem(storageKey(projectId), JSON.stringify(config));
    } else {
      localStorage.removeItem(storageKey(projectId));
    }
  } catch {
    // Ignore storage errors
  }
  if (typeof window !== "undefined") {
    window.dispatchEvent(
      new CustomEvent(MODEL_EVENT, { detail: { projectId, config } }),
    );
  }
}

export function useOpenWeightModel(projectId: string) {
  const [config, setConfig] = useState<OpenWeightModelConfig | null>(() =>
    readOpenWeightModel(projectId),
  );

  useEffect(() => {
    setConfig(readOpenWeightModel(projectId));
    const onChange = (event: Event) => {
      const detail = (event as CustomEvent<{ projectId?: string }>).detail;
      if (!detail?.projectId || detail.projectId === projectId) {
        setConfig(readOpenWeightModel(projectId));
      }
    };
    window.addEventListener(MODEL_EVENT, onChange);
    return () => window.removeEventListener(MODEL_EVENT, onChange);
  }, [projectId]);

  return {
    model: config,
    connected: config !== null,
    connect: (next: Omit<OpenWeightModelConfig, "connectedAt">) => {
      const full: OpenWeightModelConfig = {
        ...next,
        connectedAt: new Date().toISOString(),
      };
      saveOpenWeightModel(projectId, full);
      setConfig(full);
    },
    disconnect: () => {
      saveOpenWeightModel(projectId, null);
      setConfig(null);
    },
  };
}
