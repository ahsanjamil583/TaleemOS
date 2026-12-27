/** Made-up family data for tests. Dates are relative to today. */
const day = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return d.toLocaleDateString("en-CA");
};

const child = (id: string, name: string, more = {}) => ({
  link_id: `link-${id}`,
  school_id: "s1",
  school_name: "Light School",
  school_locale: "en",
  branding: { contact_phone: "051-1234567" },
  student_id: id,
  admission_no: `A00${id}`,
  full_name: name,
  relationship_type: "Father",
  can_view_attendance: true,
  can_view_academics: true,
  can_view_fees: true,
  can_receive_alerts: true,
  pickup_authorized: true,
  is_billing_contact: true,
  expires_at: null,
  ...more,
});

const homework = (id: string, title: string, start: string | null, due: string, status: string, more = {}) => ({
  homework_id: id,
  title,
  instructions: "Read chapter 3 and write the answers in your notebook.",
  starts_on: start,
  due_date: due,
  locale: "en",
  status: "published",
  version: 1,
  attachments: [],
  completion_status: status,
  marks_awarded: null,
  teacher_comment: null,
  ...more,
});

const statuses = ["P", "P", "P", "L", "P", "P", "A", "P", "P", "P", "LV", "P", "P", "H", "P", "P", "P", "P", "L", "P", "P", "P"];
const count = (code: string) => statuses.filter((s) => s === code).length;
const component = (id: string, title: string, obtained: string, max: string) => ({
  assessment_id: id,
  title,
  type: "exam",
  status: obtained === "ABSENT" ? "absent" : "scored",
  obtained,
  max_marks: max,
});
const invoice = (id: string, period: string, due: string, net: number, paid: number) => ({
  id,
  invoice_number: `INV-${id}`,
  period_key: period,
  due_date: due,
  net_amount_paisa: net,
  paid_paisa: paid,
  status: paid >= net ? "paid" : paid ? "partial" : "issued",
  lines: [],
});

