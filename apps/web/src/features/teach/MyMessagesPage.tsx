import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { listMyMessages, markMyMessagesRead } from "../office/api";
import { MAIN_BUTTON } from "../office/family/shared";

const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

function useMyMessages() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  // The person is part of the key, so one person's messages can never show under another.
  const queryKey = ["school", schoolId, "my-messages", meQuery.data?.user_id];
  const query = useQuery({ queryKey, queryFn: () => listMyMessages(schoolId!), enabled: Boolean(schoolId), refetchInterval: 60_000 });
  return { schoolId, queryKey, query };
}

/** Says that there is a new message, without its text: this page is often open in class. */
export function NewMessageNote() {
  const { query } = useMyMessages();
  const count = (query.data ?? []).filter((m) => m.is_new).length;
  if (!count) return null;
  return (
    <section className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-card-sm">
      <div>
        <h2 className="text-base font-semibold text-ink">
          {count === 1 ? "You have a new message" : `You have ${count} new messages`} from the school
        </h2>
        <p className="text-sm text-ink-secondary">Only you can open it here.</p>
      </div>
      <a href="/my-messages" className={MAIN_BUTTON}>
        Open My Messages
      </a>
    </section>
  );
}

/** The messages themselves. Showing them marks them as read. */
export function MyMessagesList({ quiet = false }: { quiet?: boolean }) {
  const queryClient = useQueryClient();
  const { schoolId, queryKey, query } = useMyMessages();
  // Keeps the "New" mark on screen for this visit, after the server has been told they were read.
  const [seenNow, setSeenNow] = useState<string[]>([]);
  const { mutate } = useMutation({
    mutationFn: (ids: string[]) => markMyMessagesRead(schoolId!, ids),
    onMutate: (ids) => setSeenNow((old) => [...old, ...ids]),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey }),
  });
  const items = query.data;
  useEffect(() => {
    const ids = (items ?? []).filter((m) => m.is_new && !seenNow.includes(m.id)).map((m) => m.id);
    if (ids.length) mutate(ids);
  }, [items, seenNow, mutate]);

  if (query.isError && !quiet) {
    return (
      <p role="alert" className="text-sm text-status-error-text">
        Your messages could not be loaded. Refresh the page.
      </p>
    );
  }
  if (!items) return quiet ? null : <p role="status" className="text-sm text-ink-secondary">Loading your messages…</p>;
  if (!items.length) {
    return quiet ? null : (
      <p className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-ink-secondary">
        No messages yet. When the school writes to you, it appears here.
      </p>
    );
  }
  const list = (
    <ul className="space-y-4">
      {items.map((m) => (
        <li key={m.id} className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-card-sm">
          <p className="flex flex-wrap items-center gap-2 text-xs text-ink-secondary">
            {when(m.sent_at)}
            {m.is_new || seenNow.includes(m.id) ? (
              <span className="rounded-full bg-status-success-bg px-2 py-0.5 font-semibold text-status-success-text">New</span>
            ) : null}
          </p>
          {m.subject ? <h2 dir="auto" className="mt-1 break-words text-base font-semibold text-ink">{m.subject}</h2> : null}
          <p dir="auto" className="mt-1 whitespace-pre-line break-words text-sm text-ink">{m.body}</p>
        </li>
      ))}
    </ul>
  );
  if (!quiet) return list;
  return (
    <section aria-label="Messages to you" className="space-y-3">
      <h2 className="text-base font-semibold text-ink">Messages to you</h2>
      {list}
    </section>
  );
}

export function MyMessagesPage() {
  return (
    <main className="mx-auto max-w-3xl space-y-5">
      <header>
        <h1 className="t-page-heading">My messages</h1>
        <p className="mt-1 text-sm text-ink-secondary">What the school has written to you. You cannot reply here.</p>
      </header>
      <MyMessagesList />
    </main>
  );
}
