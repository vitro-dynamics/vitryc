import { Component, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "@tanstack/react-router";
import { Skeleton } from "@/components/ui/skeleton";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Api, ApiError, fetchAuthSession, fetchLocalSession, tour } from "./client/api";
import { useTheme, type Theme } from "./workspace/hooks";
import { createStudioRouter } from "./workspace/router";
import { Session } from "./workspace/session";
import { showTools, OfflineTools } from "./connect/tools";
import { Icon, Logo, Notice } from "./shared/ui";
import { isMe, type Me } from "./client/types";

type SignedIn = { api: Api; me: Me; serial: number };
let serial = 0;

const ThemeButton = ({
  theme,
  toggle,
}: {
  theme: Theme;
  toggle: () => void;
}) => (
  <button
    className="square"
    onClick={toggle}
    aria-label={`Use ${theme === "dark" ? "light" : "dark"} theme`}
    title={`Use ${theme === "dark" ? "light" : "dark"} theme`}
  >
    <Icon name={theme === "dark" ? "light" : "dark"} />
  </button>
);

function Login({
  notice,
  onReady,
  themeButton,
}: {
  notice: string;
  onReady: (api: Api, me: Me) => void;
  themeButton: ReactNode;
}) {
  const [authMode, setAuthMode] = useState<"signup" | "signin">("signup");
  const [name, setName] = useState("");
  const [workspace, setWorkspace] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sso, setSso] = useState<{
    google: boolean;
    github: boolean;
    microsoft: boolean;
  }>({
    google: false,
    github: false,
    microsoft: false,
  });
  const deepLink = window.location.hash.startsWith("#/")
    ? window.location.hash
    : "";

  useEffect(() => {
    if (tour) return;
    let alive = true;
    fetch("/api/auth/providers", { headers: { Accept: "application/json" } })
      .then((res) => (res.ok ? res.json() : null))
      .then(
        (
          data: {
            google?: boolean;
            github?: boolean;
            microsoft?: boolean;
          } | null,
        ) => {
          if (alive && data) {
            setSso({
              google: Boolean(data.google),
              github: Boolean(data.github),
              microsoft: Boolean(data.microsoft),
            });
          }
        },
      )
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  const startSocialSso = async (provider: "google" | "github" | "microsoft") => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/auth/sign-in/social", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          provider,
          callbackURL: window.location.href,
        }),
      });
      const json = (await res.json().catch(() => ({}))) as { url?: string; message?: string };
      if (!res.ok || !json.url) {
        throw new Error(json.message || `Could not start ${provider} sign-in.`);
      }
      window.location.href = json.url;
    } catch (cause) {
      setBusy(false);
      setError(cause instanceof Error ? cause.message : "Could not start SSO sign-in.");
    }
  };

  const submitCloudAuth = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    const cleanEmail = email.trim();
    if (!cleanEmail || !password) {
      setError("Enter your email and password to continue.");
      return;
    }
    if (authMode === "signup" && password.length < 8) {
      setError("Choose a password with at least 8 characters.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const endpoint =
        authMode === "signup" ? "/api/auth/sign-up/email" : "/api/auth/sign-in/email";
      const payload =
        authMode === "signup"
          ? {
              name: name.trim() || cleanEmail.split("@")[0] || "Vitryc User",
              email: cleanEmail,
              password,
            }
          : { email: cleanEmail, password };
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        credentials: "same-origin",
        body: JSON.stringify(payload),
      });
      const json = (await res.json().catch(() => ({}))) as { message?: string; error?: string };
      if (!res.ok) {
        throw new Error(json.message || json.error || `Authentication failed (${res.status})`);
      }
      if (authMode === "signup" && workspace.trim()) {
        const slug = workspace
          .trim()
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-+|-+$/g, "")
          .slice(0, 48);
        await fetch("/api/auth/organization/create", {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ name: workspace.trim(), slug: slug || "workspace" }),
        }).catch(() => {});
      }
      const api = new Api("");
      onReady(api, await api.me());
    } catch (cause) {
      setBusy(false);
      setError(cause instanceof Error ? cause.message : "Could not sign in.");
    }
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const value = token.trim();
    if (busy) return;
    if (!/^[\x21-\x7e]+$/.test(value)) {
      setError(
        value
          ? "That doesn’t look like a token. Copy it again without spaces."
          : "Paste your access token to continue.",
      );
      return;
    }
    setBusy(true);
    setError("");
    const api = new Api(value);
    try {
      onReady(api, await api.me());
    } catch (cause) {
      api.close();
      setBusy(false);
      setError(
        cause instanceof ApiError && cause.status === 401
          ? "Token not accepted. It may be incomplete or revoked."
          : cause instanceof Error
            ? cause.message
            : "Sign-in failed.",
      );
    }
  };
  return (
    <div className="login">
      <section className="pitch">
        <div className="brand">
          <Logo />
          <strong>VITRYC</strong>
          <span>/ Studio</span>
        </div>
        <div>
          <p className="label">Vitryc Cloud &amp; Local Studio</p>
          <h1>Catch bad AI agent actions before they hit production.</h1>
          <p className="lede">
            Inspect recorded runs, fork from any step with 0 live writes, and
            enforce deterministic policies across Python, TypeScript, and GitHub PRs.
            Free locally forever · Team Cloud is currently in Free Beta.
          </p>
          <div className="clocks" aria-hidden="true">
            <span>Happened</span>
            <div>
              <i className="hollow" />
              <b />
            </div>
            <span>Known</span>
            <div>
              <b />
              <i />
              <b />
              <i className="late" />
            </div>
          </div>
        </div>
        <p className="mono">Vitro Dynamics · vitryc.app</p>
      </section>
      <main className="gate">
        <div className="corner">{themeButton}</div>
        <form onSubmit={(event) => void submitCloudAuth(event)} noValidate>
          <h2>{authMode === "signup" ? "Create your free workspace" : "Sign in to Studio"}</h2>
          <p>
            {authMode === "signup"
              ? "Team Cloud is currently in Free Beta — hosted Postgres 17 & vitryc[bot] PR checks included."
              : "Sign in with your Vitryc Cloud account."}
          </p>
          {(sso.google || sso.github || sso.microsoft) && (
            <div className="sso-block">
              {sso.google && (
                <button
                  type="button"
                  className="button wide"
                  disabled={busy}
                  onClick={() => void startSocialSso("google")}
                >
                  Continue with Google
                </button>
              )}
              {sso.github && (
                <button
                  type="button"
                  className="button wide"
                  disabled={busy}
                  onClick={() => void startSocialSso("github")}
                >
                  Continue with GitHub
                </button>
              )}
              {sso.microsoft && (
                <button
                  type="button"
                  className="button wide"
                  disabled={busy}
                  onClick={() => void startSocialSso("microsoft")}
                >
                  Continue with Microsoft (Azure Entra)
                </button>
              )}
              <p className="sso-divider">
                <span>or continue with email</span>
              </p>
            </div>
          )}
          <div className="segments" role="group" aria-label="Account mode">
            <button
              type="button"
              aria-pressed={authMode === "signup"}
              onClick={() => {
                setAuthMode("signup");
                setError("");
              }}
            >
              Create account
            </button>
            <button
              type="button"
              aria-pressed={authMode === "signin"}
              onClick={() => {
                setAuthMode("signin");
                setError("");
              }}
            >
              Sign in
            </button>
          </div>
          {deepLink && !notice && !error && (
            <Notice>
              Shared link preserved — signing in opens directly to{" "}
              <code>{deepLink}</code>.
            </Notice>
          )}
          {notice && !error && <Notice>{notice}</Notice>}
          {authMode === "signup" && (
            <>
              <label htmlFor="cloud-name">Your name</label>
              <input
                id="cloud-name"
                type="text"
                autoComplete="name"
                placeholder="Alex Rivera"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
              <label htmlFor="cloud-org">Workspace / Organization name</label>
              <input
                id="cloud-org"
                type="text"
                placeholder="Acme AI"
                value={workspace}
                onChange={(event) => setWorkspace(event.target.value)}
              />
            </>
          )}
          <label htmlFor="cloud-email">Work email</label>
          <input
            id="cloud-email"
            type="email"
            autoComplete="email"
            placeholder="you@company.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <label htmlFor="cloud-password">Password</label>
          <input
            id="cloud-password"
            type="password"
            autoComplete={authMode === "signup" ? "new-password" : "current-password"}
            placeholder={authMode === "signup" ? "At least 8 characters" : "Your password"}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          {error && (
            <p className="problem" role="alert">
              {error}
            </p>
          )}
          <button className="button primary wide" disabled={busy}>
            {busy
              ? "Working…"
              : authMode === "signup"
                ? "Create free workspace"
                : "Sign in to workspace"}
          </button>
        </form>
        <form onSubmit={(event) => void submit(event)} noValidate>
          <label htmlFor="token">Or sign in with a self-hosted access token</label>
          <input
            id="token"
            type="password"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            aria-invalid={error !== ""}
            aria-describedby="token-source token-help"
          />
          <button className="button wide" disabled={busy}>
            {busy ? "Checking…" : "Open Studio"}
          </button>
          <dl id="token-source" className="token-source">
            <dt>Running Studio yourself?</dt>
            <dd>
              Copy the owner token from the terminal where you started Studio.
              It’s printed at each start. Keep it private.
            </dd>
            <dt>Joining someone’s project?</dt>
            <dd>
              Ask the project owner to issue your own token. Don’t share theirs.
            </dd>
          </dl>
          <p id="token-help" className="minor">
            The token stays in this tab’s memory. Reloading or closing the tab
            signs you out. No cookies, no third-party requests.
          </p>
        </form>
        {showTools && (
          <div className="offline">
            <p className="label">No token? Explore offline</p>
            <p className="minor">
              These tools use synthetic examples and need no access.
            </p>
            <OfflineTools />
          </div>
        )}
      </main>
    </div>
  );
}

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override render() {
    return this.state.failed ? (
      <main className="crash">
        <h1>Studio hit a display error</h1>
        <p>Your stored records were not changed. Reload and sign in again.</p>
        <button
          className="button primary"
          onClick={() => window.location.reload()}
        >
          Reload Studio
        </button>
      </main>
    ) : (
      this.props.children
    );
  }
}

