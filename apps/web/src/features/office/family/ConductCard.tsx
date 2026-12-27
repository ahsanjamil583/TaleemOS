import type { UseQueryResult } from "@tanstack/react-query";
import type { FamilyConductMessage } from "../api";
import { Chip, Loaded, Section, formatDay, type CardProps } from "./shared";

/** What the school chose to tell the parent about behaviour. Hidden when there is nothing. */
export function ConductCard({ query, t, locale }: CardProps & { query: UseQueryResult<FamilyConductMessage[]> }) {
  if (query.isLoading || query.data?.length === 0) return null;
  return (
    <Section id="family-conduct" icon="conduct" title={t.conduct}>
      <Loaded query={query} t={t}>
        {(messages) => (
          <ul className="space-y-3 text-sm">
            {messages.map((m) => (
              <li key={m.id} className="rounded-[var(--radius-button)] bg-surface-secondary px-4 py-3">
                <p className="flex flex-wrap items-center gap-2 text-xs text-ink-secondary">
                  {formatDay(m.incident_date, locale)}
                  <Chip tone="info">
                    <bdi>{m.category}</bdi>
                  </Chip>
                </p>
                <p dir="auto" className="rtl:text-right mt-1.5 whitespace-pre-line break-words text-ink">
                  {m.guardian_summary}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Loaded>
    </Section>
  );
}
