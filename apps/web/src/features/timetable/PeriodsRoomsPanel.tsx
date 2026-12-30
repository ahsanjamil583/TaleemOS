import { useState, type FormEvent } from "react";
import { fetchSchoolCampuses } from "../auth/api";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Button, Card, Input } from "../../shared/ui";
import {
  createPeriod,
  createRoom,
  deletePeriod,
  deleteRoom,
  updatePeriod,
  type PeriodCreate,
  type PeriodOut,
  type RoomOut,
} from "./api";
import { formatTime, toMinutes } from "./WeekGrid";

const MAX_PERIODS = 14;

const toTime = (minutes: number) =>
  `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;

/** The section's own classroom. Not just the section's name, which reads as a repeat. */
export const roomNameFor = (sectionLabel: string) => `${sectionLabel} room`.slice(-80);

/** Builds a whole day of equal periods with one break. */
export function buildPeriods(o: {
  start: string;
  length: number;
  count: number;
  breakAfter: number;
  breakLength: number;
}): PeriodCreate[] {
  let at = toMinutes(o.start);
  return Array.from({ length: Math.min(o.count, MAX_PERIODS) }, (_, i) => {
    const period = {
      code: `P${i + 1}`,
      label: `Period ${i + 1}`,
      starts_at: toTime(at),
      ends_at: toTime(at + o.length),
    };
    at += o.length + (i + 1 === o.breakAfter ? o.breakLength : 0);
    return period;
  });
}

function PeriodRow({
  period,
  busy,
  onSave,
  onDelete,
}: {
  period: PeriodOut;
  busy: boolean;
  onSave: (body: PeriodCreate) => void;
  onDelete: () => void;
}) {
  const [label, setLabel] = useState(period.label);
  const [start, setStart] = useState(period.starts_at.slice(0, 5));
  const [end, setEnd] = useState(period.ends_at.slice(0, 5));
  const changed =
    label !== period.label || start !== period.starts_at.slice(0, 5) || end !== period.ends_at.slice(0, 5);
  return (
    <li className="grid grid-cols-2 items-end gap-2 sm:grid-cols-[1fr_auto_auto_auto_auto]">
      <Input label="Name" value={label} onChange={(e) => setLabel(e.target.value)} />
      <Input label="Starts" type="time" value={start} onChange={(e) => setStart(e.target.value)} />
      <Input label="Ends" type="time" value={end} onChange={(e) => setEnd(e.target.value)} />
      <Button
        variant="outline"
        disabled={!changed || !label.trim() || !start || !end || busy}
        onClick={() => onSave({ code: period.code, label: label.trim(), starts_at: start, ends_at: end })}
      >
        Save
      </Button>
      <Button variant="ghost" disabled={busy} aria-label={`Delete ${period.label}`} onClick={onDelete}>
        Delete
      </Button>
    </li>
  );
}

export function PeriodsRoomsPanel({
  schoolId,
  periods,
  rooms,
  sectionLabels,
  onChanged,
}: {
  schoolId: string;
  periods: PeriodOut[];
  rooms: RoomOut[];
  sectionLabels: string[];
  onChanged: () => Promise<unknown>;
}) {
  const [plan, setPlan] = useState({
    start: "08:00",
    length: "40",
    count: "8",
    breakAfter: "4",
    breakLength: "30",
  });
  const [extra, setExtra] = useState({ label: "", start: "", end: "" });
  const [campusId, setCampusId] = useState("");
  const campuses = useQuery({ queryKey: ["campuses", schoolId], queryFn: () => fetchSchoolCampuses(schoolId) });
  const [roomName, setRoomName] = useState("");

  // One mutation for both cards, so their controls lock together.
  const run = useMutation({
    mutationFn: async (work: { card: "periods" | "rooms"; steps: (() => Promise<unknown>)[] }) => {
      for (const step of work.steps) await step();
    },
    // Also after a failure: earlier steps may have been saved.
    onSettled: onChanged,
  });
  const errorFor = (card: "periods" | "rooms") =>
    run.error && run.variables.card === card ? (
      <p role="alert" className="text-sm text-status-error-text">
        {run.error.message}
      </p>
    ) : null;

  const preview = buildPeriods({
    start: plan.start || "08:00",
    length: Number(plan.length),
    count: Number(plan.count),
    breakAfter: Number(plan.breakAfter),
    breakLength: Number(plan.breakLength),
  });
  const last = preview.at(-1);
  const pastMidnight = Boolean(last && toMinutes(last.ends_at) >= 24 * 60);
  const missingRooms = sectionLabels.map(roomNameFor).filter((n) => !rooms.some((r) => r.name === n));

  function handlePlan(e: FormEvent) {
    e.preventDefault();
    run.mutate({ card: "periods", steps: preview.map((p) => () => createPeriod(schoolId, p)) });
  }

  function handleExtra(e: FormEvent) {
    e.preventDefault();
    let n = periods.length + 1;
    while (periods.some((p) => p.code === `P${n}`)) n += 1;
    run.mutate(
      {
        card: "periods",
        steps: [
          () =>
            createPeriod(schoolId, {
              code: `P${n}`,
              label: extra.label.trim(),
              starts_at: extra.start,
              ends_at: extra.end,
            }),
        ],
      },
      { onSuccess: () => setExtra({ label: "", start: "", end: "" }) }
    );
  }

  function handleRoom(e: FormEvent) {
    e.preventDefault();
    run.mutate(
      { card: "rooms", steps: [() => createRoom(schoolId, roomName.trim(), campusId)] },
      { onSuccess: () => setRoomName("") }
    );
  }

  const number = (key: "length" | "count" | "breakAfter" | "breakLength", label: string, min: number, max: number) => (
    <Input
      label={label}
      type="number"
      required
      min={min}
      max={max}
      value={plan[key]}
      onChange={(e) => setPlan({ ...plan, [key]: e.target.value })}
    />
  );

  return (
    <div className="grid gap-5 lg:grid-cols-[3fr_2fr]">
      <Card className="space-y-4">
        <div>
          <h2 className="t-card-heading">Periods</h2>
          <p className="mt-1 text-sm text-ink-secondary">
            The lesson times for the whole school. A gap between two periods is shown as a break.
          </p>
        </div>
        {periods.length === 0 ? (
          <form onSubmit={handlePlan} className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <Input
                label="First period starts"
                type="time"
                required
                value={plan.start}
                onChange={(e) => setPlan({ ...plan, start: e.target.value })}
              />
              {number("length", "Minutes per period", 10, 180)}
              {number("count", "Periods per day", 1, MAX_PERIODS)}
              {number("breakAfter", "Break after period", 0, MAX_PERIODS)}
              {number("breakLength", "Break minutes", 0, 120)}
            </div>
            <Button type="submit" loading={run.isPending} disabled={pastMidnight}>
              Create periods
            </Button>
            {pastMidnight ? (
              <p className="text-sm text-status-error-text">These periods run past midnight.</p>
            ) : last ? (
              <p className="text-xs text-ink-muted">The school day would end at {formatTime(last.ends_at)}.</p>
            ) : null}
          </form>
        ) : (
          <>
            <ul className="space-y-3">
              {periods.map((p) => (
                <PeriodRow
                  key={`${p.id}-${p.label}-${p.starts_at}-${p.ends_at}`}
                  period={p}
                  busy={run.isPending}
                  onSave={(body) =>
                    run.mutate({ card: "periods", steps: [() => updatePeriod(schoolId, p.id, body)] })
                  }
                  onDelete={() =>
                    run.mutate({ card: "periods", steps: [() => deletePeriod(schoolId, p.id)] })
                  }
                />
              ))}
            </ul>
            <form
              onSubmit={handleExtra}
              className="grid grid-cols-2 items-end gap-2 border-t border-edge pt-4 sm:grid-cols-[1fr_auto_auto_auto]"
            >
              <Input
                label="New period name"
                required
                maxLength={80}
                value={extra.label}
                onChange={(e) => setExtra({ ...extra, label: e.target.value })}
              />
              <Input
                label="New period starts"
                type="time"
                required
                value={extra.start}
                onChange={(e) => setExtra({ ...extra, start: e.target.value })}
              />
              <Input
                label="New period ends"
                type="time"
                required
                value={extra.end}
                onChange={(e) => setExtra({ ...extra, end: e.target.value })}
              />
              <Button type="submit" variant="outline" disabled={run.isPending}>
                Add period
              </Button>
            </form>
          </>
        )}
        {errorFor("periods")}
      </Card>

      <Card className="space-y-4">
        <div>
          <h2 className="t-card-heading">Rooms</h2>
          <p className="mt-1 text-sm text-ink-secondary">Used to stop two classes being put in one room.</p>
        </div>
        {missingRooms.length > 0 ? (
          <Button
            variant={rooms.length === 0 ? "primary" : "outline"}
            disabled={run.isPending}
            onClick={() =>
              run.mutate({ card: "rooms", steps: missingRooms.map((n) => () => createRoom(schoolId, n, campusId)) })
            }
          >
            Create a room for each section
          </Button>
        ) : null}
        <form onSubmit={handleRoom} className="space-y-3">
          <Input
            label="Room name"
            required
            maxLength={80}
            value={roomName}
            onChange={(e) => setRoomName(e.target.value)}
            placeholder="Science Lab"
          />
          {campuses.data?.length ? (
            <label className="block text-sm font-medium text-ink">
              Campus
              <select
                className="mt-1 block w-full rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-sm text-ink"
                value={campusId}
                onChange={(e) => setCampusId(e.target.value)}
              >
                <option value="">Shared or default campus</option>
                {campuses.data.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <Button type="submit" variant="outline" disabled={run.isPending || !roomName.trim()}>
            Add room
          </Button>
        </form>
        {errorFor("rooms")}
        <ul className="divide-y divide-edge">
          {rooms.map((r) => (
            <li key={r.id} className="flex items-center justify-between gap-2 py-1.5 text-sm text-ink">
              {r.name}
              <Button
                variant="ghost"
                size="sm"
                disabled={run.isPending}
                aria-label={`Delete ${r.name}`}
                onClick={() => run.mutate({ card: "rooms", steps: [() => deleteRoom(schoolId, r.id)] })}
              >
                Delete
              </Button>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
