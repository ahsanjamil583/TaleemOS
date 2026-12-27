import type { UseQueryResult } from "@tanstack/react-query";
import { downloadReportCardPdf, type ResultSnapshotSummary } from "../api";
import { Empty, Loaded, PercentBar, Section, SMALL_BUTTON, formatDay, type CardProps } from "./shared";

/** The newest version of each exam's report card; the API sends the newest first. */
export const currentReports = (all: ResultSnapshotSummary[] | undefined) =>
  (all ?? []).filter(
    (r) =>
      !all!.some(
        (o) => o.exam_session_id === r.exam_session_id && o.snapshot_version > r.snapshot_version
      )
  );

export function ResultsCard({
  query,
  schoolId,
  onError,
  t,
  locale,
}: CardProps & {
  query: UseQueryResult<ResultSnapshotSummary[]>;
  schoolId: string;
  onError: (err: unknown) => void;
}) {
  return (
    <Section id="family-results" icon="exams" title={t.results}>
      <Loaded query={query} t={t}>
        {(all) => {
          const reports = currentReports(all);
          if (reports.length === 0) return <Empty>{t.resultsEmpty}</Empty>;
          const [latest] = reports;
          return (
            <div className="space-y-6">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className="text-xs text-ink-secondary">{t.latestResult}</p>
                  <p className="text-4xl font-bold text-ink">{latest.percentage_text}%</p>
                </div>
                <p className="rounded-[var(--radius-button)] bg-status-success-bg px-4 py-2 text-sm font-semibold text-status-success-text">
                  {t.grade} {latest.grade_label}
                </p>
              </div>
              {latest.payload_json?.components?.length ? (
                <ul className="space-y-4">
                  {latest.payload_json.components.map((c) => {
                    const percent = (Number(c.obtained) / Number(c.max_marks)) * 100;
                    const marked = Number.isFinite(percent);
                    return (
                      <li key={c.assessment_id}>
                        <PercentBar
                          label={c.title}
                          percent={marked ? percent : 0}
                          value={marked ? `${Math.round(percent)}%` : c.status === "absent" ? t.A : t.notMarked}
                          note={marked ? t.marksOf(String(Number(c.obtained)), String(Number(c.max_marks))) : undefined}
                        />
                      </li>
                    );
                  })}
                </ul>
              ) : null}
              {latest.teacher_comment ? (
                <p className="rounded-[var(--radius-button)] bg-surface-secondary px-4 py-3 text-sm text-ink-secondary">
                  <strong className="text-ink">{t.teacherSays}:</strong> <bdi>{latest.teacher_comment}</bdi>
                </p>
              ) : null}
              <div>
                <h3 className="mb-2 text-sm font-semibold text-ink">{t.reportCards}</h3>
                <ul className="divide-y divide-edge">
                  {reports.map((r) => (
                    <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                      <span className="text-ink-secondary">
                        {t.reportCard}
                        {r.published_at ? `, ${formatDay(r.published_at, locale)}` : ""}:{" "}
                        <strong className="text-ink">{r.percentage_text}%</strong>
                      </span>
                      <button
                        type="button"
                        onClick={() => void downloadReportCardPdf(schoolId, r.id).catch(onError)}
                        className={SMALL_BUTTON}
                      >
                        {t.download}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          );
        }}
      </Loaded>
    </Section>
  );
}
