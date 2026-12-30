import { Component, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "@tanstack/react-router";
import { Api, ApiError, fetchLocalSession, tour } from "./client/api";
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
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const deepLink = window.location.hash.startsWith("#/")
    ? window.location.hash
    : "";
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
          <p className="label">Private alpha</p>
          <h1>See what was known when the action happened.</h1>
          <p className="lede">
            Review agent decisions against the evidence available at each point
            in time. Later corrections never rewrite the earlier view.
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
        <p className="mono">Vitro Dynamics Limited</p>
      </section>
      <main className="gate">
        <div className="corner">{themeButton}</div>
        <form onSubmit={(event) => void submit(event)} noValidate>
          <h2>Open your workspace</h2>
          <p>Paste an access token to sign in.</p>
          {deepLink && !notice && !error && (
            <Notice>
              Shared link preserved — signing in opens directly to{" "}
              <code>{deepLink}</code>.
            </Notice>
          )}
          {notice && !error && <Notice>{notice}</Notice>}
          <label htmlFor="token">Access token</label>
          <input
            id="token"
            type="password"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            autoFocus
            aria-invalid={error !== ""}
            aria-describedby="token-source token-help"
          />
          {error && (
            <p className="problem" role="alert">
              {error}
            </p>
          )}
          <button className="button primary wide" disabled={busy}>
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
  const [theme, toggle] = useTheme();
  const themeButton = <ThemeButton theme={theme} toggle={toggle} />;

  // Zero-friction local-first bootstrap on loopback (skips token paste unless disabled or signed out).
  useEffect(() => {
    if (session || tour || signedOut) return;
    const controller = new AbortController();
    void (async () => {
      const local = await fetchLocalSession(controller.signal);
      if (!local || controller.signal.aborted) return;
      const api = new Api(local.token);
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
    })();
    return () => controller.abort();
  }, [session, signedOut]);

  const leave = (message: string) => {
    window.history.replaceState(null, "", window.location.pathname);
    setSignedOut(true);
    setNotice(message);
    setSession(null);
  };
  if (!session)
    return (
      <Login
        notice={notice}
        themeButton={themeButton}
        onReady={(api, me) => {
          setSignedOut(false);
          setNotice("");
          setSession({ api, me, serial: ++serial });
        }}
      />
    );
  return (
    <Session
      key={session.serial}
      api={session.api}
      initial={session.me}
      themeButton={themeButton}
      onLeave={leave}
    />
  );
}

const router = createStudioRouter(App);

createRoot(document.getElementById("root")!).render(
  <Boundary>
    <RouterProvider router={router} />
  </Boundary>,
);
