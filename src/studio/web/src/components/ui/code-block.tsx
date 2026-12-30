import { Check, Copy as CopyIcon } from "lucide-react";
import { Fragment, useState, type ReactNode } from "react";
import { cn } from "../../lib/utils";

type CodeLang =
  | "python"
  | "typescript"
  | "json"
  | "yaml"
  | "bash"
  | "graphql"
  | "sql"
  | "text";

const KEYWORDS: Record<string, Set<string>> = {
  python: new Set([
    "import",
    "from",
    "as",
    "with",
    "def",
    "class",
    "return",
    "if",
    "else",
    "elif",
    "for",
    "in",
    "True",
    "False",
    "None",
    "try",
    "except",
    "finally",
    "raise",
    "await",
    "async",
  ]),
  typescript: new Set([
    "import",
    "from",
    "export",
    "const",
    "let",
    "type",
    "interface",
    "function",
    "return",
    "async",
    "await",
    "true",
    "false",
    "null",
    "if",
    "else",
  ]),
  graphql: new Set([
    "query",
    "mutation",
    "subscription",
    "type",
    "input",
    "enum",
    "scalar",
    "interface",
    "fragment",
    "on",
    "true",
    "false",
    "null",
  ]),
  bash: new Set(["export", "cd", "make", "docker", "vitryc", "tofu", "pip", "npm", "pnpm"]),
  yaml: new Set(["true", "false", "null", "on", "jobs", "steps", "uses", "with", "name", "runs-on"]),
  sql: new Set(["SELECT", "FROM", "WHERE", "INSERT", "UPDATE", "DELETE", "CREATE", "TABLE", "POLICY"]),
};

const TOKEN_RE =
  /(#.*$|\/\/.*$)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\b(\d+(?:_\d+)*(?:\.\d+)?)\b|\b([A-Za-z_][A-Za-z0-9_-]*)\b/g;

function highlightLine(line: string, lang: CodeLang): ReactNode[] {
  if (lang === "text") return [line || " "];
  const kw = KEYWORDS[lang];
  const out: ReactNode[] = [];
  let last = 0;
  let match: RegExpExecArray | null;
  TOKEN_RE.lastIndex = 0;

  while ((match = TOKEN_RE.exec(line)) !== null) {
    if (match.index > last) {
      out.push(line.slice(last, match.index));
    }
    const [full, comment, str, num, ident] = match;
    if (comment) {
      out.push(
        <span key={match.index} className="cb-tok-comment">
          {comment}
        </span>,
      );
    } else if (str) {
      const after = line.slice(match.index + full.length).trimStart();
      const cls = lang === "json" && after.startsWith(":") ? "cb-tok-key" : "cb-tok-string";
      out.push(
        <span key={match.index} className={cls}>
          {str}
        </span>,
      );
    } else if (num) {
      out.push(
        <span key={match.index} className="cb-tok-number">
          {num}
        </span>,
      );
    } else if (ident) {
      const after = line.slice(match.index + full.length);
      if (kw?.has(ident)) {
        out.push(
          <span key={match.index} className="cb-tok-keyword">
            {ident}
          </span>,
        );
      } else if (lang === "yaml" && after.startsWith(":")) {
        out.push(
          <span key={match.index} className="cb-tok-key">
            {ident}
          </span>,
        );
      } else if (after.startsWith("(")) {
        out.push(
          <span key={match.index} className="cb-tok-fn">
            {ident}
          </span>,
        );
      } else {
        out.push(ident);
      }
    }
    last = match.index + full.length;
  }

  if (last < line.length) {
    out.push(line.slice(last));
  }
  return out.length > 0 ? out : [" "];
}

/**
 * Clean shadcn editor-grade CodeBlock with VS Code GitHub Dark Default syntax coloring,
 * line-number gutter, filename/language bar, and copy button.
 */
export function CodeBlock({
  code,
  lang = "text",
  filename,
  label,
  compact = false,
  className,
}: {
  code: string;
  lang?: CodeLang;
  filename?: string;
  label?: string;
  compact?: boolean;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);
  const lines = code.replace(/\n$/, "").split("\n");

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard unavailable in headless test environments
    }
  };

  return (
    <div
      data-slot="code-block"
      className={cn("snippet cb-root", compact && "cb-compact", className)}
    >
      <div className="between cb-header">
        <span className="mono cb-filename">{filename || label || lang}</span>
        <div className="cb-header-right">
          {filename && lang !== "text" && (
            <span className="cb-lang">{lang}</span>
          )}
          <button
            type="button"
            className="cb-copy"
            onClick={handleCopy}
            aria-label={`Copy ${label || filename || "code"}`}
          >
            {copied ? (
              <>
                <Check size={12} aria-hidden="true" /> Copied
              </>
            ) : (
              <>
                <CopyIcon size={12} aria-hidden="true" /> Copy
              </>
            )}
          </button>
        </div>
      </div>
      <pre tabIndex={0} className="cb-pre">
        <code className="cb-code">
          {lines.map((line, idx) => (
            <Fragment key={idx}>
              <span className="cb-line">
                <span className="cb-gutter" aria-hidden="true">
                  {idx + 1}
                </span>
                <span className="cb-content">{highlightLine(line, lang)}</span>
              </span>
              {idx < lines.length - 1 ? "\n" : null}
            </Fragment>
          ))}
        </code>
      </pre>
    </div>
  );
}
