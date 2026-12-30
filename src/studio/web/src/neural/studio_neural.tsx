import { BrainCircuit, Plug, SlidersHorizontal, Unplug } from "lucide-react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useOpenWeightModel } from "../connect/models";
import { Empty } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { href, useStudioNavigate } from "../workspace/hooks";

/**
 * Integrated Neural Lab inside Vitryc Studio.
 * Only unlocked when an open-weight model (Hugging Face / Allen AI OLMo / Llama / Qwen)
 * is connected for the active workspace.
 */
export function NeuralLabView() {
  const { project, notify } = useWorkspace();
  const navigate = useStudioNavigate();
  const { model, connected, disconnect } = useOpenWeightModel(project.id);

  if (!connected || !model) {
    return (
      <div className="space-y-5">
        <div className="head">
          <div>
            <p className="label">Interpretability</p>
            <h1>Neural Lab</h1>
          </div>
        </div>
        <Empty
          title="Connect an open-weight model to unlock Neural Lab"
          icon="neural"
          action={
            <Button
              variant="default"
              onClick={() =>
                navigate.go(project.id, "connect", "", { tab: "models" })
              }
            >
              <Plug size={14} aria-hidden="true" /> Connect open-weight model
            </Button>
          }
        >
          Neural Lab runs activation patching, steering vectors, and layer-level
          experiments directly inside Vitryc Studio once you connect a Hugging
          Face or Allen AI OLMo checkpoint.
        </Empty>
      </div>
    );
  }

  return (
    <div className="neural-studio-shell">
      <div className="head">
        <div>
          <p className="label">Interpretability · Open-Weight Connected</p>
          <h1>Neural Lab</h1>
        </div>
        <div className="neural-studio-actions">
          <UiBadge variant="default">
            <BrainCircuit size={12} aria-hidden="true" /> {model.modelId}
          </UiBadge>
          <Button asChild variant="outline" size="sm">
            <a href={href(project.id, "connect", "", { tab: "models" })}>
              <SlidersHorizontal size={13} aria-hidden="true" /> Model settings
            </a>
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              disconnect();
              notify("Disconnected open-weight model. Neural Lab hidden.");
              navigate.go(project.id, "connect", "", { tab: "models" });
            }}
          >
            <Unplug size={13} aria-hidden="true" /> Disconnect
          </Button>
        </div>
      </div>

      <div className="neural-embed-wrap">
        <iframe
          src={`/tools/Neural.html?embed=1&model=${encodeURIComponent(model.modelId)}&provider=${encodeURIComponent(model.provider)}`}
          title={`Vitryc Neural Lab — ${model.label}`}
          className="neural-embed-frame"
        />
      </div>
    </div>
  );
}
