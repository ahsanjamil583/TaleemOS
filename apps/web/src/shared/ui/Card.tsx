import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "../lib/cn";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  padded?: boolean;
}

export function Card({ children, padded = true, className, ...rest }: CardProps) {
  return (
    <div
      className={cn(
        "rounded-[var(--radius-card)] border border-edge bg-surface shadow-card-sm",
        padded && "p-5 md:p-6",
        className
      )}
      {...rest}
    >
      {children}
    </div>
  );
}

export interface StatCardProps {
  label: string;
  value: string | number;
  hint?: string;
  badge?: ReactNode;
  className?: string;
}

export function StatCard({ label, value, hint, badge, className }: StatCardProps) {
  return (
    <Card className={cn("flex flex-col justify-between gap-2", className)}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-ink-muted">
          {label}
        </span>
        {badge}
      </div>
      <div className="text-2xl font-semibold tracking-tight text-ink tabular-nums">
        {value}
      </div>
      {hint ? <p className="text-xs text-ink-secondary">{hint}</p> : null}
    </Card>
  );
}

export interface FeaturedCardProps {
  eyebrow?: string;
  title: string;
  value: string | number;
  subtitle?: string;
  action?: ReactNode;
  className?: string;
}

export function FeaturedCard({
  eyebrow,
  title,
  value,
  subtitle,
  action,
  className,
}: FeaturedCardProps) {
  return (
    <div
      className={cn(
        "rounded-[var(--radius-card)] p-5 md:p-6 text-white shadow-card-md flex flex-col justify-between gap-3",
        className
      )}
      style={{ background: "var(--featured-gradient)" }}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          {eyebrow ? (
            <p className="text-[11px] font-semibold uppercase tracking-wider text-white/80">
              {eyebrow}
            </p>
          ) : null}
          <h3 className="text-sm font-medium text-white/95">{title}</h3>
        </div>
        {action}
      </div>
      <div className="text-3xl font-semibold tracking-tight tabular-nums">{value}</div>
      {subtitle ? <p className="text-xs text-white/85">{subtitle}</p> : null}
    </div>
  );
}
