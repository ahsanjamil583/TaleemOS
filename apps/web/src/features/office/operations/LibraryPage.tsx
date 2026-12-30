import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../../auth/api";
import { fetchSchoolContext } from "../../rbac/api";
import {
  createLibraryCopiesBulk,
  createLibraryTitle,
  getLibraryDashboard,
  getLibrarySettings,
  issueLibraryLoan,
  listLibraryCopies,
  listLibraryLoans,
  listLibraryReminders,
  listLibraryTitles,
  listOperationRooms,
  markLibraryLoanLost,
  recoverLibraryCopy,
  renewLibraryLoan,
  returnLibraryLoan,
  searchOperationStaff,
  searchOperationStudents,
  sendLibraryOverdueReminder,
  updateLibrarySettings,
  updateLibraryTitle,
  type LibraryCopy,
  type LibraryLoan,
  type LibraryTitle,
} from "../operationsApi";
import {
  OPS_BTN_PRIMARY,
  OPS_BTN_SECONDARY,
  OPS_CARD,
  OPS_INPUT,
  OPS_LABEL,
  OpsBanner,
  OpsStatusBadge,
  QueryStateNotice,
  StatCard,
  downloadOpsCsv,
} from "./OpsShared";

type LibTab = "catalogue" | "issue" | "loans" | "overdue" | "history" | "settings";

