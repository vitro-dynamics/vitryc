/**
 * Branded transactional email delivery via Resend (https://resend.com/docs/api-reference/emails/send-email).
 *
 * Uses native Node fetch (zero extra dependencies). When RESEND_API_KEY is unset
 * (e.g. local-first mode or unit tests), gracefully skips sending and returns
 * `{ sent: false }` so the UI falls back to the shareable invite link.
 */

export interface InviteEmailParams {
  to: string;
  organizationName: string;
  inviterName: string;
  inviterEmail?: string | null;
  role: string;
  inviteUrl: string;
}

export interface EmailSendResult {
  sent: boolean;
  id?: string;
  error?: string;
}

import { getEmailFrom, getEmailReplyTo } from "./config.ts";

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function roleDescription(role: string): string {
  switch (role.toLowerCase()) {
    case "owner":
      return "Full workspace control, team RBAC, billing, and GitHub CI configuration";
    case "admin":
      return "Manage teammates, invitations, API keys, and workspace integrations";
    default:
      return "Inspect agent executions, run 0-write forks, and review policy cases";
  }
}

export function renderVitrycInviteHtml(params: InviteEmailParams): string {
  const org = escapeHtml(params.organizationName);
  const inviter = escapeHtml(params.inviterName);
  const roleLabel = escapeHtml(params.role.toUpperCase());
  const roleDesc = escapeHtml(roleDescription(params.role));
  const safeUrl = escapeHtml(params.inviteUrl);

  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width,initial-scale=1" />
    <title>Join ${org} on Vitryc Studio</title>
  </head>
  <body style="margin:0;padding:0;background:#EDEDE9;color:#0E0E0E;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#EDEDE9;padding:32px 16px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#FAFAF6;border:1px solid #CFCFCA;">
            <tr>
              <td style="height:4px;background:#FF4F00;font-size:0;line-height:0;">&nbsp;</td>
            </tr>
            <tr>
              <td style="padding:28px 32px 20px;border-bottom:1px solid #E4E4DF;">
                <table role="presentation" cellspacing="0" cellpadding="0">
                  <tr>
                    <td style="width:28px;height:28px;background:#0E0E0E;color:#FF4F00;text-align:center;vertical-align:middle;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-weight:900;font-size:15px;">
                      V
                    </td>
                    <td style="padding-left:10px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px;font-weight:700;letter-spacing:0.12em;color:#0E0E0E;text-transform:uppercase;">
                      VITRYC <span style="color:#5C5C58;font-weight:500;">· VITRO DYNAMICS</span>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
            <tr>
              <td style="padding:28px 32px;">
                <p style="margin:0 0 8px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;color:#FF4F00;">
                  WORKSPACE INVITATION
                </p>
                <h1 style="margin:0 0 14px;font-size:22px;line-height:1.25;font-weight:700;color:#0E0E0E;">
                  Join ${org} on Vitryc Studio
                </h1>
                <p style="margin:0 0 20px;font-size:14px;line-height:1.6;color:#2C2C28;">
                  <strong>${inviter}</strong> invited you to collaborate in <strong>${org}</strong> on Vitryc Cloud Studio — deterministic counterfactual debugging and fail-closed agent verification with 0 live writes.
                </p>
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:0 0 24px;background:#EDEDE9;border:1px solid #CFCFCA;border-left:3px solid #FF4F00;">
                  <tr>
                    <td style="padding:14px 16px;">
                      <p style="margin:0 0 4px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;font-weight:700;letter-spacing:0.06em;color:#0E0E0E;">
                        ASSIGNED ROLE · ${roleLabel}
                      </p>
                      <p style="margin:0;font-size:13px;line-height:1.5;color:#5C5C58;">
                        ${roleDesc}
                      </p>
                    </td>
                  </tr>
                </table>
                <table role="presentation" cellspacing="0" cellpadding="0" style="margin:0 0 24px;">
                  <tr>
                    <td style="background:#FF4F00;">
                      <a href="${safeUrl}" style="display:inline-block;padding:12px 22px;font-size:14px;font-weight:700;color:#0E0E0E;text-decoration:none;">
                        Accept invitation →
                      </a>
                    </td>
                  </tr>
                </table>
                <p style="margin:0 0 6px;font-size:12px;color:#5C5C58;">
                  Or copy and open this link directly in your browser:
                </p>
                <p style="margin:0;padding:10px 12px;background:#EDEDE9;border:1px solid #CFCFCA;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;line-height:1.5;color:#0E0E0E;word-break:break-all;">
                  ${safeUrl}
                </p>
              </td>
            </tr>
            <tr>
              <td style="padding:18px 32px;border-top:1px solid #E4E4DF;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:#5C5C58;">
                Vitro Dynamics · <a href="https://vitryc.app" style="color:#0E0E0E;text-decoration:underline;">vitryc.app</a> · <a href="https://studio.vitryc.app" style="color:#0E0E0E;text-decoration:underline;">studio.vitryc.app</a>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>`;
}

export async function sendVitrycInviteEmail(
  params: InviteEmailParams,
): Promise<EmailSendResult> {
  const apiKey = process.env.RESEND_API_KEY?.trim();
  if (!apiKey) {
    return { sent: false };
  }
  const from = getEmailFrom();
  const replyTo =
    params.inviterEmail && params.inviterEmail.includes("@")
      ? params.inviterEmail
      : getEmailReplyTo();

  const text = [
    `${params.inviterName} invited you to join ${params.organizationName} on Vitryc Studio as ${params.role}.`,
    "",
    `Role permissions: ${roleDescription(params.role)}`,
    "",
    `Accept invitation: ${params.inviteUrl}`,
    "",
    "— Vitryc by Vitro Dynamics (https://vitryc.app)",
  ].join("\n");

  try {
    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        from,
        to: [params.to],
        reply_to: replyTo,
        subject: `${params.inviterName} invited you to ${params.organizationName} on Vitryc`,
        html: renderVitrycInviteHtml(params),
        text,
      }),
      signal: AbortSignal.timeout(10_000),
    });
    if (!res.ok) {
      const detail = await res.text().catch(() => "");
      console.error(`Resend invite delivery failed (${res.status}): ${detail.slice(0, 240)}`);
      return { sent: false, error: `Resend returned HTTP ${res.status}` };
    }
    const body = (await res.json().catch(() => ({}))) as { id?: string };
    return body.id ? { sent: true, id: body.id } : { sent: true };
  } catch (err) {
    const message = err instanceof Error ? err.message : "Email delivery error";
    console.error(`Resend invite delivery error: ${message}`);
    return { sent: false, error: message };
  }
}

export interface AlertEmailParams {
  to: string[];
  projectName: string;
  kind: "violation" | "ci_fail" | "test";
  title: string;
  summary: string;
  studioUrl: string;
}

export interface AssignmentEmailParams {
  to: string;
  assigneeName: string;
  assignedBy: string;
  projectName: string;
  targetType: "case" | "run";
  targetTitle: string;
  note?: string;
  studioUrl: string;
}

function renderBrandedShell(opts: {
  eyebrow: string;
  heading: string;
  bodyHtml: string;
  ctaLabel: string;
  ctaUrl: string;
}): string {
  const safeUrl = escapeHtml(opts.ctaUrl);
  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width,initial-scale=1" />
    <title>${escapeHtml(opts.heading)}</title>
  </head>
  <body style="margin:0;padding:0;background:#EDEDE9;color:#0E0E0E;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#EDEDE9;padding:32px 16px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#FAFAF6;border:1px solid #CFCFCA;">
            <tr><td style="height:4px;background:#FF4F00;font-size:0;line-height:0;">&nbsp;</td></tr>
            <tr>
              <td style="padding:24px 32px 18px;border-bottom:1px solid #E4E4DF;">
                <table role="presentation" cellspacing="0" cellpadding="0">
                  <tr>
                    <td style="width:28px;height:28px;background:#0E0E0E;color:#FF4F00;text-align:center;vertical-align:middle;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-weight:900;font-size:15px;">V</td>
                    <td style="padding-left:10px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px;font-weight:700;letter-spacing:0.12em;color:#0E0E0E;text-transform:uppercase;">
                      VITRYC <span style="color:#5C5C58;font-weight:500;">· VITRO DYNAMICS</span>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
            <tr>
              <td style="padding:28px 32px;">
                <p style="margin:0 0 8px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;color:#FF4F00;">
                  ${escapeHtml(opts.eyebrow)}
                </p>
                <h1 style="margin:0 0 14px;font-size:21px;line-height:1.25;font-weight:700;color:#0E0E0E;">
                  ${escapeHtml(opts.heading)}
                </h1>
                ${opts.bodyHtml}
                <table role="presentation" cellspacing="0" cellpadding="0" style="margin:20px 0 0;">
                  <tr>
                    <td style="background:#FF4F00;">
                      <a href="${safeUrl}" style="display:inline-block;padding:12px 22px;font-size:14px;font-weight:700;color:#0E0E0E;text-decoration:none;">
                        ${escapeHtml(opts.ctaLabel)} →
                      </a>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
            <tr>
              <td style="padding:18px 32px;border-top:1px solid #E4E4DF;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:#5C5C58;">
                Vitro Dynamics · <a href="https://vitryc.app" style="color:#0E0E0E;text-decoration:underline;">vitryc.app</a> · <a href="https://studio.vitryc.app" style="color:#0E0E0E;text-decoration:underline;">studio.vitryc.app</a>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>`;
}

