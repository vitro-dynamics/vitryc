import { cva, type VariantProps } from "class-variance-authority";
import { Circle, Hexagon, Triangle } from "lucide-react";
import * as React from "react";
import { cn } from "../../lib/utils";

const badgeVariants = cva("badge", {
  variants: {
    variant: {
      default: "",
      clear: "clear",
      ok: "ok",
      violation: "violation",
      error: "error",
      unknown: "unknown",
    },
  },
  defaultVariants: {
    variant: "default",
  },
});

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function StatusShape({ variant }: { variant: BadgeProps["variant"] }) {
  if (variant === "violation" || variant === "error") {
    return (
      <Hexagon
        size={10}
        className="shrink-0 fill-current stroke-current"
        aria-hidden="true"
      />
    );
  }
  if (variant === "unknown") {
    return (
      <Triangle
        size={10}
        className="shrink-0 fill-current stroke-current"
        aria-hidden="true"
      />
    );
  }
  if (variant === "clear" || variant === "ok") {
    return (
      <Circle
        size={8}
        className="shrink-0 fill-current stroke-current"
        aria-hidden="true"
      />
    );
  }
  return null;
}

function UiBadge({ className, variant, children, ...props }: BadgeProps) {
  return (
    <span
      data-slot="badge"
      data-variant={variant ?? "default"}
      className={cn(badgeVariants({ variant, className }))}
      {...props}
    >
      <StatusShape variant={variant} />
      {children}
    </span>
  );
}

export { UiBadge, badgeVariants };
