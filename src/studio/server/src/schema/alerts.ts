/**
 * GraphQL domain module: Violation Alerts (Resend, Webhooks, Sentry, Browser Push)
 * and Teammate Verification Assignments.
 */
import { GraphQLError } from "graphql";
import type {
  AlertDispatchResult,
  AlertSettings,
  VerificationAssignment,
  VerificationStatus,
  VerificationTargetType,
} from "../alerts.ts";
import { getStudioOrigin } from "../config.ts";
import { builder, resolveOrgScope } from "./builder.ts";

const AlertSettingsType = builder.objectRef<AlertSettings>("AlertSettings").implement({
  description: "Violation email, webhook, Sentry DSN, and browser push notification rules for a project.",
  fields: (t) => ({
    projectId: t.exposeString("projectId"),
    organizationId: t.exposeString("organizationId"),
    emailEnabled: t.exposeBoolean("emailEnabled"),
    recipients: t.exposeStringList("recipients"),
    webhookUrl: t.exposeString("webhookUrl"),
    sentryDsn: t.exposeString("sentryDsn"),
    onViolation: t.exposeBoolean("onViolation"),
    onCiFail: t.exposeBoolean("onCiFail"),
    browserPush: t.exposeBoolean("browserPush"),
    updatedAt: t.exposeString("updatedAt"),
  }),
});

const AlertDispatchResultType = builder
  .objectRef<AlertDispatchResult>("AlertDispatchResult")
  .implement({
    description: "Delivery result from dispatching a violation or test alert.",
    fields: (t) => ({
      emailSent: t.exposeBoolean("emailSent"),
      webhookSent: t.exposeBoolean("webhookSent"),
      sentrySent: t.exposeBoolean("sentrySent"),
      recipientsNotified: t.exposeInt("recipientsNotified"),
      note: t.exposeString("note"),
    }),
  });

const VerificationAssignmentType = builder
  .objectRef<VerificationAssignment>("VerificationAssignment")
  .implement({
    description: "Teammate verification review assignment on a case or execution run.",
    fields: (t) => ({
      id: t.exposeID("id"),
      projectId: t.exposeString("projectId"),
      targetType: t.exposeString("targetType"),
      targetId: t.exposeString("targetId"),
      targetTitle: t.exposeString("targetTitle"),
      assigneeEmail: t.exposeString("assigneeEmail"),
      assigneeName: t.exposeString("assigneeName"),
      assignedBy: t.exposeString("assignedBy"),
      status: t.exposeString("status"),
      note: t.exposeString("note"),
      emailSent: t.exposeBoolean("emailSent"),
      createdAt: t.exposeString("createdAt"),
      updatedAt: t.exposeString("updatedAt"),
    }),
  });

builder.queryFields((t) => ({
  alertSettings: t.field({
    type: AlertSettingsType,
    description: "Email, webhook, and browser alert settings for this project.",
    resolve: (_root, _args, ctx) =>
      ctx.alerts.getAlertSettings(ctx.project, resolveOrgScope(ctx)),
  }),
  verificationAssignments: t.field({
    type: [VerificationAssignmentType],
    description: "Teammate verification review assignments for cases and executions in this project.",
    args: {
      targetType: t.arg.string({ required: false }),
      targetId: t.arg.string({ required: false }),
    },
    resolve: (_root, args, ctx) =>
      ctx.alerts.listAssignments(ctx.project, {
        targetType: args.targetType ?? null,
        targetId: args.targetId ?? null,
      }),
  }),
}));