async function sendResendEmail(payload: {
  to: string[];
  subject: string;
  html: string;
  text: string;
}): Promise<EmailSendResult> {
  const apiKey = process.env.RESEND_API_KEY?.trim();
  if (!apiKey || payload.to.length === 0) {
    return { sent: false };
  }
  const from = getEmailFrom();
  try {
    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        from,
        to: payload.to,
        reply_to: getEmailReplyTo(),
        subject: payload.subject,
        html: payload.html,
        text: payload.text,
      }),
      signal: AbortSignal.timeout(10_000),
    });
    if (!res.ok) {
      return { sent: false, error: `Resend returned HTTP ${res.status}` };
    }
    const body = (await res.json().catch(() => ({}))) as { id?: string };
    return body.id ? { sent: true, id: body.id } : { sent: true };
  } catch (err) {
    return { sent: false, error: err instanceof Error ? err.message : "Email delivery error" };
  }
}

export async function sendVitrycAlertEmail(params: AlertEmailParams): Promise<EmailSendResult> {
  const badge =
    params.kind === "ci_fail"
      ? "CI GATE ALERT"
      : params.kind === "test"
        ? "ALERT TEST"
        : "POLICY VIOLATION ALERT";
  const html = renderBrandedShell({
    eyebrow: `${badge} · ${params.projectName}`,
    heading: params.title,
    bodyHtml: `
      <p style="margin:0 0 16px;font-size:14px;line-height:1.6;color:#2C2C28;">
        ${escapeHtml(params.summary)}
      </p>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#EDEDE9;border:1px solid #CFCFCA;border-left:3px solid #FF4F00;">
        <tr>
          <td style="padding:12px 14px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;color:#0E0E0E;">
            Project: ${escapeHtml(params.projectName)} · 0 live writes on replay
          </td>
        </tr>
      </table>`,
    ctaLabel: "Inspect in Vitryc Studio",
    ctaUrl: params.studioUrl,
  });
  return sendResendEmail({
    to: params.to,
    subject: `[Vitryc] ${badge}: ${params.title}`,
    html,
    text: `${badge} (${params.projectName})\n\n${params.title}\n${params.summary}\n\nOpen in Studio: ${params.studioUrl}`,
  });
}

