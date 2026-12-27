import type { UseQueryResult } from "@tanstack/react-query";
import type { FamilyMessageOut } from "../api";
import { Section, SMALL_BUTTON, formatDay, type CardProps } from "./shared";

const SHOWN = 3;

function Message({ item, locale }: { item: FamilyMessageOut; locale: CardProps["locale"] }) {
  return (
    <li className="border-s-2 border-sage ps-3 text-sm">
      <p className="text-xs text-ink-secondary">{formatDay(new Date(item.sent_at).toLocaleDateString("en-CA"), locale, true)}</p>
      {item.subject ? (
        <p dir="auto" className="rtl:text-right break-words font-semibold text-ink">{item.subject}</p>
      ) : null}
      <p dir="auto" className="rtl:text-right whitespace-pre-line break-words text-ink-secondary">{item.body}</p>
    </li>
  );
}

/** What the school wrote to this parent. Hidden when there is nothing. */
export function MessagesCard({ query, t, locale }: CardProps & { query: UseQueryResult<FamilyMessageOut[]> }) {
  if (!query.data?.length && !query.isError) return null;
  const items = query.data ?? [];
  return (
    <Section id="family-messages" icon="notifications" title={t.messages}>
      {query.isError && !query.data ? (
        <div className="space-y-2 text-sm text-status-error-text">
          <p role="alert">{t.loadFailed}</p>
          <button type="button" onClick={() => void query.refetch()} className={SMALL_BUTTON}>{t.tryAgain}</button>
        </div>
      ) : (
        <>
          <ul className="space-y-4">{items.slice(0, SHOWN).map((m) => <Message key={m.id} item={m} locale={locale} />)}</ul>
          {items.length > SHOWN ? (
            <details className="mt-4">
              <summary className="cursor-pointer text-sm font-semibold text-primary">{t.olderMessages(items.length - SHOWN)}</summary>
              <ul className="mt-3 space-y-4">{items.slice(SHOWN).map((m) => <Message key={m.id} item={m} locale={locale} />)}</ul>
            </details>
          ) : null}
        </>
      )}
    </Section>
  );
}