builder.mutationFields((t) => ({
  updateAlertSettings: t.field({
    type: AlertSettingsType,
    description: "Save violation email, webhook, Sentry DSN, and browser alert settings for this project.",
    args: {
      emailEnabled: t.arg.boolean({ required: false }),
      recipients: t.arg.stringList({ required: false }),
      webhookUrl: t.arg.string({ required: false }),
      sentryDsn: t.arg.string({ required: false }),
      onViolation: t.arg.boolean({ required: false }),
      onCiFail: t.arg.boolean({ required: false }),
      browserPush: t.arg.boolean({ required: false }),
    },
    resolve: async (_root, args, ctx) => {
      try {
        const saved = await ctx.alerts.updateAlertSettings({
          projectId: ctx.project,
          organizationId: resolveOrgScope(ctx),
          emailEnabled: args.emailEnabled ?? undefined,
          recipients: args.recipients ?? undefined,
          webhookUrl: args.webhookUrl ?? undefined,
          sentryDsn: args.sentryDsn ?? undefined,
          onViolation: args.onViolation ?? undefined,
          onCiFail: args.onCiFail ?? undefined,
          browserPush: args.browserPush ?? undefined,
        });
        ctx.events.publish(ctx.project, "alerts.updated");
        return saved;
      } catch (err) {
        throw new GraphQLError(err instanceof Error ? err.message : "Invalid alert settings");
      }
    },
  }),
  sendTestAlert: t.field({
    type: AlertDispatchResultType,
    description: "Dispatch a test violation alert to configured email recipients and webhook URL.",
    resolve: async (_root, _args, ctx) => {
      const origin = getStudioOrigin();
      return ctx.alerts.notifyViolation({
        projectId: ctx.project,
        organizationId: resolveOrgScope(ctx),
        kind: "test",
        title: `Test alert from ${ctx.project}`,
        summary: `Triggered by ${ctx.identity.email || ctx.identity.name || "owner"} to verify Vitryc alert delivery.`,
        studioUrl: `${origin}/#/${encodeURIComponent(ctx.project)}/connect?tab=alerts`,
      });
    },
  }),
  assignVerification: t.field({
    type: VerificationAssignmentType,
    description: "Assign a case or execution run to a teammate for independent verification review.",
    args: {
      targetType: t.arg.string({ required: true }),
      targetId: t.arg.string({ required: true }),
      targetTitle: t.arg.string({ required: true }),
      assigneeEmail: t.arg.string({ required: true }),
      assigneeName: t.arg.string({ required: false }),
      note: t.arg.string({ required: false }),
    },
    resolve: async (_root, args, ctx) => {
      const targetType: VerificationTargetType = args.targetType === "run" ? "run" : "case";
      const origin = getStudioOrigin();
      const view = targetType === "run" ? "devtools" : "case";
      const studioUrl = `${origin}/#/${encodeURIComponent(ctx.project)}/${view}/${encodeURIComponent(args.targetId)}`;
      try {
        const rec = await ctx.alerts.createAssignment({
          projectId: ctx.project,
          targetType,
          targetId: args.targetId,
          targetTitle: args.targetTitle,
          assigneeEmail: args.assigneeEmail,
          assigneeName: args.assigneeName ?? null,
          assignedBy: ctx.identity.name || ctx.identity.email || "owner",
          note: args.note ?? null,
          studioUrl,
        });
        ctx.events.publish(ctx.project, "verification.assigned");
        return rec;
      } catch (err) {
        throw new GraphQLError(err instanceof Error ? err.message : "Could not assign verification");
      }
    },
  }),
  updateVerificationStatus: t.field({
    type: VerificationAssignmentType,
    description: "Update the status of a teammate verification review assignment (pending, verified, or rejected).",
    args: {
      assignmentId: t.arg.id({ required: true }),
      status: t.arg.string({ required: true }),
      note: t.arg.string({ required: false }),
    },
    resolve: async (_root, args, ctx) => {
      const status: VerificationStatus =
        args.status === "verified" || args.status === "rejected" ? args.status : "pending";
      try {
        const rec = await ctx.alerts.updateAssignmentStatus(
          ctx.project,
          String(args.assignmentId),
          status,
          args.note ?? null,
        );
        ctx.events.publish(ctx.project, "verification.updated");
        return rec;
      } catch (err) {
        throw new GraphQLError(err instanceof Error ? err.message : "Could not update verification");
      }
    },
  }),
}));
