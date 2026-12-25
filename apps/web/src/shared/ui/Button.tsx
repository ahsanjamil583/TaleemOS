import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "../lib/cn";

export type ButtonVariant = "primary" | "secondary" | "outline" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  children: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-primary text-white hover:bg-primary-hover shadow-card-sm disabled:opacity-50",
  secondary:
    "bg-surface-secondary text-ink hover:bg-surface-hover border border-edge disabled:opacity-50",
  outline:
    "bg-surface text-ink border border-edge hover:bg-surface-hover disabled:opacity-50",
  ghost:
    "bg-transparent text-ink-secondary hover:bg-surface-hover hover:text-ink disabled:opacity-50",
  danger:
    "bg-status-error text-white hover:opacity-90 shadow-card-sm disabled:opacity-50",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "px-3 py-1.5 text-xs rounded-[10px]",
  md: "px-4 py-2 text-sm rounded-[var(--radius-button)]",
  lg: "px-5 py-2.5 text-sm rounded-[var(--radius-button)]",
};

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled,
  className,
  type = "button",
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        "inline-flex items-center justify-center gap-2 font-medium transition-colors duration-150 cursor-pointer disabled:cursor-not-allowed",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className
      )}
      {...rest}
    >
      {children}
    </button>
  );
}