export function LibraryPage() {
  const qc = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const ctxQuery = useQuery({
    queryKey: ["rbac", "context", schoolId],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(ctxQuery.data?.permissions ?? []);
  const canManageCat = perms.has("library.manage_catalogue") || perms.has("setup.manage");
  const canIssue = perms.has("library.issue") || perms.has("students.manage") || perms.has("setup.manage");
  const canReturn = perms.has("library.return") || perms.has("students.manage") || perms.has("setup.manage");
  const canRenew = perms.has("library.renew") || canIssue;
  const canLosses = perms.has("library.manage_losses") || perms.has("setup.manage");
  const canRemind = perms.has("library.send_reminders") || perms.has("setup.manage");
  const canSettings = perms.has("library.manage_settings") || perms.has("setup.manage");

  const [tab, setTab] = useState<LibTab>("catalogue");
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Catalogue & Copies state
  const [catSearch, setCatSearch] = useState("");
  const [catStatus, setCatStatus] = useState("active");
  const [selectedTitleId, setSelectedTitleId] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newAuthor, setNewAuthor] = useState("");
  const [newIsbn, setNewIsbn] = useState("");
  const [newCategory, setNewCategory] = useState("general");
  const [newPublisher, setNewPublisher] = useState("");
  const [newShelf, setNewShelf] = useState("");
  const [copyTitleId, setCopyTitleId] = useState("");
  const [copyBarcode, setCopyBarcode] = useState("");
  const [copyQty, setCopyQty] = useState("1");
  const [copyRoomId, setCopyRoomId] = useState("");
  const [copyCondition, setCopyCondition] = useState<"good" | "fair" | "damaged">("good");

  // Issue state
  const [copySearch, setCopySearch] = useState("");
  const [issueCopyId, setIssueCopyId] = useState("");
  const [borrowerType, setBorrowerType] = useState<"student" | "staff">("student");
  const [borrowerSearch, setBorrowerSearch] = useState("");
  const [borrowerId, setBorrowerId] = useState("");
  const [issuedOn, setIssuedOn] = useState(() => new Date().toISOString().slice(0, 10));
  const [dueOn, setDueOn] = useState("");

  // Loans / Return / Renew / Lost state
  const [loanFilter, setLoanFilter] = useState<"all" | "due_today" | "overdue" | "student" | "staff">("all");
  const [loanSearch, setLoanSearch] = useState("");
  const [returnTarget, setReturnTarget] = useState<LibraryLoan | null>(null);
  const [returnCond, setReturnCond] = useState<"good" | "damaged">("good");
  const [returnRemarks, setReturnRemarks] = useState("");
  const [renewTarget, setRenewTarget] = useState<LibraryLoan | null>(null);
  const [renewReason, setRenewReason] = useState("");
  const [renewDue, setRenewDue] = useState("");
  const [lostTarget, setLostTarget] = useState<LibraryLoan | null>(null);
  const [lostRemarks, setLostRemarks] = useState("");

  // Settings state
  const [defaultDays, setDefaultDays] = useState("7");
  const [maxStuLoans, setMaxStuLoans] = useState("3");
  const [maxStfLoans, setMaxStfLoans] = useState("5");
  const [maxRenewals, setMaxRenewals] = useState("2");
  const [remindersEnabled, setRemindersEnabled] = useState(true);
  const [finesEnabled, setFinesEnabled] = useState(false);

  const dashQuery = useQuery({
    queryKey: ["ops", "lib", "dash", schoolId],
    queryFn: () => getLibraryDashboard(schoolId!),
    enabled: Boolean(schoolId),
  });
  const settingsQuery = useQuery({
    queryKey: ["ops", "lib", "settings", schoolId],
    queryFn: () => getLibrarySettings(schoolId!),
    enabled: Boolean(schoolId),
  });
  useEffect(() => {
    if (settingsQuery.data) {
      setDefaultDays(String(settingsQuery.data.default_loan_days));
      setMaxStuLoans(String(settingsQuery.data.max_active_student_loans));
      setMaxStfLoans(String(settingsQuery.data.max_active_staff_loans));
      setMaxRenewals(String(settingsQuery.data.max_renewals));
      setRemindersEnabled(settingsQuery.data.overdue_reminders_enabled);
      setFinesEnabled(settingsQuery.data.overdue_fines_enabled);
      if (!dueOn) {
        const d = new Date(issuedOn || Date.now());
        d.setDate(d.getDate() + settingsQuery.data.default_loan_days);
        setDueOn(d.toISOString().slice(0, 10));
      }
    }
  }, [settingsQuery.data, dueOn, issuedOn]);

  const titlesQuery = useQuery({
    queryKey: ["ops", "lib", "titles", schoolId, catSearch, catStatus],
    queryFn: () => listLibraryTitles(schoolId!, { q: catSearch, status: catStatus }),
    enabled: Boolean(schoolId),
  });
  const copiesQuery = useQuery({
    queryKey: ["ops", "lib", "copies", schoolId, selectedTitleId, copySearch, tab],
    queryFn: () =>
      listLibraryCopies(schoolId!, {
        q: tab === "issue" ? copySearch : "",
        status: tab === "issue" ? "available" : "all",
        titleId: tab === "catalogue" && selectedTitleId ? selectedTitleId : undefined,
      }),
    enabled: Boolean(schoolId),
  });
  const roomsQuery = useQuery({
    queryKey: ["ops", "rooms", schoolId],
    queryFn: () => listOperationRooms(schoolId!),
    enabled: Boolean(schoolId && canManageCat),
  });
  const studentsQuery = useQuery({
    queryKey: ["ops", "students", schoolId, borrowerSearch],
    queryFn: () => searchOperationStudents(schoolId!, borrowerSearch, 100),
    enabled: Boolean(schoolId && tab === "issue" && borrowerType === "student"),
  });
  const staffQuery = useQuery({
    queryKey: ["ops", "staff", schoolId, borrowerSearch],
    queryFn: () => searchOperationStaff(schoolId!, borrowerSearch, 100),
    enabled: Boolean(schoolId && tab === "issue" && borrowerType === "staff"),
  });
  const loansQuery = useQuery({
    queryKey: ["ops", "lib", "loans", schoolId, tab, loanFilter, loanSearch],
    queryFn: () =>
      listLibraryLoans(schoolId!, {
        status: tab === "history" ? "all" : "active",
        borrowerType: loanFilter === "student" || loanFilter === "staff" ? loanFilter : "",
        overdueOnly: tab === "overdue" || loanFilter === "overdue",
        dueTodayOnly: loanFilter === "due_today",
        q: loanSearch,
      }),
    enabled: Boolean(schoolId && (tab === "loans" || tab === "overdue" || tab === "history")),
  });
  const remindersQuery = useQuery({
    queryKey: ["ops", "lib", "reminders", schoolId],
    queryFn: () => listLibraryReminders(schoolId!),
    enabled: Boolean(schoolId && tab === "overdue"),
  });

  const refreshLib = () => {
    void qc.invalidateQueries({ queryKey: ["ops", "lib"] });
  };
  const ok = (msg: string) => {
    setError(null);
    setBanner(msg);
    refreshLib();
  };
  const fail = (err: unknown) => {
    setBanner(null);
    setError(err instanceof Error ? err.message : "Operation failed");
  };

  const titleMut = useMutation({
    mutationFn: () =>
      createLibraryTitle(schoolId!, {
        title: newTitle.trim(),
        author: newAuthor.trim(),
        isbn: newIsbn.trim() || null,
        category: newCategory,
        publisher: newPublisher.trim() || null,
        shelf_location: newShelf.trim() || null,
      }),
    onSuccess: (created: LibraryTitle) => {
      setNewTitle("");
      setNewAuthor("");
      setNewIsbn("");
      setCopyTitleId(created.id);
      ok(`Book "${created.title}" registered in catalogue.`);
    },
    onError: fail,
  });

  const archiveTitleMut = useMutation({
    mutationFn: (t: LibraryTitle) =>
      updateLibraryTitle(schoolId!, t.id, { status: t.status === "active" ? "archived" : "active" }),
    onSuccess: (t) => ok(`Book "${t.title}" is now ${t.status}.`),
    onError: fail,
  });

  const copyMut = useMutation({
    mutationFn: () =>
      createLibraryCopiesBulk(schoolId!, {
        title_id: copyTitleId,
        barcode: copyBarcode.trim() || null,
        quantity: Number(copyQty) || 1,
        room_id: copyRoomId || null,
        condition: copyCondition,
      }),
    onSuccess: (rows: LibraryCopy[]) => {
      setCopyBarcode("");
      setCopyQty("1");
      ok(`${rows.length} physical cop${rows.length === 1 ? "y" : "ies"} added (${rows.map((r) => r.barcode).join(", ")}).`);
    },
    onError: fail,
  });

  const recoverCopyMut = useMutation({
    mutationFn: (c: LibraryCopy) =>
      recoverLibraryCopy(schoolId!, c.id, {
        action: "restore_available",
        condition: "good",
        notes: "Restored to active circulation",
      }),
    onSuccess: (c) => ok(`Copy ${c.barcode} restored to available.`),
    onError: fail,
  });

  const issueMut = useMutation({
    mutationFn: () =>
      issueLibraryLoan(schoolId!, {
        copy_id: issueCopyId,
        borrower_type: borrowerType,
        borrower_id: borrowerId,
        issued_on: issuedOn || null,
        due_on: dueOn || null,
      }),
    onSuccess: (ln) => {
      setIssueCopyId("");
      setBorrowerId("");
      ok(`Issued "${ln.book_title}" (${ln.barcode}) to ${ln.borrower_name}. Due ${ln.due_on}.`);
    },
    onError: fail,
  });

  const returnMut = useMutation({
    mutationFn: () =>
      returnLibraryLoan(schoolId!, returnTarget!.id, {
        return_condition: returnCond,
        remarks: returnRemarks.trim() || null,
      }),
    onSuccess: (ln) => {
      setReturnTarget(null);
      setReturnRemarks("");
      ok(`Returned "${ln.book_title}" (${ln.barcode}) in ${returnCond} condition.`);
    },
    onError: fail,
  });

  const renewMut = useMutation({
    mutationFn: () =>
      renewLibraryLoan(schoolId!, renewTarget!.id, {
        new_due_on: renewDue || null,
        reason: renewReason.trim(),
      }),
    onSuccess: (ln) => {
      setRenewTarget(null);
      setRenewReason("");
      ok(`Renewed "${ln.book_title}" (${ln.barcode}) until ${ln.due_on}.`);
    },
    onError: fail,
  });

  const lostMut = useMutation({
    mutationFn: () =>
      markLibraryLoanLost(schoolId!, lostTarget!.id, {
        remarks: lostRemarks.trim(),
      }),
    onSuccess: (ln) => {
      setLostTarget(null);
      setLostRemarks("");
      ok(`Marked "${ln.book_title}" (${ln.barcode}) as lost.`);
    },
    onError: fail,
  });

  const remindMut = useMutation({
    mutationFn: (loanId: string) => sendLibraryOverdueReminder(schoolId!, loanId),
    onSuccess: (rem) => ok(`Overdue reminder recorded for ${rem.recipient_label}.`),
    onError: fail,
  });

  const saveSettingsMut = useMutation({
    mutationFn: () =>
      updateLibrarySettings(schoolId!, {
        default_loan_days: Number(defaultDays),
        max_active_student_loans: Number(maxStuLoans),
        max_active_staff_loans: Number(maxStfLoans),
        max_renewals: Number(maxRenewals),
        overdue_reminders_enabled: remindersEnabled,
        overdue_fines_enabled: finesEnabled,
      }),
    onSuccess: () => ok("Library settings updated."),
    onError: fail,
  });

  const dash = dashQuery.data;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className={`${OPS_CARD} flex flex-wrap items-center justify-between gap-3`}>
        <div>
          <h1 className="text-xl font-semibold text-ink">Library Management</h1>
          <p className="text-sm text-ink-secondary">
            Manage book titles, barcoded physical copies, loans, returns, renewals, and overdue reminders.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canIssue ? (
            <button type="button" onClick={() => setTab("issue")} className={OPS_BTN_PRIMARY}>
              Issue Book
            </button>
          ) : null}
          {canReturn ? (
            <button type="button" onClick={() => setTab("loans")} className={OPS_BTN_SECONDARY}>
              Active Loans & Returns
            </button>
          ) : null}
          {schoolId ? (
            <button
              type="button"
              onClick={() =>
                void downloadOpsCsv(
                  `/schools/${schoolId}/operations/library/reports/export.csv?report_type=catalogue`,
                  "library_catalogue.csv"
                ).catch(fail)
              }
              className={OPS_BTN_SECONDARY}
            >
              Export CSV
            </button>
          ) : null}
        </div>
      </header>

      <OpsBanner banner={banner} error={error} />

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Book Titles" value={dash?.total_titles ?? 0} />
        <StatCard label="Physical Copies" value={dash?.total_copies ?? 0} />
        <StatCard label="Available Copies" value={dash?.available_copies ?? 0} tone="success" />
        <StatCard label="Currently Issued" value={dash?.issued_copies ?? 0} tone="info" />
        <StatCard label="Overdue Loans" value={dash?.overdue_loans ?? 0} tone={(dash?.overdue_loans ?? 0) > 0 ? "error" : "neutral"} />
        <StatCard label="Lost Copies" value={dash?.lost_copies ?? 0} tone={(dash?.lost_copies ?? 0) > 0 ? "error" : "neutral"} />
        <StatCard label="Damaged Copies" value={dash?.damaged_copies ?? 0} tone={(dash?.damaged_copies ?? 0) > 0 ? "warning" : "neutral"} />
      </section>

      <nav className="flex flex-wrap gap-2">
        {(
          [
            ["catalogue", "Catalogue & Copies"],
            ...(canIssue ? [["issue", "Issue Book"]] : []),
            ["loans", "Active Loans"],
            ["overdue", "Overdue & Reminders"],
            ["history", "Borrowing History"],
            ...(canSettings ? [["settings", "Library Settings"]] : []),
          ] as [LibTab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-[var(--radius-button)] px-3.5 py-1.5 text-xs font-medium ${
              tab === key ? "bg-primary text-white" : "border border-edge bg-white text-ink-secondary"
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {tab === "catalogue" ? (
        <div className="space-y-6">
          {canManageCat ? (
            <div className="grid gap-6 lg:grid-cols-2">
              <section className={`${OPS_CARD} space-y-3`}>
                <h2 className="text-base font-semibold text-ink">Add Book to Catalogue</h2>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className={OPS_LABEL}>
                    Book title
                    <input value={newTitle} onChange={(e) => setNewTitle(e.target.value)} className={OPS_INPUT} placeholder="Mathematics Grade 7" />
                  </label>
                  <label className={OPS_LABEL}>
                    Author
                    <input value={newAuthor} onChange={(e) => setNewAuthor(e.target.value)} className={OPS_INPUT} placeholder="Author name" />
                  </label>
                  <label className={OPS_LABEL}>
                    ISBN (optional)
                    <input value={newIsbn} onChange={(e) => setNewIsbn(e.target.value)} className={OPS_INPUT} />
                  </label>
                  <label className={OPS_LABEL}>
                    Category
                    <input value={newCategory} onChange={(e) => setNewCategory(e.target.value)} className={OPS_INPUT} />
                  </label>
                  <label className={OPS_LABEL}>
                    Publisher (optional)
                    <input value={newPublisher} onChange={(e) => setNewPublisher(e.target.value)} className={OPS_INPUT} />
                  </label>
                  <label className={OPS_LABEL}>
                    Shelf / rack location
                    <input value={newShelf} onChange={(e) => setNewShelf(e.target.value)} className={OPS_INPUT} placeholder="Rack A-2" />
                  </label>
                </div>
                <button
                  type="button"
                  disabled={newTitle.trim().length < 2 || newAuthor.trim().length < 2 || titleMut.isPending}
                  onClick={() => titleMut.mutate()}
                  className={OPS_BTN_PRIMARY}
                >
                  {titleMut.isPending ? "Saving..." : "Add Book Title"}
                </button>
              </section>

              <section className={`${OPS_CARD} space-y-3`}>
                <h2 className="text-base font-semibold text-ink">Add Physical Copies</h2>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className={`${OPS_LABEL} sm:col-span-2`}>
                    Book title
                    <select value={copyTitleId} onChange={(e) => setCopyTitleId(e.target.value)} className={OPS_INPUT}>
                      <option value="">
                        {titlesQuery.isLoading ? "Loading books…" : titlesQuery.isError ? "Failed to load books" : "Select book…"}
                      </option>
                      {(titlesQuery.data ?? []).map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.title} — {t.author}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className={OPS_LABEL}>
                    Number of copies
                    <input type="number" min={1} max={50} value={copyQty} onChange={(e) => setCopyQty(e.target.value)} className={OPS_INPUT} />
                  </label>
                  <label className={OPS_LABEL}>
                    Barcode (blank = auto-generate)
                    <input
                      value={copyBarcode}
                      disabled={Number(copyQty) > 1}
                      onChange={(e) => setCopyBarcode(e.target.value)}
                      placeholder="Auto-generated if blank"
                      className={OPS_INPUT}
                    />
                  </label>
                  <label className={OPS_LABEL}>
                    Room (optional)
                    <select value={copyRoomId} onChange={(e) => setCopyRoomId(e.target.value)} className={OPS_INPUT}>
                      <option value="">
                        {roomsQuery.isLoading ? "Loading rooms…" : roomsQuery.isError ? "Failed to load rooms" : "No specific room"}
                      </option>
                      {(roomsQuery.data ?? []).map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name} {r.campus_name ? `(${r.campus_name})` : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className={OPS_LABEL}>
                    Condition
                    <select value={copyCondition} onChange={(e) => setCopyCondition(e.target.value as "good" | "fair" | "damaged")} className={OPS_INPUT}>
                      <option value="good">Good</option>
                      <option value="fair">Fair</option>
                      <option value="damaged">Damaged</option>
                    </select>
                  </label>
                </div>
                <button
                  type="button"
                  disabled={!copyTitleId || copyMut.isPending}
                  onClick={() => copyMut.mutate()}
                  className={OPS_BTN_PRIMARY}
                >
                  {copyMut.isPending ? "Adding..." : "Add Copies"}
                </button>
              </section>
            </div>
          ) : null}

          <section className={`${OPS_CARD} space-y-4`}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-ink">Book Catalogue</h2>
              <div className="flex flex-wrap gap-2">
                <input
                  value={catSearch}
                  onChange={(e) => setCatSearch(e.target.value)}
                  placeholder="Search title, author, ISBN, barcode..."
                  className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs text-ink"
                />
                <select
                  value={catStatus}
                  onChange={(e) => setCatStatus(e.target.value)}
                  className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="active">Active</option>
                  <option value="archived">Archived</option>
                  <option value="all">All</option>
                </select>
              </div>
            </div>

            <QueryStateNotice
              isLoading={titlesQuery.isLoading}
              isError={titlesQuery.isError}
              error={titlesQuery.error}
              empty={(titlesQuery.data ?? []).length === 0}
              emptyText="No books match your search. Register a book title above to get started."
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-edge text-ink-secondary">
                      <th className="py-2 pr-3">Title</th>
                      <th className="py-2 pr-3">Author</th>
                      <th className="py-2 pr-3">ISBN</th>
                      <th className="py-2 pr-3">Category</th>
                      <th className="py-2 pr-3">Total</th>
                      <th className="py-2 pr-3">Available</th>
                      <th className="py-2 pr-3">Issued</th>
                      <th className="py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-edge">
                    {(titlesQuery.data ?? []).map((t) => (
                      <tr key={t.id}>
                        <td className="py-2 pr-3 font-medium text-ink">{t.title}</td>
                        <td className="py-2 pr-3 text-ink-secondary">{t.author}</td>
                        <td className="py-2 pr-3 text-ink-secondary">{t.isbn || "—"}</td>
                        <td className="py-2 pr-3 text-ink-secondary">{t.category}</td>
                        <td className="py-2 pr-3">{t.total_copies}</td>
                        <td className="py-2 pr-3 font-medium text-status-success-text">{t.available_copies}</td>
                        <td className="py-2 pr-3">{t.issued_copies}</td>
                        <td className="flex flex-wrap gap-1.5 py-2">
                          <button
                            type="button"
                            onClick={() => setSelectedTitleId(selectedTitleId === t.id ? "" : t.id)}
                            className={OPS_BTN_SECONDARY}
                          >
                            {selectedTitleId === t.id ? "All Copies" : "View Copies"}
                          </button>
                          {canManageCat ? (
                            <button
                              type="button"
                              onClick={() => archiveTitleMut.mutate(t)}
                              className={OPS_BTN_SECONDARY}
                            >
                              {t.status === "active" ? "Archive" : "Restore"}
                            </button>
                          ) : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </QueryStateNotice>
          </section>

          <section className={`${OPS_CARD} space-y-3`}>
            <h2 className="text-base font-semibold text-ink">
              Physical Copies {selectedTitleId ? "(Filtered by Selected Title)" : ""}
            </h2>
            <QueryStateNotice
              isLoading={copiesQuery.isLoading}
              isError={copiesQuery.isError}
              error={copiesQuery.error}
              empty={(copiesQuery.data ?? []).length === 0}
              emptyText="No physical copies found."
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-edge text-ink-secondary">
                      <th className="py-2 pr-3">Barcode</th>
                      <th className="py-2 pr-3">Title</th>
                      <th className="py-2 pr-3">Room / Shelf</th>
                      <th className="py-2 pr-3">Condition</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-edge">
                    {(copiesQuery.data ?? []).map((c) => (
                      <tr key={c.id}>
                        <td className="py-2 pr-3 font-mono font-medium text-ink">{c.barcode}</td>
                        <td className="py-2 pr-3 text-ink">{c.title}</td>
                        <td className="py-2 pr-3 text-ink-secondary">
                          {[c.room_name, c.shelf_location].filter(Boolean).join(" • ") || "—"}
                        </td>
                        <td className="py-2 pr-3 text-ink-secondary">{c.condition}</td>
                        <td className="py-2 pr-3"><OpsStatusBadge status={c.status} /></td>
                        <td className="py-2">
                          {canLosses && (c.status === "damaged" || c.status === "lost") ? (
                            <button
                              type="button"
                              onClick={() => recoverCopyMut.mutate(c)}
                              className={OPS_BTN_SECONDARY}
                            >
                              Restore Available
                            </button>
                          ) : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </QueryStateNotice>
          </section>
        </div>
      ) : null}

      {tab === "issue" && canIssue ? (
        <section className={`${OPS_CARD} space-y-4`}>
          <h2 className="text-base font-semibold text-ink">Issue Library Book</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className={OPS_LABEL}>
              1. Search available copy by title or barcode
              <input
                value={copySearch}
                onChange={(e) => setCopySearch(e.target.value)}
                placeholder="Type title or barcode..."
                className={OPS_INPUT}
              />
            </label>
            <label className={OPS_LABEL}>
              Select available copy
              <select value={issueCopyId} onChange={(e) => setIssueCopyId(e.target.value)} className={OPS_INPUT}>
                <option value="">
                  {copiesQuery.isLoading
                    ? "Loading available copies…"
                    : copiesQuery.isError
                    ? "Failed to load copies"
                    : (copiesQuery.data ?? []).length === 0
                    ? "No available copies. Add a book copy first."
                    : "Select available copy…"}
                </option>
                {(copiesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.barcode} — {c.title} ({c.author})
                  </option>
                ))}
              </select>
            </label>

            <label className={OPS_LABEL}>
              2. Borrower type
              <select
                value={borrowerType}
                onChange={(e) => {
                  setBorrowerType(e.target.value as "student" | "staff");
                  setBorrowerId("");
                }}
                className={OPS_INPUT}
              >
                <option value="student">Student</option>
                <option value="staff">Staff</option>
              </select>
            </label>
            <label className={OPS_LABEL}>
              3. Search {borrowerType}
              <input
                value={borrowerSearch}
                onChange={(e) => setBorrowerSearch(e.target.value)}
                placeholder={borrowerType === "student" ? "Search student name or admission no..." : "Search staff name or code..."}
                className={OPS_INPUT}
              />
            </label>

            <label className={`${OPS_LABEL} sm:col-span-2`}>
              Select {borrowerType}
              <select value={borrowerId} onChange={(e) => setBorrowerId(e.target.value)} className={OPS_INPUT}>
                <option value="">
                  {borrowerType === "student"
                    ? studentsQuery.isLoading
                      ? "Loading students…"
                      : studentsQuery.isError
                      ? "Failed to load students"
                      : "Select student…"
                    : staffQuery.isLoading
                    ? "Loading staff…"
                    : staffQuery.isError
                    ? "Failed to load staff"
                    : "Select staff member…"}
                </option>
                {borrowerType === "student"
                  ? (studentsQuery.data ?? []).map((st) => (
                      <option key={st.id} value={st.id}>
                        {st.full_name} ({st.admission_no}) {st.class_name ? `— ${st.class_name} ${st.section_name}` : ""}
                      </option>
                    ))
                  : (staffQuery.data ?? []).map((sf) => (
                      <option key={sf.id} value={sf.id}>
                        {sf.full_name} ({sf.employee_code || "Staff"}) — {sf.designation}
                      </option>
                    ))}
              </select>
            </label>

            <label className={OPS_LABEL}>
              4. Issue date
              <input type="date" value={issuedOn} onChange={(e) => setIssuedOn(e.target.value)} className={OPS_INPUT} />
            </label>
            <label className={OPS_LABEL}>
              Due date
              <input type="date" value={dueOn} onChange={(e) => setDueOn(e.target.value)} className={OPS_INPUT} />
            </label>
          </div>

          <button
            type="button"
            disabled={!issueCopyId || !borrowerId || issueMut.isPending}
            onClick={() => issueMut.mutate()}
            className={OPS_BTN_PRIMARY}
          >
            {issueMut.isPending ? "Issuing..." : "Confirm Issuance"}
          </button>
        </section>
      ) : null}

      {(tab === "loans" || tab === "overdue" || tab === "history") ? (
        <section className={`${OPS_CARD} space-y-4`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-semibold text-ink">
              {tab === "overdue" ? "Overdue Books & Reminders" : tab === "history" ? "Borrowing History" : "Active Loans"}
            </h2>
            <div className="flex flex-wrap gap-2">
              <input
                value={loanSearch}
                onChange={(e) => setLoanSearch(e.target.value)}
                placeholder="Search book, barcode, borrower..."
                className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs text-ink"
              />
              {tab === "loans" ? (
                <select
                  value={loanFilter}
                  onChange={(e) => setLoanFilter(e.target.value as typeof loanFilter)}
                  className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="all">All active</option>
                  <option value="due_today">Due today</option>
                  <option value="overdue">Overdue</option>
                  <option value="student">Students</option>
                  <option value="staff">Staff</option>
                </select>
              ) : null}
            </div>
          </div>

          <QueryStateNotice
            isLoading={loansQuery.isLoading}
            isError={loansQuery.isError}
            error={loansQuery.error}
            empty={(loansQuery.data ?? []).length === 0}
            emptyText="No matching library loans found."
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-edge text-ink-secondary">
                    <th className="py-2 pr-3">Book & Barcode</th>
                    <th className="py-2 pr-3">Borrower</th>
                    <th className="py-2 pr-3">Issued</th>
                    <th className="py-2 pr-3">Due</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge">
                  {(loansQuery.data ?? []).map((ln) => (
                    <tr key={ln.id}>
                      <td className="py-2 pr-3">
                        <div className="font-medium text-ink">{ln.book_title}</div>
                        <div className="font-mono text-[11px] text-ink-secondary">{ln.barcode}</div>
                      </td>
                      <td className="py-2 pr-3">
                        <div className="text-ink">{ln.borrower_name} ({ln.borrower_type})</div>
                        <div className="text-[11px] text-ink-secondary">
                          {[ln.borrower_identifier, ln.class_name, ln.section_name].filter(Boolean).join(" • ")}
                        </div>
                      </td>
                      <td className="py-2 pr-3 text-ink-secondary">{ln.issued_on}</td>
                      <td className="py-2 pr-3 text-ink-secondary">
                        {ln.due_on}
                        {ln.days_overdue > 0 ? (
                          <span className="ml-1 font-medium text-status-error-text">
                            ({ln.days_overdue}d overdue)
                          </span>
                        ) : null}
                      </td>
                      <td className="py-2 pr-3"><OpsStatusBadge status={ln.status} /></td>
                      <td className="flex flex-wrap gap-1.5 py-2">
                        {ln.status === "active" && canReturn ? (
                          <button
                            type="button"
                            onClick={() => {
                              setReturnTarget(ln);
                              setReturnCond("good");
                              setReturnRemarks("");
                            }}
                            className={OPS_BTN_PRIMARY}
                          >
                            Return
                          </button>
                        ) : null}
                        {ln.status === "active" && canRenew ? (
                          <button
                            type="button"
                            onClick={() => {
                              setRenewTarget(ln);
                              setRenewReason("");
                              setRenewDue("");
                            }}
                            className={OPS_BTN_SECONDARY}
                          >
                            Renew ({ln.renewal_count})
                          </button>
                        ) : null}
                        {ln.status === "active" && canLosses ? (
                          <button
                            type="button"
                            onClick={() => {
                              setLostTarget(ln);
                              setLostRemarks("");
                            }}
                            className={OPS_BTN_SECONDARY}
                          >
                            Mark Lost
                          </button>
                        ) : null}
                        {ln.status === "active" && ln.days_overdue > 0 && canRemind ? (
                          <button
                            type="button"
                            disabled={remindMut.isPending}
                            onClick={() => remindMut.mutate(ln.id)}
                            className={OPS_BTN_SECONDARY}
                          >
                            Send Reminder
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </QueryStateNotice>

          {returnTarget ? (
            <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4">
              <div className="text-sm font-semibold text-ink">
                Confirm Return: {returnTarget.book_title} ({returnTarget.barcode})
              </div>
              <div className="text-xs text-ink-secondary">
                Borrower: {returnTarget.borrower_name} • Issued: {returnTarget.issued_on} • Due: {returnTarget.due_on}
                {returnTarget.days_overdue > 0 ? ` • Overdue: ${returnTarget.days_overdue} day(s)` : ""}
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className={OPS_LABEL}>
                  Return condition
                  <select value={returnCond} onChange={(e) => setReturnCond(e.target.value as "good" | "damaged")} className={OPS_INPUT}>
                    <option value="good">Good</option>
                    <option value="damaged">Damaged</option>
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Remarks
                  <input value={returnRemarks} onChange={(e) => setReturnRemarks(e.target.value)} className={OPS_INPUT} placeholder="Optional condition notes" />
                </label>
              </div>
              <div className="flex gap-2">
                <button type="button" disabled={returnMut.isPending} onClick={() => returnMut.mutate()} className={OPS_BTN_PRIMARY}>
                  Confirm Return
                </button>
                <button type="button" onClick={() => setReturnTarget(null)} className={OPS_BTN_SECONDARY}>
                  Cancel
                </button>
              </div>
            </div>
          ) : null}

          {renewTarget ? (
            <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4">
              <div className="text-sm font-semibold text-ink">
                Renew Loan: {renewTarget.book_title} ({renewTarget.barcode})
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className={OPS_LABEL}>
                  New due date (blank = extend by default days)
                  <input type="date" value={renewDue} onChange={(e) => setRenewDue(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Reason (required)
                  <input value={renewReason} onChange={(e) => setRenewReason(e.target.value)} className={OPS_INPUT} placeholder="Student requested extension" />
                </label>
              </div>
              <div className="flex gap-2">
                <button type="button" disabled={renewReason.trim().length < 3 || renewMut.isPending} onClick={() => renewMut.mutate()} className={OPS_BTN_PRIMARY}>
                  Confirm Renewal
                </button>
                <button type="button" onClick={() => setRenewTarget(null)} className={OPS_BTN_SECONDARY}>
                  Cancel
                </button>
              </div>
            </div>
          ) : null}

          {lostTarget ? (
            <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4">
              <div className="text-sm font-semibold text-ink">
                Mark Lost: {lostTarget.book_title} ({lostTarget.barcode})
              </div>
              <label className={OPS_LABEL}>
                Loss details / remarks (required)
                <input value={lostRemarks} onChange={(e) => setLostRemarks(e.target.value)} className={OPS_INPUT} placeholder="Reported lost by borrower" />
              </label>
              <div className="flex gap-2">
                <button type="button" disabled={lostRemarks.trim().length < 3 || lostMut.isPending} onClick={() => lostMut.mutate()} className={OPS_BTN_PRIMARY}>
                  Confirm Lost
                </button>
                <button type="button" onClick={() => setLostTarget(null)} className={OPS_BTN_SECONDARY}>
                  Cancel
                </button>
              </div>
            </div>
          ) : null}

          {tab === "overdue" ? (
            <div className="space-y-2 border-t border-edge pt-4">
              <h3 className="text-sm font-semibold text-ink">Reminder History</h3>
              {(remindersQuery.data ?? []).length === 0 ? (
                <p className="text-xs text-ink-secondary">No overdue reminders sent yet.</p>
              ) : (
                <ul className="space-y-1 text-xs text-ink-secondary">
                  {(remindersQuery.data ?? []).map((r) => (
                    <li key={r.id}>
                      {r.sent_at.slice(0, 10)} • <strong>{r.recipient_label}</strong> ({r.recipient_type}): {r.message_preview}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : null}
        </section>
      ) : null}

      {tab === "settings" && canSettings ? (
        <section className={`${OPS_CARD} space-y-4`}>
          <h2 className="text-base font-semibold text-ink">Library Settings</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className={OPS_LABEL}>
              Default loan duration (days)
              <input type="number" min={1} max={90} value={defaultDays} onChange={(e) => setDefaultDays(e.target.value)} className={OPS_INPUT} />
            </label>
            <label className={OPS_LABEL}>
              Max active student loans
              <input type="number" min={1} max={20} value={maxStuLoans} onChange={(e) => setMaxStuLoans(e.target.value)} className={OPS_INPUT} />
            </label>
            <label className={OPS_LABEL}>
              Max active staff loans
              <input type="number" min={1} max={30} value={maxStfLoans} onChange={(e) => setMaxStfLoans(e.target.value)} className={OPS_INPUT} />
            </label>
            <label className={OPS_LABEL}>
              Max renewals per loan
              <input type="number" min={0} max={10} value={maxRenewals} onChange={(e) => setMaxRenewals(e.target.value)} className={OPS_INPUT} />
            </label>
          </div>
          <div className="flex flex-wrap gap-6 text-xs text-ink">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={remindersEnabled} onChange={(e) => setRemindersEnabled(e.target.checked)} />
              Enable overdue reminders
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={finesEnabled} onChange={(e) => setFinesEnabled(e.target.checked)} />
              Enable overdue/lost book fines
            </label>
          </div>
          <button type="button" disabled={saveSettingsMut.isPending} onClick={() => saveSettingsMut.mutate()} className={OPS_BTN_PRIMARY}>
            {saveSettingsMut.isPending ? "Saving..." : "Save Library Settings"}
          </button>
        </section>
      ) : null}
    </main>
  );
}
