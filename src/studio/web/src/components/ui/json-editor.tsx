import {
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  FileJson,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import {
  useId,
  useMemo,
  useRef,
  useState,
  type DragEvent,
  type KeyboardEvent,
} from "react";
import { Button } from "@/components/ui/button";

function highlightJsonLine(line: string) {
  const parts: Array<{ cls?: string; text: string }> = [];
  const regex =
    /("(?:\\.|[^"\\])*"(?=\s*:))|("(?:\\.|[^"\\])*")|(\b(?:true|false|null)\b)|(-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)|([{}[\]:,])/g;
  let last = 0;
  let match: RegExpExecArray | null;
  while ((match = regex.exec(line)) !== null) {
    if (match.index > last) {
      parts.push({ text: line.slice(last, match.index) });
    }
    if (match[1]) parts.push({ cls: "cb-tok-key", text: match[1] });
    else if (match[2]) parts.push({ cls: "cb-tok-string", text: match[2] });
    else if (match[3]) parts.push({ cls: "cb-tok-keyword", text: match[3] });
    else if (match[4]) parts.push({ cls: "cb-tok-number", text: match[4] });
    else if (match[5]) parts.push({ cls: "text-[#c9d1d9]", text: match[5] });
    last = regex.lastIndex;
  }
  if (last < line.length) {
    parts.push({ text: line.slice(last) });
  }
  return parts;
}

export function JsonEditor({
  id: idProp,
  label,
  filename = "payload.json",
  value,
  onChange,
  onError,
  limitBytes = 512 * 1024,
  disabled = false,
  placeholder,
}: {
  id?: string;
  label: string;
  filename?: string;
  value: string;
  onChange: (value: string) => void;
  onError: (message: string) => void;
  limitBytes?: number;
  disabled?: boolean;
  placeholder?: string;
}) {
  const autoId = useId();
  const id = idProp ?? autoId;
  const [over, setOver] = useState(false);
  const [copied, setCopied] = useState(false);
  const preRef = useRef<HTMLPreElement>(null);
  const gutterRef = useRef<HTMLDivElement>(null);

  const lines = useMemo(() => {
    const split = (value || "").split("\n");
    return split.length > 0 ? split : [""];
  }, [value]);

  const validation = useMemo(() => {
    const trimmed = value.trim();
    if (!trimmed) return { state: "empty" as const, message: "Ready for JSON" };
    try {
      JSON.parse(trimmed);
      return {
        state: "valid" as const,
        message: `Valid JSON · ${lines.length} ${lines.length === 1 ? "line" : "lines"}`,
      };
    } catch (err) {
      return {
        state: "invalid" as const,
        message:
          err instanceof Error
            ? err.message.replace(/^JSON\.parse:\s*/i, "")
            : "Invalid JSON syntax",
      };
    }
  }, [value, lines.length]);

  const read = async (file: File | undefined) => {
    if (!file) return;
    if (file.size > limitBytes) {
      return onError("Imports are limited to 4 MiB.");
    }
    try {
      const bytes = await file.arrayBuffer();
      onChange(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
    } catch {
      onError("Couldn’t read that file as UTF-8 text.");
    }
  };

  const drag = (event: DragEvent, active: boolean) => {
    event.preventDefault();
    setOver(active);
  };

  const syncScroll = (target: HTMLTextAreaElement) => {
    if (preRef.current) {
      preRef.current.scrollTop = target.scrollTop;
      preRef.current.scrollLeft = target.scrollLeft;
    }
    if (gutterRef.current) {
      gutterRef.current.scrollTop = target.scrollTop;
    }
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Tab") {
      event.preventDefault();
      const el = event.currentTarget;
      const start = el.selectionStart;
      const end = el.selectionEnd;
      const next = `${value.slice(0, start)}  ${value.slice(end)}`;
      onChange(next);
      window.requestAnimationFrame(() => {
        el.selectionStart = el.selectionEnd = start + 2;
      });
    }
  };

  const formatJson = () => {
    if (!value.trim()) return;
    try {
      // Only pretty-print when no >53-bit integer literals would lose precision
      if (/\b\d{16,}\b/.test(value)) {
        onError("Skipped auto-format to preserve 64-bit integer precision.");
        return;
      }
      onChange(JSON.stringify(JSON.parse(value), null, 2));
    } catch (err) {
      onError(err instanceof Error ? err.message : "Cannot format invalid JSON.");
    }
  };

  const copyJson = async () => {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Ignore clipboard failures
    }
  };

  return (
    <div
      className={over ? "json over" : "json"}
      onDragOver={(event) => drag(event, true)}
      onDragLeave={(event) => drag(event, false)}
      onDrop={(event) => {
        drag(event, false);
        void read(event.dataTransfer.files[0]);
      }}
    >
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <label htmlFor={id} className="text-xs font-semibold text-foreground">
          {label}
        </label>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            type="button"
            variant="outline"
            size="xs"
            disabled={!value.trim()}
            onClick={formatJson}
          >
            <Sparkles className="size-3 text-primary" aria-hidden="true" />
            Format
          </Button>
          <Button
            type="button"
            variant="outline"
            size="xs"
            disabled={!value.trim()}
            onClick={() => void copyJson()}
          >
            {copied ? (
              <Check className="size-3 text-primary" aria-hidden="true" />
            ) : (
              <Copy className="size-3" aria-hidden="true" />
            )}
            {copied ? "Copied" : "Copy"}
          </Button>
          <label className="inline-flex h-6 cursor-pointer items-center gap-1 border border-border bg-card px-2 font-mono text-xs font-medium text-foreground transition-colors hover:border-primary">
            <Upload className="size-3 text-primary" aria-hidden="true" />
            <span>Choose .json</span>
            <input
              type="file"
              accept=".json,application/json"
              className="sr-only"
              onChange={(event) => {
                void read(event.target.files?.[0]);
                event.target.value = "";
              }}
            />
          </label>
          {value && (
            <Button
              type="button"
              variant="ghost"
              size="xs"
              onClick={() => onChange("")}
            >
              <Trash2 className="size-3" aria-hidden="true" />
              Clear
            </Button>
          )}
        </div>
      </div>

      {/* VS Code / GitHub Dark Default IDE surface */}
      <div
        className={`overflow-hidden border bg-[#111110] ${
          over ? "border-primary ring-1 ring-primary" : "border-border"
        }`}
      >
        <div className="flex items-center justify-between gap-2 border-b border-[#2b2b27] bg-[#191917] px-3 py-1.5 font-mono text-[11px]">
          <span className="inline-flex items-center gap-1.5 text-[#c9d1d9]">
            <FileJson className="size-3.5 text-primary" aria-hidden="true" />
            {filename}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 ${
              validation.state === "valid"
                ? "text-[#7ee787]"
                : validation.state === "invalid"
                  ? "text-[#ff7b72]"
                  : "text-[#8b949e]"
            }`}
          >
            {validation.state === "valid" ? (
              <CheckCircle2 className="size-3" aria-hidden="true" />
            ) : validation.state === "invalid" ? (
              <AlertCircle className="size-3" aria-hidden="true" />
            ) : null}
            <span className="max-w-[320px] truncate">{validation.message}</span>
          </span>
        </div>

        <div className="relative flex h-[320px] w-full overflow-hidden font-mono text-[13px] leading-[1.6]">
          <div
            ref={gutterRef}
            aria-hidden="true"
            className="w-11 shrink-0 select-none overflow-hidden border-r border-[#242420] bg-[#141413] py-3 pr-2.5 text-right text-[#5b5b54]"
          >
            {lines.map((_, idx) => (
              <div key={idx} className="h-[20.8px]">
                {idx + 1}
              </div>
            ))}
          </div>

          <div className="relative min-w-0 flex-1 overflow-hidden">
            <pre
              ref={preRef}
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 m-0 overflow-hidden bg-transparent px-3.5 py-3 font-mono text-[13px] leading-[1.6] whitespace-pre text-[#e6edf3]"
            >
              {value ? (
                lines.map((line, idx) => (
                  <div key={idx} className="min-h-[20.8px]">
                    {highlightJsonLine(line).map((tok, tIdx) =>
                      tok.cls ? (
                        <span key={tIdx} className={tok.cls}>
                          {tok.text}
                        </span>
                      ) : (
                        <span key={tIdx}>{tok.text}</span>
                      ),
                    )}
                  </div>
                ))
              ) : (
                <span className="text-[#6e7681]">
                  {placeholder ?? 'Drop a .json file here, click "Fill in an example", or paste JSON…'}
                </span>
              )}
            </pre>

            <textarea
              id={id}
              data-slot="json-editor"
              disabled={disabled}
              value={value}
              spellCheck={false}
              autoCapitalize="off"
              autoCorrect="off"
              wrap="off"
              aria-label={label}
              onKeyDown={handleKeyDown}
              onScroll={(event) => syncScroll(event.currentTarget)}
              onChange={(event) => onChange(event.target.value)}
              className="absolute inset-0 m-0 h-full w-full resize-none overflow-auto border-0 bg-transparent px-3.5 py-3 font-mono text-[13px] leading-[1.6] whitespace-pre text-transparent caret-[#ff4f00] outline-none selection:bg-[#ff4f00]/30"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