function App() {
  const [session, setSession] = useState<SignedIn | null>(() => {
    if (!tour) return null;
    const me = tour["/api/me"];
    if (!isMe(me)) throw new Error("Invalid tour");
    return { api: new Api(""), me, serial: 0 };
  });
  const [notice, setNotice] = useState("");
  const [signedOut, setSignedOut] = useState(false);
  const [checkingSession, setCheckingSession] = useState(!session && !tour);
  const [theme, toggle] = useTheme();
  const themeButton = <ThemeButton theme={theme} toggle={toggle} />;

  // Auto-restore either loopback local-first session OR persisted Cloud Better Auth session cookie.
  useEffect(() => {
    if (session || tour || signedOut) {
      setCheckingSession(false);
      return;
    }
    setCheckingSession(true);
    const controller = new AbortController();
    void (async () => {
      try {
        const local = await fetchLocalSession(controller.signal);
        if (local && !controller.signal.aborted) {
          const api = new Api(local.token);
          try {
            const me = await api.me();
            if (controller.signal.aborted) {
              api.close();
              return;
            }
            setNotice("");
            setSession({ api, me, serial: ++serial });
            return;
          } catch {
            api.close();
          }
        }
        if (controller.signal.aborted) return;
        const hasCookie = await fetchAuthSession(controller.signal);
        if (!hasCookie || controller.signal.aborted) return;
        const api = new Api("");
        try {
          const me = await api.me();
          if (controller.signal.aborted) {
            api.close();
            return;
          }
          setNotice("");
          setSession({ api, me, serial: ++serial });
        } catch {
          api.close();
        }
      } finally {
        if (!controller.signal.aborted) {
          setCheckingSession(false);
        }
      }
    })();
    return () => controller.abort();
  }, [session, signedOut]);

  const leave = (message: string) => {
    if (session?.api.isCookieSession) {
      void fetch("/api/auth/sign-out", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      }).catch(() => {});
    }
    window.history.replaceState(null, "", window.location.pathname);
    setSignedOut(true);
    setCheckingSession(false);
    setNotice(message);
    setSession(null);
  };
  if (!session && checkingSession) {
    return (
      <main
        className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background p-6 text-foreground"
        aria-busy="true"
        aria-label="Opening Vitryc Studio"
      >
        <div className="flex items-center gap-3">
          <Logo size={36} />
          <div className="flex flex-col">
            <strong className="font-serif text-xl font-black tracking-wide">
              VITRYC
            </strong>
            <span className="font-mono text-[10px] font-semibold tracking-widest text-primary uppercase">
              Studio
            </span>
          </div>
        </div>
        <div className="w-56 space-y-2">
          <Skeleton className="h-2 w-full" />
          <Skeleton className="mx-auto h-2 w-2/3" />
        </div>
        <p className="font-mono text-xs text-muted-foreground">
          Restoring workspace…
        </p>
      </main>
    );
  }
  if (!session)
    return (
      <Login
        notice={notice}
        themeButton={themeButton}
        onReady={(api, me) => {
          setSignedOut(false);
          setCheckingSession(false);
          setNotice("");
          setSession({ api, me, serial: ++serial });
        }}
      />
    );
  return (
    <TooltipProvider delayDuration={150}>
      <Session
        key={session.serial}
        api={session.api}
        initial={session.me}
        theme={theme}
        toggleTheme={toggle}
        onLeave={leave}
      />
    </TooltipProvider>
  );
}

const router = createStudioRouter(App);

createRoot(document.getElementById("root")!).render(
  <Boundary>
    <RouterProvider router={router} />
  </Boundary>,
);
