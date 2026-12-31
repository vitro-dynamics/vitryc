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

const DEFAULT_FROM = "Vitryc by Vitro Dynamics <hello@vitrodynamics.io>";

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
  const from = process.env.VITRYC_EMAIL_FROM?.trim() || DEFAULT_FROM;
  const replyTo =
    params.inviterEmail && params.inviterEmail.includes("@")
      ? params.inviterEmail
      : "hello@vitrodynamics.io";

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