export function familyFixture() {
  const first = child("1", "Sarim Khan");
  const second = child("2", "Hira Khan", { can_view_fees: false, can_view_attendance: false });
  const base = "/schools/s1/family/children/1";
  return {
    dates: { start: day(-1), end: day(4) },
    routes: {
      "/family/children": [first, second],
      [base]: { ...first, status: "active", current_section_name: "Grade 7 - Section A", current_roll_no: "12" },
      "/schools/s1/family/children/2": { ...second, status: "active", current_section_name: "Grade 4 - Section B", current_roll_no: "3" },
      [`${base}/attendance`]: {
        student_id: "1",
        total_sessions: statuses.length,
        counts: { P: count("P"), A: count("A"), L: count("L"), LV: count("LV"), H: count("H") },
        entries: statuses.map((status, i) => ({
          register_id: `r${i}`,
          date: day(-1 - i),
          slot: "daily",
          section_name: "Grade 7 - Section A",
          status,
          minutes_late: status === "L" ? 15 : null,
          reason: status === "LV" ? "Fever" : null,
        })),
      },
      [`${base}/homework`]: [
        homework("h1", "Science: the water cycle", day(-1), day(4), "unreviewed"),
        homework("h2", "Maths: fractions", day(-3), day(0), "unreviewed"),
        homework("h3", "Urdu essay", null, day(-4), "completed", { marks_awarded: 9, teacher_comment: "Very neat work." }),
        homework("h4", "English spellings", day(-12), day(-8), "late"),
        homework("h5", "Islamiat questions", day(-15), day(-11), "completed"),
        homework("h6", "Map of Pakistan", day(-20), day(-16), "incomplete"),
      ],
      "/schools/s1/family/children/2/homework": [],
      [`${base}/results`]: [
        {
          id: "res1",
          exam_session_id: "e1",
          student_id: "1",
          snapshot_version: 1,
          percentage_text: "82.5",
          grade_label: "A",
          teacher_comment: "Good progress. Please practise reading aloud.",
          published_at: `${day(-10)}T08:00:00Z`,
          payload_json: {
            components: [
              component("c1", "Mathematics", "44.00", "50.00"),
              component("c2", "English", "39.00", "50.00"),
              component("c3", "Science", "41.00", "50.00"),
              component("c4", "Computer", "ABSENT", "50.00"),
            ],
          },
        },
      ],
      "/schools/s1/family/children/2/results": [],
      "/schools/s1/finance/students/1/billing": {
        student_id: "1",
        total_billed_paisa: 1_500_000,
        total_paid_paisa: 900_000,
        balance_due_paisa: 600_000,
        invoices: [
          invoice("3", "2026-12", day(6), 500_000, 0),
          invoice("2", "2026-11", day(-20), 500_000, 400_000),
          invoice("1", "2026-10", day(-50), 500_000, 500_000),
        ],
        payments: [{ id: "p1", receipt_number: "R-1", amount_paisa: 900_000, payment_date: day(-18), status: "confirmed" }],
      },
      [`${base}/calendar`]: [
        { id: "old", title: "Last month's sports day", starts_on: day(-30), ends_on: day(-30) },
        { id: "h9", title: "Homework Due: Science: the water cycle", starts_on: day(4), ends_on: day(4), source: "homework" },
        { id: "ev", title: "Parent and teacher meeting", starts_on: day(9), ends_on: day(9) },
        { id: "ev2", title: "Winter holidays", starts_on: day(12), ends_on: day(20) },
      ],
      "/schools/s1/family/children/2/calendar": [],
      [`${base}/conduct`]: [
        { id: "b1", incident_date: day(-1), category: "behaviour", guardian_summary: "Please talk with Sarim about class rules." },
      ],
      "/schools/s1/family/children/2/conduct": [],
      "/schools/s1/family/messages?student_id=1": [
        { id: "m1", subject: "Science fair", body: "Sarim did very well today.", sent_at: `${day(0)}T07:00:00Z` },
      ],
      "/schools/s1/family/messages?student_id=2": [],
      "/schools/s1/circulars?student_id=2": [],
      "/schools/s1/circulars?student_id=1": [
        { id: "c1", title: "New winter timings", body: "School starts at 8:30 am from Monday.", priority: "urgent", attachments: [{ id: "f1", name: "timings.pdf", content_type: "application/pdf", size_bytes: 52_000 }], requires_acknowledgement: true, acknowledged_by_me: false },
        { id: "c2", title: "Uniform reminder", body: "Please send pupils in full winter uniform.", priority: "normal", attachments: [], requires_acknowledgement: false, acknowledged_by_me: false },
      ],
      "/schools/s1/trip-consent-forms?student_id=1": [
        { id: "t1", title: "Museum trip", details: "Bring lunch.", event_date: day(14), destination: "Lok Virsa Museum", fee_paisa: 50_000, version: 1, open: true, status: "active", my_decision: null },
        { id: "t2", title: "Closed trip", details: "Full.", event_date: day(14), open: false, status: "closed", my_decision: null },
        { id: "t3", title: "Past trip", details: "Done.", event_date: day(-3), open: false, status: "active", my_decision: null },
      ],
      "/schools/s1/trip-consent-forms?student_id=2": [],
      [`${base}/meetings`]: [
        {
          id: "pm1",
          title: "Winter meeting",
          meeting_date: day(9),
          location: "Main hall",
          notes: null,
          book_by: null,
          status: "scheduled",
          open: true,
          teachers: [
            {
              staff_id: "st1",
              full_name: "Ayesha Malik",
              subjects: ["Mathematics"],
              slots: [
                { id: "sl1", starts_at: "09:00:00", ends_at: "09:10:00", state: "taken" },
                { id: "sl2", starts_at: "09:10:00", ends_at: "09:20:00", state: "free" },
              ],
            },
            {
              staff_id: "st2",
              full_name: "Bilal Ahmed",
              subjects: ["English"],
              slots: [{ id: "sl3", starts_at: "13:00:00", ends_at: "13:10:00", state: "mine" }],
            },
          ],
        },
      ],
      "/schools/s1/family/children/2/meetings": [],
    } as Record<string, unknown>,
  };
}