export async function sendVitrycAssignmentEmail(
  params: AssignmentEmailParams,
): Promise<EmailSendResult> {
  const kindLabel = params.targetType === "run" ? "execution run" : "case";
  const noteBlock = params.note?.trim()
    ? `<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:14px 0 0;background:#EDEDE9;border:1px solid #CFCFCA;border-left:3px solid #FF4F00;">
        <tr><td style="padding:12px 14px;font-size:13px;line-height:1.5;color:#2C2C28;"><strong>Reviewer note:</strong> ${escapeHtml(params.note.trim())}</td></tr>
      </table>`
    : "";
  const html = renderBrandedShell({
    eyebrow: `VERIFICATION REQUEST · ${params.projectName}`,
    heading: `Please verify: ${params.targetTitle}`,
    bodyHtml: `
      <p style="margin:0 0 12px;font-size:14px;line-height:1.6;color:#2C2C28;">
        Hi <strong>${escapeHtml(params.assigneeName)}</strong>, <strong>${escapeHtml(params.assignedBy)}</strong> assigned you to verify this ${kindLabel} in <strong>${escapeHtml(params.projectName)}</strong>.
      </p>
      ${noteBlock}`,
    ctaLabel: "Review & verify in Studio",
    ctaUrl: params.studioUrl,
  });
  return sendResendEmail({
    to: [params.to],
    subject: `[Vitryc] Verification requested: ${params.targetTitle}`,
    html,
    text: `${params.assignedBy} assigned you to verify ${kindLabel} "${params.targetTitle}" in ${params.projectName}.\n${params.note ? `\nNote: ${params.note}\n` : ""}\nOpen in Studio: ${params.studioUrl}`,
  });
}
