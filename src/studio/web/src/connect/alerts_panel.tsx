import { Bell, Mail, Send, ShieldAlert, Webhook } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useWorkspace } from "../workspace/context";

interface AlertRuleState {
  emailEnabled: boolean;
  recipients: string[];
  webhookUrl: string;
  sentryDsn: string;
  onViolation: boolean;
  onCiFail: boolean;
  browserPush: boolean;
}

/**
 * Violation Alerts & Push Notification configuration panel for Connect -> Alerts.
 * Persists rules in PostgreSQL 17 and dispatches branded Resend emails
 * (hello@vitrodynamics.io), Slack/Discord webhooks, and Browser Notifications.
 */
export function AlertsPanel() {
  const { api, project, notify } = useWorkspace();
  const [state, setState] = useState<AlertRuleState>({
    emailEnabled: true,
    recipients: [],
    webhookUrl: "",
    sentryDsn: "",
    onViolation: true,
    onCiFail: true,
    browserPush: false,
  });
  const [recipientsInput, setRecipientsInput] = useState("");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [browserPermission, setBrowserPermission] = useState<string>(
    typeof Notification !== "undefined" ? Notification.permission : "unsupported",
  );

  useEffect(() => {
    let alive = true;
    void api
      .alertSettings()
      .then((res) => {
        if (!alive || !res) return;
        const recs = Array.isArray(res.recipients)
          ? res.recipients.map(String)
          : [];
        setState({
          emailEnabled: Boolean(res.emailEnabled),
          recipients: recs,
          webhookUrl: String(res.webhookUrl ?? ""),
          sentryDsn: String(res.sentryDsn ?? ""),
          onViolation: Boolean(res.onViolation),
          onCiFail: Boolean(res.onCiFail),
          browserPush: Boolean(res.browserPush),
        });
        setRecipientsInput(recs.join(", "));
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [api, project.id]);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    try {
      const recipients = recipientsInput
        .split(/[,\n;\s]+/)
        .map((s) => s.trim())
        .filter(Boolean);
      const saved = await api.updateAlertSettings({
        emailEnabled: state.emailEnabled,
        recipients,
        webhookUrl: state.webhookUrl.trim(),
        sentryDsn: state.sentryDsn.trim(),
        onViolation: state.onViolation,
        onCiFail: state.onCiFail,
        browserPush: state.browserPush,
      });
      if (saved && Array.isArray(saved.recipients)) {
        const clean = saved.recipients.map(String);
        setState((prev) => ({ ...prev, recipients: clean }));
        setRecipientsInput(clean.join(", "));
      }
      notify("Alert rules saved to PostgreSQL.");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not save alert settings.");
    } finally {
      setSaving(false);
    }
  }

  async function handleTest() {
    if (testing) return;
    setTesting(true);
    try {
      const res = await api.sendTestAlert();
      if (state.browserPush && typeof Notification !== "undefined" && Notification.permission === "granted") {
        new Notification(`Vitryc Alert · ${project.name}`, {
          body: "Test alert confirmed — browser notifications are active.",
        });
      }
      notify(
        res && typeof res.note === "string"
          ? res.note
          : "Test alert dispatched.",
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Test alert failed.");
    } finally {
      setTesting(false);
    }
  }

  async function toggleBrowserPush(enabled: boolean) {
    if (enabled && typeof Notification !== "undefined" && Notification.permission === "default") {
      const perm = await Notification.requestPermission();
      setBrowserPermission(perm);
      if (perm !== "granted") {
        notify("Browser notification permission was not granted.");
        return;
      }
    }
    setState((prev) => ({ ...prev, browserPush: enabled }));
  }

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Bell size={16} className="text-primary" aria-hidden="true" />
            Violation &amp; CI failure alerts
          </CardTitle>
          <CardDescription>
            Receive instant branded emails (via Resend), Sentry error events, Slack/Discord
            webhooks, or browser notifications whenever a policy violation or CI gate failure occurs.
          </CardDescription>
        </div>
        <UiBadge variant={state.recipients.length > 0 || state.webhookUrl || state.sentryDsn ? "clear" : "default"}>
          {state.recipients.length > 0 || state.webhookUrl || state.sentryDsn ? "Alerts active" : "Not configured"}
        </UiBadge>
      </CardHeader>
      <CardContent className="pt-5">
        <form onSubmit={(e) => void handleSave(e)} className="space-y-5">
          <div className="grid gap-4 md:grid-cols-3">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="alert-recipients" className="flex items-center gap-1.5">
                <Mail size={13} className="text-primary" aria-hidden="true" />
                Email recipients (comma-separated)
              </Label>
              <Input
                id="alert-recipients"
                value={recipientsInput}
                onChange={(e) => setRecipientsInput(e.target.value)}
                placeholder="oncall@vitrodynamics.io, eng@vitrodynamics.io"
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="alert-sentry" className="flex items-center gap-1.5">
                <ShieldAlert size={13} className="text-primary" aria-hidden="true" />
                Sentry DSN (log sync)
              </Label>
              <Input
                id="alert-sentry"
                type="url"
                value={state.sentryDsn}
                onChange={(e) =>
                  setState((prev) => ({ ...prev, sentryDsn: e.target.value }))
                }
                placeholder="https://key@o0.ingest.sentry.io/123456"
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="alert-webhook" className="flex items-center gap-1.5">
                <Webhook size={13} className="text-primary" aria-hidden="true" />
                Slack / Discord / JSON webhook URL
              </Label>
              <Input
                id="alert-webhook"
                type="url"
                value={state.webhookUrl}
                onChange={(e) =>
                  setState((prev) => ({ ...prev, webhookUrl: e.target.value }))
                }
                placeholder="https://hooks.slack.com/services/..."
              />
            </div>
          </div>

          <div className="grid gap-3 border-t border-border pt-4 sm:grid-cols-2 lg:grid-cols-4">
            <label className="flex cursor-pointer items-center gap-2.5 border border-border bg-background px-3 py-2.5 text-xs">
              <input
                type="checkbox"
                className="size-4 shrink-0 accent-primary"
                checked={state.onViolation}
                onChange={(e) =>
                  setState((prev) => ({ ...prev, onViolation: e.target.checked }))
                }
              />
              <span>Policy violations</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2.5 border border-border bg-background px-3 py-2.5 text-xs">
              <input
                type="checkbox"
                className="size-4 shrink-0 accent-primary"
                checked={state.onCiFail}
                onChange={(e) =>
                  setState((prev) => ({ ...prev, onCiFail: e.target.checked }))
                }
              />
              <span>GitHub CI failures</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2.5 border border-border bg-background px-3 py-2.5 text-xs">
              <input
                type="checkbox"
                className="size-4 shrink-0 accent-primary"
                checked={state.emailEnabled}
                onChange={(e) =>
                  setState((prev) => ({ ...prev, emailEnabled: e.target.checked }))
                }
              />
              <span>Resend email delivery</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2.5 border border-border bg-background px-3 py-2.5 text-xs">
              <input
                type="checkbox"
                className="size-4 shrink-0 accent-primary"
                checked={state.browserPush}
                disabled={browserPermission === "unsupported"}
                onChange={(e) => void toggleBrowserPush(e.target.checked)}
              />
              <span>Browser push alerts</span>
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" variant="default" disabled={saving}>
              {saving ? "Saving…" : "Save alert rules"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={testing}
              onClick={() => void handleTest()}
            >
              <Send size={13} aria-hidden="true" />
              {testing ? "Sending…" : "Send test alert"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
