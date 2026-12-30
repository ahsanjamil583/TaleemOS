# TaleemOS: complete end-to-end testing guide

Written on 28 December 2026 from the project's code (commit 2226849). It covers every page, field, button and rule, with 767 numbered tests.

It was made by reading the code, not by running every test. If the screen and this guide disagree, that is a finding: write it down with its test ID.

---

# Part 0. Read this first

## 0.1 Instructions for GPT (or any assistant given this file)

You are helping the owner of TaleemOS test the system by hand in a browser. You cannot see the screen or the code. This document is your only source.

1. When the owner names a page or a test ID, give exact values for **every** field of that form, in the order of its table, using the labels exactly as written here.
2. Say which person must be signed in, and which address to open.
3. Use the sample data in 0.3. Keep names, codes and numbers the same through the whole test.
4. After the entries, say what must appear on that page **and** on the other pages (last column of the test, and section 0.5).
5. Check "What must exist first". If something is missing, send the owner to that step first.
6. Before calling something a new bug, look at the page's "Limits to know" and at section 0.6.
7. Never invent a field, button or page. If it is not in this document, say so.
8. Give one test or one small group at a time and wait for the result.
9. Never ask for passwords, codes, tokens or the `.env` file.
10. Dates are written for 28 December 2026. On a later day use the real "today", but stay inside the school year 2026-08-01 to 2027-06-30.

**How the owner reports a problem:**

| Item | Example |
|---|---|
| Test ID | FEE-05 |
| Signed in as | Owner |
| Page address | /office/finance |
| What I typed | Receipt number RCP-001, amount 2000 |
| What I expected | (from the guide) |
| What happened | The exact message, or "nothing happened" |
| Screenshot | Yes / no (hide codes and tokens) |

## 0.2 Start the system (PowerShell)

Window 1, database and backend:
```powershell
cd D:\TaleemOS
docker compose up -d postgres
cd D:\TaleemOS\apps\api
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Window 2, website:
```powershell
cd D:\TaleemOS\apps\web
npm run dev
```
Open `http://localhost:5173`.

- **Make a new school for testing (Green Valley School).** Do not test in a school that holds your real work: many records cannot be edited or deleted on screen.
- Use one normal and one private browser window when two people must be signed in together.
- After a role or permission change, the other person must refresh the page.

## 0.3 Sample data used everywhere

| Item | Value |
|---|---|
| School | Green Valley School, short name `green-valley` |
| Plan | Professional (Starter does not include the library module) |
| Campus | Main Campus, code MAIN |
| School year | 2026-27, from 2026-08-01 to 2027-06-30 |
| Classes | Grade 6 (G6), Grade 7 (G7) |
| Sections | Grade 7: A with code 7-A, B with code 7-B. Grade 6: A with code 6-A, B with code 6-B |
| Subjects | Mathematics (MATH), English (ENG), Science (SCI) |

| Person | Role | Staff code | Sign-in |
|---|---|---|---|
| Ayesha Khan | Owner | - | `<owner email>` |
| Kashif Ahmed | Principal | EMP-001 | `<principal email>` |
| Sana Tariq | Teacher, Grade 7 A, Mathematics | EMP-002 | `<teacher email>` |
| Bilal Hussain | Teacher, Grade 7 B, English | EMP-003 | `<second teacher email>` |
| Hina Raza | Receptionist | EMP-004 | `<receptionist email>` |
| Omar Farooq | Accountant | EMP-005 | `<accountant email>` |
| Imran Khan | Parent of Sarim, phone +923001234567 | - | `<parent email>` |

| Student | Admission no | Class | Roll | Used for |
|---|---|---|---|---|
| Sarim Khan | GV-001 | Grade 7 A | 1 | Everything. Never withdraw |
| Zara Ali | GV-002 | Grade 7 A | 2 | Absences, comparisons |
| Hamza Iqbal | GV-003 | Grade 7 B | 1 | "Must not see this" checks |
| Test Mover | GV-090 | Grade 7 A | 90 | Transfer and withdrawal only. Create him **after** the fee and exam tests |

Use email addresses you control. With Gmail, `yourname+teacher@gmail.com` and `yourname+parent@gmail.com` are separate sign-ins that reach the same inbox.

## 0.4 The order to test in

Later steps need the records of earlier ones.

| Step | Who | Do | Tests |
|---|---|---|---|
| 1 | Nobody signed in | Landing page, register the school, track it | PUB, REG |
| 2 | Platform admin | Sign in at `/admin/login`, approve the school | ADM |
| 3 | Owner | Activate the account, sign in, choose the school | REG, LOG |
| 4 | Owner | Guided Setup: campus, year, terms, classes, sections, subjects, calendar, policy | SET |
| 5 | Owner | Roles & Access: invite five staff. Each accepts and signs in | ROL |
| 6 | Owner | Teaching Today: Create Staff Profile for each, then Assign Teacher to Section | ATT |
| 7 | Receptionist | Students: create and place Sarim, Zara and Hamza | STU |
| 8 | Receptionist, then the parent | Guardians: create Imran, link, verify, invite. The parent accepts | GUA, PAR |
| 9 | Owner | Timetable: periods, rooms, lessons. Teacher checks My Timetable | TIM, MYT |
| 10 | Owner | Repeat the tests that need **no** approval rule, then make the rules in Approvals | APV |
| 11 | Teacher | Attendance, corrections, homework | ATT, HOM |
| 12 | Teacher, then principal | My Leave, approval, staff attendance, substitutes | LEA, STA |
| 13 | Owner | Fees: follow the worked example **exactly in order**, then the other fee tests | FEE, DIS, CASH |
| 14 | Owner | Salaries and payslips | SAL, PAY-MY |
| 15 | Principal, then teacher | Exams, marks, submit, approve, publish | EXA, RES |
| 16 | Teacher, then principal | Lesson plans and syllabus | PLA |
| 17 | Principal | Messages, calendar, circulars, trips, PTM. Teacher and parent check them | NOT, MSG-MY, CAL, CIR, TRI, PTM |
| 18 | Principal | Conduct, documents and cards, library and stock | CON, DOC, LIB, STO |
| 19 | Parent | Check every card of the Family Portal | FAM |
| 20 | Receptionist, and a visitor | Public website, applications, admission | APP, WEB |
| 21 | Owner | Roster Import, scanned register (made-up names only) | IMP, OCR |
| 22 | Principal | Overview, Dashboards: compare the numbers with what you entered | PRI, DAS |
| 23 | Owner | Files, forms and reports, audit history, pilot | FIL, FOR, AUD, PIL |
| 24 | Receptionist | Transfer and withdraw Test Mover | STU-12 to STU-20 |
| 25 | Owner | Year-End Rollover. At present it cannot be used (see 0.6) | ROLL |

## 0.5 Where every action must appear

Start here to check that the parts of the system are connected.

### Setup, people and access

| Action | Done on | Must appear on | Must NOT appear on |
|---|---|---|---|
| School application sent | `/register-school` | Platform: School Registration Requests. Applicant: Track your application | Any school page |
| School approved | `/platform` | Owner's inbox (activation link). Platform: School Subscriptions | - |
| Class, section, subject created | Guided Setup | Choosers on Students, Teaching Today, Timetable, Exams, Planning, Admissions, Calendar, Notifications | Another school |
| Holiday saved | Guided Setup | Calendar & Circulars, the parent's School calendar, expected school days | - |
| Staff member joins | The link in the invitation email (`/staff-invite`) | Roles & Access (REDEEMED), "Staff membership..." list on Teaching Today | Staff lists, until the staff profile is made |
| Staff profile created | Teaching Today | Timetable teachers, Staff Attendance & Leave, Payroll staff, PTM teachers. The person's own menu gets My Leave and My Payslips | - |
| Teacher assigned to a section | Teaching Today | The teacher's class cards, register, homework, marks for that class | Other teachers' class cards |
| Permission changed | Roles & Access | That role's menu after refresh, Audit History | - |
| Student created | Students | Student choosers on Guardians, Finance, Conduct, Documents, Library | Registers and fees, until placed in a section |
| Student placed in a section | Students | Register, mark sheets, billing, ID cards, Dashboards "Active Enrolments", parent portal | Another section |
| Guardian link verified and invitation accepted | Guardians, `/parent-invite` | Family Portal of that parent shows that child | Other children |
| Application sent | Public website | Admissions, Application review | Students, until "Admit and enrol" |
| Applicant admitted | Admissions | Students, the class register, the admission fee challan if such a fee exists | - |

### Daily work

| Action | Done on | Must appear on | Must NOT appear on |
|---|---|---|---|
| Attendance submitted (CONFIRMED) | Teaching Today | Principal Overview, monthly register, Dashboards, Family Portal: Attendance | - |
| Attendance corrected, no approval rule | Teaching Today | The same places at once, and Revision History | - |
| Attendance corrected, with a rule | Teaching Today | Approvals (waiting). The change shows only after approval | Parent portal before approval |
| Homework published | Teaching Today | Family Portal: Homework | Parents of other sections; the school calendar |
| Homework checked | Teaching Today | Family Portal: status, marks and comment of that homework | - |
| Lesson saved | Timetable | The teacher's My Timetable; Substitutes tab when the teacher is away | Other teachers' My Timetable |
| Staff leave requested | My Leave, or "Request Leave on Behalf of Staff" | Approvals; Staff Attendance & Leave: Waiting for approval; that person's My Leave | Attendance |
| Staff leave approved | Approvals | My Leave: Approved; Leave Balances go down; Upcoming approved leave; Substitutes list on those days; unpaid leave lowers the payslip | Attendance, until the day is marked |
| Staff attendance saved | Staff Attendance & Leave | Same tab for that date; an absent teacher's lessons in Substitutes | The staff member's own pages |
| Substitute assigned | Staff Attendance & Leave | Substitutes arranged from today | The substitute's My Timetable or messages: tell them yourself |
| Lesson plan sent for review | Planning & Support | Lesson plan review for the principal | Parents |

### Money

| Action | Done on | Must appear on |
|---|---|---|
| Fee rule saved | Fees & Finance | Next billing run for **every** active student |
| Discount given | Fees & Finance | Next challans of that student only (first in Approvals, if there is a rule) |
| Challans issued | Fees & Finance | Challan list and PDF; Dashboards: Outstanding Dues; Family Portal: Fees (if View Fees is on) |
| Payment recorded | Fees & Finance | Receipts; challan becomes partial or paid; Cashbook: Fees received; Dashboards; Family Portal: Fees and Receipts |
| Payment refunded | Fees & Finance | Receipt (reversed); challan is due again; Cashbook: Refunds |
| Expense up to PKR 5,000 | Fees & Finance, Cashbook | Balance falls at once |
| Expense above PKR 5,000 | Fees & Finance, Cashbook | "Waiting for approval"; Approvals if there is a rule; the balance falls only after approval |
| Payroll approved | Payroll | My Payslips appears. Each recorded payment creates a cashbook expense. |

### Academics and communication

| Action | Done on | Must appear on | Must NOT appear on |
|---|---|---|---|
| Marks saved | Exams & Results | Class results table | Family Portal |
| Result submitted | Exams & Results | Approvals, or the Approve button on Exams | Family Portal |
| Result approved | Approvals or Exams & Results | Exams: "Approved, not published" | Family Portal |
| Result **published** | Exams & Results | Family Portal: Results and report card PDF | Other parents |
| Conduct case saved | Conduct & Wellbeing | Restricted Cases, for those allowed | Family Portal, unless a part is shared with the guardian |
| Certificate or ID card issued | Templates & Cards | Issued Documents Archive | - |
| Message sent | Notifications | Sent messages; My Messages (staff); Messages from the school (parents) | People outside the chosen group |
| Event saved | Calendar & Circulars | Calendar for its audience; Family Portal calendar; a notice in the portal | Classes not chosen |
| Circular published | Calendar & Circulars | Staff list; Family Portal: "Needs your reply", or Notices | Anyone, while it is a draft, scheduled or waiting |
| Trip opened | Calendar & Circulars | Family Portal: "Needs your reply"; the teacher of that class | A challan: the trip fee is only shown |
| PTM day made | Calendar & Circulars | Family Portal: Parent-teacher meetings; the teacher's PTM tab | - |
| Parent books a time | Family Portal | The teacher's and principal's PTM tab | Free times of other parents |
| Parent answers a trip or confirms a circular | Family Portal | Counts and answers in Calendar & Circulars | - |
| Parent asks for the child's leave | Family Portal | Approvals; after approval the register shows "Approved leave" | The parent sees **no** decision (known problem) |

**Email and SMS:** almost everything appears only inside the system. Email is sent for the registration code, the activation link, application decisions, and a message with "Also send by email" ticked. Nothing is sent by SMS or WhatsApp.

## 0.6 Known problems found while writing this guide

Do not spend time on these as "new" bugs. Test around them, and confirm them if you like.

"Checked twice" means the code was read a second time. The others come from one careful reading and still need your test. File and line numbers are in `TESTING_KNOWN_ISSUES.md`.

### Most serious

| # | Problem | Page | Checked twice |
|---|---|---|---|
| 1 | A principal can invite someone as **Owner**, which gives that person fee and payroll rights | Roles & Access | Yes |
| 2 | Withdrawn students are still billed, and transferred students are billed twice. The same cause puts them in old mark sheets and ID cards | Students, Finance, Exams, Documents | Yes |
| 3 | A receipt number used before says "Payment recorded and allocated." but nothing is saved | Fees & Finance | Yes |
| 4 | Year-End Rollover cannot be used: the year lists stay empty | Year-End Rollover | Yes |
| 5 | Roster Import of a staff member with a new email fails | Roster Import | Yes |
| 6 | "Create Portability Export" always fails | Files & Exports | Yes |
| 7 | With "Notify guardians on register submission" off, registers are never counted and parents never see them. **Keep it on** | Guided Setup, Teaching Today | Yes |
| 8 | Student choosers show only the first 25 students | Guardians, Finance, Conduct, Documents, Library | Yes |
| 9 | Attendance saved offline may be lost when the tab is closed | Teaching Today | Partly |
| 10 | Section lists do not name the class, so Grade 6 A and Grade 7 A look the same. Go by the section code | Students, Admissions, Notifications | No |

### Others you will probably meet

| Page | Problem |
|---|---|
| Guided Setup | Saving the calendar replaces earlier holidays with the one in the form |
| Guided Setup | The attendance policy form does not show saved values |
| Menu | "School Context" is listed twice. Modules that are off stay in the menu |
| Platform | "Activate" makes a new invoice on every click |
| Roles & Access | No screen to see or remove a person's roles, or to deactivate staff |
| Students, Guardians | Nothing can be edited after saving. A revoked guardian link cannot be restored |
| Teaching Today | Teaching assignments are listed by a long ID. "Open My Messages" gives the principal Access Denied |
| Teaching Today | Any teacher can see and mark the homework of any class |
| Staff Attendance & Leave | Approved leave cannot be cancelled on screen |
| Fees & Finance | The standard Accountant cannot choose a student. Refused actions often show no message. Refund has no confirmation |
| Fees & Finance | Fee rules and discounts cannot be edited or stopped. Online payment cannot be set up |
| Payroll | The standard Accountant sees codes instead of names, and cannot configure salaries, approve or pay by default |
| Library & Stock | A loan or a pickup cannot be finished after the page is refreshed: keep the Loan ID |
| Exams & Results | Papers, exams and scales cannot be corrected or deleted |
| Planning & Support | Early Support flags never appear |
| Notifications | The Receptionist sees the page but cannot use it |
| Audit History | The filter does nothing |
| Forms & Reports | Answers cannot be read, and a report shows only a row count |
| Family Portal | The parent never sees the decision on a leave request |
| Several pages | Before 5:00 AM Pakistan time, some date boxes open on yesterday |

## 0.7 Contents

**Part 1. Access, registration, setup and roles**
- Before you start: codes, links and settings
- Landing page (`/`)
- Register your school (`/register-school`)
- Track your application (`/registration-status`)
- Activate your account (`/activate`)
- Platform Administration sign-in (`/admin/login`)
- Platform (`/platform`)
- Sign in (`/login`)
- School Context (`/choose-school`)
- Accept parent invite (`/parent-invite`)
- Guided Setup (`/setup`)
- Roles & Access (`/roles`)
- Menu and frame (all pages after sign-in)

**Part 2. Students, guardians, import and admissions**
- Students (`/office/students`)
- Guardians (`/office/guardians`)
- Roster Import (`/office/imports`)
- Admissions (`/office/admissions`)
- Public school website and application form (`/public/green-valley`)

**Part 3. Daily school work**
- Timetable (`/office/timetable`)
- My Timetable (`/my-timetable`)
- Teaching Today (`/teach`)
- My Leave (`/my-leave`)
- My Payslips (`/my-payslips`)
- My Messages (`/my-messages`)
- Staff Attendance & Leave (`/office/staff-ops`)
- Principal Overview (`/principal`)
- Dashboards (`/office/dashboards`)

**Part 4. Exams, documents, planning, conduct, rollover**
- Exams & Results (`/office/exams`)
- Templates & Cards (`/office/documents`)
- Planning & Support (`/office/planning`)
- Conduct & Wellbeing (`/office/conduct`)
- Year-End Rollover (`/office/rollover`)

**Part 5. Finance, payroll, stock and approvals**
- Fees & Finance (`/office/finance`)
- Payroll (`/office/payroll`)
- Library & Stock (`/office/operations`)
- Approvals (`/approvals`)

**Part 6. Communication, parents and governance**
- Notifications (`/office/notifications`)
- Calendar & Circulars (`/office/communications`)
- Family Portal (`/family`)
- Files & Exports (`/office/files`)
- Forms & Reports (`/office/forms-reports`)
- Audit History (`/office/audit`)
- Pilot & Support (`/pilot`)


---

# Part 1. Access, registration, setup and roles

## Before you start: codes, links and settings

Everything below is for local testing at `http://localhost:5173`. The settings named here are in the `.env` file in the project root. After changing one, restart the backend. Never paste that file into a chat.

| What you wait for | Where you find it | Which setting decides |
|---|---|---|
| School registration code (email) | Only in the inbox of the owner's email. Subject "Your TaleemOS verification code". It is never shown on screen. | Needs `SMTP_USERNAME`, `SMTP_APP_PASSWORD`, `SMTP_FROM` and `OTP_HMAC_SECRET` |
| School registration code (phone) | On the registration screen, in a yellow "Development mode" box | Needs `ALLOW_DEV_VERIFICATION_CODES=true` and `OTP_HMAC_SECRET` (with no SMS service set) |
| Owner activation link | In the owner's inbox, subject "Activate your TaleemOS account". If Gmail is not set up and `ALLOW_DEV_VERIFICATION_CODES=true`, it is shown on the Platform page instead. | Gmail settings, or the development setting |
| Application decision (question, rejection) | In the owner's inbox, subject "Update on your TaleemOS application", and always on the Track your application page | Gmail settings (the page works without them) |
| Staff invitation link | In the invited person's inbox, subject "You are invited to join <school> on TaleemOS". If the email cannot be sent, the link is shown once on Roles & Access instead. | Needs `SMTP_USERNAME`, `SMTP_APP_PASSWORD`, `SMTP_FROM`; the link starts with `PUBLIC_APP_URL` |
| Parent invitation link | Only on the Guardians screen, once. No email or SMS is sent. | None |
| Password reset code | Only in the inbox of the account's email. Subject "Your TaleemOS password reset code". It is never shown on screen. | Needs `SMTP_USERNAME`, `SMTP_APP_PASSWORD`, `SMTP_FROM` and `OTP_HMAC_SECRET` |
| Email verification code (School Context page) | On that page, only when `ALLOW_DEV_VERIFICATION_CODES=true`. It is never emailed. | `ALLOW_DEV_VERIFICATION_CODES` |
| Two-step sign-in code | In the authenticator app on your phone | Asked only when `MFA_ENFORCED=true`. The owner has it off (`false`). |

These messages are sent directly. They do not need the background worker.

**Best settings for testing:** Gmail set up, `ALLOW_DEV_VERIFICATION_CODES=true`, `MFA_ENFORCED=false`.

**Order to follow:** 1. platform admin signs in. 2. Register Green Valley School and approve it. 3. Owner activates and signs in. 4. Guided Setup. 5. Roles & Access: invite the staff. 6. Staff accept and sign in. 7. Parents are invited later, after students and guardians exist.

**Use separate browser windows** (one normal, one private) when two people must be signed in at once. One browser holds one sign-in.

---

## Landing page (`/`)
**Who can open it:** anyone, signed in or not.
**What must exist first:** nothing.
**What is on the page:** top bar; opening section; number strip; "What you get" (Features); "Isolation" (Security); "Coverage" (Modules); Pricing; Questions (FAQ); "See it with your own school's data" (contact); footer.
There is no form on this page.

**Links and buttons**

| Where | Text | What it does |
|---|---|---|
| Top bar | TaleemOS logo | Jumps to the top |
| Top bar | Features, Security, Modules, Pricing, FAQ | Scroll to that section |
| Top bar | Sign In | Opens `/login` (on a phone it is inside the menu button) |
| Top bar | Register Your School | Opens `/register-school` |
| Top bar, phone only | Round menu button | Opens and closes the list of links |
| Opening section | Register Your School | Opens `/register-school` |
| Opening section | Book a demo | Scrolls to the contact section |
| Opening section | Sign in | Opens `/login` |
| Pricing (Starter, Growth, Institution) | Talk to us | Scrolls to the contact section |
| FAQ | Six questions | Open and close. The first is open at the start; only one is open at a time |
| Contact section | Book a demo | Opens your email program with a message to hello@taleemos.pk |
| Contact section | Sign in | Opens `/login` |
| Footer | Track a school application | Opens `/registration-status` |

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| PUB-01 | Open `/` | Page loads with no left menu and no sign-in | - |
| PUB-02 | Click each of the five top links | Page scrolls to the right section | - |
| PUB-03 | Click Register Your School (both places) | - | "Register your school" page opens |
| PUB-04 | Click Sign In | - | Sign in page opens |
| PUB-05 | Click Talk to us, then Book a demo at the bottom | Scrolls down; then the email program opens (or the browser asks which one) | No record is saved in TaleemOS |
| PUB-06 | Open two FAQ questions one after the other | The first closes when the second opens | - |
| PUB-07 | Click Track a school application | - | "Track your application" page opens |
| PUB-08 | Make the window as narrow as a phone; open the menu button | Links and Sign In are listed; nothing runs off the side | - |
| PUB-09 | Open `/abc` (a wrong address) | "404 — Page Not Found" with button Return Home | Return Home opens `/`, or School Context when signed in |

### Limits to know
- The pricing names here (Starter, Growth, Institution) are advertising text. The real plans at registration come from the database and have other names and prices.
- "Book a demo" and "Talk to us" save nothing.
- If you are already signed in, this page still shows Sign In.

---

## Register your school (`/register-school`)
**Who can open it:** anyone.
**What must exist first:** at least one active plan in the database, and a way to send a code (see the first table).
**What is on the page:** a progress line with four steps: 1 Your school, 2 Choose a plan, 3 Verify contact, 4 Submitted. "Back to TaleemOS" returns to the landing page.

If no code can be sent at all, the page shows only "Online registration is closed right now".

### Step 1: School & owner details
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| School name | Text | Yes | 2 to 200 characters | Green Valley School |
| School address (optional — used in your TaleemOS web address) | Text | No | This is the short web name, not the street. Capitals become small letters, spaces and signs become "-". Empty: made from the school name. The result must have at least 2 characters | green-valley |
| City | Text | No | Up to 120 characters | Lahore |
| Approximate pupils | Number | No | 1 to 100,000 | 300 |
| Main language for parents | List | Yes | English (default), Urdu | English |
| Your full name | Text | Yes | 2 to 200 characters | Ayesha Khan |
| Your email | Email | Yes | A normal address with a dot in the domain. Saved in small letters | <owner email> |
| Your phone (optional) / Your phone | Phone | Only when Phone is chosen below | 7 to 15 digits, "+" allowed; spaces and dashes are removed | +923009876543 |
| How should we verify you? You will also sign in with this. | Two choices | - | Email, Phone. Shown only when both are possible. Default Email | Email |

**Buttons:** Continue (goes to step 2; nothing is saved yet).

### Step 2: Choose a plan
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (list of plans) | One choice | Yes | Each line shows name, code and monthly price. With the sample data: Starter PKR 1,999/mo, Professional PKR 4,999/mo, Premium PKR 9,999/mo. Nothing is chosen at the start | Professional (it includes the library module, which Library & Stock needs) |

**Buttons:** Back (step 1, your text is kept); Submit application (saves the application).

### Step 3: Verify your email (or: Verify your phone number)
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Verification code | 6 digits | Yes | Letters are ignored. Works 10 minutes, once. A new code cancels the old one | The code from the email |

**Buttons:** Send verification code (sends it; then becomes "Resend code in 30s", then "Resend code"); Verify email or Verify phone (active only with 6 digits).

A box "Keep this safe" shows **Reference** (like REG-1A2B3C4D) and **Token**. Copy both now. The token cannot be shown again.

### Step 4: Application submitted
Shows the same two values and the button Track my application.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| REG-01 | Press Continue with an empty School name | Browser asks you to fill the field | - |
| REG-02 | Fill step 1 with the sample data; Continue; press Submit application with no plan | "Select a plan to continue" | - |
| REG-03 | Choose Professional; Submit application | Step 3 opens with Reference and Token | Platform page: Show = "Not verified" lists the school |
| REG-04 | Press Send verification code | "Code sent to your email. It works for 10 minutes. Check your spam folder if you cannot see it." The button counts down from 30 | Email arrives in <owner email> |
| REG-05 | Type a wrong code, e.g. 000000; Verify email | "That code is incorrect. 4 attempts left." | - |
| REG-06 | Wrong code five times | "Too many incorrect attempts. Please request a new code." The old code is dead | - |
| REG-07 | Resend, then type the older code | It is refused as incorrect; only the newest works | - |
| REG-08 | Type the correct newest code | "Application submitted" with your email in bold | Platform page: Show = "Pending review" lists it with Verified "By email" |
| REG-09 | After approval, register again with address green-valley | "That school address is already taken" | - |
| REG-10 | While the first application is still under review, make a second one with the same email and enter its correct code | "You already have an application under review" | The second stays "Not verified" |
| REG-11 | Type phone "123" and submit | "Enter a valid phone number" | - |
| REG-12 | Type email "a@b" and submit | "Enter a valid email address" | - |
| REG-13 | With development codes on: choose Phone, submit, send code | "Development mode: no message was sent. Your code is ..." | The approved owner signs in with the phone, not the email |
| REG-14 | Submit six applications within 5 minutes | "Too many registration attempts from this network; try again later." | - |
| REG-15 | Refresh the browser in step 3 | The form starts again at step 1 | The saved application continues at `/registration-status` in the same tab |

### Limits to know
- Registering does not create a school. Only approval does.
- No password is asked here, on purpose. The owner sets it after approval.
- Errors about the details appear only after Submit application in step 2. Press Back to correct them.
- At most 6 codes an hour go to one address. After that: "Too many codes requested. Please try again in an hour."
- A school name with no English letters or digits (for example only Urdu) needs the School address filled in by hand.
- The email or phone that was not verified is not used for sign-in.

---

## Track your application (`/registration-status`)
**Who can open it:** anyone who has the Reference and Token.
**What must exist first:** a submitted application.
**What is on the page:** the search form; below it the status, the notes, and the action that fits the status.

### Form: search
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Reference | Text | Yes | Capitals or small letters both work. Filled in for you in the same browser tab | REG-... from your registration |
| Tracking token | Text | Yes | At least 20 characters. Filled in for you in the same tab | The token you copied |

**Buttons:** Check status.

### What each status shows
| Label on screen | Meaning | What you can do |
|---|---|---|
| Awaiting verification | Code not entered yet | The verification form from step 3 appears |
| Under review | Waiting for the platform admin | Nothing |
| More information needed | The admin asked a question ("Note from our team") | Reply form |
| Approved | The school exists | Before activation: text about the activation link. After: button "Sign in and set up your school" |
| Not approved | Rejected; reason under "Note from our team" | Nothing; make a new application |

Below the status: School, Web address, Plan (its code), Contact verified (Yes or No). Web address and Plan show what was **asked for**, even if the admin changed them on approval.

### Form: reply (only when "More information needed")
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Your reply | Long text | Yes | 2 to 2,000 characters | We have one campus and 300 pupils. |

**Buttons:** Send reply.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| REG-16 | Enter the right pair; Check status | The right label and school details | - |
| REG-17 | Change one letter of the token | "No registration found for that reference and token" | - |
| REG-18 | After the admin asks a question, check the status and send a reply | Status returns to "Under review"; "Your reply" shows the text | Platform page: back under "Pending review" with "Applicant replied: ..." |
| REG-19 | Check after approval, before activation | "Approved", and the text "Use your activation link to set a password..." | - |
| REG-20 | Check after activation | Button "Sign in and set up your school" | It opens sign in, then Guided Setup |
| REG-21 | Check after a rejection | "Not approved" with the reason | The same reason is in the email |

### Limits to know
- The page does not refresh by itself. Press Check status again.
- A lost token cannot be recovered. There is no screen for this.
- 20 wrong tries in 5 minutes give "Too many failed lookups. Try again later."

---

## Activate your account (`/activate`)
**Who can open it:** the new school owner, with the activation link. The link opens this page with the token already filled in.
**What must exist first:** an approved application, or a school made with Provision School.

### Form
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Activation token | Text | Yes | Filled in from the link. Works once, for 72 hours | Leave as filled |
| New password | Password | Yes | At least 8 characters | A password of your own |
| Confirm password | Password | Yes | Must be the same | The same password |

**Buttons:** Activate account; afterwards Go to sign in.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| REG-22 | Open the link; type two different passwords | "The two passwords do not match" | - |
| REG-23 | Type a 5-character password | The browser refuses and asks for at least 8 characters | - |
| REG-24 | Type the same good password twice | "Account ready" and "You can now sign in as <owner email>..." | Platform page: "Owner account activated"; the "New activation link" button is gone. School's Audit History: `school.owner_activated` |
| REG-25 | Open the same link again and try once more | "Activation link is invalid, already used, or expired" | - |
| REG-26 | Click Go to sign in and sign in | - | Guided Setup opens |
| REG-27 | Before activating, ask the admin for "New activation link", then use the **old** link | Refused as in REG-25; the new link works | - |

### Limits to know
- This page only sets the first password. It is not a password reset.
- An owner who already had a TaleemOS account gets no link. They sign in with the password they have.

---

## Platform Administration sign-in (`/admin/login`)
**Who can open it:** anyone can open the page; only the platform admin can sign in.
**What must exist first:** a platform admin account. There is no screen to create one. The sample data makes `platform.op@example.test`. To change the email or password, run `.\.venv\Scripts\python scripts\set_admin.py` in `D:\TaleemOS\apps\api` (this script asks for at least 12 characters).

### Form
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Operator email | Email | Yes | - | The platform admin's email |
| Password | Password | Yes | - | The platform admin's password |
| Authentication code | Text | Yes, if shown | Shown only when two-step sign-in is on and already set up. 6 digits, or a recovery code | Code from the app |

**Buttons:** Continue; Verify & continue and Use a different account (code step only); Back to TaleemOS. First-time two-step setup is described under Sign in.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| ADM-01 | Sign in with the right details | - | `/platform` opens; the menu shows Platform |
| ADM-02 | Wrong password | "Invalid credentials" | - |
| ADM-03 | Sign in here with the school owner's right details | "This sign-in page is for platform operators only" | - |
| ADM-04 | Open `/platform` while signed in as a school owner | "Platform operators only" with button Operator sign-in | - |
| ADM-05 | Sign in as the platform admin on the normal `/login` page, then open `/platform` | The same refusal. The Platform page needs the operator sign-in page | - |

### Limits to know
- Five wrong tries in 5 minutes for one email block it: "Too many failed attempts. Try again later." Wait 5 minutes.

---

## Platform (`/platform`)
**Who can open it:** the platform admin, signed in through `/admin/login`.
**What must exist first:** plans in the database. There is no screen to create or edit a plan.
**What is on the page:** heading "Schools, Plans & Usage"; School Registration Requests; Provision School; School Subscriptions; Platform Usage & SaaS Billing.

### Section: School Registration Requests
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Show | List | - | Pending review (default), Waiting for applicant, Approved, Rejected, Not verified, All | Pending review |

Each application shows Owner, Email, Phone, City, Pupils, Plan, Applied, Verified, and any "Note to applicant" and "Applicant replied".

**Buttons (only for Pending review and Waiting for applicant):** Approve, Request information, Reject. Each opens a window.

### Window: Approve application
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| School address | Text | Yes | What the applicant asked for. 2 to 100: small letters, digits and "-"; must not start with "-" | green-valley |
| Plan | List | Yes | Active plans with price; the applicant's choice is selected | Professional |
| Subscription | List | Yes | 14-day Trial (default), Active (Issue SaaS Invoice) | 14-day Trial |
| This contact already has a TaleemOS account. Make that account the owner. Its password does not change. | Tick box | Yes, when shown | Shown only when the verified email or phone already belongs to an account | Tick it if shown |
| Note to applicant (optional) | Long text | No | 2 to 2,000 characters | Welcome to TaleemOS. |

**Buttons:** Cancel; Approve and create school.

### Windows: Request more information, and Reject application
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Message to applicant | Long text | Yes | 2 to 2,000 characters. The applicant sees it | How many campuses do you have? |

**Buttons:** Cancel; Request more information, or Reject application.

### What approval creates
The school (address, name, language, time zone Asia/Karachi); campus "Main Campus" with code MAIN; five roles (Owner, Principal, Teacher, Receptionist, Accountant); the owner's membership; the subscription; an invoice if "Active" was chosen.
It does **not** create a year, classes, subjects or other staff.

### Form: Provision School
Creates a school without an application. The boxes have no labels on screen, only grey example text.

| Field (grey text on screen) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| school-c (the school address) | Text | Yes | 2 to 100: small letters, digits, "-" | hill-side |
| School Name | Text | Yes | 2 to 255 characters | Hill Side School |
| (plan list) | List | Yes | All plans with price | Starter |
| (subscription list) | List | Yes | 14-day Trial (default), Active (Issue SaaS Invoice) | 14-day Trial |
| owner@school.example.test (the owner's email) | Email | Yes | 5 to 255 characters | A second address you control |
| Owner Full Name | Text | Yes | 2 to 200 characters | Test Owner |
| This owner already has a TaleemOS account | Tick box | No | Off | Leave off |

**Buttons:** Create & Activate School.

### Section: School Subscriptions
Each school shows its name, address, plan code and status.
**Buttons:** New activation link (only while the owner has not set a password); Activate (status becomes active **and a new invoice is made every time you press it**); Suspend.

### Section: Platform Usage & SaaS Billing
Table: School, Plan, Status, Storage (bytes), Messages, SaaS Invoiced (PKR).

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| ADM-06 | Request information on Green Valley with the sample message | "Green Valley School will see your question on their status page." It moves to "Waiting for applicant" | Track your application: "More information needed"; email to the owner |
| ADM-07 | After the reply, Approve with the sample data | "Green Valley School was created." and "Activation link sent to <owner email>..." or the link itself in development mode | School Subscriptions: plan professional, status trial. Usage table: new row. School's Audit History: `school.registration_approved` |
| ADM-08 | In the approve window, use an address that exists | "School slug exists"; nothing is created | - |
| ADM-09 | Reject a second test application with a reason | "... was rejected." | Track your application shows the reason; email |
| ADM-10 | Open an application under "Not verified" | No Approve, Request or Reject buttons | - |
| ADM-11 | Provision Hill Side School | "School provisioned." and the activation link message | School Subscriptions |
| ADM-12 | Provision another school with <owner email>, tick box off | "This owner already has an account; confirm to attach it (reuse_existing_user=true)" | - |
| ADM-13 | Same, tick box on | "School provisioned. The owner signs in with their existing account." | The owner sees two schools on School Context |
| ADM-14 | Type address "Hill Side" with a space and capitals | The browser refuses the format | - |
| ADM-15 | Click New activation link for a school that is not activated | A new link message; the old link stops working | School's Audit History: `school.owner_activation_reissued` |
| ADM-16 | Suspend Hill Side School | "Subscription updated to suspended." | That school: people already inside get "School is read-only" when saving. At the next sign-in the school is missing from School Context |
| ADM-17 | Activate it again | "Subscription updated to active." | School works again. SaaS Invoiced grows by one month's price. School Context shows one more SaaS invoice |
| ADM-18 | Look for pupils or staff of any school | None. Only school name, plan and totals | - |
| ADM-19 | Provision a school with a platform admin's email as owner, tick box on | "This email or phone number cannot be used for a school account. Use a different one." | No school is made |
| ADM-20 | Use the admin's email in Register your school (after the code), a staff invite, a parent invite, or a staff import | The same message | No account or link is made |

### Limits to know
- "Rejected" is final; there is no reopen button.
- No screen for: cancelling a subscription, changing the plan later, ending a trial, viewing or voiding an invoice, editing a school's name or address, deleting a school.
- A trial that has ended does not lock the school by itself.
- The plan's limits on pupils and campuses are stored but not enforced.
- Storage and Messages stay 0 for new schools. Nothing counts them yet.
- Provision School always sets the language to English.
- With an existing owner account, an approved application keeps saying "Waiting for the owner to sign in", even after they signed in.

---

## Sign in (`/login`)
**Who can open it:** anyone. Staff, owners and parents all use this page.
**What must exist first:** an active account.
**What is on the page:** three buttons at the top (Sign In, Accept Staff Invite, Accept Parent Invite); the form, with the link Forgot password?; links Register your school, Track an application, Platform operator sign-in; and "← Back Home".

### Tab: Sign In
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Email or Phone | Text | Yes | At least 3 characters. Capitals do not matter in an email. A phone must be typed with the same country code as it was saved; spaces and dashes are ignored | <owner email> |
| Password | Password | Yes | Capitals matter | The owner's password |

**Buttons:** Sign In. It opens School Context (or Guided Setup, when you came from the activation page).

### Button: Accept Staff Invite
Opens `/staff-invite`. The link in the invitation email opens the same page with the token already read.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Invite token | Text | Yes | Only shows if the page was opened without the full link | normally not needed |
| You will sign in with | Read only | - | The invited email | - |
| New password (at least 8 characters) | Password | Yes | Only for a new account | A password of your own |
| Confirm password | Password | Yes | Must match | The same password |
| Current password | Password | Yes | Shown instead of the two above when this email already has an account | That account's password |

**Buttons:** Continue (only with a pasted token); Join school. The person is signed in and School Context opens.

### Button: Accept Parent Invite
Opens `/parent-invite` (own section below).

### Link: Forgot password?
Under the Sign In button. It has three steps on the same card.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Account email | Email | Yes | Filled in if you already typed your email on Sign In | <teacher email> (a real inbox you can open) |
| Code from the email | 6 digits | Yes | Works once, for 10 minutes. 5 wrong tries cancel it. Never shown on screen | The code from the inbox |
| New password (min 8 characters) | Password | Yes | At least 8 characters. Save within 10 minutes of the code being accepted | A new password of your own |
| Type the new password again | Password | Yes | Must match | The same password |

**Buttons:** Send code; Check code; Send a new code (after 30 seconds, at most 6 codes an hour); Save new password; links Back to sign in and Start again.

### Two-Factor Verification (only when `MFA_ENFORCED=true`)
Asked from owners, principals, the platform admin, and anyone who has set up an authenticator.

First time:

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| 1. Add this key to your authenticator app | Key to copy | - | In the app choose "Enter a setup key", type time-based. There is no QR picture | Copy the key |
| 2. Save your recovery codes | 8 codes | - | Each works once instead of the app. Not shown again | Save them |
| I have saved my recovery codes | Tick box | Yes | - | Tick |
| 3. Enter the 6-digit code from the app | 6 digits | Yes | The code changes every 30 seconds | Code from the app |

**Buttons:** Set up authenticator, then Finish setup.

Later sign-ins:

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Verification Code | Text | Yes | 6-digit code or a recovery code | Code from the app |

**Buttons:** Verify & Continue.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| LOG-01 | Sign in as the owner with the right details | - | School Context opens; the menu shows the school's name |
| LOG-02 | Wrong password | "Invalid credentials" | - |
| LOG-03 | An email that does not exist | The same "Invalid credentials" (it never says which part is wrong) | - |
| LOG-04 | Five wrong tries, then a sixth | "Too many failed attempts. Try again later." Wait 5 minutes | - |
| LOG-05 | Open the link in the staff invitation email, type a password twice, Join school | You are signed in and School Context opens | Roles & Access: the invitation shows REDEEMED. Audit History: `staff_invitation.redeemed` |
| LOG-06 | Open the same link again | "This invite is wrong, already used or expired. Ask the school for a new one" | - |
| LOG-07 | Open a link that was revoked, or replaced by Send again | The same message | - |
| LOG-08 | Invite an email that already has an account, open the link and type a wrong password | "That is not the current password of this account" | The old password keeps working |
| LOG-09 | Staff password of 5 characters | The browser refuses it | - |
| LOG-10 | Forgot password?, <teacher email>, Send code | "If an account uses <teacher email>, we have sent it a 6-digit code." The code is not on the screen | The code is in the teacher's inbox |
| LOG-11 | Enter the code, Check code, type a new password twice, Save new password | "Password changed. Sign in with your new password." | The old password fails. Every open sign-in of that person ends. Email "Your TaleemOS password was changed" arrives |
| LOG-12 | Start again and type the used code | It is refused; a new code is needed. A wrong code says how many attempts are left | - |
| LOG-13 | Send a code to an unknown email, then to the platform admin's email | Exactly the same message as LOG-10 | No email arrives in either case |
| LOG-14 | Two-step on: first sign-in of the owner | Setup screen with key and 8 recovery codes; then you enter | School Context shows "MFA Verified" |
| LOG-15 | Two-step on: type a wrong code three times | "Invalid MFA code" each time; the sign-in is then cancelled and you start again | - |
| LOG-16 | Two-step on: use a recovery code twice | The first time works, the second is refused | - |
| LOG-17 | Two-step off: sign in as owner | No code is asked | School Context shows "MFA Not Required" |

### Limits to know
- Password reset works by email only. A person with only a phone number cannot reset it; there is no screen for the school office to do it yet.
- **The platform admin cannot reset a password on the website.** Use `scripts\set_admin.py` on the server.
- Without the Gmail settings, Send code says "Password reset by email is not available right now."
- An invited person who already has an account must enter their current password. If they forgot it, they reset it first.
- A school owner who has not activated gets no reset code.
- There is no screen to change your password while signed in, or to turn on two-step sign-in by yourself.
- A sign-in ends after 8 hours unless the setting was changed.
- 20 wrong tries from one computer in 5 minutes block everyone on that computer for a few minutes.
- A parent saved as +923001234567 must sign in with +923001234567. The form 03001234567 is refused.

---

## School Context (`/choose-school`)
**Who can open it:** everyone who is signed in. It is also behind the button Switch Context at the top.
**What must exist first:** a sign-in.
**What is on the page:** Active Account; School & Context Selector; Active School Campuses (RLS-Scoped); School Subscription & Modules (owner and principal only); Active & Recent Sessions.

### Section: Active Account
Shows name, email or phone, "Email Verified" or "Email Unverified", and the MFA state.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Enter 6-digit code (grey text) | Text | Yes | Shown after Verify Email, only when development codes are on. Works 15 minutes | The code shown beside it |

**Buttons:** Verify Email (only when the email is unverified, for example a parent); Confirm; Sign Out.

### Section: School & Context Selector
One card for each school and kind of access. A card shows the school, `staff` or `guardian`, the roles and the language (Locale). Click a card to enter it. The green card is the current one.

### Section: Active School Campuses (RLS-Scoped)
List of campus names and codes. Read only.

### Section: School Subscription & Modules
Shows plan, status, number of SaaS invoices, and one button per module in the plan, such as `attendance: on`. Click to switch it off or on. `core` cannot be switched off.

| Module | What stops when it is off |
|---|---|
| rbac | Roles & Access disappears from the menu |
| attendance | Student attendance and Principal Overview answer with an error |
| billing | Fees & Finance answers with an error |
| exams | Exams & Results answers with an error |
| library | Library & Stock answers with an error |
| transport | Nothing; there is no transport page |

### Section: Active & Recent Sessions
The last 20 sign-ins by their technical ID; labels `current` and `revoked`.
**Buttons:** Revoke (ends one); Revoke All Sessions (ends all, also this one).

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| LOG-18 | Sign in as someone in two schools and click the other card | The green mark moves | Left menu, school name and all data change to that school |
| LOG-19 | As a person who is staff and parent in one school, click the guardian card | - | Menu shrinks to Family Portal and School Context; the top shows "Family" |
| LOG-20 | As owner, click `exams: on` | It becomes `exams: off` | Exams & Results shows "Module 'exams' is disabled or not included in the school's plan". Audit History: `module.toggled` |
| LOG-21 | Click it again | `exams: on` | Exams & Results works again with its old data |
| LOG-22 | As teacher, open this page | No subscription section | - |
| LOG-23 | Sign in in two browsers; in one, Revoke the other session | It gets the label `revoked` | The other browser is signed out at its next action or refresh |
| LOG-24 | Revoke All Sessions | You go to the sign-in page | Every browser of this person is signed out |
| LOG-25 | Sign Out, then press the browser's Back button and refresh | "Not Signed In" or "Select an active school first." No school data | - |
| LOG-26 | As a parent with an email: Verify Email, type the shown code, Confirm | "Email Verified"; the button goes away | - |
| LOG-27 | Type a wrong code of 6 digits | "Invalid or expired verification code" | - |

### Limits to know
- With development codes off, Verify Email seems to do nothing. No email is sent.
- A parent sees a red "Permission denied: campuses.read" in the campuses section. This is harmless.
- Switching a module off does not remove its page from the menu (except Roles & Access) and does not delete data.
- A teacher may see "MFA Verified" without ever entering a code. It only means nothing more is needed.
- A suspended school is not listed here.

---

## Accept parent invite (`/parent-invite`)
**Who can open it:** a parent with the link from the school.
**What must exist first:** a guardian record with an email or phone, and "Create Invite Link" pressed on the Guardians page. The link looks like `http://localhost:5173/parent-invite#token=tlm_ginv_...`. The office copies it and sends it by hand (for example WhatsApp).
**What is on the page:** with a good link, the line "Green Valley School invited Imran Khan to the Family Portal." and the password form. Without a link, a form for the token.

### Form: token (only when opened without a link)
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Invite token | Text | Yes | At least 10 characters. Only the part after `#token=` | tlm_ginv_... |

**Buttons:** Continue; Back to sign in.

### Form: password
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| You will sign in with | Read only | - | The guardian's email. If there is none, the phone | Check it: <parent email> or +923001234567 |
| New password (at least 8 characters) | Password | Yes | For a parent with no account yet | A password of your own |
| Confirm password | Password | Yes | Must be the same. Only for a new account | The same |
| Current password | Password | Yes | Shown instead of the two above when this contact already has an account | The existing password |

**Buttons:** Open Family Portal (creates or joins the account, signs in, and opens the portal).

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| PAR-01 | Open Imran Khan's link in a private window | School and guardian name, and the sign-in name | - |
| PAR-02 | Two different passwords | "The two passwords do not match" | - |
| PAR-03 | Same good password twice; Open Family Portal | - | Family Portal opens. Sarim is there only if the guardian link was verified on the Guardians page. Audit History: `guardian_invitation.redeemed` |
| PAR-04 | Open the same link again | "This invite is wrong, already used or expired. Ask the school for a new one" and the token form | - |
| PAR-05 | Office creates a second link for the same guardian before the first is used; open the first | The same message. Only the newest link works | - |
| PAR-06 | Invite a contact that already has an account | "You already have a TaleemOS account. Enter its current password to add your child." | - |
| PAR-07 | In PAR-06 type a wrong password | "That is not the current password of this account" | The invite still works |
| PAR-08 | In PAR-06 type the right password | - | School Context has a `guardian` card as well as the old ones |
| PAR-09 | Paste a staff token | The message of PAR-04 | - |
| PAR-10 | Sign out; sign in at `/login` with the parent's sign-in name | School Context; menu has Family Portal | - |

### Limits to know
- The link lasts 72 hours and works once.
- No email or SMS is sent. The office must send the link.
- A parent with no verified child link can sign in but sees no child.
- A parent who is already signed in can also type a new token inside the Family Portal.
- If the contact belongs to an owner who has not activated, or to the platform admin, it says "This contact belongs to an account that cannot accept a parent invite. Ask the school to use another email or phone number".

---

## Guided Setup (`/setup`)
**Who can open it:** people with `setup.manage`: owner and principal. Others see "Access Denied (403)".
**What must exist first:** an active school. "Main Campus" (MAIN) already exists after approval.
**What is on the page:** seven step buttons, each with a count in brackets. Green means there is at least one. The page opens at the first step that is not done. You can click any step at any time.

| Step button | Needed before |
|---|---|
| Campuses | - |
| Academic Year | - |
| Terms | A year |
| Classes & Sections (the number counts sections) | A campus and a year |
| Subjects | - |
| Working Days & Holidays | A year |
| School Policies | - |

**How saving behaves:** a green message appears and the count goes up. The boxes are **not** emptied, so pressing the button twice gives a "duplicate" error. The page does not show a list of what you added; check it on the other pages named below.

### 1. Campuses
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Campus Code | Text | Yes | 1 to 50 characters; unique in the school | Skip: MAIN exists. For a second campus: NORTH |
| Campus Name | Text | Yes | 2 to 200 characters | North Campus |

**Buttons:** Add Campus. Success: "Campus created."

### 2. Academic Years
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Year Code | Text | Yes | 2 to 32 characters; unique | 2026-27 |
| Display Name | Text | Yes | 2 to 120 characters | 2026-27 |
| Start Date | Date | Yes | Default 1 April 2026: **change it** | 2026-08-01 |
| End Date | Date | Yes | After the start. Default 31 March 2027: **change it** | 2027-06-30 |

**Buttons:** Add Academic Year. Success: "Academic year created."

### 3. Terms
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Academic Year | List | Yes | Your years | 2026-27 (2026-27) |
| Term Code | Text | Yes | 1 to 32 characters; unique in the year | T1, then T2 |
| Term Name | Text | Yes | 2 to 120 characters | First Term, then Second Term |
| Start Date | Date | Yes | Default 1 April 2026: **change it** | 2026-08-01, then 2027-01-01 |
| End Date | Date | Yes | After the start. Default 30 September 2026: **change it** | 2026-12-31, then 2027-06-30 |

**Buttons:** Add Term. Success: "Term created."

### 4a. Class Levels
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Class Code | Text | Yes | 1 to 32 characters; unique | G6, then G7 |
| Class Name | Text | Yes | 1 to 120 characters | Grade 6, then Grade 7 |

**Buttons:** Add Class Level. Success: "Class level created."

### 4b. Sections
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Campus | List | Yes | Your campuses | Main Campus |
| Academic Year | List | Yes | Year codes | 2026-27 |
| Class Level | List | Yes | Your classes | Grade 7 |
| Section Code | Text | Yes | 1 to 32 characters. Unique in the campus and year **across all classes**, so "A" can be used only once | 7-A, then 7-B, then 6-A, then 6-B |
| Section Name | Text | Yes | 1 to 120 characters. Other pages show "class - section", so type only the letter | A, then B, then A (Grade 6), then B (Grade 6) |

**Buttons:** Add Section. Success: "Section created."

### 5. Subjects
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Subject Code | Text | Yes | 1 to 32 characters; unique | MATH, ENG, SCI |
| Subject Name | Text | Yes | 1 to 120 characters | Mathematics, English, Science |

**Buttons:** Add Subject. Success: "Subject created."

### 6. Working Days & Holidays
These boxes have no labels on screen.

| Field (as seen) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Academic Year... | List | Yes | Year codes | 2026-27 |
| School Default Calendar | List | No | School Default Calendar (default), or one campus. A campus calendar replaces the school one for that campus | School Default Calendar |
| (calendar name) | Text | Yes | 2 to 120 characters. Filled with "Standard 5-Day Calendar" | Leave |
| MON TUE WED THU FRI SAT SUN | Buttons | At least one | Green = school day. Default MON to FRI | Leave |
| (holiday date) | Date | No | Filled with 14 August 2026 | 2026-08-14 |
| Holiday label | Text | Yes, if a date is set | 1 to 120 characters. Filled with "Independence Day" | Independence Day |

**Buttons:** Save Calendar (rev 0). The number is how many times this calendar was saved. Success: "Calendar saved."

### 7. Typed School Policies
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Late Cutoff (minutes) | Number | Yes | 0 to 180; the box starts at 15 | 15 |
| Notify guardians on register submission | Tick box | No | On at the start | Leave on |

**Buttons:** Save Attendance Policy (rev 0). Success: "Attendance policy saved."

### Where the setup records appear
| Record | Appears in |
|---|---|
| Campus | School Context; campus lists in Roles & Access, Sections, Teaching Today (staff profile) and other pages |
| Year | Sections, Working Days; enrolment of students; it also decides which dates count as school days |
| Term | Planning & Support (lesson plans) and the full export in Files & Exports. **Not** in Exams & Results, which has its own exam terms |
| Class and section | Teaching Today, Students, Admissions, Roster Import, Timetable, Exams & Results, Planning & Support, Calendar & Circulars, Notifications |
| Subject | Teaching Today (assignment), Timetable, Exams & Results, Planning & Support |
| Working days and holiday | Expected school days in student attendance figures and the monthly register; the holiday also shows in Calendar & Circulars and the parents' calendar |
| Late cutoff | On the register in Teaching Today: "Late cutoff: 15 min" |

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| SET-01 | Open the page for the new school | Campuses (1) is green; the Academic Year step is open | - |
| SET-02 | Add the year with the sample dates | "Academic year created."; Academic Year (1) | Year lists of steps 3, 4b and 6 |
| SET-03 | Press Add Academic Year again | "Academic year code already exists or campus reference is invalid" | - |
| SET-04 | New code 2027-28, end date before start date | "ends_on must be after starts_on" | - |
| SET-05 | Add both terms | Terms (2) | Planning & Support: term list |
| SET-06 | Add T1 again | "Term code already exists in this academic year or year not found" | - |
| SET-07 | Add Grade 6 and Grade 7 | "Class level created."; the step number stays 0 until a section exists | Class Level list in 4b |
| SET-08 | Add sections 7-A, 7-B and 6-A | Classes & Sections (3) | Teaching Today shows "Grade 7 - A" |
| SET-09 | Add code 7-A for Grade 6 | "Duplicate section code in this academic year and campus, or invalid reference" | - |
| SET-10 | Add the three subjects, then MATH again | Subjects (3); then "Subject code already exists in this school" | Timetable and Exams & Results subject lists |
| SET-11 | Save the calendar | "Calendar saved."; button now says rev 1 | Calendar & Circulars: "Independence Day" on 14 August 2026, shown as a school holiday |
| SET-12 | Switch all seven days off and save | An error that the list needs at least 1 item | - |
| SET-13 | Keep the date, empty the Holiday label, save | An error that the text needs at least 1 character | - |
| SET-14 | Save again with holiday 2026-12-25, Quaid-e-Azam Day | "Calendar saved."; rev 2 | Calendar & Circulars shows 25 December, and 14 August **is gone** (see limits) |
| SET-15 | Save the policy with 20 minutes | "Attendance policy saved."; School Policies (1) | Teaching Today: a new register shows "Late cutoff: 20 min". Audit History: `setting.updated` |
| SET-16 | Type 200 minutes | The browser refuses more than 180 | - |
| SET-17 | Open the page in two windows; save the calendar in one, then in the other | "Calendar revision expired (current version is ...)". Refresh and save again | - |
| SET-18 | Add campus MAIN | "Campus code already exists in this school" | - |
| SET-19 | As teacher, open `/setup` | "Access Denied (403)" | Guided Setup is not in the teacher's menu |
| SET-20 | As principal, open the page and add a test subject ART, Art | It works as for the owner | - |

### Limits to know
- **No edit and no delete** for campuses, years, terms, classes, sections and subjects. Check your spelling before saving.
- **Only one holiday can be kept here.** Every save replaces the old one. Enter further holidays on Calendar & Circulars; they also close the school in attendance.
- The calendar and policy boxes always start with the standard values, not your saved ones. If you save without looking, you overwrite your earlier choice.
- Keep "Notify guardians on register submission" on. When it is off, registers stay "submitted" and are left out of attendance figures and the monthly register, and there is no confirm button.
- The tick box does not mean a real SMS is sent. See Notifications.
- Dates of terms are not checked against the year or against each other.
- Every new year is marked as the current one; the old one stays current too.
- Classes with the same order are sorted by code, so G10 comes before G6. Use G06, G07, G10 if you will have ten classes.
- Only the attendance policy writes to Audit History. Adding a campus, year, term, class, section, subject or calendar does not.
- No screen for: grading, fee, language or branding policies in this wizard.

---

## Roles & Access (`/roles`)
**Who can open it:** people with `roles.read` or `roles.manage`: owner and principal. The `rbac` module must be on. The staff invitation part also needs `staff.manage`.
**What must exist first:** the school. The five standard roles exist already.
**What is on the page:** Create Custom Role; School Roles; Assign Scoped Staff Grant; Invite Staff Member with the list of invitations.

### The 20 permissions
| Name on screen | Text under it | Owner | Principal | Teacher | Receptionist | Accountant |
|---|---|---|---|---|---|---|
| campuses.read | View school campuses | Yes | Yes | Yes | Yes | Yes |
| setup.manage | Configure academic structure, calendars, and settings | Yes | Yes | - | - | - |
| staff.read | View staff directory and teaching assignments | Yes | Yes | - | - | - |
| staff.manage | Manage staff profiles and teaching assignments | Yes | Yes | - | - | - |
| students.read | Search and view basic student profiles | Yes | Yes | Yes | Yes | - |
| students.read_sensitive | View restricted emergency and medical notes | Yes | Yes | - | Yes | - |
| students.manage | Create and update students and enrolments | Yes | Yes | - | Yes | - |
| roles.read | View roles and permissions | Yes | Yes | - | - | - |
| roles.manage | Create roles and assign scoped grants | Yes | Yes | - | - | - |
| attendance.submit | Submit class attendance | Yes | Yes | Yes | - | - |
| attendance.correct | Correct submitted attendance | Yes | Yes | - | - | - |
| results.approve | Approve and publish exam results | Yes | Yes | - | - | - |
| fees.collect | Record fee collections | Yes | - | - | - | Yes |
| fees.refund | Approve fee refunds and reversals | Yes | - | - | - | Yes |
| payroll.read | View staff payroll records | Yes | - | - | - | Yes |
| guardians.verify | Verify guardian-student links | Yes | Yes | - | Yes | - |
| records.export | Export school registers and reports | Yes | Yes | - | - | Yes |
| files.upload | Upload private school files | Yes | Yes | - | - | - |
| files.read | Download private school files | Yes | Yes | - | - | - |
| audit.read | View school audit history | Yes | Yes | - | - | - |

### Form: Create Custom Role
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Role Code (lowercase) | Text | Yes | 2 to 64: starts with a small letter; then small letters, digits, "_" or "-". Unique | coordinator |
| Display Name | Text | Yes | 2 to 120 characters | Academic Coordinator |
| (20 permission tick boxes) | Tick boxes | No | All off at the start. You can give only what you have yourself | campuses.read, students.read, attendance.submit, attendance.correct |

**Buttons:** Create Role.

### Section: School Roles
Every role with its name, code, the mark `system` for the five standard ones, and a button for each permission. Green = the role has it.
**Buttons:** each permission name switches it on or off and **saves at once**, with no question. The Owner role is locked.

### Form: Assign Scoped Staff Grant
Gives an extra role to someone who has already joined.

| Field (first line of the list) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Select staff member... | List | Yes | Staff who have joined, "Name (role)". Each active role appears once. Owners are not in the list | Bilal Hussain |
| Select role... | List | Yes | All roles, "name (code)" | Academic Coordinator (coordinator) |
| All Campuses (School-wide) | List | No | Whole school (default) or one campus | All Campuses (School-wide) |

**Buttons:** Add Grant.

### Form: Invite Staff Member
| Field (grey text or first line) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| staff@school.test (the email) | Email | Yes | 3 to 255 characters. It becomes their sign-in | See the table below |
| Full name | Text | Yes | 2 to 200 characters | See below |
| Select role... | List | Yes | All roles of the school | See below |
| All Campuses (School-wide) | List | No | Whole school (default) or one campus | All Campuses (School-wide) |

| Email | Full name | Role |
|---|---|---|
| <principal email> | Kashif Ahmed | Principal (principal) |
| <teacher email> | Sana Tariq | Teacher (teacher) |
| <second teacher email> | Bilal Hussain | Teacher (teacher) |
| <receptionist email> | Hina Raza | Receptionist (receptionist) |
| <accountant email> | Omar Farooq | Accountant (accountant) |

Tip: with Gmail, yourname+teacher@gmail.com and yourname+office@gmail.com are different sign-ins but reach one inbox.

**Buttons:** Send invitation. The person gets an email with a link. Next to PENDING and EXPIRED: Send again emails a new link and cancels the old one; Revoke cancels the invitation.

Each invitation in the list shows PENDING, EXPIRED, REDEEMED or REVOKED.

### After a staff member joins
Joining gives a sign-in and a role, but **not** a staff profile. Next, on Teaching Today, use "Create Staff Profile" (choose the person, code EMP-001, full name, designation) and, for teachers, "Assign Teacher to Section". Without a profile the person has no My Leave or My Payslips. Without an assignment a teacher sees no classes.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| ROL-01 | Create the role "coordinator" | "Custom role created."; it is in School Roles without `system` | Role lists for invite and grant. Audit History: `role.created` |
| ROL-02 | Create "coordinator" again | "Role code already exists in this school" | - |
| ROL-03 | Role code "Head Teacher" | The browser refuses the format | - |
| ROL-04 | On Receptionist, click fees.collect | "Role permissions updated."; the button turns green | Receptionist's menu gets Fees & Finance after they refresh. Audit History: `role.permissions_updated` |
| ROL-05 | Click it again | The button turns white | Fees & Finance is gone after refresh |
| ROL-06 | Try the buttons of the Owner role | They cannot be clicked | - |
| ROL-07 | As principal, click any permission of Accountant | "Cannot delegate permissions you do not hold: fees.collect, fees.refund, payroll.read" | Nothing changes |
| ROL-08 | Invite Sana Tariq as Teacher | "Invitation emailed to <teacher email> (Teacher). The link works for 7 days."; list shows PENDING. The link is not on the screen | The email is in the teacher's inbox. Audit History: `staff_invitation.created` |
| ROL-09 | Press Send again next to Sana | The same message. The earlier row shows REVOKED, a new one PENDING | Only the link in the newest email works |
| ROL-10 | Open the link from the email and join | The list shows REDEEMED after refresh | "Select staff member..." list; Teaching Today "Staff membership..." list; Notifications staff list |
| ROL-11 | Invite a test person, press Revoke | "Invitation revoked. Its link no longer works."; REVOKED | The link in the email is refused |
| ROL-12 | Invite the other four people and accept each | All REDEEMED | Each signs in and sees the menu listed under "Menu and frame" |
| ROL-13 | Give Bilal the Coordinator role for the whole school | "Scoped role grant assigned." | Bilal's School Context card: "Your role: Coordinator, Teacher"; his menu now has Approvals, Principal Overview and Pilot & Support. Audit History: `membership.grants_replaced` |
| ROL-14 | As principal, give someone the Owner role with Add Grant | Refused: "Cannot delegate permissions you do not hold: ..." | - |
| ROL-15 | As teacher, open `/roles` | "Access Denied (403)" | Not in the teacher's menu |
| ROL-16 | Give a second campus-only role: Teacher at North Campus | It works | Rights from that grant count only for North Campus |

### Limits to know
- **No screen to remove a role from a person, to see a person's roles in a list, or to block or remove a staff member.** Test grants with care. The roles are visible only on that person's own School Context page.
- No screen to rename or delete a role.
- The list lets you add the same role twice to one person. It has no extra effect.
- The invite text names four roles, but every role is in the list, also Owner.
- Grants for one section or one subject, or with start and end dates, cannot be set here. Use teaching assignments.
- A changed permission works at once on the server; the person's menu changes after a refresh.

---

## Menu and frame (all pages after sign-in)
**Who can open it:** everyone signed in. The server decides which items each person gets.
**What is on it:** left side: school name with its first letter or logo, menu groups, and at the bottom a card with your name, your role and your email or phone. Top: path (school / group / page), your role again, and Switch Context. The role is Owner, Principal, Teacher and so on; Parent for a parent; Platform Admin at `/admin/login`. Two roles are shown together.

**Buttons:** Collapse sidebar / Expand sidebar (computer); Open navigation menu (phone; Esc or a click outside closes it); Switch Context (opens School Context). Sign Out is only on School Context.

### Menu for each standard role
| Group | Owner | Principal | Teacher | Receptionist | Accountant | Parent |
|---|---|---|---|---|---|---|
| Overview | Teaching Today, Dashboards, Principal Overview | Same as owner | Teaching Today, My Messages, My Timetable, Dashboards | Teaching Today, My Messages, Dashboards | Teaching Today, My Messages, Dashboards | Family Portal |
| People | Students, Admissions, Roster Import, Guardians | Same | Students | Students, Admissions, Roster Import, Guardians | - | - |
| Academics | Timetable, Templates & Cards, Exams & Results, Planning & Support, Conduct & Wellbeing | Same | Exams & Results, Planning & Support | Templates & Cards, Conduct & Wellbeing | - | - |
| Finance | Fees & Finance, Payroll | - | - | - | Fees & Finance, Payroll | - |
| Operations | Notifications, Approvals, Calendar & Circulars, Staff Attendance & Leave, Library & Stock, Year-End Rollover | Same | Calendar & Circulars | Notifications, Calendar & Circulars, Library & Stock | Calendar & Circulars | - |
| Governance | Pilot & Support, Forms & Reports, Audit History, Files & Exports, Guided Setup, Roles & Access | Same | - | - | Forms & Reports, Files & Exports | - |
| System | School Context | School Context | School Context | School Context | School Context | School Context |

Extra items:
- **My Leave** and **My Payslips**: for anyone who has a staff profile.
- **Approvals**: also for a person whose role is in an active approval rule, or who has sent something for approval.
- **Admissions**: only when the right covers the whole school, not one campus.
- **Platform** (System group): only after signing in at `/admin/login`.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| ROL-17 | Sign in as each of the five roles and compare the menu | It matches the table. The right role shows in the top bar and in the card at the bottom of the menu | School Context: "Your role: ..." on the school card |
| ROL-18 | As accountant, type `/office/students` in the address bar | "Access Denied (403)" and "Your current role does not have permission to access /office/students." | - |
| ROL-19 | Create a staff profile for Sana, then she refreshes | My Leave and My Payslips are added | - |
| ROL-20 | Collapse and expand the menu | Only icons, then full names | - |
| ROL-21 | Phone width: open the menu, choose a page | The page opens and the menu closes | - |
| ROL-22 | Click Switch Context | - | School Context opens |

### Limits to know
- "School Context" is listed twice in the System group. Both open the same page.
- The collapsed menu opens again after a browser refresh.
- When nobody is signed in, the menu shows only Sign In.


---

# Part 2. Students, guardians, import and admissions

## Students (`/office/students`)
**Who can open it:** anyone with students.read or students.manage: owner, principal, teacher, receptionist. The accountant and parents have no menu item; typing the address shows "Access Denied (403)" and "Your current role does not have permission to access /office/students."

| Part of the page | Owner | Principal | Receptionist | Teacher |
|---|---|---|---|---|
| Search and student details | Yes | Yes | Yes | Yes (if the role is limited to a campus or section, only students placed there now) |
| Emergency contact and medical notes | Yes | Yes | Yes | No |
| Create Student, Place Student in Section | Yes | Yes | Yes | No |
| Class history and changes | Yes | Yes | Yes (school-wide role) | No |
| Student registers | Yes | Yes | No (needs records.export) | No |

**What must exist first:** an active school. For placement: the year 2026-27, classes and sections from Guided Setup. This guide assumes section codes 6-A, 6-B, 7-A and 7-B; use your own codes if they differ.

**What is on the page (in order):**
1. Heading "Students & Enrolments".
2. "Student registers" (closed; click to open).
3. "Directory Search".
4. The chosen student's details, with "Class history and changes" and "Enrolments".
5. "Create Student".
6. "Place Student in Section".
7. "Cumulative Academic History" (after you choose a student).

The boxes in "Create Student" and "Place Student in Section" have no label above them. The grey text inside the box is its name.

### Section: Directory Search
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Search by name or admission no... | Search box (grey text) | No | Finds part of a name or admission number. Capital letters do not matter. Results update while you type. At most 25 students show, in name order | Sarim |

**Buttons:** each result is a button with the name and admission number. Click it to open the details.
**Details shown:** full name; "Admission No: ... • Status: ..." (active, withdrawn or graduated); then either "Emergency Contact: name (phone)" and "Medical Notes: ..." or, for a teacher, "Restricted emergency contact and medical notes are hidden for your role."; then "Enrolments".

### Form: Create Student
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Admission No (e.g. A001) | Text | Yes | 1 to 64 characters. Must be new in this school. Cannot be changed later on screen | GV-001 |
| Student Full Name | Text | Yes | 2 to 200 characters. Urdu is accepted | Sarim Khan |
| Emergency Contact Name (restricted) | Text | No | Up to 200 characters | Imran Khan |
| Emergency Contact Phone (restricted) | Text | No | Up to 32 characters. The format is not checked | +923001234567 |
| Medical Notes (restricted) | Text | No | Up to 1000 characters | Mild dust allergy |

**Buttons:** "Create Student" saves, clears the form and shows "Student created."

There is no box for date of birth or gender here. Only Roster Import and the scanned register can save them.

### Form: Place Student in Section
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Select student... | List | Yes | Shows "Name (admission no)". It lists only the students found by Directory Search, at most 25. If a student is missing, search for them above first | Sarim Khan (GV-001) |
| Select section... | List | Yes | Shows "section name (section code)", for example "A (7-A)". The class and year are not shown, so go by the code | A (7-A) |
| Roll No (e.g. 17) | Text | Yes | 1 to 32 characters. Unique in the section, also counting students who left it | 1 |
| Enrolment start date (no visible label; the date box) | Date | Yes | Filled with today when today is inside the section's year, otherwise the first day of the year. Must be inside the year | 2026-08-01 (so earlier attendance can also be taken) |

After you choose a section, this line shows: "The start date must be within 2026-27: ... – .... Attendance can be taken from the start date."

**Buttons:** "Enrol Student" saves and shows "Student enrolled in section."

**Sample data to enter here**
| Student | Admission no | Roll | Section | Start date |
|---|---|---|---|---|
| Sarim Khan | GV-001 | 1 | A (7-A) | 2026-08-01 |
| Zara Ali | GV-002 | 2 | A (7-A) | 2026-08-01 |
| Hamza Iqbal | GV-003 | 1 | B (7-B) | 2026-08-01 |
| Test Mover (only for change tests) | GV-090 | 90 | A (7-A) | 2026-08-01 |

Do the change tests on Test Mover, not on the three main students. A change cannot be undone on screen.

### Section: Class history and changes
Click the title to open it. It shows every placement ("Main Campus · 2026-27 · A · Roll 1" and its dates), the attendance marks of each placement, and earlier changes. If the student was never placed it shows "No placement yet" and there is no form.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Change | List | Yes | transfer (default), withdrawal, readmission, graduation | transfer |
| Effective date | Date | Yes | First day of the new situation. Must be later than the start of the latest placement and later than the last change. For transfer and readmission it must be inside the year of the new section | 2026-12-29 |
| Section | List | Yes (only for transfer and readmission) | "Select destination" is the empty choice. Choices read "campus · year · section". The class is not shown | Main Campus · 2026-27 · B (see Limits) |
| Roll number | Text | Yes (only for transfer and readmission) | Up to 32 characters, unique in the new section | 91 |
| Reason | Large text | Yes | Up to 500 characters | Family asked for section B |

**Buttons:** "Record change" saves and shows "Change recorded".

What each choice does:
| Change | Result |
|---|---|
| transfer | The old placement ends the day before. A new one starts on the effective date. Status stays active |
| withdrawal | The placement ends the day before. From the effective date the status is withdrawn |
| readmission | Only after a withdrawal. Starts a new placement. Status is active again |
| graduation | The placement ends the day before. Status becomes graduated. There is no way back on this page |

### Section: Student registers
Click the title to open it. The table loads at once with the admissions register.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Register | List | Yes | admissions (default), withdrawals, active, graduations | active |
| Class | List | No | "All classes" (default) or a class | Grade 7 |
| Section | List | No | "All sections" (default) or "campus · year · section" | All sections |
| From | Date | No | Compared with the date in the first column | leave empty |
| Through / active as of | Date | No | For "active": who was in a class on this day (empty means today). For the others: the last date to include | 2026-12-28 |

**Buttons:** "Apply filters" loads the table. "Print" opens the browser print window with only the register. "Download CSV" saves for example `active.csv`.
**Columns:** Date, Admission no., Student, Section, Event, Reason.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| STU-01 | As receptionist, create Sarim Khan with the values above | "Student created." The form is empty again and the student is in the list | Student lists on Guardians, Conduct & Wellbeing, Library & Stock and Fees & Finance. Audit History has `student.created` |
| STU-02 | Create another student with admission no GV-001 | "Admission number already exists in this school". What you typed stays | Nothing new anywhere |
| STU-03 | Leave Admission No empty and press Create Student | The browser asks you to fill in the box. Nothing is sent | - |
| STU-04 | Type one letter as the name, with admission no GV-099 | "String should have at least 2 characters" | - |
| STU-05 | Create GV-002 and GV-003 from the sample table. Create GV-090 (Test Mover) only at step 24 of the test order, because an extra active student changes the fee totals | "Student created." each time | As STU-01 |
| STU-06 | Search for "zara", then for "GV-003", then for "zzz" | Zara Ali; then Hamza Iqbal; then "No students found in this school." | - |
| STU-07 | Clear the search. Place Sarim: A (7-A), roll 1, start 2026-08-01 | "Student enrolled in section." In his details, Enrolments shows "Roll #1 • Section ... • 2026-08-01 – open". The section appears as a long technical ID (known problem) | Teaching Today register for Grade 7 A from that date; Exams & Results mark sheets; Fees & Finance billing; Templates & Cards; Dashboards "Active Enrolments" goes up by 1; the parent's portal once linked |
| STU-08 | Place Zara in A (7-A) with roll 1 | "Duplicate roll number in section or conflicting active placement" | She is not in the register |
| STU-09 | Place Zara with roll 2 and Hamza in B (7-B) roll 1. (Later, at step 24: Test Mover in A (7-A) roll 90) | Saved. The same roll number in another section is allowed | As STU-07 |
| STU-10 | Try to place Sarim again in B (7-B), roll 5 | "Student already has an active placement in this academic year" | - |
| STU-11 | Choose a section and pick a start date before 2026-08-01 | The browser refuses the date | - |
| STU-12 | Open Test Mover, open Class history and changes. transfer, 2026-12-29, the Grade 7 B section, roll 91, a reason | "Change recorded". The old placement ends 2026-12-28; the new one starts 2026-12-29; the change and reason are listed | Teaching Today: Grade 7 A lists him until 28 December, Grade 7 B from 29 December. Audit History: `student.transfer`. See Limits for fees |
| STU-13 | Transfer him again with an effective date of 2026-08-01 | "Reload the latest placement and choose a later date" | - |
| STU-14 | Transfer him with date 2026-12-30 to the same section he is in | "Choose another section" | - |
| STU-15 | Record withdrawal, effective 2026-12-30, reason "Moving to another city" | "Change recorded". The status changes to withdrawn when that date arrives | Register "withdrawals" lists him. Teaching Today no longer lists him from 30 December |
| STU-16 | After that, try to place him with "Place Student in Section" | "Use a dated readmission" | - |
| STU-17 | Record readmission, effective 2026-12-31, Grade 7 B section, roll 92 | "Change recorded" and a new placement | Register "admissions" lists him again with event readmission |
| STU-18 | For Zara (never withdrawn), choose readmission with 2026-12-29, any section, roll 77 | "Readmission requires a recorded withdrawal" | - |
| STU-19 | Take attendance for Grade 7 A today. Then try to withdraw Zara from today or an earlier day | "Cannot invalidate recorded attendance" | The marks are kept |
| STU-20 | Take attendance for Grade 7 B today. Then try to transfer Zara into Grade 7 B from today | "Destination already has recorded attendance for this period". Use tomorrow instead | - |
| STU-21 | Student registers: choose active, Class Grade 7, press Apply filters | "active · N records" with the right students. Then press Download CSV and open the file | - |
| STU-22 | In registers set From to 2026-12-31 and Through to 2026-12-01 | "End must follow start" | - |
| STU-23 | As teacher Sana, open the page and choose Sarim | The restricted notice is shown; no Create, no Place, no Class history, no registers | - |
| STU-24 | As receptionist, look for Student registers | It is not on the page | - |
| STU-25 | As accountant, type the address | "Access Denied (403)" | - |
| STU-26 | Choose any placed student and scroll to the end | "Historic enrolment & published result records:" with the number of placements | Only the number is shown. Results are on Exams & Results |

### Limits to know
- No screen to edit or delete a student. A spelling mistake in a name, or a wrong admission number, cannot be corrected here.
- Only the first 25 students show, and there is no "next" button. Use the search.
- In "Section" lists, Grade 6 A and Grade 7 A in the same campus and year look exactly the same. In "Class history and changes", check the result after saving. For testing, you can avoid the problem by giving sections full names such as "Grade 7 A" in Guided Setup.
- After "Apply filters", the Class and Section lists can jump back to "All ..." although the table is still filtered. Choose them again before the next Apply.
- After a withdrawal or transfer, attendance is right, but the old placement is still counted by Fees & Finance billing, exam mark sheets, ID cards and "Active Enrolments". A withdrawn student can still get a challan, and a transferred student can get two. This is a defect to fix, so do not issue real challans for such a student.
- A roll number stays used even after the student leaves the section.
- Emergency contact details here do not create a guardian and give no portal access. Use Guardians for that.

## Guardians (`/office/guardians`)
**Who can open it:** guardians.verify: owner, principal, receptionist. Teacher, accountant and parents cannot.
**What must exist first:** the student (Students page). Creating a guardian from this form requires Full Name, Phone Number, and Email Address.
**What is on the page (in order):** heading "Guardians & Verification"; messages; "Create Guardian Profile"; "Link Child & Rights"; "Guardian Directory & Links".

The normal order is: create the guardian (with required email), link the child, click **Send Invite** (which emails the activation link to the guardian's registered email), and **Verify Link** for each child relationship.

### Form: Create Guardian Profile
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Full Name * | Text | Yes | 2 to 200 characters | Imran Khan |
| Phone Number * (e.g. 03001234567) | Text | Yes | 7 to 15 digits. +, spaces, dashes, dots and brackets are allowed | +923001234567 |
| Email Address * | Email | Yes | Up to 255 characters. Valid email format, saved in lowercase. Used for email invitation and sign-in | <parent email> |

**Buttons:** "Create Guardian" (disabled until all three fields are valid) saves, shows "Created guardian profile for Imran Khan." and selects this guardian in the next form. No email is sent automatically on creation or linking.

### Form: Link Child & Rights
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Select guardian... | List | Yes | "Name (hidden phone, or email, or no contact)" | Imran Khan |
| Select student... | List | Yes | "Name (admission no)". Only the first 25 students by name; there is no search here | Sarim Khan (GV-001) |
| Relationship (e.g. mother, father, uncle) | Text | Yes | 2 to 64 characters. Default: mother | father |
| View Fees | Tick box | No | Off. Ticked: the parent sees fees in the portal | Tick |
| Pickup Authorized | Tick box | No | Off. Shown on this page and in the portal | Tick |
| Billing Contact | Tick box | No | Off. It is saved, but nothing on screen shows or uses it | Tick |

Attendance, homework and results, and alerts are always given. There is no tick box for them.

**Buttons:** "Create Link" saves and shows "Student-guardian link created in pending state. Verify to grant access."

### Section: Guardian Directory & Links
Each guardian shows "Phone: ... • Email: ... • Account: Joined / Active" or "Not Joined Yet", an invitation status badge (`Not Sent`, `Sent`, `Delivery Failed`, `Expired`, `Revoked`, `No Email`, `No Student Linked`, `Joined / Active`), and last sent / expiry timestamps when available. Existing guardians without an email show "Email not provided" and an **Add Email** button.

**Buttons**
| Button | When it shows | What it does |
|---|---|---|
| Add Email / Edit Email | Guardian has not joined yet | Opens an inline email editor to add or update the guardian's email (revoking any older unused invite) |
| Send Invite / Resend Invite / Retry Sending / Send New Invite | Guardian has an email and at least one non-revoked student link (and has not joined yet) | Generates a single-use 72-hour invitation and emails the activation link to the guardian's stored email address |
| Revoke Invite | Invitation is `Sent` | Revokes the outstanding invitation without affecting any student-guardian link |
| Verify Link | The link is pending | Shows "Guardian-student link verified." The parent can see the child from now on |
| Revoke | The link is pending or verified | Revokes that child relationship only. Sibling links remain unaffected |

### Page the parent opens: Accept parent invite (`/parent-invite`)
Open it in a private browser window, so you do not sign out of your own account.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Invite token | Text | Yes | Only shows if the page was opened without the full link. At least 10 characters | normally not needed |
| You will sign in with | Read-only text | - | The guardian's email, or phone if there is no email | (already filled) |
| New password (at least 8 characters) | Password | Yes | For a new account. At least 8 characters | a password of your own |
| Confirm password | Password | Yes | For a new account. Must be the same | the same password |
| Current password | Password | Yes | Shows instead of the two above when this email or phone already has an account | that account's password |

**Buttons:** "Continue" (after typing a token), "Open Family Portal" (joins, signs in and opens `/family`), "Back to sign in".

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| GUA-01 | As receptionist, create Imran Khan with the values above | "Created guardian profile for Imran Khan." In the directory: Account: Not joined yet, "No student links yet." | Audit History: `guardian.created` |
| GUA-02 | Clear the Full name box | The Create Guardian button cannot be pressed | - |
| GUA-03 | Create "Phone Test" with phone 12ab | "Invalid phone format" | Nothing saved |
| GUA-04 | Link Imran to Sarim: father, tick all three boxes | The pending message; the child line says PENDING, Pickup: Yes, Fees: Yes | Nothing in the portal yet. Audit: `guardian_link.created` |
| GUA-05 | Create the same link again | "Guardian-student link already exists" | - |
| GUA-06 | Before verifying, press Send Invite | Shows "Invitation sent successfully to <email>." (or delivery/dev status). Status badge becomes `Sent` with Resend Invite & Revoke Invite | Guardian receives email with `[ Activate My Account ]`; Audit: `guardian_invitation.issued`, `guardian_invitation.delivery` |
| GUA-07 | Press Verify Link | VERIFIED; the Verify button is gone | Audit: `guardian_link.verified`. The guardian can now receive messages from Notifications and messages about this child |
| GUA-08 | Open the link in a private window. Type two different passwords | "The two passwords do not match" | - |
| GUA-09 | Type the same password twice, press Open Family Portal | The Family Portal opens and shows Sarim | On Guardians, after a refresh: Account: Linked. Portal shows attendance, homework, results, fees and "Collect from school: Yes" |
| GUA-10 | Open the same link again in another private window | "This invite is wrong, already used or expired. Ask the school for a new one" | - |
| GUA-11 | For a guardian who has not joined, create a link twice. Open the first one | The same "wrong, already used or expired" message. The second link works | - |
| GUA-12 | Create a guardian with only a name | No Create Invite Link button | - |
| GUA-13 | Link Imran also to Zara as "uncle" with View Fees off, and verify | Two child lines | The portal lets the parent choose between the children. For Zara there is no fees card |
| GUA-14 | Press Revoke on Zara's line | REVOKED; Sarim's line does not change | After a refresh, Zara is gone from the portal and Sarim is still there. Audit: `guardian_link.revoked` |
| GUA-15 | Try to give Zara back to Imran with Create Link | "Guardian-student link already exists". There is no way to restore a revoked link on screen | - |
| GUA-16 | Mark Sarim absent in Teaching Today | - | Portal: the attendance card shows the absence |
| GUA-17 | As teacher or accountant, type the address | "Access Denied (403)" | - |

### Limits to know
- No screen to edit or delete a guardian, or to change the rights of a link. If a link has wrong rights, it cannot be corrected here.
- Do not press Revoke on Sarim's link while testing. It cannot be put back.
- The same person can be created twice; there is no duplicate check. Check the directory first.
- A guardian with email and phone signs in with the email only.
- The preferred language is saved as English; there is no box for it here.
- Do not use an address that already belongs to a platform operator, or to an account without a password. The parent then sees "This contact belongs to an account that cannot accept a parent invite. Ask the school to use another email or phone number".
- If more than 25 students exist, some are missing from "Select student...". This is a known problem.

## Roster Import (`/office/imports`)
**Who can open it:** students.manage or setup.manage: owner, principal, receptionist. For "Staff Directory" files you need staff.manage or setup.manage: owner, principal. A receptionist who tries it sees "Permission denied: staff.manage".
**What must exist first:** the school year, classes and sections in Guided Setup. The import never creates a year, class or section.
**What is on the page (in order):** heading "Staged Roster Import"; "1. Stage CSV or XLSX File"; "Staged Batches"; "2. Column Mapping"; "3. Validation Preview"; "Scanned Paper Register" (next section of this guide).

The order is: upload, check the mapping, look at the errors, approve, commit. Nothing is added to the student records before the last step.

### Form: 1. Stage CSV or XLSX File
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Roster Type | List | Yes | "Students & Enrolments" (default), "Staff Directory" | Students & Enrolments |
| Spreadsheet (.csv / .xlsx) | File | Yes (the button stays off without it) | CSV saved as UTF-8, or XLSX (only the first sheet is read). The first row holds the column names | the CSV below |

**Buttons:** "Upload to Staging" reads and checks the file and shows "Staged N rows from file.csv." "Download Sample CSV" gives a correct file with your own school's year and section in it.

### Columns for "Students & Enrolments"
The column names below are recognised by themselves (capital letters do not matter). With other names, choose the columns by hand in "2. Column Mapping".

| Column | Required | Rules | Where it is saved |
|---|---|---|---|
| admission_no | Yes | New in the school and not twice in the file. Keep it to 64 characters | Admission number |
| student_name | Yes | At least 2 characters | Full name |
| year | Yes | Name or code of the school year. Capitals and extra spaces do not matter | Placement |
| section | Yes | Section name or code; or class and section ("Grade 7 A"); or campus, class and section ("Main Campus Grade 7 A"). If it fits two sections, the row is refused | Placement |
| roll_no | Yes | Unique in the section. Keep it to 32 characters | Placement |
| guardian_ref | No | Any text | Only kept in the import. No guardian is created |
| phone | No | 7 to 15 digits, + allowed | Emergency contact phone of the student |
| gender | No | Any text. Keep it to 16 characters | Gender |
| date_of_birth | No | YYYY-MM-DD only | Date of birth |

The placement starts on the first day of the school year (2026-08-01), not today.

### Columns for "Staff Directory"
| Column | Required | Rules |
|---|---|---|
| employee_code | Yes | New in the school and not twice in the file |
| full_name | Yes | At least 2 characters |
| email | Yes | Must contain @, not twice in the file |
| phone | No | 7 to 15 digits, + allowed |
| designation | No | Empty means Teacher |
| qualification | No | Any text |

### Files to save for testing
Paste each block into Notepad. Choose File, Save As, type the name with .csv, choose "All files" and Encoding "UTF-8". Do not open and save the file in Excel: Excel changes the dates and phone numbers.

**File 1: `green-valley-main.csv`** (the main sample students). Use this only if you did not create them by hand. Otherwise every row says the admission number already exists.
```csv
admission_no,student_name,year,section,roll_no,guardian_ref,phone,gender,date_of_birth
GV-001,Sarim Khan,2026-27,Grade 7 A,1,Imran Khan,+923001234567,male,2014-05-12
GV-002,Zara Ali,2026-27,Grade 7 A,2,,,female,2014-08-23
GV-003,Hamza Iqbal,2026-27,Grade 7 B,1,,,male,2014-02-17
```

**File 2: `green-valley-new.csv`** (three new students; always usable once).
```csv
admission_no,student_name,year,section,roll_no,guardian_ref,phone,gender,date_of_birth
GV-101,Import Student One,2026-27,Grade 7 A,101,Test Father One,TEST_CONTACT_101,male,2014-03-10
GV-102,Import Student Two,2026-27,Grade 7 A,102,Test Father Two,TEST_CONTACT_102,female,2014-06-21
GV-103,Import Student Three,2026-27,Grade 7 B,101,,,male,2014-10-05
```

**File 3: `green-valley-errors.csv`** (only row 1 is correct).
```csv
admission_no,student_name,year,section,roll_no,guardian_ref,phone,gender,date_of_birth
GV-201,Good Row,2026-27,Grade 7 A,201,,,male,2014-03-10
GV-201,Same Admission,2026-27,Grade 7 A,202,,,male,2014-03-10
GV-203,Same Roll,2026-27,Grade 7 A,201,,,male,2014-03-10
GV-204,Wrong Year,2030-31,Grade 7 A,204,,,male,2014-03-10
GV-205,Wrong Section,2026-27,Grade 9 A,205,,,male,2014-03-10
GV-206,Unclear Section,2026-27,A,206,,,male,2014-03-10
GV-207,Wrong Date,2026-27,Grade 7 A,207,,,male,10/03/2014
GV-208,Wrong Phone,2026-27,Grade 7 A,208,,12ab,male,2014-03-10
,No Number,2026-27,Grade 7 A,209,,,male,2014-03-10
```

A phone that starts with TEST_CONTACT_ is accepted as a made-up phone.

The file `Light_School_Roster_Valid.csv` in the project folder is made for a school whose year is named "Academic Year 2026-27" and whose sections are named "Grade 7 Section A" and "Grade 7 Section B". With the sample data of this guide (year "2026-27", sections "A" and "B") all its rows are refused. That is correct behaviour.

### Section: Staged Batches
A list of all uploads, newest first: file name, status, type, "valid/total valid", errors. Click one to open it. Statuses: STAGED (no column recognised yet), MAPPED (checked), APPROVED (locked), COMMITTED (saved).

### Section: 2. Column Mapping
One list for each column name of the tables above (labels are exactly admission_no, student_name and so on). Each list offers "— Unmapped —" and the column names found in your file. After approval the lists are locked.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| admission_no | List | Yes | The matching column of the file | admission_no |
| student_name | List | Yes | as above | student_name |
| year | List | Yes | as above | year |
| section | List | Yes | as above | section |
| roll_no | List | Yes | as above | roll_no |
| guardian_ref | List | No | as above | guardian_ref |
| phone | List | No | as above | phone |
| gender | List | No | as above | gender |
| date_of_birth | List | No | as above | date_of_birth |
| employee_code (staff file only) | List | Yes | as above | employee_code |
| full_name (staff file only) | List | Yes | as above | full_name |
| email (staff file only) | List | Yes | as above | email |
| designation (staff file only) | List | No | as above | designation |
| qualification (staff file only) | List | No | as above | qualification |

A staff file shows employee_code, full_name, email, phone, designation and qualification only.

**Buttons**
| Button | When it shows | What it does |
|---|---|---|
| Apply Mapping & Validate | Before approval | Checks all rows again: "Validated 9 rows: 1 valid, 8 errors." Press it after every change in the lists; without it the change is not used |
| Download Errors CSV | There are error rows | Saves the wrong rows with their number and errors |
| Approve Immutable Batch | Status MAPPED | Locks the batch. Also possible with errors: those rows are left out |
| Commit Valid Rows | Status APPROVED | Saves the valid rows: "Committed 3 rows (0 skipped)." |
| Re-run Idempotent Commit | Status COMMITTED | Safe to press. Nothing is saved twice |

### Section: 3. Validation Preview
Columns: #, Status (valid, error, committed, skipped), Identifier, Name, Masked Phone, Errors. Row number 1 is the first row under the column names.

**Main row errors**
| Error | Meaning |
|---|---|
| Missing required admission_no (also year, section, roll_no) | The cell is empty |
| Missing or invalid student_name | Empty or one letter |
| Unknown school year: 2030-31. Available academic years: ... | No such year. The real ones are listed |
| Unknown section: Grade 9 A. Available sections: ... | No such section in that year. The real ones are listed |
| Ambiguous section: A matches 2 sections: ... | Write the class too, for example "Grade 7 A" |
| Duplicate admission_no in batch: GV-201 | Twice in the file |
| Student admission_no already exists: GV-001 | Already in the school |
| Duplicate roll_no 201 in section Grade 7 A within batch | Twice in the file |
| Roll_no 1 already assigned in section Grade 7 A | Already used in the school |
| Invalid phone format | Not 7 to 15 digits |
| Invalid date_of_birth (expected YYYY-MM-DD): 10/03/2014 | Wrong date format |

**Whole-file refusals:** "Unsupported file extension; upload .csv or .xlsx", "CSV file must be UTF-8 encoded", "CSV file is empty", "Spreadsheet contains no data rows", "Invalid XLSX file signature".

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| IMP-01 | Press Download Sample CSV | `sample-students-import.csv` with two made-up students and your real year and section | - |
| IMP-02 | Upload File 2 | "Staged 3 rows from green-valley-new.csv." Status MAPPED, 3 valid, 0 errors | Students: the three are not there yet. Audit: `import.staged` |
| IMP-03 | Press Approve Immutable Batch | "Batch ... approved and locked for commit." The lists are locked | Audit: `import.approved` |
| IMP-04 | Press Commit Valid Rows | "Committed 3 rows (0 skipped)." Status COMMITTED | Students: search GV-101 finds the student, placed from 2026-08-01. Teaching Today lists them. Dashboards "Active Enrolments" goes up by 3. The phone is the emergency phone. Guardians: nothing new. Audit: `import.committed` |
| IMP-05 | Press Re-run Idempotent Commit | The same message "Committed 3 rows (0 skipped)." | Students: still only one GV-101 |
| IMP-06 | Upload File 2 again | 0 valid, 3 errors: admission number already exists and roll number already assigned | - |
| IMP-07 | Upload File 3 | 1 valid, 8 errors, with the messages of the table above | - |
| IMP-08 | On File 3 press Download Errors CSV | A file with 8 rows, first columns row_number and errors | - |
| IMP-09 | Approve and commit File 3 | "Committed 1 rows (0 skipped)." | Only GV-201 is in Students |
| IMP-10 | Copy File 2, rename the column student_name to Name, use new numbers GV-301 to GV-303 and rolls 301, 302, 303. Upload it | Errors "Missing or invalid student_name". Choose Name in the student_name list, press Apply Mapping & Validate: 3 valid | - |
| IMP-11 | Rename a photo or PDF to .csv and upload it | "CSV file must be UTF-8 encoded" or another file message. No batch | - |
| IMP-12 | Upload a file with only the column names | "Spreadsheet contains no data rows" | - |
| IMP-13 | Upload `Light_School_Roster_Valid.csv` with the sample setup | 0 valid, 5 errors: Unknown school year and Unknown section | - |
| IMP-14 | As receptionist, choose Staff Directory and press Download Sample CSV or upload | "Permission denied: staff.manage" | - |
| IMP-15 | As owner, choose Staff Directory, upload the staff sample | 1 valid row | Do not expect the commit to work for a new email: see Limits |
| IMP-16 | As teacher, type the address | "Access Denied (403)" | - |

### Limits to know
- **Staff import is broken for new people.** Committing a row whose email has no account yet fails with "Request failed (500)" and saves nothing. Invite staff from Roles & Access instead.
- A row cannot be corrected on the page. Correct the file and upload it again.
- A batch cannot be deleted. Old ones stay in the list.
- In an XLSX file, a real Excel date cell is refused, because Excel stores it as a number. Format the date column as Text, or use CSV.
- If you correct the "Errors CSV" and upload it again, a phone starting with + is refused, because a safety mark (') was put before it. Remove that mark.
- If another person uses the same roll number between your approve and your commit, the commit fails and nothing is saved. Upload the file again.
- Scanned registers also appear in "Staged Batches" (format OCR) after they are approved.

### Section on this page: Scanned Paper Register
**Who can use it:** students.manage: owner, principal, receptionist.

**Privacy: read this first.** The pages you upload leave your computer. They are sent over the internet to an outside AI service to be read. The page names the service: with the usual setting "Pages are sent to Groq, an AI service in the United States, to be read." If it says "TEST PAGES ONLY" (NVIDIA), never upload a real register. For testing, write a made-up page.

If no service is set up, you see "Reading scans is not set up on this server yet." with a hint, and no upload box. Then these tests cannot be done.

**Made-up page for testing.** Write or print this and take a clear photo. Heading: "Green Valley School, Academic Year 2026-27, Grade 7 A".
| Adm. no | Name | Father | Roll | Date of birth | Gender | Phone |
|---|---|---|---|---|---|---|
| GV-401 | Scan Student One | Test Father One | 401 | 12-05-2014 | male | 03000000401 |
| GV-402 | Scan Student Two | Test Father Two | 402 | 23-08-2014 | female | 03000000402 |
| GV-403 | Scan Student Three | Test Father Three | 403 | 04-11-2014 | male | 03000000403 |

**Upload and choose**
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Register pages (JPG, PNG or PDF; up to 30 pages) | Files (several allowed) | Yes | JPG, JPEG, PNG, PDF. By default 20 MB together. No password on the PDF | your photo |
| Open a scan | List | No | "Choose..." and earlier scans with their status. Only shows when a scan exists | the new scan (opens by itself after upload) |

**For the open page** (these show while some students are not verified)
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Academic year for this page | List | No | "Do not change" (default) or a year of your school | 2026-27 |
| Section for this page | List | No | "Do not change" (default) or a section of your school. With the sample setup the codes show | 7-A |

**For each student** (* = must be filled)
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Admission no * | Text | Yes | Same rules as the file import | GV-401 |
| Student name * | Text | Yes | At least 2 characters | Scan Student One |
| Academic year * | Text with suggestions | Yes | Name or code of a year | 2026-27 |
| Section * | Text with suggestions | Yes | Name, code, or class and section | Grade 7 A |
| Roll no * | Text | Yes | Unique in the section | 401 |
| Date of birth | Text | No | YYYY-MM-DD | 2014-05-12 |
| Gender | Text | No | Any text. Keep it short | male |
| Phone | Text | No | 7 to 15 digits. Becomes the emergency phone | 03000000401 |
| Father / guardian | Text | No | "For checking only". It is not saved to the student | Test Father One |

Each box takes up to 200 characters. A yellow box with "Hard to read: check" means the AI was not sure.

**Statuses:** "Being checked", "Approved, not saved yet", "Saved to students", "Expired".

**Buttons**
| Button | What it does |
|---|---|
| Upload Scanned Register | Uploads the pages and starts reading them one by one. It can take a minute or two for each page |
| Read remaining pages | Reads pages that are waiting or failed |
| Page 1, Page 2 ... | Changes the page. "(reading)" or "(failed)" can show |
| − and + | Zoom from 100% to 300% |
| Open in new tab | Shows the picture alone |
| Apply to unverified students | Puts the chosen year and section on all unverified students of this page |
| Save and Verify | Saves the student. If there is no error the card turns green with "Verified" |
| Remove | Removes the student from the scan at once, without asking |
| Add a missing student | Adds an empty student with the year and section of the first one |
| Approve Verified Students | Locks the scan. Off until every page is read and every student is verified; the line "To approve: ..." says what is missing |
| Save to Student Records | Saves the students: "Saved 3 students." |
| Discard Scan, then "Yes, delete this scan" or "Keep it" | Deletes the pictures and what was read. Not possible after saving |

#### Tests for the scanned register
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| OCR-01 | Read the notice under the file box | It names the outside service and says "The scans kept here are deleted after 7 days." | - |
| OCR-02 | Upload the made-up page | "Reading this page. It can take a minute or two." Then three students next to the picture. Names can contain mistakes: that is why you check | Students: nothing new yet. Audit: `ocr.uploaded`, `ocr.page_read` |
| OCR-03 | Compare every box with the page. Correct mistakes and press Save and Verify on two students | "2 of 3 students verified" and "To approve: 1 students still to verify." | - |
| OCR-04 | On the third student, type admission no GV-001 and press Save and Verify | "Student admission_no already exists: GV-001" (if Sarim exists). It is not verified | - |
| OCR-05 | Correct it to GV-403, Save and Verify | "3 of 3 students verified". Approve is on | - |
| OCR-06 | Change a box in a verified student without saving | Its green colour goes away; "To approve: Save your changes first." | - |
| OCR-07 | Save again, then press Approve Verified Students | "Approved, not saved yet". Boxes are locked | "Staged Batches" shows it as APPROVED |
| OCR-08 | Press Save to Student Records | "Saved 3 students." and "Saved to students" | Students: GV-401 to GV-403, placed from 2026-08-01, with date of birth and gender. Teaching Today lists them. Batch is COMMITTED |
| OCR-09 | Upload the page again. Press Add a missing student, then Remove on that one | An empty card is added, then removed | - |
| OCR-10 | Press Discard Scan, then Keep it. Then Discard Scan and Yes, delete this scan | First nothing changes; then the scan is gone from the list | Saved students stay |
| OCR-11 | Upload a text file renamed to .jpg | "name.jpg: The file's content does not match its name" | - |
| OCR-12 | Turn off the internet after upload and press Read remaining pages | The page is "(failed)" with a message such as "Groq could not be reached. Check the internet connection". The picture is kept; try again later | - |
| OCR-13 | As teacher | The page cannot be opened | - |

#### Limits to know (scanned register)
- With a free Groq plan only about 10 students can be read at a time. The page then tells you to upload smaller photos.
- Scans are kept for 7 days. After that: "This scan has expired. Upload it again". Students already saved are not affected.
- If a student or roll number was added elsewhere after approval, saving is refused with "Student records changed after approval. Correct the marked students, then approve again".
- A page that cannot be read can still be used: press Add a missing student and type the students by hand.

## Admissions (`/office/admissions`)
**Who can open it:** a school-wide role with students.manage or setup.manage: owner, principal, receptionist.

| Panel | Owner, principal | Receptionist |
|---|---|---|
| Website editor | Yes | No |
| Configure application form | Yes | No |
| Reception application | Yes | Yes |
| Application review | Yes | Yes |
| Download of an uploaded document | Yes | No (needs files.read) |
| Choose who approves admissions | Yes, until it is chosen | No |
| Enquiries | Yes | Yes |

**What must exist first:** nothing for enquiries. For the public page: a published website. For applications: an approver. For enrolling: year, class and section.
**What is on the page (in order):** the panels in the table above. All are closed except Enquiries. Click a title to open it.

The path of a new student: enquiry (optional), application, documents, assessment (optional), approval, admit and enrol.

### Panel: Website editor
Left: the form. Right: "Draft preview", which changes while you type.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Information | Large text | Yes | Up to 4000 characters. The first sentences (about 220 characters) go to the top of the site, the rest to "About our school" | see below |
| Facilities | Large text | No | Up to 2000 characters. One short line each (up to 70 letters) becomes a tile | see below |
| Fees | Large text | No | Up to 2000 characters. "Name: amount" lines become a table | see below |
| Notices | Large text | No | Up to 2000 characters. The first line is the heading of the notice board | see below |
| Contact | Large text | Yes | Up to 1000 characters. "Name: value" lines. A phone or email becomes a link | see below |
| Color | Text | Yes | # and six letters or digits (0-9, A-F). Default: the school colour, or #047857 | #047857 |

Text to paste:
```text
Information:
Green Valley School is a friendly school for Grade 6 and Grade 7. We teach in small classes. Every child is known by name.
We started in 2010. Our teachers help each child to read well, count well and speak with confidence.

Facilities:
Science lab
Library
Computer room
Playground

Fees:
Admission fee: PKR 10,000
Grade 6 monthly fee: PKR 5,000
Grade 7 monthly fee: PKR 6,000
Fees are due by the 10th of each month.

Notices:
Admissions are open for 2026-27
Office hours are 8 am to 2 pm

Contact:
Address: Main Road, Lahore
Phone: 0421234567
Email: office@example.com
```
Paste only the lines under each name. These amounts are only text on the website. They do not create fees.

**Buttons:** "Save draft" ("Draft saved"; visitors see no change). "Publish saved draft" ("Published"; off while there are unsaved changes or no draft). "View public site" (link, after the first publish).

### Panel: Configure application form
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Field name | Text | Yes | 1 to 100 characters. Different from every other field and document | Date of birth |
| Type | List | Yes | text (default), date, checkbox, dropdown | date |
| Options, one per line | Large text | Yes, only for dropdown | Up to 50 options, no empty line, also not at the end | Grade 6 / Grade 7 (two lines) |
| Required | Tick box | No | Off | Tick |
| Required documents, one per line | Large text | No | Up to 15 names | B-Form / Photo (two lines) |
| Days until review | Number | Yes | 1 to 180. Default 7 | 7 |

The first four repeat for each extra field (up to 40). Suggested set:
| Field name | Type | Options | Required |
|---|---|---|---|
| Date of birth | date | - | Tick |
| Class applying for | dropdown | Grade 6, Grade 7 | Tick |
| Father or guardian name | text | - | Tick |
| Previous school | text | - | No |

**Buttons:** "Add field"; "Remove" (removes that field); "Update live form" ("Form updated"). The form is live at once, also on the public page. Applications already sent keep the old questions.

### Panel: Reception application
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Applicant name | Text | Yes | 2 to 200 characters. This becomes the student's name | Noor Fatima |
| Phone | Phone | Yes | 7 to 15 digits; + ( ) - and spaces allowed | 03001112233 |
| Enquiry reference, if available | Text | No | The long reference of an enquiry. The phone must be the same as in that enquiry | leave empty (see APP-10) |
| (each field you configured; * = required) | as configured | as configured | Text up to 1000 characters. A date field named like "birth" does not accept a future date | 2014-04-15; Grade 7; Adeel Fatima; empty |
| Permission to send a missing-document reminder | Tick box | No | Off | Tick |

The panel also says "Review in 7 days" and "Upload after submission · B-Form, Photo".

**Buttons:** "Submit application" shows "Application recorded" and "Keep this private reference · ...". "Another application" opens an empty form.

### Panel: Application review
First use: the box "Choose who approves admissions" (owner or principal only).

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Approver | List | Yes | School owner (default), Principal | Principal |
| The approver may also approve applications they sent themselves. Tick this if one person does both jobs. | Tick box | No | Off | Leave off (tick it if you test alone) |

**Button:** "Save approver". This is the same rule as Approvals, "Approval rules", area "Admissions". Change it later there.

Each application is one line "name · status". Click it to see: application ID, phone, "Review by" date, answers, documents, what is missing, and the assessment.

| Status | Meaning | What you can do |
|---|---|---|
| submitted | New | Upload, assessment, send |
| pending | Waiting for the approver | Only the link "Review in Approvals" |
| returned | Sent back for correction | Correct and send again |
| rejected | Refused | Can be corrected and sent again |
| expired | Nobody decided within the time (72 hours) | Send again |
| approved | Accepted | Admit and enrol |
| admitted | A student exists | Nothing |

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (document name) · PDF, PNG or JPEG, up to 5 MB | File, one for each missing document | No, but all are needed before sending | PDF, PNG, JPG, JPEG; 5 MB each | a made-up picture |
| Schedule or change assessment in local time | Date and time | No | If set, the time must have passed and a result must be written before sending. Left empty, the old time stays | 2026-12-28, one hour from now |
| Assessment result or review note | Large text | Only with an assessment | Up to 1000 characters | Reads well. Maths good. |
| Admission number (only when approved) | Text | Yes | 1 to 64 characters, new in the school | GV-010 |
| Section (only when approved) | List | Yes | "campus · year · section". The class is not shown | Main Campus · 2026-27 · A |
| Roll number (only when approved) | Text | Yes | Up to 32 characters, unique in the section | 10 |
| Start date (only when approved) | Date | Yes | Inside the school year | 2026-12-29 |

**Buttons**
| Button | What it does |
|---|---|
| Refresh decisions | Loads the list again. Press it after a decision in Approvals |
| Choose files to upload / Upload 2 chosen documents | Uploads all chosen files. A result line shows for each: "B-Form · uploaded" |
| Download | Next to an approved document |
| Save assessment | "Assessment saved" |
| Send for approval | "Sent to approver". While it is off, "Not ready to send." and the reason show |
| Review in Approvals | Link to the Approvals page |
| Admit and enrol | "Enrolled". Makes the student and the placement together |
| First page / Next page | When there are more than 50 applications |

### Panel: Enquiries
Shows "N enquiries · N applied · N enrolled" and the list. Open "New call, visit or referral" to add one.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Source | List | Yes | call (default), visit, referral | visit |
| Name | Text | Yes | 2 to 200 characters | Adeel Fatima |
| Phone | Phone | Yes | 7 to 15 digits; + ( ) - and spaces allowed; up to 30 characters | 03001112233 |
| Message | Large text | Yes | Up to 1500 characters | Asked about Grade 7 admission. |
| Permission to call back | Tick box | No | Off. Without it no callback date can be set | Tick |

For each enquiry in the list ("name · phone · stage", stage is new, applied or enrolled; "· Repeat" when the same name and phone wrote more than once):
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Officer | List | No (yes with a callback) | "Unassigned" or a person who can manage students | Hina Raza |
| Next callback (or "No callback consent") | Date | No | Needs an officer. Off without consent or after enrolment | 2026-12-30 |

**Buttons:** "Send enquiry" ("Recorded · Private reference ..."); "Save follow-up" ("Assignment saved"); "My callbacks" (only those given to you with a date) and "All enquiries"; "First page", "Next page".

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| APP-01 | As owner, open Website editor, paste the texts, press Save draft | "Draft saved". The preview shows the site | The public address does not change yet. Audit: `website.draft` |
| APP-02 | Change Color to "green" and press Save draft | An error that says the text should match a pattern. Nothing is saved. Put #047857 back | - |
| APP-03 | Change one word without saving | "Publish saved draft" is off until you save | - |
| APP-04 | Save, then press Publish saved draft | "Published" and the link "View public site" | `/public/green-valley` opens. Audit: `website.publish` |
| APP-05 | Set up the application form with the suggested set, press Update live form | "Form updated" | Reception application and the public form show the new fields at once |
| APP-06 | Give a document the same name as a field and save | "Use unique, non-empty labels up to 100 characters" | - |
| APP-07 | Add a dropdown and leave an empty line after the last option | "Only dropdowns require choices" (it means: remove the empty line) | - |
| APP-08 | As receptionist, record the enquiry of Adeel Fatima. Copy the reference | "Recorded · Private reference ..." and the list shows it with stage new | Dashboards "Open Enquiries" goes up by 1 |
| APP-09 | Record it again with the same name and phone | Still one enquiry, with two messages and "· Repeat" | The number of enquiries does not change |
| APP-10 | Submit the application of Noor Fatima with that reference and the same phone 03001112233 | "Application recorded". The enquiry stage becomes applied | Dashboards "Pending Admissions" goes up by 1. Audit: `application.submitted` |
| APP-11 | Submit another application with the same reference but phone 03009998877 | "Invalid enquiry reference or phone" | - |
| APP-12 | Submit with phone "abcdefgh" | An error that says the text should match a pattern | - |
| APP-13 | Leave a required field empty | The browser asks for it | - |
| APP-14 | In the enquiry set a callback date but leave Officer on Unassigned | "A callback requires an owner and consent before enrolment" | - |
| APP-15 | Choose Officer Hina Raza and 2026-12-30, Save follow-up. As Hina press My callbacks | "Assignment saved"; the enquiry is in her list | - |
| APP-16 | Record an enquiry without the permission tick | "No callback consent"; the date is off | - |
| APP-17 | As owner, open Application review and save the approver | "Saved"; the box disappears | Approvals, Approval rules: Admissions |
| APP-18 | Open Noor's application without documents | "Not ready to send. Upload these first: B-Form, Photo." The button is off | - |
| APP-19 | Upload a text file renamed to .png for Photo | "Photo · not accepted: choose a real PDF, PNG or JPEG file" | The document is still missing |
| APP-20 | Choose a file over 5 MB | "... · not uploaded: the file is larger than 5 MB" | - |
| APP-21 | Upload two good files together | Two lines "· uploaded"; the missing line disappears | - |
| APP-22 | Set an assessment one hour from now, Save assessment | "Assessment saved". Sending is off: "The assessment is set for ..." | - |
| APP-23 | Change the time to a past time, write the result, save | Sending is possible | - |
| APP-24 | As receptionist, press Send for approval | "Sent to approver"; status pending | Approvals: "Admission of Noor Fatima" under "Waiting for you" for the principal |
| APP-25 | As principal, in Approvals press Send back for correction with a reason. Press Refresh decisions here | Status returned. The boxes are open again | Send it again |
| APP-26 | As principal, approve it. Press Refresh decisions | Status approved; the enrol form shows | Approvals: "Finished" |
| APP-27 | Enter admission number GV-001 and press Admit and enrol | "Admission number already exists in this school". No student | - |
| APP-28 | Enter 2028-01-01 as the start date | "Start date outside destination year". No student | - |
| APP-29 | Enter GV-010, the Grade 7 A section, roll 10, 2026-12-29 | "Enrolled"; status admitted; the enquiry is enrolled | Students: Noor Fatima, placed. Teaching Today from 29 December. "Pending Admissions" goes down by 1. If an active Admission fee rule exists in Fees & Finance for that class and date, a challan ADM-... is made |
| APP-30 | Reject another application in Approvals (a reason is needed) | Status rejected | "Pending Admissions" still counts it |
| APP-31 | As the person who sent it and also the approver, without the tick | - | Approvals: "You sent this, so someone else must approve it" |
| APP-32 | As receptionist, look for the Website editor and Configure application form | They are not there | - |
| APP-33 | As teacher or accountant, type the address | "Access Denied (403)" | - |

### Limits to know
- Admitting copies only the applicant's name. Date of birth, phone, father's name and documents stay in the application. Add the guardian on Guardians.
- The review shows an application ID, not the private reference the family received. Search with the name and phone.
- The lists are not in date order and have no search. A new item can be anywhere in the list.
- Grade 6 A and Grade 7 A look the same in the Section list. Check the student after enrolling.
- A receptionist sees "Download" but gets an error page, because downloading needs files.read.
- The reminder about missing documents does not reach the family at present. Nobody gets an SMS or email. The applicant is also not told about the decision. Call them.
- An application or enquiry cannot be deleted or edited. A rejected one stays.
- A published website cannot be taken offline on screen. You can only publish new text.
- No photo upload for the website.

## Public school website and application form (`/public/green-valley`)
The last part of the address is the short name of the school.

**Who can open it:** everyone, without signing in. Use a private window for testing.
**What must exist first:** the website must be published (APP-04) and the school must be active.
**What is on the page (in order):** top bar with the school name, links (About, Facilities, Fees, Admissions, Contact) and "Apply now"; welcome area with "Apply for admission" and "Ask a question"; notice board; "About our school"; "Facilities"; "Fees"; "Apply for admission" (steps and form); "Visit or contact us" (contact lines and message form); footer with "Sign in". A part you left empty does not show. On a phone a bar at the bottom has "Call school" and "Apply now".

### Form: Apply for admission
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Applicant name | Text | Yes | 2 to 200 characters | Web Applicant |
| Phone | Phone | Yes | 7 to 15 digits; + ( ) - and spaces allowed | 03004445566 |
| Enquiry reference, if available | Text | No | The reference from the message form. Same phone needed | leave empty |
| Date of birth * | Date | As configured | Not in the future | 2014-09-01 |
| Class applying for * | List | As configured | "Select…" and your options | Grade 7 |
| Father or guardian name * | Text | As configured | Up to 1000 characters | Web Father |
| Previous school | Text | As configured | Up to 1000 characters | leave empty |
| Permission to send a missing-document reminder | Tick box | No | Off | Tick |

The four middle fields are the suggested set. You see whatever you configured.

**Button:** "Submit application". Then "Application recorded", "Keep this private reference · ..." and the upload form:
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| B-Form · PDF, PNG or JPEG, up to 5 MB | File | No | 5 MB | a made-up picture |
| Photo · PDF, PNG or JPEG, up to 5 MB | File | No | 5 MB | a made-up picture |

**Buttons:** "Upload 2 chosen documents" (reads "Choose files to upload" when nothing is chosen); "Another application".

### Form: Send us a message
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Name | Text | Yes | 2 to 200 characters | Web Visitor |
| Phone | Phone | Yes | 7 to 15 digits; up to 30 characters | 03007778899 |
| Message | Large text | Yes | Up to 1500 characters | When can we visit the school? |
| Permission to call back | Tick box | No | Off | Tick |

**Button:** "Send enquiry" shows "Recorded · Private reference ...".

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| WEB-01 | Before publishing, open the address | "This school page is not available" and "Check the address, or ask the school whether its website is published yet." | - |
| WEB-02 | After publishing, open it in a private window | All parts with your text. The fees are a table, the facilities are tiles, phone and email are links. The browser tab shows the school name | - |
| WEB-03 | Open `/public/no-such-school` | The same "not available" page | - |
| WEB-04 | Save a new draft, but do not publish. Refresh the public page | The old text. After publishing: the new text | - |
| WEB-05 | Send a message | "Recorded · Private reference ..." | Admissions, Enquiries: Web Visitor, source web, stage new. Dashboards "Open Enquiries" goes up |
| WEB-06 | Send with phone 123 | The browser asks for more characters | - |
| WEB-07 | Submit the application form | "Application recorded" and a reference | Admissions, Application review: "Web Applicant · submitted". Dashboards "Pending Admissions" goes up |
| WEB-08 | Upload one document now | "B-Form · uploaded"; Photo is still open | In the review: B-Form · approved, Missing · Photo |
| WEB-09 | Close the page and open it again | There is no way back to the application to add Photo | The office uploads it in Application review |
| WEB-10 | Keep the public form open. As owner change the form in Admissions. Submit the open one | "Form changed. Reload and check the fields." | - |
| WEB-11 | Send more than 10 messages within 5 minutes | "Too many failed attempts. Try again later." It means: too many messages. Wait 5 minutes | - |
| WEB-12 | Open the page at phone width | Everything fits. The bottom bar shows "Call school" and "Apply now" | - |
| WEB-13 | Press "Sign in" in the footer | The normal sign-in page | - |

### Limits to know
- "approved" beside a document means only that the file passed the safety check. It is not a decision about the application.
- At most 10 submissions a minute from one internet address; each application and each document counts. Then: "Please wait before submitting again".
- The family cannot see the status of the application and gets no message. They must keep the reference and call the school.
- The website text shows as you wrote it. The words of the page itself (buttons, form labels) are in English only.


---

# Part 3. Daily school work

## Timetable (`/office/timetable`)
**Who can open it:** people with "setup.manage": owner and principal. The menu item is "Timetable" in the group Academics. Teacher, receptionist, accountant and parent do not see it. Typing the address shows "Access Denied (403)".

**What must exist first:** the school year, classes, sections and subjects (Guided Setup), and staff profiles (Teaching Today, "Create Staff Profile"). Better also: teaching assignments, because then the form can suggest the teacher.

**What is on the page:**
1. Heading "Timetable" and the text "Plan every section's week. Each teacher sees only their own lessons."
2. Four view buttons: "By section", "Whole school", "By teacher", "Periods and rooms". They appear only after at least one period and one room exist. Before that you see: "First add your periods and at least one room. Then you can fill in the timetable." and only the periods and rooms screen.
3. The week table: periods down the side, days (Monday to Saturday) or sections across. A gap of 10 minutes or more between two periods shows as "Break, 30 minutes".

How names look: Grade 7 section A is written "Grade 7, A". Its room, when made by the button, is "Grade 7, A room".

### Section: Periods (view "Periods and rooms")
Text under the heading: "The lesson times for the whole school. A gap between two periods is shown as a break."

This first form shows only while the school has no periods:

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| First period starts | Time | Yes | Default 08:00 | 08:00 |
| Minutes per period | Number | Yes | 10 to 180. Default 40 | 40 |
| Periods per day | Number | Yes | 1 to 14. Default 8 | 8 |
| Break after period | Number | Yes | 0 to 14. Default 4. 0 means no break | 4 |
| Break minutes | Number | Yes | 0 to 120. Default 30 | 30 |

**Buttons:** "Create periods" makes "Period 1", "Period 2" and so on. Under it: "The school day would end at 1:50 PM." (for the values above). If the day is too long: "These periods run past midnight." and the button is off.

After periods exist, each period is a row:

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Name | Text | Yes | 1 to 80 letters | Period 1 |
| Starts | Time | Yes | Must not overlap another period | 08:00 |
| Ends | Time | Yes | Must be after Starts | 08:40 |

**Buttons:** "Save" (works only after a change), "Delete" (deletes at once, no question).

Below the rows, to add one more period:

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| New period name | Text | Yes | Up to 80 letters | Period 9 |
| New period starts | Time | Yes | Must not overlap | 13:50 |
| New period ends | Time | Yes | After the start | 14:30 |

**Button:** "Add period".

### Section: Rooms (view "Periods and rooms")
Text: "Used to stop two classes being put in one room."

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Room name | Text | Yes | 1 to 80 letters, no two the same. Grey example text: "Science Lab" | Science Lab |

**Buttons:** "Create a room for each section" (shows while some section has no room of its own), "Add room", and "Delete" beside each room (deletes at once).

### Choosers above the week table
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Section (view "By section") | Choice | Yes | Sections of years that have not ended. First one is chosen | Grade 7, A |
| Day (view "Whole school") | Choice | Yes | Monday to Saturday. Default Monday | Monday |
| Teacher (view "By teacher") | Choice | Yes | Every active staff profile, also office staff | Sana Tariq |

In "By section" the page also says from which day to which day the lessons run, for example "Runs 28 Dec 2026 – 30 Jun 2027 (2026-27)".

### Form: Add lesson / Change lesson (small window)
Opens when you press "Add" in an empty box ("Add lesson") or press a lesson ("Change lesson"), in the views "By section" and "Whole school". The view "By teacher" is for reading only.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Subject | Choice | Yes | "Choose a subject", then all subjects | Mathematics |
| Teacher | Choice | Yes | "Choose a teacher", then all active staff. Assigned people have "(assigned)" after the name. Choosing the subject fills in the assigned teacher | Sana Tariq (assigned) |
| Room | Choice | Yes | "Choose a room". Filled in with the room last used by the section, or its own room | Grade 7, A room |
| Repeat on these days | Tick boxes | At least one | Monday to Saturday. The day you pressed is ticked. A day that already has a lesson shows "(filled)" and cannot be ticked. Only when adding | Monday to Friday |

**Buttons:** adding: "Cancel", "Save lesson". Changing: "Remove lesson" (then "Yes, remove it"), "Save lesson".

A warning appears if the teacher is not assigned: "[Name] is not assigned to this section for this subject. You can still save, but assign them in Teaching Today so they can take attendance." It does not stop you.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| TIM-01 | Sign in as Ayesha Khan (owner) or Kashif Ahmed. Open Timetable in a school with no periods. | The yellow text "First add your periods and at least one room..." and no view buttons. | |
| TIM-02 | Keep the default values. Press "Create periods". | Eight periods, "Period 1" 08:00 to 08:40 up to "Period 8" ending 13:50. | My Timetable uses the same times. |
| TIM-03 | Press "Create a room for each section". | One room per section, such as "Grade 7, A room". The button goes away. The four view buttons appear. | |
| TIM-04 | Room name: Science Lab. Press "Add room". Then add "Science Lab" again. | First time it is added. Second time: "A room with that name already exists". | |
| TIM-05 | New period name: Test, starts 08:10, ends 08:30. Press "Add period". | "These times overlap Period 1". Nothing is added. | |
| TIM-06 | New period name: Test, starts 15:00, ends 14:00. Press "Add period". | "Period end time must be after start time". | |
| TIM-07 | Add "Period 9", 13:50 to 14:30. Change its Name to "Extra period" and press "Save". Then press "Delete" on it. | It is added, renamed, then gone. | |
| TIM-08 | "By section", Section "Grade 7, A". Press "Add" at Monday, Period 1. Subject Mathematics, Teacher Sana Tariq, Room Grade 7, A room, tick Monday to Friday. "Save lesson". | "Timetable saved." The lesson is in five boxes. | My Timetable of Sana; "By teacher"; "Whole school". |
| TIM-09 | Section "Grade 7, B". Add at Monday, Period 2: English, Bilal Hussain, Grade 7, B room, Monday to Friday. | "Timetable saved." | My Timetable of Bilal. |
| TIM-10 | Teacher clash: Section "Grade 7, B", Monday, Period 1: Mathematics, Sana Tariq, Grade 7, B room, Monday only. | "Timetable clash: Sana Tariq is already teaching A on Monday, Period 1". (The message uses the short section name.) Nothing is saved. | |
| TIM-11 | Room clash: same box, but English, Bilal Hussain, Room "Grade 7, A room". | "Timetable clash: Grade 7, A room is already used by A on Monday, Period 1". | |
| TIM-12 | Same box: English, Bilal, Room "Grade 7, A room", tick Monday and Saturday. | Refused because of Monday. Saturday is not saved either: all days or none. | |
| TIM-13 | Press "Save lesson" with no subject chosen. | The browser asks you to choose. Nothing is saved. | |
| TIM-14 | Untick all days. | "Save lesson" is off. | |
| TIM-15 | Press the Friday lesson of Grade 7, A. Change Room to Science Lab. "Save lesson". | "Timetable saved." Only Friday changes. | Sana's My Timetable, Friday: Science Lab. |
| TIM-16 | Press the Friday lesson, "Remove lesson", then "Yes, remove it". | "Lesson removed." The box shows "Add". | Gone from Sana's My Timetable. |
| TIM-17 | In "Periods and rooms", delete Period 1 (it has lessons). | "This period has lessons, so it cannot be deleted". | |
| TIM-18 | Delete the room "Grade 7, A room". | "This room is in use, so it cannot be deleted". | |
| TIM-19 | "By teacher", Teacher Sana Tariq. | Her lessons with class and room. The boxes cannot be pressed. | |
| TIM-20 | Sign in as Sana (teacher), Hina (receptionist), Omar (accountant). Type the address `/office/timetable`. | "Access Denied (403)" for each. | |
| TIM-21 | Open Audit History after TIM-08, 15 and 16. | | Entries `timetable.slot.published`, `timetable.slot.changed`, `timetable.slot.removed`. Periods and rooms write no audit entry. |

### Limits to know
- A new lesson starts today (or on the first day of the school year, if that is later) and runs until the year ends. There is no date field.
- Changing a lesson changes it from today on. Earlier days keep the old lesson in the records.
- One set of period times for the whole school and for all days. There are no different Friday times and no Sunday column.
- To change the day or period of a lesson, remove it and add it again.
- There is no automatic timetable maker, no printing and no download on screen.
- A period or room that was used by a lesson in the past may still be "in use" after the lesson was removed.
- The timetable does not look at holidays.
- Parents do not see a timetable in their portal.
- A lesson in the timetable does not let the teacher take attendance. The teaching assignment on Teaching Today does that.
- Room size is not asked on screen.

---

## My Timetable (`/my-timetable`)
**Who can open it:** people who can take attendance but do not manage the school: teachers. The owner and principal do not have it in the menu (they use Timetable, view "By teacher"); the address shows them "Access Denied (403)". Receptionist and accountant also have no access.

**What must exist first:** a staff profile for the teacher, periods, and lessons in Timetable.

**What is on the page:** (reading only, no fields and no buttons)
1. A yellow note if lessons have not started: "This timetable starts on 1 Aug 2027." or "Some lessons below start on ... or later."
2. "Today, 28 Dec 2026": today's lessons with period, time, subject, class and room.
3. "Weekly timetable": the week, with today marked "(today)".

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| MYT-01 | Sign in as Sana Tariq. Open My Timetable. | "Today, 28 Dec 2026" shows Period 1, 8:00 AM – 8:40 AM, Mathematics, "Grade 7, A", "Grade 7, A room". The week shows her lessons only. | Same as Timetable, "By teacher". |
| MYT-02 | Sign in as Bilal Hussain. | Only the Grade 7 B English lessons. Nothing of Sana. | |
| MYT-03 | A teacher with a staff profile and no lessons. | "No lessons scheduled yet". | |
| MYT-04 | A teacher without a staff profile. | "Your staff profile is not set up yet". | |
| MYT-05 | The principal removes a lesson. The teacher reloads the page. | The lesson is gone. | |
| MYT-06 | Arrange Bilal as substitute for Sana (test STA-24). Look at Bilal's My Timetable. | It does NOT show the cover lesson. This is how it works now. | Only on Staff Attendance & Leave, tab Substitutes. |
| MYT-07 | As principal, type `/my-timetable`. | "Access Denied (403)". | |

### Limits to know
- Substitute lessons are not shown here. Tell the substitute yourself.
- It shows lessons also on holidays and on days when the teacher has leave.
- On a day without lessons: "You have no lessons today."

---

## Teaching Today (`/teach`)
Staff need attendance submission, attendance correction, setup management or staff management access.

| Person | What they get |
|---|---|
| Owner, principal | Everything. The register and homework list every section of the school. The forms "Create Staff Profile" and "Assign Teacher to Section" (need "staff.manage"). |
| Teacher | Own assigned classes, register and homework for those classes. |
| Receptionist, accountant | No Teaching Today menu or direct access unless granted one of those permissions. Check that My Messages still opens. |
| Parent | No access. |

**What must exist first:** campus, year, classes, sections, subjects (Guided Setup); staff who accepted their invitation (Roles & Access); students enrolled in the section with a start date on or before the register date.

**What is on the page, in order:**
1. "Today's Assigned Classes" with today's date and the button "Refresh Classes".
2. Notes, only when they apply: "You have a new message from the school" (button "Open My Messages"), "Your December 2026 payslip is ready" (button "Open My Payslips"), "Leave" (button "Open My Leave", for people with a staff profile).
3. Cards of your classes: class, section, code, campus, and "Subject: Mathematics" or "Class Teacher (Daily)".
4. "Create Staff Profile" and "Assign Teacher to Section" (owner and principal only).
5. "Daily Attendance Register".
6. "Homework Diary & Completion".

### Form: Create Staff Profile
Text: "Directory omits private payroll fields." The boxes have no label above them; the grey text inside is given here.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Staff membership... | Choice | Yes | Staff who belong to the school, as "Name (role)". Each active role appears once. Owners are not in the list | Sana Tariq (Teacher) |
| All Campuses | Choice | No | "All Campuses" or one campus | Main Campus |
| EMP-001 (employee code) | Text | Yes | 1 to 50 letters, unique in the school | EMP-002 |
| Full Name | Text | Yes | 2 to 200 letters | Sana Tariq |
| Designation | Text | Yes | 2 to 120 letters. Default "Teacher" | Teacher |

**Button:** "Save Staff Profile".

Suggested profiles: Kashif Ahmed EMP-001 Principal; Sana Tariq EMP-002 Teacher; Bilal Hussain EMP-003 Teacher; Hina Raza EMP-004 Receptionist; Omar Farooq EMP-005 Accountant. If a staff import already made them, skip this form.

A staff profile is needed for: My Leave, My Payslips, staff attendance, salaries, the timetable, teaching assignments and PTM times. The role alone is not enough.

### Form: Assign Teacher to Section
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Staff profile... | Choice | Yes | "Name (code)" | Sana Tariq (EMP-002) |
| Section... | Choice | Yes | "Section (section code)". The class is not written, so look at the code | A (the code of Grade 7 A) |
| Class Teacher (All Subjects) | Choice | No | That option, or one subject as "Mathematics (MATH)" | Mathematics (MATH) |
| (date box, no label: first day of the assignment) | Date | Yes | Default 1 April 2026. The teacher can open the register only from this day on | 2026-08-01 |

**Buttons:** "Assign Class"; and "Revoke" beside each active assignment in the list below.

The list below shows a long ID, "from [date]" and "(active)" or "(revoked)". It does not show the teacher's or class's name.

### Section: Daily Attendance Register
Text: "Confirm roster, mark all present, record exceptions, and submit once." A small label shows "Online" or "Offline".

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (class chooser, no label) | Choice | Yes | "Select class...", then for example "Grade 7 - A". The first class is chosen | Grade 7 - A |
| (date box, no label) | Date | Yes | Default today. Past and future dates are accepted | 2026-12-28 |
| Status (one row per pupil) | Five buttons | Yes, for every pupil | P Present, A Absent, L Late, LV Leave, H Half Day | Sarim: P. Zara: A |
| Late (min) | Number | No | Only when L is chosen. 0 to 600. May stay empty | 20 |
| Correction reason... | Text | For a correction | 2 to 300 letters. Only after the register was submitted | Zara came at 9, register was wrong |

**Buttons:**
- "Mark All Present": gives P to every pupil who has no mark yet. It does not change marks already chosen.
- "Submit Register": works when no pupil is unmarked. Offline its text is "Save Offline (Pending)".
- "Submit Correction": replaces the two buttons above after the register was submitted.
- "Approve Offline Device": marks this browser as your own device, so a small class list may be kept on it for 24 hours.
- "Shared-Device Mode": for a computer used by several people. No class list is kept.
- "Sync Now" and "Discard": in the yellow box "Offline Queue", which shows only when registers are waiting on this device.

**The line above the table:** "State: OPEN • Roster v2 • Unmarked: 2 • Late cutoff: 15 min".

| State | Meaning |
|---|---|
| OPEN | Not submitted yet. |
| CONFIRMED | Submitted. Counted, and parents can see it. |
| SUBMITTED | Submitted while "Notify guardians on register submission" was OFF in Guided Setup. Not counted in the overview or monthly report, and parents do not see it. |
| CORRECTED | Changed after it was submitted. Counted. |

**Lock and correction rules**
- One register per class per day. After it was submitted it is never submitted again; only corrected.
- Every pupil enrolled on that day must have a mark.
- With no rule for "Attendance changes" in Approvals, a correction is used at once, also when a teacher sends it.
- With an active rule for "Attendance changes", every correction waits for approval, also one from the principal or owner.
- There is no time limit for corrections.
- A teacher can open only assigned classes. Owner and principal can open all.

**Device mode text:** "Not Enrolled", "Approved Personal Device (Minimum Roster Cached)" or "Shared Device (No Offline Cache)".

**Pupil on approved leave:** the row says "Approved leave: [reason]" and LV is already chosen. You can change it.

"Revision History" under the table lists each version with its action and time: CONFIRMED, CORRECTED, PENDING_APPROVAL, REJECTED.

### Section: Homework Diary & Completion
Text: "Publish tasks to frozen class rosters (including absent pupils) and track physical notebook outcomes."

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (class chooser, no label) | Choice | Yes | "Select class...", then your classes | Grade 7 - A |
| Homework title | Text | Yes | 2 to 200 letters | Exercise 5.2 |
| Start date | Date | Yes | Default today | 2026-12-28 |
| End date (due) | Date | Yes | Same day as the start, or later. Default today | 2026-12-30 |
| Instructions... | Text | Yes | 2 to 4000 letters | Solve questions 1 to 10 in your notebook |

**Buttons:** "Publish Homework". Press a homework in the list to see its pupils. For each pupil: "Completed", "Late", "Incomplete", "Exempt". Before any mark the pupil shows "(unreviewed)".

### Tests
**Staff profiles, assignments and the class cards**

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| ATT-01 | As principal, create the profile of Sana: values in the table above. | "Staff profile created." | Timetable (Teacher list), Staff Attendance & Leave, Payroll (Staff member list). Sana gets My Leave and My Payslips in her menu after a reload. |
| ATT-02 | Create a second profile with the code EMP-002, or for Sana again. | "Duplicate employee code, existing profile for membership, or invalid campus". | |
| ATT-03 | Assign Sana to section A of Grade 7, Mathematics, from 2026-08-01. Assign Bilal to section B, English. | "Teaching assignment created." A new line "(active)" in the list. | Sana's Teaching Today shows a card "Grade 7 — A". Timetable shows "(assigned)". |
| ATT-04 | Sign in as Sana. | One card with "Subject: Mathematics". No staff forms. | |
| ATT-05 | Sign in as a teacher without an assignment. | "No classes assigned for today. Unassigned teachers receive no pupil rosters." | |
| ATT-06 | As principal, make a test assignment and press "Revoke" on it. | "Assignment revoked." The line says "(revoked)". | The card disappears for the teacher, and the register refuses: "Not assigned to this section". |
| ATT-07 | Assign a teacher from tomorrow's date. | Saved. Today the teacher does not see the class. | Tomorrow it appears. |

**Attendance**

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| ATT-08 | As Sana, choose "Grade 7 - A", date 2026-12-28. | Two pupils: roll 1 Sarim Khan, roll 2 Zara Ali. "State: OPEN", "Unmarked: 2". "Submit Register" is off. | |
| ATT-09 | Press A for Zara, then "Mark All Present". | Sarim gets P. Zara stays A. "Unmarked: 0". | |
| ATT-10 | Press "Submit Register". | "Register confirmed (v1): 1 absence event(s)." State CONFIRMED. The button is now "Submit Correction". | Principal Overview: Grade 7 - A under "Submitted Registers" with P:1 A:1. Dashboards: "Present Today" goes up by 1. Monthly report. Students, "Class history and changes": "2026-12-28 · P". Parent portal, Attendance (for a verified parent who may see attendance). Audit History: `attendance.confirmed`. |
| ATT-11 | Open the same class and date in two browser windows while it is OPEN (use another date, such as 2026-12-24). Submit in the first, then in the second. | Second window: "Refresh the class and review changed rows." No double register. | |
| ATT-12 | On the submitted register of 2026-12-28, choose L for Zara, Late (min) 20. Leave the reason empty. | "Submit Correction" is off. | |
| ATT-13 | No approval rule for "Attendance changes". Reason: "Zara came late". Press "Submit Correction". | "Correction applied (v2)." State CORRECTED. Revision History has a CORRECTED line with the reason. | Principal Overview: "corrected v2", P:1 L:1. Parent of Zara sees "Late, 20 min late". |
| ATT-14 | Type a reason but change no mark. "Submit Correction". | "Change at least one pupil mark before submitting a correction". | |
| ATT-15 | Reason with one letter, with a changed mark. | "String should have at least 2 characters". | |
| ATT-16 | Late (min): 700, then submit. | "Input should be less than or equal to 600". | |
| ATT-17 | In Approvals, "Approval rules": "What needs approval" = Attendance changes, "Number of approvals" = One person approves, "Approver" = Principal, "Save rule". As Sana correct Zara to P, reason "Second check". | "Correction submitted for supervisor approval." The state and version do not change. Revision History: PENDING_APPROVAL. | Principal Overview, "Pending Corrections" 1. Approvals, "Waiting for you" of Kashif. |
| ATT-18 | Send another correction for Zara while the first waits. | "A correction for one of these students is already waiting for approval". | |
| ATT-19 | Kashif approves (Approvals or Principal Overview). Sana reloads. | Zara is P, the version is one higher, state CORRECTED. | Monthly report and parent portal change too. |
| ATT-20 | Repeat, but Kashif presses "Reject" in Approvals with a reason. | Register unchanged. Revision History: REJECTED. | Approvals, tab "Finished". |
| ATT-21 | Pupil leave: Imran Khan asks for leave for Sarim for 2026-12-29 in the parent portal, and the school approves it in Approvals. Sana opens 2026-12-29. | Sarim shows "Approved leave: ..." and LV is already chosen. | |
| ATT-22 | Choose a date before the pupils were enrolled. | "No pupils to mark" with an explanation. | |
| ATT-23 | As Hina or Omar, open Teaching Today. | No classes: "Select an assigned section to open the register." | |
| ATT-24 | As principal, open "Grade 7 - B" and submit it (Hamza P). | Works, although the principal is not assigned. | Principal Overview shows both classes. |
| ATT-25 | In Guided Setup switch OFF "Notify guardians on register submission" and save. Submit a register for another date. | "Register submitted (v1): 0 absence event(s)." State SUBMITTED. | Principal Overview lists it under "Submitted Registers", but "Register Completion" does not count it. The monthly report and parent portal do not show it. Switch the setting ON again afterwards. |

**Offline**

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| ATT-26 | Press "Approve Offline Device". | "Device approved for minimum-roster offline attendance." Device Mode: "Approved Personal Device (Minimum Roster Cached)". | Audit History: `device.enrolled`. |
| ATT-27 | Press "Shared-Device Mode". | "Shared-device mode enabled: no roster will be cached locally." | Then approve the device again for the next test. |
| ATT-28 | Open a register that is OPEN. Turn the internet off (browser F12, Network, Offline). The label must say "Offline". Mark all, press "Save Offline (Pending)". | It should say "Saved to offline queue (pending sync — not yet sent)." and show "Offline Queue (1 pending/paused)". See the limit below: reading the code shows that it probably stays on "Saving..." instead. Write down what you see. | Nothing in Principal Overview yet. |
| ATT-29 | Without closing the page, turn the internet on again. | The register is sent and becomes CONFIRMED. | Principal Overview. |
| ATT-30 | If a line in the queue says CONFLICT, because someone else submitted the same register. | The reason is shown. "Discard" removes the line. It is never sent again by itself. | |
| ATT-31 | As Omar (accountant), press "Approve Offline Device". | "Permission denied: attendance.submit". | |

**Homework**

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| HOM-01 | As Sana, enter the homework from the table. "Publish Homework". | "Published homework to 2 enrolled pupil(s)." It opens in the list with "published • v1 • 2 pupils". Absent pupils also get it. | Parent portal, Homework, "To do", and the parent's calendar as "Homework Due: Exercise 5.2". Audit History: `homework.created`. |
| HOM-02 | Leave the title or instructions empty. | "Publish Homework" is off. | |
| HOM-03 | Title with one letter. | "String should have at least 2 characters". | |
| HOM-04 | Set Start date to a day after the End date. | The End date moves to the same day. If you then type an earlier End date: "The end date must be on or after the start date." and the button is off. | |
| HOM-05 | Choose a class without pupils (for example Grade 6 A, as principal). | "No students are enrolled in this class today or on the due date, so nobody would receive this homework." | |
| HOM-06 | Press the homework. Sarim "Completed", Zara "Incomplete". | The chosen button turns green and the status in brackets changes. | Parent of Sarim: status "Completed", now under "Earlier". Planning & Support uses it in the weekly report. |
| HOM-07 | Press another status for the same pupil. | It is replaced at once. No reason is asked. | Parent portal. |
| HOM-08 | Sign in as Bilal and look at the homework list. | Sana's homework is also in the list, without the class name. This is how it works now. | |
| HOM-09 | As Omar or Hina. | No class to choose, the button is off, the list is empty. | |

### Limits to know
- **Offline saving is doubtful.** The page waits for the internet before it saves to the offline queue. Do not close the page while offline, or the marks can be lost. Changing the class while offline may show nothing.
- Attendance can be submitted for a future date and for a holiday. The page does not stop it.
- "Late cutoff" is only shown. It does not change L into A.
- A new pupil enrolled after the register was submitted cannot be added to that day.
- There is no field for a reason per pupil. If a pupil on approved leave is changed to P, the leave reason stays with the mark and the parent can see it.
- After a correction was sent for approval, the table may still show your new choice until you reload. The register itself is unchanged.
- With **Notify guardians on register submission** enabled, confirmed absences appear automatically in the linked child’s portal messages. No SMS, WhatsApp or email is sent.
- Staff profiles cannot be edited, stopped or deleted on screen. The same assignment can be saved twice.
- An assignment has no last-day field. Use "Revoke".
- Homework has no edit, cancel or delete button, no subject, no marks, no comment and no file upload on screen.
- A substitute teacher does not get the register of the covered class.
- The register covers the whole day. There is no register per period.

---

## My Leave (`/my-leave`)
**Who can open it:** every person who has a staff profile, whatever the role. Without a profile the menu item is missing and the address shows "Access Denied (403)".

**What must exist first:** a staff profile. For a decision: a rule for "Leave" in Approvals, tab "Approval rules".

**What is on the page:**
1. Three cards: "Casual left in 2026", "Sick left in 2026", "Earned left in 2026". Each starts with 12 and "0 of 12 used".
2. "Ask for leave".
3. "Leave history".

### Form: Ask for leave
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Type of leave | Choice | Yes | Casual (default), Sick, Earned, Unpaid | Casual |
| First day | Date | Yes | Default today. A past date is accepted | 2026-12-29 |
| Last day | Date | Yes | Same day or later. Moves with First day | 2026-12-29 |
| Reason | Text | Yes | 3 to 300 letters | Family wedding |

**Button:** "Send request for 1 day" (the number changes with the dates).

### Section: Leave history
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Filter (no label) | Choice | No | All, Waiting, Approved, Rejected, Withdrawn. Shows when there is a request | All |

**Buttons on a waiting request:** "Withdraw request"; "Send again" (when the time to decide ran out, or the rule was changed).
**Statuses:** "Waiting for approval", "Approved", "Rejected", "Withdrawn", "Not decided in time".

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| LEA-01 | As principal or owner: Approvals, "Approval rules". What needs approval: Leave. Number of approvals: One person approves. Approver: Principal. "Save rule". | "Rule saved." | |
| LEA-02 | As Sana, send the request in the table. | "Sent. You can follow it below." Status "Waiting for approval", "Waiting for the Principal (Kashif Ahmed)". The balance does not change yet. | Approvals of Kashif: "Casual leave for Sana Tariq". Staff Attendance & Leave, tab Leave, "Waiting for approval". Sana's Teaching Today: the "Leave" note. |
| LEA-03 | Send another request for the same date. | "Leave for some of these dates is already waiting for approval". | |
| LEA-04 | Type Casual, First day 2026-12-29, Last day 2027-01-10. | "This is 13 days, but only 12 casual days are left. Choose fewer days or unpaid leave." The button is off. | |
| LEA-05 | Same dates with type Unpaid. Do not send. | No warning. The button works. | |
| LEA-06 | Reason: "ok". | The button is off (3 letters needed). | |
| LEA-07 | Kashif opens Approvals and presses "Approve" on Sana's request. Sana opens My Leave. | "Approved", "Approved by Kashif Ahmed (Principal)". "Casual left in 2026" is 11, "1 of 12 used". | Tab Leave: "Upcoming approved leave". Tab Leave Balances. Tab Substitutes on 2026-12-29. Tab Attendance on that day: "Approved casual leave". |
| LEA-08 | Sana asks again for 2026-12-29. | "Leave for some of these dates is already approved". | |
| LEA-09 | Sana asks for Sick leave on 2027-01-05. Kashif presses "Reject", writes a reason, "Reject". | "Rejected" with the reason in quotes. The balance is unchanged. | Approvals, "Finished". Tab Leave, "Earlier and closed requests". |
| LEA-10 | Sana asks for 2027-01-06, then presses "Withdraw request". | "Withdrawn". It is withdrawn at once, without a question. | Approvals: "Withdrawn", under "Finished". |
| LEA-11 | Choose a First day in January 2027. | The cards change to "left in 2027". | |
| LEA-12 | Turn off the Leave rule in Approvals, then send a request. | "The school has not chosen who approves leave yet. Your request is saved." | Approvals: "Leave: 1 waiting, but nobody is chosen to approve them yet." After a rule is saved, it can be decided. |
| LEA-13 | Kashif asks for his own leave. The rule has the approver Principal and he is the only one. | "Nobody can decide this under the school's present rule. The rule is changed under Approvals, Approval rules." | In Approvals he cannot approve it: "This is for you, so someone else must approve it". |
| LEA-14 | Bilal asks for Unpaid leave on 2026-12-30, and it is approved. | "Approved". No card changes, because unpaid leave has no limit. | Payroll for 2026-12: one unpaid day. See PAY-MY-02. |

### Limits to know
- Every calendar day counts, also weekends and holidays.
- All days are counted in the year of the first day.
- Requests that wait are not taken off the balance. Two waiting requests can together be more than 12; the second then fails when it is approved: "Insufficient staff leave balance".
- 12 days per type is fixed. There is no screen to change it.
- An approved leave cannot be cancelled on any screen, neither by the person nor by the principal.
- No half days and no attached papers. No email is sent about the decision.

---

## My Payslips (`/my-payslips`)
**Who can open it:** every person with a staff profile. Each sees only their own payslips.

**What must exist first:** a saved salary, and a month that was prepared and approved in Payroll.

**What is on the page:** one card per approved or historical month, newest first. There are no fields. Each card has the month, "Posted on ...", "Net pay", and the lines "Basic salary", "Allowances", "Deductions", and "Unpaid leave (1 day)" when there is any.

**Button:** "Download payslip PDF".

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| PAY-MY-01 | As Bilal, before any payroll was approved. | "No payslips yet. A payslip appears here after the school approves payroll." | |
| PAY-MY-02 | First do LEA-14. As owner, in Payroll save for Bilal: Basic salary (PKR) 50000, Allowances (PKR) 5000, Deductions (PKR) 1000. Prepare 2026-12. Bilal looks before approval. | Still nothing. A prepared month is not visible to staff. | |
| PAY-MY-03 | The owner presses "Approve Payroll". Bilal opens the page. | "December 2026". Basic salary PKR 50,000. Allowances PKR 5,000. Deductions - PKR 1,000. Unpaid leave (1 day) - PKR 1,666.66. Net pay PKR 52,333.34. | Bilal's Teaching Today: "Your December 2026 payslip is ready", without the amount. The cashbook changes only on payment. |
| PAY-MY-04 | Press "Download payslip PDF". | The file "payslip-2026-12.pdf" with the same numbers. | |
| PAY-MY-05 | Sign in as Sana, who has no salary in that month. | She does not see Bilal's payslip. | |
| PAY-MY-06 | As a person without a staff profile, type `/my-payslips`. | "Access Denied (403)". | |

### Limits to know
- One unpaid day costs the basic salary divided by 30.
- All unpaid days of one leave are taken in the month in which the leave starts.
- Absent marks in staff attendance do not lower the salary. Only approved unpaid leave does.
- The note on Teaching Today stays; it cannot be closed.

---

## My Messages (`/my-messages`)
**Who can open it:** staff who do not manage the school: teacher, receptionist, accountant. The owner and principal read theirs on Notifications, under "Messages to you". Parents read theirs in the parent portal.

**What must exist first:** a message to staff, sent from Notifications.

**What is on the page:** a list, newest first: date and time, a "New" mark, subject (if any) and text. There are no fields and no buttons.

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| MSG-MY-01 | As Sana, before any message. | "No messages yet. When the school writes to you, it appears here." | |
| MSG-MY-02 | The principal writes to all staff on Notifications. Sana opens Teaching Today. | "You have a new message from the school" with "Open My Messages". The text of the message is not shown there. | |
| MSG-MY-03 | Press "Open My Messages". | The message with the mark "New". | |
| MSG-MY-04 | Leave the page and come back. | The message is there without "New". | The note on Teaching Today is gone. |
| MSG-MY-05 | The principal writes only to Bilal. | Sana does not see it. Bilal does. | |
| MSG-MY-06 | As principal, type `/my-messages`. | "Access Denied (403)". | The principal's own messages are on Notifications. |

### Limits to know
- Opening the page marks everything as read.
- You cannot reply, delete or search. The newest 50 are shown.
- The page looks for new messages every minute.

---

## Staff Attendance & Leave (`/office/staff-ops`)
**Who can open it:** people with "staff.read" or "staff.manage": owner and principal. Teacher, receptionist, accountant and parent cannot.

| Action | Permission needed |
|---|---|
| See all four tabs | staff.read |
| Mark attendance, request leave for others, assign or remove a substitute | staff.manage |
| Correct a saved mark | attendance.correct |

Someone who has the role for one campus only sees the staff of that campus and staff without a campus.

**What must exist first:** staff profiles. For leave: the approval rule from LEA-01. For substitutes: the timetable.

**What is on the page:** the text "Mark who came, follow leave, and arrange substitutes." and four tabs: "Attendance", "Leave", "Leave Balances", "Substitutes". The open tab is kept in the address, for example `?tab=leave`. Messages appear at the top of the screen and go away after 8 seconds; errors stay until you close them.

### Tab: Attendance
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Attendance date | Date | Yes | Default today. The calendar stops at today; past days are allowed | 2026-12-28 |
| Mark for each person | Buttons | No; people without a mark are left out | Present, Late, Absent. "On leave" only for a person with approved leave that day, and then it is already chosen | Sana Present, Hina Late, Bilal Absent |

**Buttons:** "Mark the other 3 present" (everyone you have not marked), "Save attendance for 5 people". On a saved mark: "Correct".

A line of totals: "Present 0, Late 0, Absent 0, On leave 0, not marked 5".

**Form after "Correct":**

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Correct mark for [name] | Choice | Yes | Present, Late, Absent; On leave only with approved leave. Must be different from the saved mark | Late |
| Reason for the correction | Text | Yes | 3 to 300 letters | He came at 9:00 |

**Buttons:** "Save", "Close".

### Tab: Leave
Text: "Staff ask for their own leave on My Leave." with a link. Then three lists:
- "Waiting for approval", each with "Waiting for the Principal (...)", and the link "Decide in Approvals".
- "Upcoming approved leave": "Planned days off. They count as attendance only once the day is marked." The mark is "Approved", or "On leave now".
- "Earlier and closed requests (n)": press to open. Marks: "Taken", "Rejected", "Cancelled".

**Button:** "Request Leave on Behalf of Staff" (staff.manage). It opens this form with the text "For someone who cannot ask themselves. Staff normally ask on their own My Leave page.":

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Staff member | Choice | Yes | "Choose a person", then "Name (designation)" | Bilal Hussain (Teacher) |
| Type of leave | Choice | Yes | Casual (default), Sick, Earned, Unpaid | Sick |
| First day | Date | Yes | Default today. Past dates are accepted | 2026-12-28 |
| Last day | Date | Yes | Same day or later | 2026-12-28 |
| Reason | Text | Yes | 3 to 300 letters | Fever, he phoned in the morning |

After a person is chosen: "12 sick days left in 2026."
**Buttons:** "Send for approval"; the cross closes the window.

### Tab: Leave Balances
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Year | Choice | Yes | Last year, this year (default), next year | 2026 |

A table: "Staff member", "Casual left", "Sick left", "Earned left", each with "1 of 12 used". Reading only.

### Tab: Substitutes
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Date | Date | Yes | Default today. Substitutes can be assigned for today and later | 2026-12-29 |
| Substitute chooser (no label, beside each lesson) | Choice | To assign | "Choose a free teacher", then staff who have no lesson and no cover in that period and are not away | Bilal Hussain (Teacher) |

The page lists "Lessons of teachers who are marked absent or have approved leave on this day." Below is "Substitutes arranged from today".
**Buttons:** "Assign", and "Remove" beside an arranged substitute.

### Tests
**Attendance**

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| STA-01 | As Kashif, open the page. | Tab Attendance, today, all active staff by name and designation. | |
| STA-02 | Mark Bilal Absent and Hina Late. Press "Mark the other 3 present" (the number depends on your staff). | The others get Present. Bilal and Hina keep their marks. Nothing is saved yet. | |
| STA-03 | Press "Save attendance for 5 people". | "Attendance saved for 5 people." Saved marks are shown with "Correct". The totals change. | Audit History: `staff_ops.attendance.recorded`. Substitutes, today: Bilal's lessons are listed. |
| STA-04 | On another past day (2026-12-24) mark only Sana and save. | "Attendance saved for 1 person." The others are still not marked and can be saved later. | |
| STA-05 | Choose marks for one day, look at another day without saving, and go back. | Your choices are still there. (A page reload loses them.) | |
| STA-06 | Press "Correct" for Hina. Choose Present, leave the reason empty. | "Save" is off. | |
| STA-07 | Reason: "Clock was wrong". "Save". | "Attendance corrected." Present, and "Corrected: Clock was wrong". | Audit History: `staff_ops.attendance.corrected`, with the old and new mark. |
| STA-08 | Look for "On leave" for a person without approved leave. | It is not offered. | |
| STA-09 | Open the same day in two windows. Mark and save Omar as Present in one (use a past day), then as Absent in the other. | "Already marked differently: Omar Farooq. Correct the saved mark instead". | |
| STA-10 | Try to choose tomorrow in the calendar. If you type a future date with the keyboard: | The calendar does not allow it. When typed: "This day has not come yet. You can see who has approved leave, but attendance is marked on the day." People show "Not yet" or "Leave planned". | |

**Leave**

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| STA-11 | Tab Leave, "Request Leave on Behalf of Staff". Send the values in the table for Bilal, who is marked Absent today. | "Leave request sent. It is decided on the Approvals page." The window closes. It is under "Waiting for approval". | Approvals. Bilal's My Leave. |
| STA-12 | Kashif sent it himself. He opens Approvals. | He cannot approve: "You sent this, so someone else must approve it". To go on, let someone else send or approve, or tick "An approver may also approve what they sent themselves..." in a new Leave rule and then press "Move to the new approval rule" on the request. | |
| STA-13 | The leave is approved. Open tab Attendance, today. | Bilal's mark changed from Absent to "On leave", with "Corrected: Leave was approved for this day". | |
| STA-14 | Tab Leave Balances, Year 2026. | Bilal: Sick left 11, "1 of 12 used". | Bilal's My Leave shows the same. |
| STA-15 | Tab Leave after LEA-07. | Sana's leave of 29 Dec is under "Upcoming approved leave", not in attendance. | Tab Attendance shows no saved mark for her on that day until someone saves it. |
| STA-16 | In the form choose Casual, 13 days (2026-12-31 to 2027-01-12), for Hina. | "12 casual days left in 2026. This is 13 days. Choose fewer days or unpaid leave." "Send for approval" is off. | |
| STA-17 | Send leave for someone for a date that already has a request. | "Leave for some of these dates is already waiting for approval" (or "already approved"). | |
| STA-18 | Close the form with the cross. | Nothing is sent. | |
| STA-19 | Leave Balances, choose 2027. | 12 left for all types, unless leave starting in 2027 was approved. | |

**Substitutes**

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| STA-20 | Tab Substitutes, a day on which nobody is away. | "No lesson needs a substitute on this day." | |
| STA-21 | Date 2026-12-29 (Tuesday; Sana has approved leave). | "Period 1 (08:00 to 08:40), Grade 7 - A", "Mathematics. Sana Tariq is on leave." | |
| STA-22 | Open the chooser. | Bilal is in the list (his lesson is in Period 2). Sana is not. | |
| STA-23 | Give Bilal a lesson in Period 1 on Tuesday in Timetable, then look again. | Bilal is no longer in the list. Remove that lesson afterwards. If nobody is free: "No teacher is free in this period." | |
| STA-24 | Choose Bilal, press "Assign". | "Substitute assigned. Please let them know." The lesson says "Covered by Bilal Hussain". Below: "Bilal Hussain for Sana Tariq". | Audit History: `timetable.cover.assigned`. NOT on Bilal's My Timetable or Teaching Today, and no message is sent. |
| STA-25 | Press "Remove" beside it. | "Substitute removed." The lesson needs a substitute again. | Audit History: `timetable.cover.cancelled`. |
| STA-26 | Choose a past date with an absent teacher. | The lesson shows "No substitute" and cannot be assigned. | |
| STA-27 | On 29 December mark Sana Present although she had leave. | Her lessons are no longer in the list: the real attendance is stronger than the plan. | |

**Permissions**

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| STA-28 | As Sana, Hina and Omar: look at the menu and type `/office/staff-ops`. | No menu item. "Access Denied (403)". | |
| STA-29 | Optional: make a role with only "staff.read" in Roles & Access and give it to a test person. | All four tabs can be read. No mark buttons, no "Correct", no "Request Leave on Behalf of Staff", no "Assign" or "Remove". | |

### Limits to know
- A saved mark cannot be deleted, only corrected.
- There is no monthly staff attendance report, no download, and no field for the time of arrival.
- Marks do not change salaries.
- Staff cannot see their own attendance on any screen.
- The page does not know holidays. You can mark staff on a holiday, and lessons on a holiday are listed for a substitute.
- The chooser for substitutes offers all active staff, also office staff.
- A substitute cannot open the class register because of the cover. Assign the class on Teaching Today if needed.
- There is no button to cancel an approved leave. If the person comes anyway, mark them Present; the leave day is still counted as used.
- If a leave or absence changes after a substitute was arranged, the substitute stays until you press "Remove".

---

## Principal Overview (`/principal`)
**Who can open it:** people with "attendance.correct" or "setup.manage": owner and principal.

**What must exist first:** sections, enrolled pupils, and registers from Teaching Today.

**What is on the page:** date box, three cards, "Unsubmitted Classes", "Submitted Registers", "Decisions Awaiting Approval (Corrections)", "Monthly Register Report & Exports".

### Fields
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (date box at the top, no label) | Date | Yes | Default today | 2026-12-28 |
| (section chooser of the monthly report, no label) | Choice | Yes | "Select section...", then "Section (code)". The class is not written | A (the code of Grade 7 A) |
| (month box, no label) | Month | Yes | Default this month | December 2026 |
| (small number box, no label: how many absences count as repeated) | Number | Yes | 1 to 31. Default 3 | 1 |

**Buttons:** "Approve Correction" beside each waiting correction; "Download CSV"; "Download PDF".

### Where every number comes from
| On screen | Where it comes from |
|---|---|
| Register Completion, for example "1/2" | First number: registers of that day with state CONFIRMED or CORRECTED. Second number: classes expected that day, which is submitted registers plus classes with pupils but no register. "No sessions" when nothing is expected. |
| "Not a school day (weekend, holiday or outside the school year)" | The working days and holidays in Guided Setup, the dates of the school year, and holidays in Calendar & Circulars. |
| Unsubmitted Classes (card and list) | Classes with at least one enrolled pupil, a school day, and no register. The list shows "2 enrolled • Missing". Classes without pupils are left out. |
| Pending Corrections (card) and the list of decisions | Every correction that waits for approval, for ALL dates, not only the chosen one. |
| Submitted Registers | Class, state, version, and the number of pupils for each mark (P, A, L, LV, H). |
| Expected School Days | School days in the whole month by the calendar, also the days still to come. |
| Confirmed Sessions | Registers of the month that are CONFIRMED or CORRECTED. |
| Missing Registers So Far | School days up to today with pupils but no counted register. |
| P, A, L, LV, H | The pupil's marks in the counted registers. |
| Rate | (P + L + half of H) divided by all marks. Leave (LV) lowers the rate. "No sessions" when there is no mark. |
| "Repeated Absence" | The pupil has at least as many A as the number in the small box. |

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| PRI-01 | Date 2026-12-28, before any register. | "0/2"; both Grade 7 - A and Grade 7 - B are "Missing". | |
| PRI-02 | After ATT-10. | "1/2". Grade 7 - A is under Submitted Registers with "P:1" and "A:1". | |
| PRI-03 | After ATT-24. | "2/2". "No unsubmitted classes for 2026-12-28." | |
| PRI-04 | Date Sunday 2026-12-27. | "No sessions" and "Not a school day ...". | |
| PRI-05 | Add a holiday for a coming day in Calendar & Circulars. Choose that date. | "No sessions" and "Not a school day ...". | The day also leaves "Expected School Days". |
| PRI-06 | With a waiting correction (ATT-17), press "Approve Correction". | "Correction approved and the register is updated." The card goes down by 1. | The register, monthly report, parent portal, and Approvals "Finished". |
| PRI-07 | The rule for Attendance changes has two approvers. The first presses "Approve Correction". | "Your approval is recorded. It now waits for the final approver on the Approvals page." | Approvals of the second approver. |
| PRI-08 | The person who sent the correction presses "Approve Correction". | "You sent this, so someone else must approve it" (unless the rule allows it). | |
| PRI-09 | Monthly report: section A of Grade 7, December 2026, number 1. | Sarim and Zara with their marks. Whoever has an A gets "Repeated Absence". | The numbers agree with the registers. |
| PRI-10 | Set the number to 3. | The mark "Repeated Absence" goes away for one absence. | |
| PRI-11 | A month without registers. | "No sessions". | |
| PRI-12 | "Download CSV" and "Download PDF". | Two files with the same numbers. The PDF has the name of the school. | Audit History: `attendance.report_exported` for each. |
| PRI-13 | As Sana, Hina, Omar, type `/principal`. | "Access Denied (403)". | |

### Limits to know
- A correction can only be approved here. To reject it, use Approvals.
- Here you see only how many pupils a correction changes. The names and marks are in Approvals, "View details". There a Half Day is called "Holiday".
- Registers in the state SUBMITTED (setting switched off) are listed but not counted.
- The name of the teacher is not shown for a missing register, and there is no reminder button.
- If the page cannot load, the upper part stays empty without a message. Reload it.

---

## Dashboards (`/office/dashboards`)
**Who can open it:** people with "students.read", "fees.collect" or "setup.manage": all five staff roles. Parents cannot. Each role sees only its parts:

| Part | Permission | Default roles |
|---|---|---|
| Key numbers (Net Cashflow, Active Enrolments, Present Today, Pending Admissions, Campus Breakdown) | records.export or setup.manage | Owner, principal, accountant |
| Reception & Document Queue | students.manage, guardians.verify, or setup.manage | Owner, principal, receptionist |
| Accounts & Verification Queue | fees.collect | Owner, accountant |
| Teacher Dashboard | Staff context with attendance.submit | Teacher (and Management/Teacher tab switcher for Owner/Principal) |

A part that is not allowed is simply missing. There is no message.

**What must exist first:** nothing. Without data the numbers are 0.

### Fields
| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Period | Text | Yes | Year and month as YYYY-MM. Default this month. The page changes while you type | 2026-12 |

There are no buttons.

### Where every number comes from
| On screen | Where it comes from | Changes with Period? |
|---|---|---|
| Net Cashflow | Posted cashbook lines of the month: receipts + other income − expenses − refunds | Yes |
| Outstanding dues (under Net Cashflow), Outstanding Dues | The unpaid part of all challans that are issued or partly paid, of all months | No |
| Active Enrolments | All active enrolments of the school | No |
| Present Today | Pupils marked P, L or H in today's registers. Late and half day count as present | No, always today |
| Pending Admissions (in two places) | Applications that did not become a student yet. Rejected ones are also counted | No |
| Campus Breakdown | The same cashbook lines, per campus. Lines without a campus are "School-Wide". Hidden when the month has no lines | Yes |
| Open Enquiries | Enquiries that are not enrolled yet | No |
| Issued Docs | All documents with the status issued, from Templates & Cards | No |
| Collections | Posted receipts in the cashbook of the month | Yes |
| Pending Expenses | Expenses of the month that wait for approval (a number, not money) | Yes |
| Unmatched Bank Lines | Bank statement lines without a matching payment | No |

Money is shown in rupees with two decimals, for example "PKR 5,000.00".

### Tests
| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| DAS-01 | As owner, open the page. | All three parts. "Period 2026-12". | |
| DAS-02 | Note "Present Today". Submit a register for today with 1 P and 1 A. Reload. | It is 1 higher. | Principal Overview shows the same marks. |
| DAS-03 | Correct the A to L. Reload. | 1 higher again. | |
| DAS-04 | In Fees & Finance record a fee payment of PKR 1,000 dated this month. Reload. | "Collections" and "Net Cashflow" are 1,000 higher. "Outstanding Dues" is 1,000 lower. | Cashbook of Fees & Finance. |
| DAS-05 | Record an expense of PKR 2,000 and one of PKR 6,000, with an approval rule for Expenses. | Net Cashflow is 2,000 lower. "Pending Expenses" is 1 higher. After the 6,000 is approved, Net Cashflow falls by 6,000. | Approvals. |
| DAS-06 | Record a salary payment dated this month. | Net Cashflow is lower by the salaries. | Cashbook. |
| DAS-07 | Enrol a new student. | "Active Enrolments" is 1 higher. | Students. |
| DAS-08 | Add an application in Admissions, then admit the applicant. | "Pending Admissions" goes 1 up, then 1 down. | Admissions. |
| DAS-09 | Period: 2026-11. | Only the money numbers of the month change. "Present Today" stays. | |
| DAS-10 | Period: "abc" or an unfinished month. | No error message. The month numbers are 0. | |
| DAS-11 | As principal. | Key numbers and Reception. No Accounts part. | |
| DAS-12 | As accountant. | Key numbers and Accounts. No Reception part. | |
| DAS-13 | As receptionist. | Only "Reception & Document Queue". | |
| DAS-13b | As teacher. | Dedicated Teacher Dashboard (no Reception & Document Queue, no finance). | |
| DAS-14 | As parent, type `/office/dashboards`. | "Access Denied (403)". | |

### Teacher Dashboard (`/office/dashboards` as Teacher)
- **Required permissions & setup:** Staff context and a current `attendance.submit` grant. An active staff profile alone does not grant access. Assign classes/subjects in Teaching Today and timetable slots in Timetable to populate periods, student counts, attendance, homework, and exams.
- **Overview cards:** Assigned Classes (unique active sections), Assigned Subjects (unique active subjects), Assigned Students (unique active pupils excluding withdrawn/transferred), Today's Periods (regular + approved substitute cover), Awaiting Attendance (school days without a register), Pending HW Reviews (`unreviewed` completions), Pending Marks Entry (assessments missing marks), and Unread Messages. Cards with `0` vs unassigned classes (`—`) are clearly distinguished.
- **Sections & Charts:** Today's Timetable (highlights ongoing/next period, marks elapsed periods as "Period ended"), Today's Student Attendance (section-wise breakdown distinguishing not marked, submitted, confirmed, corrected, holiday, and non-working day), Quick Actions (permission-gated), Homework & Assignments, Exams & Results, Class Performance (published scores using school-configured `pass_marks`), Students Requiring Attention (latest open support flag for each of up to ten assigned students within student-read scope), 4 responsive charts (Weekly Attendance Trend, Class-wise Attendance Comparison, Homework Completion Status, Subject-wise Academic Performance), My Attendance, My Leave & Payslip (availability only, no salary amount shown), Messages & Circulars (read-only, never marks read), Upcoming Events, and Substitute Teaching Assignments.
- **Empty states & mobile:** Teachers with no assignments see helpful empty states (e.g. "No classes are assigned to you yet."). Verify at desktop and 390px mobile width for no horizontal overflow.

- **Attendance checks** Compare two registers for one class. Each slot should be listed, eligible students counted once per section and half days weighted 0.5 in both daily and weekly rates. A class is pending only on a school day with eligible students and no register. Check the separate disabled, holiday and empty-roster states.
- **Visibility checks** Compare two teachers with different campus or subject grants. Check that future or expired homework, another teacher’s results and unposted payslips stay out. Unpublished marks may advance entry progress, but averages and pass rates change only on publication. Compare upcoming events and pending acknowledgements with Calendar & Circulars.

### Limits to know
- Reload the page to refresh dashboard data.
- The management overview has no charts. The teacher view includes charts and shortcuts.
- There is no campus filter on screen.
- After an application is rejected, "Pending Admissions" does not go down.


---

# Part 4. Exams, documents, planning, conduct, rollover

## Exams & Results (`/office/exams`)

Menu group: Academics. The heading on the page is "Exams, Marks & Report Cards".

**Who can open it:** anyone with `attendance.submit`, `results.approve` or `setup.manage`. By default: owner, principal, teacher. Receptionist, accountant and parents do not have it in their menu; if they type the address they see "Access Denied (403)".

| Part of the page | Owner | Principal | Teacher |
|---|---|---|---|
| Grading Scales & Exam Sessions (create scale, session, paper) | Yes | Yes | Not shown |
| Save Mark | Yes | Yes | Yes |
| Export Register CSV | Yes | Yes | Not shown |
| Save weights / Change weights | Yes | Yes | Not shown |
| Submit result | Yes | Yes | Yes |
| Approve, Send back, Publish to parents | Yes | Yes | Not shown |
| Preview and download report card | Yes | Yes | Yes |

**What must exist first:** school year, class, section and subjects (Guided Setup); students placed in the section (Students page); the "exams" module switched on in the school's plan; for the parent check, a verified guardian with academic access who accepted the invitation (Guardians page). For the approval test, a second person who can approve.

**What is on the page, in order:**
1. "Grading Scales & Exam Sessions": grading scale, exam session, then the paper ("assessment").
2. "Marks Entry & Register Export": one mark for one student at a time.
3. "Results: Review, Approve & Publish": weights, class result table, and a "Review" panel for each student.

**The order of work:** scale, session, papers, marks for every paper, weights total 100%, submit, approve, publish. Each student is submitted, approved and published separately.

**Status words in the class table**

| Badge | Meaning |
|---|---|
| Marks missing | At least one paper has no mark, or is set to Missing |
| Weights not ready | The papers of this class do not total 100% |
| Exempt from all | The student is exempt from every paper; no result can be made |
| Ready to submit | Everything is complete, nothing submitted yet |
| Waiting for approval | Submitted |
| Approved, not published | Approved; parents still see nothing |
| Published | Parents with academic access can see it |
| Sent back | An approver sent it back with a reason |
| Marks changed | A mark or weight changed after submission; it must be submitted again |

### Form or section: Grading Scales & Exam Sessions (grading scale)

Shown only with `setup.manage`.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (no label; first box in the section, beside the "Create 0-100 Scale" button) | Text | Yes | Name of the scale. Starts filled with "Standard Scale". 2 to 120 characters. If you empty it, "Standard Scale" is used. | Standard Scale |

**Buttons:** "Create 0-100 Scale" saves the scale and selects it in the list below. Message: `Grading scale "Standard Scale" v1 saved.` Saving the same name again makes v2, v3 and so on.

The bands are fixed. There is no screen to type your own bands:

| Grade | From | To |
|---|---|---|
| F | 0 | below 50 |
| C | 50 | below 70 |
| B | 70 | below 80 |
| A | 80 | 100 |

Percentages are rounded to 1 decimal place (half goes up) before the grade is chosen, so 79.96 becomes 80.0 and is an A.

### Form or section: Grading Scales & Exam Sessions (exam session)

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Exam session name" (grey hint in the box) | Text | Yes | 2 to 120 characters | First Term Exam 2026 |
| "Term" (grey hint in the box) | Text | Yes | Starts as "Term 1". 2 to 64 characters. Free text; it is not linked to the terms in Guided Setup | Term 1 |
| "Select scale..." | List | Yes | All scales, shown as "name (v1)" | Standard Scale (v1) |
| "Each result must be approved before it is published. Who approves is set on the Approvals page." | Tick box | No | Ticked at the start. Not ticked: a submitted result is approved at once | Leave ticked |

**Buttons:** "Create Exam Session" (grey until a name and a scale are given). Message: `Exam session "First Term Exam 2026" created.` The new session is then selected in "Session for assessment...".

### Form or section: Grading Scales & Exam Sessions (assessment, meaning one paper)

One paper belongs to one session, one section and one subject. Grade 7 A and Grade 7 B each need their own papers.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Session for assessment..." | List | Yes | All sessions | First Term Exam 2026 |
| "Assessment title (e.g. Math Midterm)" (grey hint) | Text | Yes | 2 to 120 characters. This title is printed in the "Subject" column of the report card | Mathematics Paper |
| "Section..." | List | Yes | Shown as "Grade 7 - A". The year is added when the school has more than one year | Grade 7 - A |
| "Subject..." | List | Yes | Subjects from Guided Setup | Mathematics |
| "Type" | List | Yes | Midterm (default), Final, Class test, Quiz, Practical. A label only; it does not change the calculation | Midterm |
| "Exam date" | Date | Yes | Today at the start. Past and future dates are both accepted | 2026-12-21 |
| "Total marks" | Number | Yes | Starts at 100. Must be above 0. Cannot be changed later | 100 |
| "Weight in final result (%)" | Number | Yes | Above 0, up to 100. Filled in for you with what is left up to 100 for this session and section | 40 |

Tip for "Weight in final result (%)": select the old number and type over it. If you empty the box, the suggested number comes back at once.

If the papers of this class would go above 100%, a yellow note appears: "This class's papers will add up to 130%. After adding the paper, share the weights out under Results below so that they total 100%." You can still save.

**Buttons:** "Create Assessment" (grey until every field is filled). Message: `Assessment "Mathematics Paper" created.` The new paper is then selected under Marks Entry.

### Form or section: Marks Entry & Register Export

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Select assessment..." | List | Yes | Shown as "title, class (date)" | Mathematics Paper, Grade 7 - A (2026-12-21) |
| "Select student..." | List | Yes | Shows "Choose an assessment first" until a paper is chosen. Then every student of that class with the saved mark in brackets, for example "Sarim Khan (not marked)" | Sarim Khan |
| (no label; status list) | List | Yes | Scored (default), Absent, Missing, Exempt | Scored |
| "Marks out of 100" (grey hint; the number is the paper's total) | Number | Only when status is Scored | Hidden for the other statuses. 0 up to the paper's total marks. Decimals allowed (2 places kept) | 83 |

What each status does:

| Status | Effect on the result |
|---|---|
| Scored | The mark counts. 0 is a real mark |
| Absent | Counts as 0 for this paper |
| Missing | The result is blocked until a mark is given |
| Exempt | The paper is left out and its weight is shared among the other papers |

**Buttons:** "Save Mark" saves this one mark, message "Mark saved." Saving again for the same student and paper replaces the old mark. "Export Register CSV" (with `records.export`, after choosing a paper) downloads a file with the columns Roll_No, Admission_No, Student_Name, Status, Theory_Marks, Practical_Marks.

### Form or section: Results: Review, Approve & Publish

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Exam session" | List | Yes | Newest session is chosen first. Empty: "No exam sessions yet" | First Term Exam 2026 |
| "Class" | List | Yes | Only classes that have a paper in this session. Empty: "No class has an assessment in this exam" | Grade 7 - A |
| "[paper title] (%)", one box for each paper, for example "Mathematics Paper (%)" | Number | Yes | Weights box. Above 0, up to 100, at most 2 decimals. All boxes must total exactly 100 | 40, 30, 30 |
| "Teacher comment (printed on the report card)" | Text | No | In the Review panel, only while the result can be submitted. Up to 300 characters | Good progress in Mathematics. |
| "Reason for sending it back" | Text | Yes, when sending back | Up to 1000 characters | Please check the English mark. |

**Buttons:**

| Button | When it shows | What it does |
|---|---|---|
| Change weights | Weights total 100% and you have `setup.manage` | Opens the weight boxes |
| Share equally | Weight boxes open | Fills equal whole numbers, for example 34, 33, 33. Does not save |
| Save weights | Grey until the total is 100% | Saves all weights together |
| Cancel | Weights were already 100% | Closes the boxes without saving |
| Review / Close | On every student row | Opens or closes the student's panel |
| Submit result / Submit again | All marks present, weights 100%, not already decided | Sends the result |
| Approve | Approver, status Waiting for approval, and you did not submit it yourself | Approves |
| Send back | Approver, status waiting or approved | Asks for the reason, then "Confirm" or "Cancel" |
| Publish to parents | Approver, status "Approved, not published" | Makes the report card final and visible to parents |
| Preview report card | A result was submitted | Shows a picture of the report card. "DRAFT" is printed across it until it is published |
| Download draft PDF / Download PDF | A result was submitted / is published | Downloads the PDF |

### Fully worked example

Session "First Term Exam 2026", class Grade 7 - A, scale "Standard Scale".

| Paper title | Subject | Total marks | Weight |
|---|---|---|---|
| Mathematics Paper | Mathematics | 100 | 40% |
| English Paper | English | 50 | 30% |
| Science Paper | Science | 75 | 30% |

Rule for one paper: marks divided by total marks, times the weight. The answers are added, rounded to 1 decimal, and then the grade is chosen.

**Sarim Khan**

| Paper | Mark | Calculation | Points |
|---|---|---|---|
| Mathematics | 83 / 100 | 0.83 x 40 | 33.2 |
| English | 41 / 50 | 0.82 x 30 | 24.6 |
| Science | 57 / 75 | 0.76 x 30 | 22.8 |
| **Total** | | | **80.6% = grade A** |

(A simple average of the three papers is 80.3%. If you see 80.3, the weights are not being used.)

**Zara Ali**, with Mathematics 70 / 100 (28.0 points) and English 36 / 50 (21.6 points). Change only the Science entry and watch the result:

| Science entry | Calculation | Result shown |
|---|---|---|
| Scored, 48 | 28.0 + 21.6 + (0.64 x 30 = 19.2) | 68.8% (C) |
| Absent | 28.0 + 21.6 + 0 | 49.6% (F) |
| Exempt | (28.0 + 21.6) x 100 / 70, because only 70% of the weight is left | 70.9% (B) |
| Missing | Not calculated | Not ready |

### Tests

Use the owner Ayesha Khan or the principal Kashif Ahmed, except where the test names another person.

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| EXA-01 | Leave the name "Standard Scale", press Create 0-100 Scale | `Grading scale "Standard Scale" v1 saved.` and it is selected in the scale list | Nowhere else |
| EXA-02 | Press Create 0-100 Scale again with the same name | "v2" is saved; the list shows both versions. Existing sessions keep the version they were made with | Nowhere else |
| EXA-03 | Type only "S" as the scale name and press the button | Red message: "String should have at least 2 characters". Nothing saved | None |
| EXA-04 | Create the session: First Term Exam 2026, Term 1, Standard Scale (v1), tick left on | `Exam session "First Term Exam 2026" created.` | It is in "Session for assessment..." and in Results, "Exam session" |
| EXA-05 | Clear the session name | "Create Exam Session" is grey | None |
| EXA-06 | Create the three papers of the worked example for Grade 7 - A with dates 2026-12-21, 2026-12-22, 2026-12-23 and weights 40, 30, 30 | One message for each. The suggested weight was 100, then 60, then 30 | All three are in "Select assessment...". Results, "Class" now offers Grade 7 - A. The dates do NOT appear in the school calendar |
| EXA-07 | Before pressing Create Assessment, set Total marks to 0 | Button is grey | None |
| EXA-08 | Start one more paper for the same class and weight 30, but do not save | Yellow note "This class's papers will add up to 130%..." | None. Do not save: a paper cannot be deleted |
| EXA-09 | Choose Mathematics Paper, Sarim Khan, Scored, 83, Save Mark | "Mark saved." The student list shows "Sarim Khan (83)" | Results table: Sarim still says "Marks missing" |
| EXA-10 | For Mathematics Paper enter 101 and Save Mark | Red message: "Theory marks must be between 0 and 100.00". The old mark stays | None |
| EXA-11 | Enter -5 and Save Mark | The same red message | None |
| EXA-12 | Choose Scored and leave the marks empty | "Save Mark" is grey | None |
| EXA-13 | Enter Sarim's English 41 and Science 57 | "Mark saved." both times | Results: "80.6% (A)" and badge "Ready to submit" |
| EXA-14 | Enter Zara's marks: 70, 36, 48 | Result "68.8% (C)" | Results table only |
| EXA-15 | Change Zara's Science to Absent | "49.6% (F)" | Mark list shows "(absent)" |
| EXA-16 | Change Zara's Science to Exempt | "70.9% (B)" | Mark list shows "(exempt)" |
| EXA-17 | Change Zara's Science to Missing | "Not ready", badge "Marks missing". In Review: "Marks are missing for: Science Paper. Enter them above first." No submit button | None |
| EXA-18 | Set Zara's marks to 82, 40 and 57.9 | 32.8 + 24.0 + 23.16 = 79.96, shown as "80.0% (A)". This proves rounding happens before the grade. Then put back 70, 36, 48 | None |
| EXA-19 | Enter 0 as Scored for any mark, then put the right mark back | The list shows "(0)", not "(not marked)" | CSV shows SCORED and 0.00 |
| EXA-20 | Choose Mathematics Paper and press Export Register CSV | A CSV with one row for each student of the class, ordered by roll number | The file |
| EXA-21 | Sign in as teacher Sana Tariq and open the page | No "Grading Scales & Exam Sessions" part, no Export button, no Change weights. Save Mark works | Marks she saves are seen at once by the principal |
| EXA-22 | Sign in as receptionist Hina Raza; open `/office/exams` by typing the address | "Access Denied (403)" and no menu item | None |

### Tests: weights, submit, approve, publish, report card

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| RES-01 | Change weights, press Share equally | 34, 33, 33 and "Total: 100%". Press Cancel | Nothing changed |
| RES-02 | Change weights to 40, 30, 20 | "Total: 90%" and Save weights is grey | None |
| RES-03 | Approval rule set to: Exam results, one person approves, Principal, self-approval box not ticked (Approvals, tab "Approval rules"). Sign in as Sana, open Sarim's Review, type the comment, press Submit result | "Submitted. It now waits for approval." Badge "Waiting for approval" | Approvals of the principal, "Waiting for you": "Result of Sarim Khan, First Term Exam 2026" with student, class, exam, result, each paper's marks and the comment. Sana now also has Approvals in her menu |
| RES-04 | As Sana, open Sarim's Review again | "You submitted this result. The school's approver decides it on the Approvals page..." No Approve or Publish button | None |
| RES-05 | As the principal, press Approve in the Review panel | "Approved. You can publish it now." Badge "Approved, not published" | Approvals, tab "Finished": Approved. Parent portal: still nothing |
| RES-06 | Preview report card before publishing | Report card picture with DRAFT across it | None |
| RES-07 | Check the report card against the screen | School name, "First Term Exam 2026", Sarim Khan, GV-001, Grade 7 - A, roll 1, father Imran Khan (only when his link is verified), 80.6%, grade A, attendance counts, three papers with weights, comment, three signature lines | It must match the worked example. The bars on the right are each paper's own percentage: 83%, 82%, 76% |
| RES-08 | Press Publish to parents | "Published." Badge "Published". The panel says how many parent accounts can see it, or the warning in RES-09 | Parent portal of Imran: "Latest result" 80.6%, Grade A, every paper, "Teacher says", and the report card with Download PDF. Students page: counted in "Cumulative Academic History". Forms & Reports: "Published Exam Results" has one more row. Audit History: submitted, approved, published |
| RES-09 | Publish for a student with no parent account (for example Zara) | "No parent can see this yet. Link a verified guardian with academic access and send them an invitation from the Guardians page." | None |
| RES-10 | As the parent, press Download PDF | The PDF without DRAFT, with a document number like RC-1A2B3C4D-V1 | The same PDF as staff download |
| RES-11 | On the Guardians page, link the parent without academic access and open the portal | Nothing changes here | The parent sees no result card at all |
| RES-12 | After publishing, change Sarim's English from 41 to 45 | Badge "Marks changed", result now 83.0% (A). Note: "Marks or weights changed after publishing. Parents still see the old result until a new one is published." | Parent still sees 80.6% |
| RES-13 | Press Submit again, approve, publish | New version is published | Parent sees 83.0% and only one report card for this exam. In Approvals the details show "Times submitted" 2 |
| RES-14 | Submit Zara's result. As the principal press Send back, leave the reason empty | "Confirm" is grey | None |
| RES-15 | Type "Please check the English mark." and Confirm | "Sent back." Badge "Sent back" and the reason is shown | Approvals, "Finished": Rejected with the reason. The teacher sees "Sent back: Please check the English mark." and Submit again |
| RES-16 | Submit a result, then change one mark before it is approved | Badge "Marks changed", no Approve button. Note "Marks or weights changed after this was submitted. Submit the result again." | On Approvals, pressing Approve gives the refusal "Marks or weights changed after this was submitted. Submit the result again" |
| RES-17 | The principal submits a result while the rule says Principal approves and self-approval is off | No Approve button for the principal | Approvals says "You sent this, so someone else must approve it." If nobody else has the role, a yellow note says nobody can decide it |
| RES-18 | Set the rule so that only the Owner approves. As the principal, press Approve on this page | Refused: "This stage must be decided by: Owner" (the role's name) | The owner can approve it on both pages |
| RES-19 | Set a rule with two stages (Principal, then Owner) and approve as the principal | "Your approval is recorded. It now waits for the final approver on the Approvals page." The badge stays "Waiting for approval" | Approvals shows "Stage 2 of 2" |
| RES-20 | Turn off the Exam results rule. Sana submits, the principal approves on this page | Works without a request | Approvals shows managers "Exam results: 1 waiting, but nobody is chosen to approve them yet." while it waits |
| RES-21 | Create another session without the approval tick, add one paper with weight 100, mark a student and submit | "Submitted. This exam needs no approval, so it can be published now." Badge "Approved, not published" | No request on Approvals |
| RES-22 | Set a student to Exempt in every paper | Badge "Exempt from all", no submit button | None |
| RES-23 | Sign in as the parent of Sarim and look for Zara's or Hamza's results | Not possible; only linked children are offered | None |

### Limits to know
- No screen to edit or delete a grading scale, exam session or paper. Only the weights can change. A paper made by mistake stays in the class result for ever, so check every field before pressing Create Assessment.
- Marks are entered for one student at a time. There is no class mark sheet and no mark import.
- There is no screen for practical marks, pass marks, room, or remarks on a mark.
- No bulk submit, approve or publish.
- A published result cannot be taken back. Correct the marks and publish a new version.
- Publishing sends no email, SMS or portal message. The parent finds it when opening the portal.
- A teacher can see and enter marks for every class, not only the assigned ones. This is known.
- The attendance numbers on the report card count all attendance ever recorded for the student, not only this term.
- The signature on the report card is fixed when the result is submitted. Set the Report Card template before submitting.
- Creating scales, sessions, papers and marks does not write an entry in Audit History. Weights, submitting, approving, sending back and publishing do.

## Templates & Cards (`/office/documents`)

Menu group: Academics. The heading on the page is "Templates, ID Cards & Certificates".

**Who can open it:** `students.manage` or `setup.manage`. By default: owner, principal, receptionist. Saving a template and "Preview Design" need `setup.manage` (owner, principal). Uploading a logo needs `files.upload` or `setup.manage`. Issuing cards and certificates needs `students.manage`. The receptionist sees the template form too, but it is refused when used.

**What must exist first:** active students placed in a section; staff in the staff list for staff cards; a verified father link if you want "son of / daughter of" and the father's name. A template is not required: without one, the school's name, a drawn crest and "Principal" are used.

**What is on the page, in order:** message line; "Create / Version Print Template" with the list of saved versions; "Batch ID Cards"; "Issue Certificate / Letter"; "Issued Documents Archive".

**Every document type and where it is printed**

| Document | Size | Contents | Where you get a real one |
|---|---|---|---|
| ID Card | Bank card size, 2 pages (front and back) | Front: name, class or post, admission/employee number, roll number, father, empty photo box, valid until. Back: card number, issue date, school contact, note, signature, barcode | This page |
| Leaving Certificate | A4 upright | Name, father, admission number, birth date, joining and leaving dates, class, roll, remarks | This page, only after the student has left |
| Character Certificate | A4 sideways | Name, father, class, admission number, good conduct text, remarks | This page |
| Admission Letter | A4 upright | Letter to the parent, student facts, extra text from Remarks | This page |
| Achievement Award | A4 sideways | Student name and what the award is for (the Remarks) | This page |
| Report Card | A4 upright | See Exams & Results | Exams & Results, and the parent portal |
| Exam Roll Slip | A4 upright | Papers with dates and rooms | Only "Preview Design". No screen to print a real one |
| Fee Challan | A4 sideways, 3 copies | Fee bill | Fees & Finance |

### Form or section: Create / Version Print Template

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Document" | List | Yes | ID Card (default), Report Card, Leaving Certificate, Character Certificate, Admission Letter, Achievement Award, Exam Roll Slip, Fee Challan. Changing it reloads the text fields from the active template | Character Certificate |
| "Template name" | Text | Yes, to save | 2 to 120 characters. Only a name for the list; not printed | Character 2026 |
| "School name on the document" | Text | Yes, to save | 2 to 300 characters. Filled from the active template, otherwise empty. If it ends with " - " and words such as Certificate, Card, Letter, Report, Slip, Award or Challan, that last part becomes the document's title | Green Valley School |
| "Signed by" | Text | No | Not shown for Fee Challan. Up to 120 characters. "Principal" is printed under it. Empty: only "Principal" | Kashif Ahmed |
| "School logo (PNG or JPG)" | File | No | PNG or JPG, up to 5 MB. It is uploaded as soon as you choose it, but used only after saving the template | Any small PNG |
| "Your own wording (optional)" | Long text | No | Not shown for Report Card. Up to 2000 characters. ID Card: printed on the back. Others may use {name}, {father}, {class}, {roll_no}, {admission_no} | This is to confirm that {name}, child of {father}, studies in {class}. |
| "How to pay, for example your bank account (optional)" | Long text | No | Replaces the wording field when Document is Fee Challan. Up to 300 characters | HBL, Green Valley School, account 0000-1111-2222 |

**Buttons:** "Save Template Version" (grey until name and school name are given) saves a new version and makes it the active one; the earlier one becomes "Archived". "Preview Design" draws a sample with made-up details and the word SAMPLE; nothing is saved. "Open the preview full size" opens the picture in a new tab.

The list below shows each version as "name (document code) • v1" with "Active" or "Archived". The code is the system's own word, for example `character_certificate`.

### Form or section: Batch ID Cards

No fields.

**Buttons:** "Issue Active Student ID Cards" makes one card for every active student in a section. "Issue Staff ID Cards" makes one for every active member of staff. Both use the ID Card template. Every press makes a complete new set.

### Form or section: Issue Certificate / Letter

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (no label; first list) | List | Yes | Character Certificate (default), Leaving Certificate (Exit Required), Admission Letter, Achievement Award | Character Certificate |
| "Select student..." | List | Yes | Name and admission number. Only the first 25 students by name | Sarim Khan (GV-001) |
| "Remarks" (grey hint) | Text | No | Printed on the document. For an Achievement Award it is what the award is for | First position in the science fair |

**Buttons:** "Issue Certificate" (grey until a student is chosen). It is issued at once; there is no draft and no approval.

### Form or section: Issued Documents Archive

Every issued card, letter and certificate, newest first: number, name, document code and template version.

**Buttons:** "Download PDF" on each row downloads that document. "Run Bulk ID Card Batch" makes one new ID card for every active student, like the first batch button, but the numbers start with BLK-BULK-.

**How to print:** the page has no print button. Press "Download PDF", open the file and print it. For ID cards choose "actual size", not "fit to page", and print both sides. There is no single file with all cards; download them one by one. PDFs are stored: an old document never changes when you save a new template.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| DOC-01 | Document: ID Card. Press Preview Design without typing anything | A sample card, front and back, with SAMPLE across it | Nothing saved |
| DOC-02 | Preview each of the 8 document types | Eight different designs. "Signed by" is hidden for Fee Challan; the wording field is hidden for Report Card | None |
| DOC-03 | Character Certificate: fill the testing values and press Save Template Version | `Template "Character 2026" v1 saved.` List shows Active | Audit History |
| DOC-04 | Save again with another name | v2 is Active, v1 is Archived | None |
| DOC-05 | Leave Template name empty | Save is grey, Preview still works | None |
| DOC-06 | Template name "C" and save | "String should have at least 2 characters" | None |
| DOC-07 | Choose a PNG logo | "Logo uploaded. Save the template to use it." and "Using [file name]" | Files & Exports lists the picture |
| DOC-08 | Choose a PDF as the logo | "Please choose a PNG or JPG picture." | None |
| DOC-09 | Choose a picture larger than 5 MB | "Request failed (422)" (the reason is not shown) | None |
| DOC-10 | Save an ID Card template with the logo, then press Issue Active Student ID Cards | "Issued 3 ID card(s)." for Sarim, Zara and Hamza | Three rows in the archive with numbers starting IDC-20261228-. Dashboards, "Issued Docs" goes up by 3 |
| DOC-11 | Download Sarim's card | Green Valley School, Sarim Khan, Grade 7 - A, GV-001, roll 1, valid until 30 Jun 2027, empty photo box, barcode GV-001 | The PDF |
| DOC-12 | Press Issue Staff ID Cards | One card for each active member of staff, numbers starting EMP- | Archive |
| DOC-13 | Press Run Bulk ID Card Batch | "Bulk ID card batch generated." | Three more rows, starting BLK-BULK- |
| DOC-14 | Issue a Character Certificate for Sarim, Remarks: Regular and polite | "Certificate CERT-CHAR-20261228-... issued." Remarks box is emptied | Archive. The PDF has the template wording with his name filled in, and the remarks |
| DOC-15 | Issue an Achievement Award with Remarks: First position in the science fair | Issued, number starts CERT-ACHI- | The PDF says "in recognition of First position in the science fair" |
| DOC-16 | Issue an Admission Letter | Issued, number starts CERT-ADMI- | The PDF says "Dear Imran Khan," when he is the verified father |
| DOC-17 | Issue a Leaving Certificate for Sarim, who has not left | Refused: "Leaving certificate requires a recorded student exit decision" | Not in the archive |
| DOC-18 | Use a spare test student. On Students, open the student, "Class history and changes", Change: withdrawal, a date after the start, a reason, "Record change". Then issue the Leaving Certificate here | Issued, number starts CERT-LEAV- | The PDF shows the date of leaving as the day before the date you gave |
| DOC-19 | Save a new template version, then download an old certificate | The old PDF is unchanged; its row still shows the old version | None |
| DOC-20 | Save a Fee Challan template with bank details | Saved | Fees & Finance: download a challan; the bank text is under the total |
| DOC-21 | Save a Report Card template with "Signed by" Kashif Ahmed, then submit a new result | Saved | Exams & Results: the new report card shows the name |
| DOC-22 | As receptionist Hina Raza, press Save Template Version or Preview Design | "Permission denied: setup.manage" | None |
| DOC-23 | As Hina, issue a certificate | Works | Archive |
| DOC-24 | As teacher Sana Tariq, open the address | "Access Denied (403)" | None |

### Limits to know
- Issued documents cannot be edited, cancelled or deleted, and the list has no search or filter. Test with care: each batch press adds a full set.
- The student list has only the first 25 students by name, with no search.
- Parents do not see cards or certificates in the portal. Only report cards and fee documents appear there.
- There is no photo upload; the card has an empty photo box.
- No screen to issue staff experience certificates or real exam roll slips.
- The blue message line is used for both success and refusal. Read the words, not the colour.
- Payslips always use the school's name and a drawn crest; no template can be made for them.
- A template saved for one document does not change the others, except that its logo is offered for the next template.

## Planning & Support (`/office/planning`)

Menu group: Academics. The heading on the page is "Lesson Plans, Syllabus & Early Support".

**Who can open it:** `attendance.submit` or `setup.manage`. By default: owner, principal, teacher. A teacher sees only the section and subject assigned to them. The owner and principal see every class and also review plans.

**What must exist first:** class, section, subject and at least one term in Guided Setup (part "3. Terms"); for a teacher, a teaching assignment. Suggested term: code T2, name Second Term, 2027-01-01 to 2027-06-30, in year 2026-27.

**What is on the page, in order:** "Lesson plan review" and "Syllabus completion by class" (only `setup.manage`); "Choose a class to plan"; after all four choices, "Weekly lesson plan" and "Syllabus coverage"; "Early Support Review Flags".

### Form or section: Choose a class to plan

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Class" | List | Yes | Teachers see only their own classes | Grade 7 |
| "Section" | List | Yes | "Choose a class first" until a class is chosen | A |
| "Subject" | List | Yes | "Choose a section first" until a section is chosen. A teacher sees the assigned subject, or all if the assignment has no subject | Mathematics |
| "Academic term" | List | Yes | Terms of that section's year | Second Term |

If you change a choice with unsaved work, the browser asks: "You have changes that are not saved. Leave them?"

### Form or section: Weekly lesson plan

Press "Add Week" first. Each week is a card. The first new week starts on the first day of the term; the next ones follow 7 days after the last.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Week number" | Number | Yes | Whole number 1 to 60, not used twice in this plan. Filled in for you | 1 |
| "Start date" | Date | Yes | May not overlap another week | 2027-01-04 |
| "End date" | Date | Yes | On or after the start; at most 7 days in all | 2027-01-09 |
| "Topics (needed to submit)" | Text with suggestions | To submit | Up to 160 characters each, up to 30 topics. Press "Add topic" or Enter. New topics are added to the syllabus when you save | Linear equations |
| "Learning objectives (needed to submit)" | Long text | To submit | Up to 8000 characters | Students solve one-step equations. |
| "Teaching activities (needed to submit)" | Long text | To submit | Up to 8000 characters | Board examples, then pair work. |
| "Resources" | Long text | No | Up to 8000 characters | Textbook chapter 4 |
| "Homework" | Long text | No | Up to 8000 characters. Only a note; it does not create homework | Exercise 4.1 |
| "Assessment" | Long text | No | Up to 8000 characters. Only a note; it does not create an exam | Short quiz on Friday |

**Buttons:** "Add Week"; "Edit" / "View" / "Close"; "Remove Week" (not for a reviewed week); "Add topic" and the small × to remove one; "Show saved versions" / "Hide versions"; "Save as draft" (needs a change; only number and dates must be right); "Submit for review", or "Submit all weeks for review" when there is more than one week; "Reload plan" (only after someone else changed the plan).

Week badges: Not saved yet, Draft, Waiting for review, Changes requested, Reviewed.

### Form or section: Lesson plan review

In Planning & Support, submit a teacher week and verify that either the principal or owner can decide it. Submit a different week as principal. Check that it shows “Waiting for Owner Review” and that only the owner can review it. Under All weeks, the author can view the submission but cannot review it. Request changes as owner and check the principal receives the feedback.

As owner, save a draft and then choose “Save & Finalize”. Confirm the assigned teacher sees Finalized and the week stays out of the review queue. For a previously submitted owner week, use the same button in the class planner.

In Approvals → Approval rules, a school-wide owner can clear “Require owner review for new principal submissions”. Verify that a new principal week now offers “Save & Finalize”, earlier pending weeks still require review and teachers still submit for review. Restore the setting after testing.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Show" | List | Yes | Waiting for review (default), Changes requested, Reviewed, Drafts, All weeks | Waiting for review |
| "Comment for the author (needed to request changes)" | Long text | To request changes | Up to 2000 characters | Please add one group activity. |

**Buttons:** "Review" / "View" / "Close"; "Mark as reviewed"; "Request changes"; "Saved versions".

After Request changes, sign in as the author who submitted the week. Check My Messages for an in-app notice. Open Planning & Support and find Changes requested above the class selectors. Check the class, subject, term, week and comment. Press Open week 1 for a returned first week. Check that the correct week expands, edit the plan and submit for review. The request should disappear and the previous comment should remain in Saved versions. Older requests appear without a new message.

"Syllabus completion by class" has no fields. It shows a bar for each class, subject and term, lowest first, with a line such as "4 topics. 2 weeks planned, 1 reviewed, 1 waiting".

### Form or section: Syllabus coverage

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (slider beside each topic, then a number box with %) | Slider and number | Yes | Whole number 0 to 100; the slider moves in steps of 5. New topics start at 0 | 60 |
| "New syllabus topic" | Text | Yes, to add | Owner and principal only. 2 to 160 characters; not already in this class, subject and term | Ratio and proportion |

**Buttons:** "Save" beside a topic (grey until the number changes), "Delete" (owner and principal; the browser asks first), "Add to syllabus". "Overall progress" is the average of all topics, rounded.

Test a correction in a disposable class. Submit a week with a mistaken topic at 0%, request changes, replace the topic and resubmit. Mark the replacement reviewed and set its progress to 100%. With no other topics, check that both teacher and owner see 100%. Saved versions should retain the old topic and comment. Check that a topic used in another week stays visible. To restore a hidden topic, a manager can use Add to syllabus with its original title.

### Form or section: Early Support Review Flags

**Check academic support with a first exam**

1. In a test school, select Thresholds. Enable Failed overall result, Failed subjects and Consistently low scores. Set the low score cutoff to 50 and the consecutive count to 3. Save and reopen the settings.
2. Use a test student with a single published Grade F report. For example, use a pass threshold of 50%, with two equally weighted scored subjects at 35% and 55%. Run Auto-Detection. Expect one Academic Support Required flag with the overall result and only the 35% subject listed below passing marks. Scan again to check that the same flag is reused.
3. Disable overall failure and run again. The failed subject should still appear. Repeat with only the overall rule enabled. A corrected passing report with no other triggers should leave the original flag ready for staff review.
4. With only the low score rule enabled among the new rules, publish three quizzes in the same subject with dates on or before today and scores of 41%, 43% and 48%. Check that the sequence appears on the flag. A corrected final score of exactly 50% should clear the low-score evidence. A different subject or assessment type must not complete the sequence.
5. Confirm no automatic messages, attendance changes or mark changes. Restore original settings. Threshold edits take effect on the next scan.

**Check corrected reports and multiple subjects in a test school**

1. Publish two Mathematics quizzes at 80% and 50% for the same student. Run Auto-Detection and confirm a single Falling Scores flag shows both marks.
2. Publish a qualifying Literature decline for that student and scan again. Confirm both subjects and assessment types appear in the same flag.
3. Republish the Mathematics result with the second quiz exempt, absent or corrected to 95%. Scan again. Only Literature should remain. A draft or approved revision must have no effect before publication.
4. Correct the remaining decline and scan. A system flag should say no current decline meets the threshold and remain open for staff review. Manual reasons and notes stay intact.
5. In a separate case, raise a manual Falling Scores flag before scanning. Verify detected declines appear alongside the original note. Dismiss it and rescan without changing marks. The same evidence must not reopen it.

Displays student name and admission number, class and section, concern type (`Repeated Absences`, `Falling Scores`, `Unfinished Work`), reason, supporting evidence, date raised, raised by (staff name or `System Generated`), current status (`Open`, `Reviewed`, `Family Contacted`, `Dismissed`), and review history.

**Filters:** `Open` (default), `Reviewed`, `Family Contacted`, `Dismissed`, `All`.

**Buttons:**
- `Run Auto-Detection` (owner or principal) — scans authorized students against configurable thresholds (default: 3 consecutive scheduled school days absent excluding holidays and approved leave; 20 percentage-point drop between comparable published `ResultSnapshot` assessments in the same subject and assessment type — works even while the exam session is `draft`, and ignores approved-but-unpublished or subsequently edited marks; 3 overdue incomplete homework assignments excluding cancelled tasks). Does not create duplicate open flags or re-raise dismissed flags from unchanged evidence.
- `Raise Support Flag` — opens a manual creation form with `Class`, `Section`, `Student` (scoped to the signed-in user's assigned classes/campuses), `Concern type`, `Reason`, and `Supporting evidence`.
- `Thresholds` (`setup.manage` only) — configures the three automatic detection thresholds.
- Teachers use `Review / Follow Up` on assigned students' flags. Verify that they can mark reviewed, record family contact and see history. Verify that the Run Auto-Detection, Thresholds and Dismiss buttons are absent. The Dismissed history filter remains visible.
- Owners and principals use `Review / Decide` on `Open` or `Reviewed` flags — requires a decision note (minimum 3 characters) and offers `Mark as Reviewed`, `Record Family Contact` (logs contact only; never sends automatic messages), and `Dismiss`.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| PLA-01 | As teacher Sana Tariq, open the page and look at Class, Section and Subject | Only Grade 7, A, Mathematics. No review part and no "New syllabus topic" | None |
| PLA-02 | A teacher with no assignment opens the page | "You have no teaching assignments yet. Ask the school office to assign your classes." | None |
| PLA-03 | Choose a section whose year has no terms | "This class's academic year has no terms yet. Terms are added in School Setup." | None |
| PLA-04 | As Sana, choose all four, Add Week, enter only number and dates, Save as draft | "Draft saved." Badge "Draft" | Principal: review part, Show "Drafts" |
| PLA-05 | Press Submit for review without topics or texts | "Please correct 3 fields marked in red. Nothing was saved." with "Add at least one topic", "Write the learning objectives", "Write the teaching activities" | None |
| PLA-06 | Fill week 1 with the testing values and submit | "Sent for review." Badge "Waiting for review" | Principal: "1 week is waiting for review." Syllabus coverage now has "Linear equations" at 0% |
| PLA-07 | Add Week again | Week 2, 11 Jan 2027 to 16 Jan 2027 | None |
| PLA-08 | Set week 2's number to 1 and save | "Week 1 is already in this plan" | None |
| PLA-09 | Set week 2's start to 2027-01-08, end 2027-01-13, save | "These dates overlap with week 1" | None |
| PLA-10 | Set the end before the start | "End date must be on or after the start date" | None |
| PLA-11 | Make a week 8 days long | "A week can be at most 7 days long" | None |
| PLA-12 | Choose dates outside the term | "These dates are outside Second Term (...). You can still save them." and saving works | None |
| PLA-13 | As the principal, open the waiting week and press Request changes without a comment | "Tell the teacher what to change" | None |
| PLA-14 | Write the comment and press Request changes | "Grade 7 A, Mathematics, Second Term, week 1: sent back to the teacher." | Sana's plan: badge "Changes requested" and "Review comment: Please add one group activity." No message or email is sent |
| PLA-15 | Sana changes the activities and submits again. The principal opens "Saved versions" | Version 2 waits; version 1 still has the old text and the comment | None |
| PLA-16 | Principal presses Mark as reviewed | "... marked as reviewed." | Sana sees "Reviewed" and no Remove Week button. "Syllabus completion by class" counts it as reviewed. Audit History has the entry |
| PLA-17 | Sana edits the reviewed week and saves | The note "This week is reviewed. If you change it, the new version has to be reviewed again." New version is Draft or Waiting | Principal's list |
| PLA-18 | Remove a saved draft week, confirm, then Save as draft | Before saving: "1 saved week will be removed when you save." After: gone | Gone from the principal's list |
| PLA-19 | Open the same plan in two browsers. Save a change in the first, then a change to the same week in the second | Second: "Week 1 was changed since you opened it. Reload the plan before saving" with "Reload plan" | None |
| PLA-20 | Set "Linear equations" to 60 and Save | 60% is saved; Overall progress is updated | Principal: "Syllabus completion by class" |
| PLA-21 | Type 120 in the coverage box | "Use a whole number from 0 to 100", Save is grey | None |
| PLA-22 | As the principal add "Ratio and proportion", then add it again | First works. Second: "This topic is already in the syllabus" | Teachers of this class see it as a suggestion in Topics |
| PLA-23 | Delete "Linear equations" while a week uses it | "This topic is planned for week 1. Remove it there first" | None |
| PLA-24 | Delete "Ratio and proportion" (not used) | Gone after you confirm | Audit History |
| PLA-25 | As receptionist Hina Raza, open the address | "Access Denied (403)" | None |
| PLA-26 | Look at "Early Support Review Flags" when no concerns exist | Empty-state explanation ("No open support concerns found...") | None |
| PLA-27 | As an owner or principal, click "Run Auto-Detection" when a student has 3 consecutive scheduled absences (excluding holidays/approved leave), a 20+ pp score drop, or 3 overdue homework tasks | New `Open` flags appear with `System Generated` and evidence details; re-running creates 0 duplicates | Teacher Dashboard ("Students needing attention") |
| PLA-28 | As teacher Sana Tariq, open "Raise Support Flag" | Only students in Sana's assigned sections appear; submit creates a manual flag | Teacher Dashboard |
| PLA-29 | As a teacher, click "Review / Follow Up", enter a note, and click "Mark as Reviewed" or "Record Family Contact" | Status updates, reviewer/timestamp/note appear in review history, and no automatic message is sent | Family Contacted tab; cleared from Teacher Dashboard |
| PLA-30 | As an owner or principal, dismiss an auto-detected flag with a note and run "Run Auto-Detection" again | Flag stays in `Dismissed` and is not re-raised from unchanged evidence | Dismissed tab |

### Limits to know
- Early Support Review Flags never automatically alter marks, attendance, or discipline records.
- Recording `Family Contact` logs the outreach note only and never sends an automatic SMS, WhatsApp, or portal message.
- Teachers get no notice when a plan is reviewed. They see the badge when they open the page.
- Parents never see lesson plans or syllabus coverage.
- Homework written here does not appear in Teaching Today.
- A topic cannot be renamed. Delete it (if unused) and add it again.
- The owner and principal can write a plan and mark it as reviewed themselves.

## Conduct & Wellbeing (`/office/conduct`)

Menu group: Academics. The heading on the page is "Restricted Conduct & Wellbeing".

**Who can open it:** `students.read_sensitive` or `setup.manage`. By default: owner, principal, receptionist. Teachers and accountants cannot open it. Everyone who can open it sees all cases, private notes included.

**What must exist first:** students. For the parent check: a verified guardian who has joined the portal.

**What is on the page, in order:** message line; "Record Conduct Case"; "Restricted Cases" (newest incident first).

### Form or section: Record Conduct Case

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Select student..." | List | Yes | Name and admission number. Only the first 25 students by name | Sarim Khan (GV-001) |
| "Category" (grey hint) | Text | Yes | Starts as "behaviour". 2 to 64 characters. **The parent sees this word** when the message is shared | behaviour |
| "Private staff note (parents never see this)" (grey hint) | Long text | Yes | At least 3 characters | Pushed another student in the queue at break. |
| "Message to parent (write here what the parent should read)" (grey hint) | Long text | Only when sharing | Free text | Sarim was reminded to wait his turn. Please speak to him at home. |
| "Share the message with verified guardians" | Tick box | No | Not ticked at the start | Test both ways |

**Buttons:** "Save Restricted Case" (grey until there is a student and a private note, and a message if the box is ticked).

### Form or section: Restricted Cases

Each case shows: student, date, category, status, "Private: ...", then "Parent sees: ..." or "Not shared with the parent."

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (message box that opens under a case) | Long text | Yes, to share | Up to 2000 characters | Sarim apologised today. Thank you for your help. |
| "Add follow-up action note (staff only)..." (grey hint) | Text | Yes, to add | 3 to 300 characters | Spoke to Sarim with the class teacher. |

**Buttons:** "Write message to parent" (not shared yet) or "Edit message to parent" (shared); "Share with parent" and "Cancel" in the open box; "Stop sharing" hides it from the parent at once and keeps the text; "Add Action".

**What parents see**

| Item | Parent sees it? |
|---|---|
| Date of the case | Yes, when shared |
| Category | Yes, when shared |
| Message to parent | Yes, when shared |
| Private staff note | Never |
| Follow-up actions | Never |
| Who wrote it, and the status | No |
| Cases that are not shared | No, the parent is not told they exist |

In the portal it is the card "Messages about behaviour". The card is hidden when nothing is shared. Any verified guardian of the child sees it, even without attendance, academic or fee access.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| CON-01 | Save a case for Sarim with only the private note | "Restricted conduct case recorded." The case shows today's date, "(open)" and "Not shared with the parent." | Parent portal: no card. Audit History: a case was created, without the text |
| CON-02 | Leave the private note empty | Button is grey | None |
| CON-03 | Private note "ab" and save | "String should have at least 3 characters" | None |
| CON-04 | Tick Share and leave the message empty | "Write the message to the parent above. The private note is not sent to them." Button is grey | None |
| CON-05 | Save a case with the message and Share ticked | "Parent sees: ..." with your message | Imran's portal: "Messages about behaviour" with date, category and message only |
| CON-06 | On the first case press Write message to parent, type, Share with parent | "Message shared with the parent." | Portal shows it after a refresh |
| CON-07 | Press Edit message to parent, change it, press Cancel | Old text stays | Portal unchanged |
| CON-08 | Edit and press Share with parent | New text shown | Portal shows the new text only |
| CON-09 | Press Stop sharing | "The parent can no longer see this message." and "Not shared with the parent." | Gone from the portal after a refresh. Write message to parent still has the old text ready |
| CON-10 | Add a follow-up note | "Follow-up action recorded." It is listed with today's date | Not in the portal |
| CON-11 | Type only 2 letters as the follow-up | "Add Action" is grey | None |
| CON-12 | As receptionist Hina Raza, open the page | She sees all cases and private notes. This is by design | None |
| CON-13 | As teacher Sana Tariq, open the address | "Access Denied (403)", no menu item | None |
| CON-14 | As a parent whose link is not verified | Nothing changes here | The parent sees no message |
| CON-15 | Publish Sarim's report card after saving a case | Nothing changes here | The report card says nothing about conduct |

### Limits to know
- The date is always today; there is no date field. Between midnight and 5:00 in the morning Pakistan time it is saved as the day before.
- The private note, category and student cannot be changed after saving, and a case cannot be closed or deleted. The status is always "open".
- Sharing sends no email, SMS or portal message. The parent sees it when opening the portal.
- Follow-up actions have no date field, and are not written to Audit History.

## Year-End Rollover (`/office/rollover`)

> **WARNING. Test this page last, and only in a test school, never with real students.** Rollover is meant to end every student's present placement and start a new one in the next year. Take a backup first.
>
> **At present the page cannot be used at all.** Both year lists stay empty, so "Preview Batch" can never be pressed and no batch can be made. This is a fault in the program, not in what you enter. Do tests ROLL-01 to ROLL-04 only, and stop there until it is repaired.

Menu group: Operations. The heading on the page is "Year-End Rollover & Promotion".

**Who can open it:** `setup.manage`. By default: owner and principal only.

**What must exist first (once the page is repaired):** a second school year in Guided Setup, for example "2027-28" from 2027-08-01 to 2028-06-30, with classes and sections for that year, and all results and fees of 2026-27 finished.

**What is on the page, in order:** message line; "Preview Promotion Batch"; "Rollover Batches".

### Form or section: Preview Promotion Batch

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| "Batch key" (grey hint) | Text | Yes | Starts as "PROMO-2026" (the present year). 2 to 64 characters. Each key is used once in a school | PROMO-TEST-1 |
| "Source year..." | List | Yes | Should list the school years. At present it has no years | 2026-27 (not possible at present) |
| "Target year..." | List | Yes | Should list the school years. At present it has no years | 2027-28 (not possible at present) |

**Buttons:** "Preview Batch" (grey until all three are filled, so it is always grey now).

### Form or section: Rollover Batches

No fields. When empty: "No rollover batches previewed yet." A batch row would show the key, version, number of students, status (DRAFT, COMMITTED or REVERSED) and number of exceptions.

**Buttons that would show on a batch:** "Commit Batch" while it is a draft; "Reverse Rollover" after it is committed. No batch can exist at present, so you cannot see them. Neither button asks "are you sure?".

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| ROLL-01 | As the owner, open the page | Heading, the form, and "No rollover batches previewed yet." | None |
| ROLL-02 | Open "Source year..." and "Target year..." | Correct behaviour: all school years. Present behaviour: only the grey first line. Record this as a known fault | The same years do show in Guided Setup, so your data is fine |
| ROLL-03 | Type a batch key and try Preview Batch | It stays grey | No student changes |
| ROLL-04 | As receptionist Hina Raza and as teacher Sana Tariq, open the address | "Access Denied (403)" | None |
| ROLL-05 | Only after repair, in a test school: preview, then check the numbers before committing | A DRAFT batch. No student has changed yet | Students: placements are unchanged |
| ROLL-06 | Only after repair: press Commit Batch | Status COMMITTED | Students: old placement ends today, new placement in the target year. Old attendance, results and unpaid challans must still be there |
| ROLL-07 | Only after repair: press Reverse Rollover | Status REVERSED | Students: back in the old placement, the new one is gone |

### Limits to know
- The page has no place to choose, for each student, promote, stay in the same class, graduate or leave, and no place to choose the new section or roll number. This must be built before rollover can be used.
- Exceptions would be shown only as a number, without the reasons.
- Until it is repaired, move a single student from the Students page: "Class history and changes", Change: transfer.


---

# Part 5. Finance, payroll, stock and approvals

## Fees & Finance (`/office/finance`)

**Who can open it:** the menu shows it to people with fees.collect or fees.refund. By default: Owner and Accountant. The Principal does not see it in the menu, and neither do teachers, the receptionist or parents.

**What each role can really do with the default roles (test with this in mind):**

| Action | Permission needed | Owner | Accountant | Principal (page opened by typing the address) |
|---|---|---|---|---|
| See rules, challans, payments, cashbook | fees.collect | Yes | Yes | No, lists stay empty |
| Save Rule | setup.manage | Yes | No, refused without any message on screen | Yes, but the saved rule is not visible to them |
| Choose a student in any list | students.read | Yes | **No, the student lists are empty** | Yes |
| Record & Allocate, Give discount, Post Entry, Match | fees.collect | Yes | Allowed, but payment and discount cannot be used because no student can be chosen | No |
| Preview, Issue Challans, Challan PDF | fees.collect | Yes | Yes | No |
| Refund | fees.refund | Yes | Yes | No, refused without a message |
| Export CSV | records.export | Yes | Yes | Yes |
| Approve an expense, Close Period, Reopen | setup.manage | Yes | No: `Permission denied: setup.manage` | Yes, but the cashbook is not shown |

So do the full test as **Owner (Ayesha Khan)**. To let Omar Farooq collect fees, give him a role that also contains "Search and view basic student profiles" (see Roles & Access).

**What must exist first:** campus, school year, classes, sections, and students with an active enrolment (Sarim Khan, Zara Ali, Hamza Iqbal). For the parent check: Imran Khan linked to Sarim, verified, with fee access.

**Money unit:** every amount on this page is typed in **rupees (PKR)**. The CSV file shows paisa (100 paisa = 1 rupee).

**Finance tabs**
1. `Fee Rules & Challans`: Create Fee Rule, Monthly Billing Run & Challans, Fee discounts.
2. `Payments & Receipts`: Collect Manual Payment, Receipts & Reversals.
3. `Payment Verification` for reviewing payment proofs.
4. `Cashbook & Close` for cashbook, reports, bank reconciliation and periods.
5. `Payment Methods` for receiving accounts and numbering.

### Finance checks after migration 0062

Use disposable school records and simulated email delivery. Keep the worker off against live school data during verification.

- **Accounts and QR** Upload a PNG or JPEG under Payment Methods. Verify that a guardian with fee rights at that campus can see the image. Another campus should not see it. Replace and remove it. A PDF must be refused.
- **Submission and review** Submit a screenshot with a bank reference. Check the staff notice and guardian acknowledgement. Filter by campus, class and section. Reject with a reason, resubmit and approve. Confirm that only approval changes the ledger. Verify expired links cannot view bills or receive payment emails.
- **View Proof** Open the same submission from Family Portal → Fees and Payment Verification. Choose the matching status filter. Check the image or PDF preview, Download proof, and Close. Viewing must leave the payment status unchanged.
- **Siblings** Use one reference for PKR 2,000 and PKR 3,000 in one submission. Import the matching PKR 5,000 statement line for the correct date and account. Both receipts should appear on that line. Neither may be matched again. A reviewer authorized for only one of two campuses must not see the combined proof.
- **Reminders** On a new billing run enter optional days before or after the due date. Blank means off. Check a test worker at the scheduled time. Settled or void bills should be skipped.
- **Reports** Choose the month under Cashbook & Close. Compare the CSV and PDF amounts with confirmed payments. Verify school-wide access is required. Receipt reports use payment date and the ledger uses the billing month.


A blue message bar under the heading shows results. It stays until the next message replaces it. It keeps an old success message when a later action fails without a message (see Limits).

### Tab Fee Rules & Challans: Create Fee Rule

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Fee name | Text | Yes (button is off when empty) | 1 to 120 characters. Hint inside: "For example: Monthly Tuition". This name is printed on the challan | `Monthly Tuition` |
| Fee type | List | Yes | Tuition (default), Transport, Admission, Other. Admission is charged once when an applicant is admitted; the other three are charged on every monthly run | `Tuition` |
| Amount (PKR) | Number | Yes | Must be more than 0. Default 4000 | `4000` |
| Charge from | Date | Yes | "First date this fee applies". Default today. The fee is used on a challan only if this date is on or before the **Last date to pay** of that challan | `2026-08-01` |

**Buttons:** `Save Rule` saves it and shows "Fee rule saved.". The rule then appears in the list below as, for example, "Monthly Tuition (tuition • monthly)  PKR 4,000.00". An Admission rule shows "(admission • one_off)".

**Important:** a saved rule cannot be edited, switched off or deleted on screen, and it applies to **every** active student in the school. Do not save throw-away rules of type Tuition, Transport or Other: they would be on every later challan.

### Tab Fee Rules & Challans: Monthly Billing Run & Challans

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Fee month | Month | Yes | "The month this fee is for". Default this month | `2026-12` |
| Last date to pay | Date | Yes | "Printed on the challan as the due date". Default today | `2026-12-31` |

**Buttons:**
- `Preview`: saves nothing. Shows "Preview only, nothing issued yet: 3 students, PKR 11,500.00 in total." It gives only the count and total, not a line per student. If no rule fits: "Nothing to issue: no fee rule has started by this last date to pay."
- `Issue Challans`: makes one challan per active student. Shows "Issued 3 challans (0 skipped)." A student who already has a challan for that month is skipped.
- `Challan PDF` (on each challan row): downloads the challan.

**Challan list, one row each:** number and month, for example "CH-2026-12-1A2B3C4D (2026-12)", then "Net: … • Paid: … • Arrears: … • issued". Status words: issued (nothing paid), partial, paid. The row does **not** show the student's name; open the PDF, or tell them apart by amount.

**Yellow box** (only when something is late): "Overdue Reminders: 1 challan(s) past due." It is only a count. No message is sent to parents.

**Challan PDF:** one sideways A4 page with three copies: "Bank / Cashier Copy", "School Copy", "Parent Copy". Each has Fee month, Pay before or on, Challan no., Issue date, Student, Father or Guardian, Class, Admission no., Roll no., the fee lines, then (if not zero) Discount, Unpaid from earlier challans, Already paid, and Total payable in figures and words. A fully paid challan is stamped PAID.

### Tab Fee Rules & Challans: Fee discounts

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Discount for | List | Yes | "Choose a student", then "Name (admission no)". Only the first 25 students by name | `Sarim Khan (GV-001)` |
| Fee | List | No | "Any one fee" (default) or one saved fee rule | `Monthly Tuition` |
| Kind of discount | List | Yes | Sibling (default), Scholarship, Concession. Only a label; it does not change the amount | `Sibling` |
| Discount amount (PKR) | Number | Yes | At least 1. If larger than the fee, the fee becomes 0, never negative | `500` |
| Reason for the discount | Text | Yes | 2 to 300 characters | `Brother also studies here` |

**Buttons:** `Give discount`. Message below: "Discount saved. The next billing run uses it." If an approval rule for Fee discounts is on: "Sent for approval. It is used on challans after it is approved."

**List below:** "Sarim Khan: PKR 500 off Monthly Tuition. Brother also studies here" with a badge Approved, Waiting for approval or Rejected.

A discount is used on **every** later monthly challan of that student, once per challan. It does not change challans already issued. It cannot be edited or removed on screen.

### Tab Payments & Receipts: Collect Manual Payment

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Student | List | Yes | "Select student...", then "Name (admission no)". Only the first 25 students by name | `Sarim Khan (GV-001)` |
| Receipt number | Text | Optional | Leave blank for automatic numbering or supply a unique receipt | `RCP-001` |
| Paid by | List | Yes | Cash (default), Bank Transfer, Cheque, Online. "Online" only records how it was paid | `Cash` |
| Amount received (PKR) | Number | Yes | More than 0 and not more than all the student still owes. Default 4000 | `2000` |
| Payment date | Date | Yes | Default today. The month of this date must be open. A future date is accepted | `2026-12-28` |

Enter a bank or wallet transaction reference for non-cash payments. For cheques, supply a reference or cheque number.

Choose open challans or leave them unselected to pay the oldest first. Select **Record & Allocate**. Pending cheques are allocated only at clearance.

### Tab Payments & Receipts: Receipts & Reversals

Each row: "RCP-001 • PKR 2,000.00 (confirmed)" and "2026-12-28 • cash • 1 allocation(s)". The student's name is not in the row; it is in the PDF.

**Buttons:**
- `Receipt PDF`: a plain page with receipt number, status, date, method, student, amount paid and how it was divided.
- `Refund` (only on confirmed payments): takes back the **whole** payment at once. Select a refund account or use the original receipt account, then confirm. It uses today's date and the fixed reason "Office reversal". Shows "Payment reversed and refund entry posted." The row changes to (reversed).

### Tab Cashbook & Close: Cashbook

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Month to show or close | Month | Yes | Same value as "Fee month" on the first tab | `2026-12` |
| Entry type | List | Yes | Expense (default), Other Income | `Expense` |
| Category | Text | Yes | 2 to 64 characters. Default "utilities" | `utilities` |
| Amount (PKR) | Number | Yes | More than 0. Default 1500 | `1500` |
| Entry date | Date | Yes | Default today. Its month must be open. A future date is accepted | `2026-12-28` |
| Description | Text | No | 2 to 300 characters if filled. Empty is saved as "Cashbook entry" | `Electricity bill December` |

**Boxes:** From earlier months, Fees received, Other income, Expenses and salaries, Refunds, Balance left. Balance left = earlier months + fees + other income − expenses − refunds. When something waits: "Waiting for approval: PKR 8,000.00. Not taken off the balance until it is approved, here or on the Approvals page."

**Buttons:**
- `Export CSV`: downloads `finance-2026-12.csv` with Date, Type, Category, Status, Amount_Paisa, Description.
- `Close Period`: closes the chosen month at once, without a question. Shows "December 2026 is closed." and "(closed)" beside the heading.
- `Post Entry`: saves the entry. Shows "Expense of PKR 1,500.00 is recorded in December 2026." An expense **above PKR 5,000** shows "Expense of PKR 8,000.00 is saved but not taken off yet. It waits for approval." Exactly 5,000 is recorded at once. Other income never waits.
- `Approve` (only on a waiting expense): "Expense of PKR 8,000.00 is approved and taken off the balance.", or, with two approvers, "Your approval is recorded. It now waits for the final approver on the Approvals page."

**Entries are listed** as "2026-12-28 • Expense (utilities): Electricity bill December  − PKR 1,500.00". A waiting one ends with "(waiting for approval)", a refused one with "(rejected, not counted)". Fees, refunds and salaries are added by themselves: "Fee received: Fee receipt RCP-001", "Refund: Refund for RCP-001: Office reversal", "Expense (salaries): Staff salaries for December 2026".

### Tab Cashbook & Close: Bank Settlement Reconciliation

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Bank reference | Text | Yes | 2 to 120 characters | `HBL-2812-01` |
| Amount (PKR) | Number | Yes | More than 0. Default 4000 | `4000` |

**Buttons:** `Match`. Shows "Settlement line recorded (unmatched)." The line uses today's date. Automatic matching requires the settlement date, total, reference and selected account to agree. Manual discrepancies require an audited explanation.

**Bank Statement CSV Import & Manual Match (Batch 4):**
- Upload a `.csv` file or paste CSV rows with configurable `Date column`, `Reference column`, and `Amount column` headers (with `Amounts in PKR` checked when amounts are in rupees).
- Click `Preview CSV` to inspect `matched`, `unmatched`, `ambiguous`, and `duplicate` row statuses before saving; click `Import Statement` to persist non-duplicate lines.
- For any `unmatched` settlement line, click `Manual Match`, select a confirmed payment from the dropdown, and click `Confirm`.
- **Financial Analytics (`/office/dashboards`):** Owners and accountants see the **Financial Analytics** section with KPI cards, monthly collection trend, aging breakdown, payment method breakdown, and class-wise collection.
- **Combined Sibling Payment (`/family`):** Guardians with 2+ verified children who have `View Fees` enabled see **Combined sibling payment**, allowing them to select open challans across multiple children and upload a single payment proof.

### Tab Cashbook & Close: Reopen Closed Period & Online Providers

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Reason for reopening | Text | No | 5 to 300 characters if filled. Empty is saved as "Audit adjustment" | `Late electricity bill` |
| Payment service | List | Yes | JazzCash (default), Easypaisa, Bank Sandbox | `JazzCash` |
| Amount (PKR) (beside Payment service) | Number | Yes | More than 0. Default 1000 | `1000` |

**Buttons:**
- `Reopen`: opens the month chosen in "Month to show or close". Shows "December 2026 is open again."
- `Create Online Intent`: works only after a student is chosen on the **Payments & Receipts** tab; otherwise the button is off. The answer comes in a browser pop-up.

"Configured Providers: None" stays as it is: **there is no screen to add a payment service**, so online payment cannot be used yet.

### Worked example with numbers (do it in this order, on an empty December 2026)

Rule: Monthly Tuition 4,000 for everyone, charge from 2026-08-01. Sarim has a 500 discount.

| Step | What you do | Numbers | Where each number appears |
|---|---|---|---|
| 1 | Fee month 2026-12, last date 2026-12-31, `Preview` | Sarim 4,000 − 500 = 3,500; Zara 4,000; Hamza 4,000; total **11,500** | Message bar only |
| 2 | `Issue Challans` | 3 challans | Challan list: one with Net 3,500, two with Net 4,000, all "issued". Dashboards, Outstanding Dues: 11,500. Parent portal of Sarim, Fees: "Fees due PKR 3,500", chip Unpaid. Sarim's PDF: 4,000, Discount - 500, Total payable 3,500 |
| 3 | Sarim pays 2,000, RCP-001 | 3,500 − 2,000 = **1,500 left** | Challan: Paid 2,000, "partial". Cashbook, Fees received: 2,000. Portal: "PKR 2,000 paid of PKR 3,500", chip Partly paid, "PKR 1,500 left to pay". PDF: Already paid - 2,000, Total payable 1,500 |
| 4 | Fee month 2027-01, last date 2027-01-10, `Issue Challans` **before Zara and Hamza pay** | Sarim: Net 3,500, Arrears 1,500. Zara and Hamza: Net 4,000, Arrears 4,000 | Sarim's January PDF: Unpaid from earlier challans 1,500, Total payable **5,000**. Portal: Fees due 5,000 |
| 5 | Sarim pays 5,000, RCP-002, date 2026-12-28 | 1,500 to December, 3,500 to January | Receipt row says "2 allocation(s)". Both of Sarim's challans are "paid". Portal: "All paid" |
| 6 | Zara 4,000 (RCP-003), Hamza 4,000 (RCP-004), date 2026-12-28 | Each pays December only | Their December challans "paid", January "issued". Fees received: 2,000 + 5,000 + 4,000 + 4,000 = **15,000** |
| 7 | Cashbook: Other Income 100,000 (category `donation`), Expense 1,500 | 15,000 + 100,000 − 1,500 | Balance left **113,500** |
| 8 | Expense 8,000 (category `repairs`) | Waits, balance does not move | Waiting for approval 8,000. Balance left 113,500. Dashboards, Pending Expenses: 1 |
| 9 | Approve it | 113,500 − 8,000 | Balance left **105,500** |
| 10 | Pay approved December payroll of 59,000 (see Payroll) | 105,500 − 59,000 | Expenses and salaries 68,500. Balance left **46,500** |
| 11 | Refund RCP-004 (Hamza) | 46,500 − 4,000 | Refunds 4,000. Balance left **42,500**. Hamza's December challan is "issued" again. Outstanding Dues: Zara 4,000 + Hamza 8,000 = **12,000** |

The arrears figure on a challan row is fixed when the challan is issued and does not fall later. The PDF does recalculate it, so the PDF is the correct one after a payment.

### Tests

Do these as Owner unless another role is named.

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| FEE-01 | Save the rule Monthly Tuition, Tuition, 4000, 2026-08-01 | "Fee rule saved." and the rule in the list with PKR 4,000.00 | In the "Fee" list under Fee discounts. Audit History: finance.fee_rule.created |
| FEE-02 | Clear Fee name | `Save Rule` is off | None |
| FEE-03 | Name `Zero Test`, amount `0`, `Save Rule` | Nothing is saved. No error text is shown (known gap) | Rule list unchanged after refresh |
| FEE-04 | Save `Admission Fee`, type Admission, 10000, 2026-08-01 | "(admission • one_off)" in the list | Not on monthly challans. When an applicant is admitted (Admissions), a challan "ADM-…" of 10,000 for month "ADM-2026-12" appears, due on the start date |
| FEE-05 | `Preview` with last date `2026-07-31` | "Nothing to issue: no fee rule has started by this last date to pay." | None |
| FEE-06 | Worked example steps 1 and 2 | Messages and rows as in the table | Dashboards, parent portal, PDF as in the table |
| FEE-07 | Press `Issue Challans` again for 2026-12 | "Issued 0 challans (3 skipped)." No second challan | None |
| FEE-08 | `Challan PDF` for Sarim | PDF with 3 copies, discount and total | None |
| FEE-09 | Worked example step 3 | "Payment recorded and allocated." Receipt number box is emptied | Cashbook, Dashboards (Collections), parent portal. Audit History: finance.payment.collected |
| FEE-10 | Sarim, receipt `RCP-900`, amount `99999` | Refused: nothing is saved. The reason is not shown on screen (known gap) | Receipts list and cashbook unchanged |
| FEE-11 | Use the used number `RCP-001` again, any amount | The page says "Payment recorded and allocated." but **no** new payment is made (known defect) | Receipts list and cashbook unchanged |
| FEE-12 | Select a student and enter a valid cash amount. Leave the receipt number blank. | Recording generates a unique receipt number | Check Receipts & Reversals |
| FEE-13 | Worked example steps 4 to 6 | Arrears, two allocations and statuses as in the table | January PDF totals; parent portal "All paid" for Sarim |
| FEE-14 | `Receipt PDF` for RCP-002 | PDF with status CONFIRMED and two allocated lines | Imran Khan can download it in the portal under Receipts |
| FEE-15 | `Refund` on RCP-004 | "Payment reversed and refund entry posted."; row "(reversed)"; Refund button gone | Hamza's challan open again; a Refund line in the cashbook of today's month; the receipt disappears from the parent portal. Audit History: finance.payment.refunded |
| FEE-16 | Fee month 2026-11, last date 2026-12-20, `Issue Challans` | Three more challans; yellow box "3 challan(s) past due." | Parent portal: chip Overdue. This adds 11,500 to dues, so do it after the worked example |
| FEE-17 | Sign in as Accountant (Omar) and open the page | Page opens; rules and challans are visible; student lists are empty | None |
| FEE-18 | As Accountant, fill a rule and press `Save Rule` | Nothing is saved and no message (needs setup.manage) | None |
| FEE-19 | Sign in as Teacher or Receptionist | No Fees & Finance in the menu | Typing the address opens the frame with empty lists |
| FEE-20 | As parent Imran, open the portal | Only Sarim's fees and receipts, never Zara's or Hamza's | Without fee access on the link, no fee data |
| DIS-01 | Give Sarim the 500 discount before issuing (no approval rule on) | "Discount saved. The next billing run uses it."; badge Approved | Next challan |
| DIS-02 | Leave the student or reason empty | The browser asks you to fill the field | None |
| DIS-03 | Amount `0` | The browser refuses it (at least 1) | None |
| DIS-04 | Turn on a Fee discounts rule (approver Principal), then as Owner give Zara 500 | "Sent for approval. It is used on challans after it is approved."; badge Waiting for approval | Approvals of Kashif Ahmed: "PKR 500 fee discount for Zara Ali" |
| DIS-05 | Send exactly the same discount for Zara again | "The same discount is already waiting for approval" | One request only |
| DIS-06 | Issue the next month while it waits, then approve it and issue one more month | First challan at 4,000, the next at 3,500 | Challan PDFs |
| CASH-01 | Worked example step 7 | Two messages and the new balance | Dashboards for period 2026-12: Net Cashflow and Campus Breakdown |
| CASH-02 | Expense of exactly `5000` | Recorded at once | Not in Approvals |
| CASH-03 | Expense of `8000`, category `repairs`, "Repair of classroom fans" | "…is saved but not taken off yet. It waits for approval." | With an Expenses rule: in Approvals. Without one: a yellow line there "Expenses: 1 waiting, but nobody is chosen to approve them yet." |
| CASH-04 | As Owner, no Expenses rule: `Approve` | Approved and taken off, even when you entered it yourself | Dashboards |
| CASH-05 | Rule with approver Principal: Owner presses `Approve` | "This stage must be decided by: Principal" | Kashif can decide it in Approvals |
| CASH-06 | As Accountant, press `Approve` on a waiting expense | "Permission denied: setup.manage" | None |
| CASH-07 | Category with one letter, or amount 0 | `Post Entry` is off | None |
| CASH-08 | Description with one letter | "String should have at least 2 characters" | None |
| CASH-09 | `Export CSV` | File downloads; 1,500 rupees is shown as 150000 | None |
| CASH-10 | `Close Period` for 2026-12, then post an expense dated 2026-12-28 | "December 2026 is closed.", then "Finance period 2026-12 is closed; reopen with authority and reason before editing" | Payments, refunds and payroll in December are also refused. A refused payment or refund shows no message |
| CASH-11 | Reason `abc`, `Reopen` | "String should have at least 5 characters" | None |
| CASH-12 | Reason `Late electricity bill`, `Reopen` | "December 2026 is open again."; "(closed)" is gone | Audit History: finance.period.reopened |
| CASH-13 | Choose a month never used, such as 2025-01, `Reopen` | "Finance period not found" | None |
| CASH-14 | Choose month 2027-01 | From earlier months = the December balance | None |
| CASH-15 | Bank reference `HBL-2812-01`, 4000, `Match` | "Settlement line recorded (unmatched)." | Dashboards, Unmatched Bank Lines + 1 |
| CASH-16 | Choose Sarim on Payments & Receipts, go to Cashbook & Close, JazzCash, `Create Online Intent` | Pop-up: "Online payment provider 'jazzcash' is disabled or not configured" | None |

### Limits to know
- Save Rule, Record & Allocate, Refund and Match show **no message when they are refused**. If nothing new appears in the list, it was not saved.
- Student lists on this page hold only the first 25 students by name, without a search.
- No screen for: a fee for one class or one student, quarterly or yearly fees, late fee, an end date for a fee, editing or stopping a rule or discount, cancelling a challan, part refunds, a refund reason, a payment reference, campus, or payment service setup.
- A challan with a 100% discount has Net 0 and stays "issued" in the office list; it is not overdue.
- Preview counts students even when their challan for that month already exists.
- The refund date is today, so the refund goes into this month's cashbook even if the payment was in an earlier month.
- Late payment sends no message to parents. The amount simply shows as Overdue in their portal.
- The trip fee in Trip Consent and transport routes in Library & Stock are not added to challans.

---

## Payroll (`/office/payroll`)

**Who can open it:** payroll.read. By default: Owner and Accountant. The Principal does not have it.

| Action | Permission | Owner | Accountant |
|---|---|---|---|
| See salaries, runs, payslip PDFs | payroll.read | Yes | Yes, but people appear as "Staff 1a2b3c4d" because staff names need staff.read |
| Prepare Payroll | payroll.prepare | Yes | Yes |
| Save Salary | payroll.manage | Yes | No |
| Approve or reopen | payroll.approve | Yes | No |
| Pay, add missing or record historical payment | payroll.pay | Yes | No |
| Reverse a verified error or recovery | payroll.reverse | Yes | No |

Use school-wide permissions for these actions. Run financial scenarios in a disposable school with test funds only.

Do the full test as **Owner**.

**What must exist first:** staff profiles (Sana Tariq, Bilal Hussain) on the staff list. For the unpaid leave test: an **approved** leave of type Unpaid. The cashbook month of the payment date must be open.

**Money unit:** rupees (PKR).

**What is on the page:** heading "Payroll Processing" with the month and Prepare button; Staff Monthly Salary (PKR); Saved Salaries; Payroll Runs.

### Form: heading area

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Salary month | Month | Yes | Default this month | `2026-12` |

Use **Prepare Payroll** to calculate a draft, then review and recalculate if needed. Staff see the payslip after approval.

### Form: Staff Monthly Salary (PKR)

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Staff member | List | Yes | "Select staff...", then names | `Sana Tariq` |
| Salary effective from | Month | Yes | Applies from this month through the month before the next rate | `2026-12` |
| Basic salary (PKR) | Number | Yes | More than 0. "Fixed pay for one month" | `60000` |
| Allowances (PKR) | Number | No | 0 or more. Default 0. "Extra pay, such as transport or house rent" | `5000` |
| Deductions (PKR) | Number | No | 0 or more. Default 0. "Taken off every month, such as tax or a loan" | `2000` |

The line "Pay each month: PKR 63,000.00" changes as you type. Below it: "Approved unpaid leave is taken off when the month is prepared."

Use **Save Salary** to update the selected effective month. Saved Salaries shows the rates for that month. Check that affected drafts refresh automatically and posted payslips retain their original amounts.

### Section: Payroll Runs

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Date salaries are paid | Date | Yes | Default today, not later than today. "The cashbook records the salaries on this date" | `2026-12-28` |

Approve Payroll freezes the draft without touching funds. Use Reopen for correction only with a zero paid balance and a reason. Recalculate and review again before approving.

Use Pay for one employee or Pay Salaries for the remaining balances. Choose a funding account, method, date, amount for an individual payment and reference for a digital payment. View Payment History shows receipts and reversal controls. Confirm a reversal only for recovered funds or an actual recording error.

For historical posted payroll, verify the original evidence before using Historical funding account and Record in cashbook or adding missing staff. Reverse historical expense compensates an entire verified entry on the selected date. An unassigned historical expense returns to the unassigned balance. Individual receipts remain unverified.

With no active funding accounts, open Funding & Balances → Add Funds. Enter an amount and description, then choose + Create funding account in Receiving account. Choose the actual type and name and press Create Funding Account. Verify the new account is selected, both inputs are retained and no contribution has been recorded. Only press Add Funds for a genuine entry in the test school. Users without account management see guidance to contact the owner.

In Fees & Finance, select a funding account for manual entries. For refunds, use the original receipt account or select the actual refund account. Check that a backdated expense cannot create a negative balance on any intervening day.

### Worked example: net pay with unpaid leave

| Part | Amount (PKR) |
|---|---|
| Basic salary | 60,000 |
| Allowances | + 5,000 |
| Deductions | − 2,000 |
| Normal pay | 63,000 |
| One day = basic salary ÷ 30 | 2,000 |
| 2 days of approved unpaid leave | − 4,000 |
| **Net pay** | **59,000** |

The day rate always uses 30 days and the basic salary only, not allowances. Pay never goes below 0. Absence without approved unpaid leave does **not** reduce pay.

To make it: Sana opens My Leave, Type of leave `Unpaid`, First day `2026-12-29`, Last day `2026-12-30`, Reason `Family matter`. The approver approves it in Approvals. Then press `Prepare Payroll` for 2026-12.

The draft and PDF show PKR 59,000. Approval makes the payslip visible. Only the amount actually recorded as paid appears in the cashbook.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| SAL-01 | Save Sana: 60000, 5000, 2000 | "Salary saved for Sana Tariq: PKR 63,000.00 a month."; row in Saved Salaries | Nowhere else until approved |
| SAL-02 | No staff member, or basic salary empty or 0 | `Save Salary` is off | None |
| SAL-03 | Allowances `-5` | "Input should be greater than or equal to 0" | None |
| SAL-04 | Approve Sana's 2 unpaid days, then `Prepare Payroll` for 2026-12 | "…prepared with 1 payslip(s)…"; Unpaid leave: 2d; PKR 59,000.00 | Sana's My Payslips is still empty for December |
| SAL-05 | Change Sana's basic salary to 63000, save, `Prepare Payroll` again | New numbers: 66,000 − 2 × 2,100 = 61,800. Set it back to 60000 and prepare again: 59,000 | None |
| SAL-06 | Download a prepared payslip | Draft PDF | Hidden from staff |
| SAL-07 | Approve with zero funds | Approved and unpaid | No expense |
| SAL-08 | Sign in as Sana | PKR 59,000 outstanding | Own PDF available |
| SAL-09 | Sign in as Bilal | Cannot access Sana’s slip or receipts | No salary disclosure |
| SAL-10 | Try paying from an empty account | Shortfall shown | No balance change |
| SAL-11 | Add PKR 60,000 owner funds and pay Sana PKR 20,000 | PKR 39,000 outstanding | Receipt and notification, PKR 40,000 available |
| SAL-12 | Pay Salaries | Fully paid | PKR 1,000 remains |
| SAL-13 | In a test school reverse a verified mistake in the next open month | Outstanding reopens | Net salary payments in the reversal month decrease |
| SAL-14 | Sign in as Accountant | Prepare available, approve, pay and reverse hidden | No owner funding action |
| SAL-15 | Sign in as Principal, Teacher or Receptionist | No Payroll in the menu | Own payslips are on My Payslips |

Use separate test data for the finance example.

### Limits to know
- Leave is counted in the month in which it **starts**. Leave from 30 December to 2 January takes all 4 days from December.
- Save different January and February rates, then correct January. Verify the January draft refreshes, February keeps its rate and posted December stays unchanged.
- In a second session, change a salary or approve unpaid leave. Try approving the old draft from the first session. Check for a conflict or a refreshed draft. Review the new amounts before approving.
- A payment date in a different month shows the cashbook month. Future dates and closed cashbook periods remain unavailable.
- No screen to remove a saved salary, unpost a month, correct a posted payslip, add a bonus for one month, or enter a bank account.
- Check Audit History for approval, payment and reversal events.
- Salaries never wait in Approvals, whatever the amount.

---

## Operations: Library, Stock & Inventory, Assets, Transport, Pickup & Visitors

Operations is split into focused pages under the **Operations** menu group (with `/office/operations` preserved as a hub):
- **Library (`/office/library`):** Requires `library` module entitlement + `library.*` (or `setup.manage`). Includes dashboard cards, searchable Book Catalogue, bulk auto-barcoded Physical Copies (409 on duplicate barcode), 5-step Issue Book (student & staff server-side search, configurable loan duration), persistent Active Loans (Return with `Good`/`Damaged`, Renew with reason, Mark Lost), Overdue & Reminders (in-app notice without duplicates), Borrowing History, Library Settings, and CSV export.
- **Stock & Inventory (`/office/inventory`):** Available under `core` + `inventory.*` (or `setup.manage`). Includes dashboard cards, Stock Register with decimal quantities (`pieces`, `boxes`, `packets`, `reams`, `kilograms`, `litres`), Room-Wise Inventory balances, Stock In (with optional Cashbook expense linking), Stock Out / Consumption, Room-to-Room Transfers (any valid quantity + before/after preview), Physical Adjustments (pending/approve/reject), Supply Requests (Teacher submit -> Principal/Owner approve -> Storekeeper partial/full issue), Movement History & Reversals, and CSV export.
- **Assets (`/office/assets`):** Available under `core` + `assets.*` (or `setup.manage`). Includes dashboard cards, Asset Register (auto/manual tag, warranty expiry, optional Cashbook expense linking), Assignment & Return to Store, Maintenance Lifecycle (`Reported` -> `Under Repair` -> `Completed`/`Cancelled` with nullable actual cost & optional Cashbook expense linking), Damage/Loss/Retirement/Recovery, Timeline History, and CSV export.
- **Transport (`/office/transport`):** Requires `transport` module entitlement. Create routes, assign student riders.
- **Disabled sections (31 December 2026)** Verify Authorised Pickup and Visitor Register are absent from the sidebar and Operations tabs. Both old URLs should show Operations. Skip older pickup and visitor page checks below.


### End-to-End Acceptance Scenarios (A–E)

1. **Scenario A (Library):** Register `Mathematics Grade 7`, add `5` copies, issue `1` to a student (`4` available), refresh or sign in as a second librarian, return the copy from Active Loans (`5` available, history retained).
2. **Scenario B (Inventory):** Register `100` markers in `Main Store`, transfer `20` to `Grade 7-A`, record consumption of `5` in `Grade 7-A`, receive `50` donated markers in `Main Store` -> `Main Store = 130`, `Grade 7-A = 15`, `Total = 145`, all `4` movements in Movement History.
3. **Scenario C (Assets):** Register a projector, assign to `Grade 7-B`, report maintenance & mark `Under Repair`, complete repair with `PKR 2,000` actual cost and `Record a new payment` -> asset returns to `Active` with `1` PKR `2,000` cashbook expense.
4. **Scenario D (Supply Request):** Teacher requests `10` markers -> Principal approves (stock unchanged) -> Storekeeper issues `6` (`Partially Issued`) -> Storekeeper issues `4` (`Issued`, `10` deducted total).
5. **Scenario E (Isolation & Permissions):** Verify Librarian cannot view/edit Stock (`403`), Teacher sees only own borrowed books/assets and supply requests, and cross-school IDs are rejected (`404`).

---

### Legacy Operations Reference (`/office/operations`)

**Who can open it:** setup.manage or students.manage. By default: Owner, Principal, Receptionist. Not teachers, the accountant or parents.

| Action | Permission | Owner and Principal | Receptionist |
|---|---|---|---|
| Add Book Title, Add Copy, stock, assets, routes | setup.manage | Yes | No: "Permission denied: setup.manage" |
| Issue Loan, Return, Assign Student Rider, Grant Pickup | students.manage | Yes | Yes |
| Handover, Check In Visitor, Check Out | students.read | Yes | Yes |
| Room, stock and asset lists | staff.read | Yes | Lists are empty, no message |

**What must exist first:** students; at least two rooms for stock (Timetable page, section Rooms, "Room name", `Add room`), for example `Store Room` and `Science Lab`.

**What is on the page:** heading "Library, Stock, Assets, Transport, Pickup & Visitors", then four panels: Library Catalogue & Loans; Stock & Asset Maintenance; Transport & Authorised Pickup; Visitor Register. A green bar shows success, a red bar shows the reason for a refusal.

The boxes have no label above them. The names below are the grey text inside each box, which disappears when you type.

### Panel: Library Catalogue & Loans

| Field (text in the box) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Book title | Text | Yes | 2 to 200 characters | `Science for Grade 7` |
| Author | Text | Yes | 2 to 160 characters | `A. Rahman` |
| Title ID | Text | Yes | A long code. It fills itself after `Add Book Title`. Do not type here | leave as filled |
| Copy Barcode | Text | Yes | 2 to 64 characters, unique in the school | `LIB-0001` |
| Select copy... | List | Yes for a loan | "LIB-0001 (available)" or "(on_loan)". The new copy is chosen by itself | `LIB-0001 (available)` |
| Select student... | List | Yes for a loan | Names only, first 25 students | `Sarim Khan` |
| Loan ID to return | Text | Yes for a return | A long code. Fills itself after `Issue Loan` | leave as filled |

**Buttons:** `Add Book Title` ("Book title "Science for Grade 7" created."), `Add Copy` ("Library copy LIB-0001 added."), `Issue Loan` ("Loan issued (ID: …)."), `Return` ("Book copy returned."). A loan is always for 7 days and always to a student.

**Copy the Loan ID from the green message and keep it.** After a page refresh there is no list of loans, and without the ID the book cannot be returned on screen.

### Panel: Stock & Asset Maintenance

| Field (text in the box) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Stock name | Text | Yes | 2 to 160 characters | `Whiteboard markers` |
| Category | Text | Yes | 2 to 48 characters. Default "stationery" | `stationery` |
| Select room... | List | Yes | Rooms from Timetable. **Also the "from" room of a transfer** | `Store Room` |
| Qty | Number | Yes | Whole number, 0 or more. Default 10 | `10` |
| Item to transfer... | List | Yes for a transfer | "Whiteboard markers (10)". The number is the total in all rooms | `Whiteboard markers (10)` |
| Destination room... | List | Yes for a transfer | Must differ from the "from" room | `Science Lab` |
| Asset tag | Text | Yes | 2 to 64 characters, unique in the school | `AST-001` |
| Asset name | Text | Yes | 2 to 160 characters | `Projector` |
| Asset for repair... | List | Yes for a repair | "AST-001 • Projector" | `AST-001 • Projector` |
| Maintenance issue | Text | Yes for a repair | 3 to 300 characters | `Lamp does not turn on` |

**Buttons:** `Register Stock Item` ("Stock item registered."), `Transfer 1 Unit` ("Stock moved between rooms.", always one unit), `Register Asset` ("Asset registered."), `Log Asset Maintenance` ("Maintenance log recorded.").

### Panel: Transport & Authorised Pickup

| Field (text in the box) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Route name | Text | Yes | 2 to 120 characters | `Route 1 Gulberg` |
| Vehicle # | Text | Yes | 2 to 48 characters | `LEB-1234` |
| Driver name | Text | Yes | 2 to 120 characters | `Rashid Mehmood` |
| Route... | List | Yes for a rider | Saved routes | `Route 1 Gulberg` |
| Student... (riders) | List | Yes for a rider | First 25 students | `Zara Ali` |
| Stop name | Text | Yes for a rider | 2 to 120 characters | `Main Market` |
| Student... (pickup) | List | Yes for pickup | First 25 students | `Sarim Khan` |
| Pickup person | Text | Yes | 2 to 160 characters | `Usman Khan` |
| Relation | Text | Yes | 2 to 64 characters. Default "Uncle" | `Uncle` |

**Transport regression checks** (Operations → Transport, on a test school with Transport enabled)

1. As Owner, create a shared two-seat route. Assign a Campus A student at Main Market today and a Campus B student at Canal tomorrow. Confirm the owner sees both stop options and zero available seats.
2. As staff limited to Campus B, expand the route. Only Canal should appear in the stop filter. The current stop count should be zero until the reservation starts. Both seats remain reserved.
3. As Owner, cancel the scheduled booking and assign the same student starting today. Confirm the seat can be reused.
4. On an empty test route, assign a different student starting 18 days ago and remove them effective 8 days ago. Try assigning another route starting 12 days ago and then 8 days ago. Both attempts should report an overlap. Starting 7 days ago should succeed. Verify both real assignments remain in history.
5. Remove the current rider effective today. Confirm a replacement assignment starting today succeeds.

**Buttons:** `Create Transport Route` ("Transport route created."), `Assign Student Rider` ("Student assigned to transport route.", starts today), `Grant Pickup` ("Pickup grant issued (ID: …).", valid for 24 hours), `Handover` ("Pickup handover verified and recorded."). `Handover` works only for the pickup granted just before, on the same open page. It records that the identity card was checked, although the page does not ask you; check the card yourself.

### Panel: Visitor Register

| Field (text in the box) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Visitor name | Text | Yes | 2 to 160 characters | `Tariq Mahmood` |
| Purpose of visit | Text | Yes | 2 to 200 characters | `Meeting with the principal` |

**Buttons:** `Check In Visitor` ("Visitor checked in."), `Check Out` on each visitor ("Visitor checked out."). A visitor who left shows "Checked out". The list keeps all visitors, newest first, without times.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| LIB-01 | Add the title, then the copy LIB-0001 | Two green messages; the copy is in the list as (available) | Nowhere else |
| LIB-02 | Issue LIB-0001 to Sarim | "Loan issued (ID: …)."; the copy shows (on_loan) | Not on the student's record and not in the parent portal |
| LIB-03 | Issue the same copy to Zara | "Library copy is already on loan or unavailable" | None |
| LIB-04 | Press `Return` | "Book copy returned."; (available) again | None |
| LIB-05 | Paste the same Loan ID and press `Return` again | "Loan already returned" | None |
| LIB-06 | Add a second copy with barcode LIB-0001 | Not saved. Message is only "Request failed (500)" | None |
| LIB-07 | Book title with one letter | "String should have at least 2 characters" | None |
| LIB-08 | As Receptionist, `Add Book Title` | "Permission denied: setup.manage" | Loans do work for this role |
| STO-01 | Register Whiteboard markers, Store Room, 10 | "Stock item registered."; (10) in the list | Not in the cashbook |
| STO-02 | Keep Store Room chosen, destination Science Lab, `Transfer 1 Unit` | "Stock moved between rooms." The total stays 10; the amount per room is not shown | None |
| STO-03 | Destination = Store Room | "Source and destination rooms must differ" | None |
| STO-04 | From room with none of this item, for example a third room | "Insufficient stock in source room" | None |
| STO-05 | Qty `-5` | "Input should be greater than or equal to 0" | None |
| STO-06 | Register AST-001 Projector, then log the issue | Two green messages. The log itself is not shown anywhere on screen | None |
| STO-07 | Register AST-001 again | "Request failed (500)", nothing saved | None |
| STO-08 | Create the route, then assign Zara | Two green messages. There is no list of riders | No fee is added to the challan |
| STO-09 | Grant Pickup for Sarim, then `Handover` | Two green messages | Not in the parent portal |
| STO-10 | Refresh the page, look at `Handover` | It is off; the earlier grant cannot be used any more | None |
| STO-11 | Check in the visitor, then `Check Out` | Row with `Check Out`, then "Checked out" | None |
| STO-12 | Sign in as Teacher and as Accountant | No Library & Stock in the menu | None |

### Limits to know
- No screen for: a list of titles, loans, riders, pickup grants or repair logs; a due date; loans to staff; more than one unit per transfer; adding or using up stock; changing or deleting anything; ending a rider; a bus-late message; the visitor's host.
- Overdue books are not shown or reminded.
- Nothing here is written in Audit History.
- Pickup here is separate from "Collect from school" in the parent portal, which comes from the guardian's own settings.

---

## Approvals (`/approvals`)

**Who can open it:** the menu shows it to people with setup.manage or attendance.correct (Owner, Principal), and to any other staff member who is an approver in a rule or has sent something for approval. Parents do not have this page. The tab "Approval rules" is only for setup.manage.

**Who sees which requests:** Owner and Principal see all. Others see what they sent, what is for them, what they decided and what their role helps to decide. A receptionist also sees admission requests.

**What must exist first:** at least two active staff logins with different roles, for example Owner Ayesha Khan and Principal Kashif Ahmed, because nobody may approve their own request by default.

**What is on the page:** tabs `Waiting for you (n)`, `All waiting (n)`, `Finished`, `Approval rules`. The page refreshes itself every minute. If something waits in an area without a rule, a yellow line says, for example, "Leave: 1 waiting, but nobody is chosen to approve them yet." with the button `Choose approver`.

### Form: Approval rules, Add or change a rule

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| What needs approval | List | Yes | Exam results (default), Admissions, Leave, Attendance changes, Fee discounts, Expenses, Announcements | `Fee discounts` |
| Number of approvals | List | Yes | One person approves (default); Two people approve, one after the other | `One person approves` |
| Approver (one approval) | List | Yes | Roles that may approve: by default Accountant, Owner, Principal, Receptionist. Below it: "Now: Kashif Ahmed". Teacher is not offered. Default Principal | `Principal` |
| First approver (two approvals) | List | Yes | Same list. Default Principal | `Principal` |
| Final approver (two approvals) | List | Yes | Same list, a different role. Default Owner | `Owner` |
| An approver may also approve what they sent themselves. Tick this if one person does both jobs. | Tick box | No | Default off | leave off |

**Help text per area:** Exam results "Before a result can be published to parents."; Admissions "Before an applicant can be admitted."; Leave "Leave asked for by parents and for staff."; Attendance changes "Corrections after the register was submitted."; Fee discounts "Before a discount is used on a challan."; Expenses "Expenses above PKR 5,000. Smaller ones are recorded at once."; Announcements "Circulars, before parents and teachers see them."

**Yellow warnings before saving:**
- "Choose two different approvers for two stages." (Save is off)
- "Nobody has one of the chosen roles yet, so requests would wait until someone is given it."
- "Only Kashif Ahmed has this role, and nobody can approve what they sent themselves. If Kashif Ahmed also sends these, tick the box below." This is only a warning; you may save.
- "This replaces the present rule for Fee discounts. Requests already waiting keep the old approvers."

**Buttons:** `Save rule` ("Rule saved."). In "Approval rules in use": `Turn off` asks "Turn off approval for Fee discounts? New ones will follow the normal process of that page." Requests already waiting must still be decided. With no rules: "No area needs approval yet."

### Section: a request card

It shows the area, the title, "Sent by …. Request opened …", who it waits for, and a badge.

| Badge | Meaning |
|---|---|
| Waiting | Nobody has finished deciding it |
| Approved / Rejected | Finished |
| Sent back | Returned for correction (admissions only) |
| Time ran out | Not decided within 72 hours |
| Withdrawn | Cancelled, or replaced by a newer one |

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Show | List | No | Appears when a tab holds more than one area. "All areas" (default) or one area | `All areas` |
| Why is it rejected? … will see this. | Text | Yes, to reject | Up to 500 characters | `Not needed this month` |
| What must be corrected? … will see this. | Text | Yes, to send back | Up to 500 characters. Admissions only | `Add the birth certificate` |

**Buttons:**
- `View details` / `Hide details`: the facts of the record, the approval stages and "Decide before …".
- `Approve`: no question is asked.
- `Reject`: opens the reason box; then `Reject` or `Cancel`.
- `Send back for correction`: admissions only; then `Send back` or `Cancel`.
- `Send again`: on a request whose time ran out (not for admissions).
- `Move to the new approval rule`: on a waiting request after its rule was replaced.

**Messages:** "PKR 500 fee discount for Zara Ali: approved."; with a second stage "…: approved. It now waits for the Owner."; "…: rejected."; "…: sent for approval again."

### How the rules work

| Rule | What happens |
|---|---|
| Stages | The second approver can decide only after the first. "Rejected" at any stage ends the request |
| Own request | Not allowed unless the tick box is on. Text: "You sent this, so someone else must approve it" |
| For yourself | Leave for you cannot be approved by you, even if a colleague sent it: "This is for you, so someone else must approve it" |
| Two stages | One person cannot do both: "You approved an earlier stage, so someone else must approve this one" |
| Wrong role | "This stage must be decided by: Principal". This also stops the Owner when the rule names only the Principal |
| Time limit | Always 72 hours from the request; there is no field for it. After that: Time ran out. The sender, Owner or Principal can press `Send again` |
| Nobody can decide | Yellow text: "Under this rule nobody can decide it. Choose another approver in Approval rules, or allow approving one's own there. Then move this request to the new rule." |
| Buttons on other pages | The Approve buttons in Fees & Finance, Exams & Results and Principal Overview obey the same rule |

### The seven areas

| Area | How a request is made | If there is no rule | On Approve | On Reject |
|---|---|---|---|---|
| Exam results | Exams & Results, "Results: Review, Approve & Publish": open a student, `Submit result`. The exam must have the tick "Each result must be approved before it is published…" (on by default). Without the tick the result is approved at once and no request is made | A person with results.approve (Owner, Principal) presses `Approve` on the Exams page, but not for a result they submitted | The result becomes "Approved, not published". **Parents still do not see it.** Owner or Principal must press `Publish to parents`; then it is in the parent portal | "Sent back" on Exams & Results with the reason. The teacher corrects it and presses `Submit again` |
| Admissions | Admissions, Application review: open the applicant, `Send for approval`. Documents must be complete and a planned assessment finished | It cannot be sent. The page asks the Owner or Principal to "Choose who approves admissions" | Status approved, and a form Admission number, Section, Roll number, Start date with `Admit and enrol` appears. The student is created only by that button; the admission fee challan too | Status rejected. It can be corrected and sent again. `Send back for correction` gives status returned |
| Leave (student) | Parent portal, "Ask for leave": First day, Last day, Reason, `Send request` | It is saved but nobody can decide it. Yellow line in Approvals | On those dates the teacher's register has the pupil on Leave with "Approved leave: …". Registers already submitted do not change | The register is not changed. The parent gets no message and sees no status |
| Leave (staff) | My Leave: `Send request for n days`; or Staff Attendance & Leave, `Request Leave on Behalf of Staff` | It is saved but nobody can decide it. My Leave says "The school has not chosen who approves leave yet. Your request is saved." | My Leave: Approved. Leave balance goes down. Listed under Upcoming approved leave. A day already marked Absent becomes On leave. Unpaid leave lowers pay in Payroll | My Leave: Rejected, with name and reason. Balance unchanged |
| Attendance changes | Teaching Today: open a submitted register, change a mark, write "Correction reason...", `Submit Correction`. With a rule this waits, even for the Principal | Applied at once: "Correction applied (v2)." | The mark changes in the register, the parent portal, Principal Overview and reports | The register stays as it was |
| Fee discounts | Fees & Finance, `Give discount` | Approved at once | Badge Approved; used on the next challans, not on old ones | Badge Rejected; never used |
| Expenses | Fees & Finance, Cashbook, an Expense above PKR 5,000 | It still waits. Owner presses `Approve` in the cashbook, also for their own. There is no way to reject it without a rule | Taken off the balance; counted on Dashboards | "(rejected, not counted)" in the cashbook |
| Announcements | Calendar & Circulars, Circulars, `Write a circular`, `Publish` | Published at once | Parents and staff in its audience see it. If it was a change to a published circular, the new wording replaces the old and people confirm again | "Not approved" in the Circulars list; `Edit` and send again. A rejected change leaves the old wording in place |

**Titles you will see:** "Result of Sarim Khan, First Term", "Admission of Ali Raza", "Leave for Sarim Khan", "Casual leave for Sana Tariq", "Attendance change for Grade 7 - A, 28 Dec 2026", "PKR 500 fee discount for Zara Ali", "PKR 8,000 expense: Repair of classroom fans", "Announcement: Winter timings", "Change to announcement: Winter timings".

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| APV-01 | As Owner, open Approval rules in a new school | "No area needs approval yet." | None |
| APV-02 | Save: Fee discounts, One person approves, Principal | "Rule saved."; listed with "Principal (Kashif Ahmed)" and "Nobody approves what they sent themselves" | Audit History: approval_policy.created |
| APV-03 | As Owner, give Zara a 500 discount. Sign in as Kashif | `Waiting for you (1)`, title "PKR 500 fee discount for Zara Ali"; details show Student, Class, Discount, Type, Applies to, Reason | Fees & Finance: Waiting for approval |
| APV-04 | As Owner, open the same request | No Approve button; "This stage must be decided by: Principal." | None |
| APV-05 | Kashif: `Approve` | "PKR 500 fee discount for Zara Ali: approved."; it moves to Finished | Badge Approved in Fees & Finance; next challan 3,500 |
| APV-06 | Send another discount (amount 300). Kashif: `Reject` with an empty reason | The red `Reject` button in the box is off | None |
| APV-07 | Write `Not needed this month`, `Reject` | "…: rejected."; the reason is in the details | Badge Rejected; not on the challan |
| APV-08 | Rule: Expenses, Two people, First Principal, Final Owner. As Accountant, post an expense of 8000 | All waiting: "Stage 1 of 2: waiting for the Principal (Kashif Ahmed)". Omar now has Approvals in his menu, without decision buttons | Cashbook: waiting for approval |
| APV-09 | Kashif approves, then Ayesha approves | "…It now waits for the Owner.", then "…: approved." | Only after the second approval does the cashbook balance fall |
| APV-10 | With the same rule, post 8000 as **Owner**; Kashif approves stage 1 | Owner sees "You sent this, so someone else must approve it." and the yellow text that nobody can decide it (if Ayesha is the only owner) | Fix: save the rule with the tick box on, then `Move to the new approval rule` and approve again |
| APV-11 | Choose two approvals and the same role twice | "Choose two different approvers for two stages."; `Save rule` is off | None |
| APV-12 | No Leave rule: Sana sends leave on My Leave | Yellow line "Leave: 1 waiting, but nobody is chosen to approve them yet."; `Choose approver` opens the rules with Leave chosen | My Leave: "The school has not chosen who approves leave yet. Your request is saved." |
| APV-13 | Save a Leave rule with approver Principal | The waiting leave becomes a request by itself, sent by Sana | My Leave: "Waiting for the Principal (Kashif Ahmed)" |
| APV-14 | Kashif approves Sana's leave | "Casual leave for Sana Tariq: approved." | My Leave Approved and days left lower; Staff Attendance & Leave, Upcoming approved leave |
| APV-15 | Kashif asks for his own leave | Kashif sees "You sent this, so someone else must approve it." | Needs another person with the approver role, or the tick box |
| APV-16 | Parent Imran asks leave for Sarim, 2026-12-29 to 2026-12-30, `Fever`; Kashif approves | Title "Leave for Sarim Khan" | Sana's register for 29 December: Sarim on Leave, "Approved leave: Fever" |
| APV-17 | Rule: Attendance changes, Principal. Sana corrects Zara from Present to Absent | Details show "Zara Ali (GV-002): Present → Absent" and the reason | Teaching Today: "Correction submitted for supervisor approval." After approval the mark changes in the register and the parent portal |
| APV-18 | Send the same correction again while it waits | Refused on Teaching Today: "A correction for one of these students is already waiting for approval" | One request only |
| APV-19 | Rule: Exam results, Principal. Sana submits Sarim's result; Kashif approves | Marks are shown in the details | Exams & Results: Approved, not published. Parent sees it only after `Publish to parents` |
| APV-20 | Rule: Admissions, Principal. Owner or Receptionist sends an applicant; Kashif: `Send back for correction` | "…: sent back." | Application review: returned; it can be corrected and sent again |
| APV-21 | Send it again; Kashif approves | "Admission of …: approved." | Application review: `Admit and enrol` form. After it: the student in Students and an ADM challan if an Admission fee exists |
| APV-22 | Enable Announcements with owner approval for principals. As principal, publish a circular | Details show Goes to, Title, Message, Priority, Attached files, Must be confirmed | Waiting for approval until an owner approves. The principal cannot decide it |
| APV-23 | Withdraw a waiting circular, or a waiting leave on My Leave | The request is in Finished as Withdrawn | Circular or leave: Withdrawn |
| APV-24 | `Turn off` the Fee discounts rule, confirm | It leaves the list | New discounts are Approved at once |
| APV-25 | Sign in as Teacher who sent nothing | No Approvals in the menu | It appears after they send leave or a correction |
| APV-26 | Two browsers: Kashif has the same request open twice and approves in both | The second is refused ("This request is already approved"); the card then moves to Finished, so the text may show only for a moment | One decision only |

### Limits to know
- 72 hours cannot be changed on screen, and you cannot test "Time ran out" without waiting.
- The API allows up to five stages; the screen offers one or two.
- One rule covers the whole school and one whole area. Student leave and staff leave share the Leave rule.
- Approving a result, an applicant or a discount is not the last step: publish the result, enrol the applicant, issue the next challans.
- No email or SMS is sent about a new request or a decision. People must open the page.
- Salaries, refunds, payments and trip consent never come here.
- An expense dated in a closed month cannot be approved until the month is reopened.
- The page shows the latest 150 requests.


---

# Part 6. Communication, parents and governance

## Notifications (`/office/notifications`)

The page heading is **Messages**. The menu name is **Notifications**.

**Who can open it:** the menu item shows for `setup.manage` or `guardians.verify`: owner, principal and receptionist. Only `setup.manage` (owner, principal) can really write messages. See "Limits to know" for the receptionist.

**What must exist first:** at least one class, one student, one guardian with a **verified** link to that student (Guardians page). For staff messages: at least one other staff member who has joined and has a login. For email: the server must have its email account set up, and the parent or staff member must have an email address.

**What is on the page, in order:**
1. **Write a message**: the form.
2. **Sent messages**: the last 30 messages, newest first.
3. **Saved messages**: messages kept for later use.
4. **Messages to you**: messages other people sent to you. It shows only when you have some. Opening the page marks them as read.
5. **Automatic absence alerts** shows portal deliveries, scheduled notices, cancellations and legacy test records.

### Form: Write a message

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Send to | List | Yes | Default **Everyone (parents and staff)**. Group *Parents*: **All parents**, **Parents of one class**, **Parents of one student**. Group *Staff*: **All staff**, **All teachers**, **One staff member** | Parents of one student |
| Class | List | Yes, when shown | Shows only for **Parents of one class**. First option "Select class...". Options read "section name (section code)", without the grade name | A (its code) for Grade 7 A |
| Find student | Text | No | Shows only for **Parents of one student**. Placeholder "Name or admission no.". Narrows the next list (25 at most). Typing clears the chosen student | Sarim |
| Student | List | Yes, when shown | Shows only for **Parents of one student**. First option "Select student...". Options read "name (admission no.)" | Sarim Khan (GV-001) |
| Staff member | List | Yes, when shown | Shows only for **One staff member**. First option "Select staff member...". Options read "name (role)". You are not in the list | Sana Tariq |
| Subject (optional) | Text | No | At most 200 characters | Fee reminder |
| Message | Long text | Yes | At most 10,000 characters, English or Urdu. Placeholder "Write anything you want, in English or Urdu." | Dear parent of {student_name}, please visit {school_name} before Friday. |
| Also send by email | Tick box | No | Default off. Greyed out when the server has no email account set up | Off first, then on |

**Fill-in buttons** (text before them: "Optional, filled in for you:"). Each adds a word in brackets at the end of the message. It is replaced with the real value when sent.

| Button | Adds | Becomes |
|---|---|---|
| Student name | `{student_name}` | The child's name. A parent with two children in the group sees both names. Button is hidden for Everyone and all staff choices |
| School name | `{school_name}` | Green Valley School |
| Today's date | `{date}` | 28 December 2026 |

**Who each "Send to" choice reaches**

| Choice | Reaches |
|---|---|
| Everyone (parents and staff) | All verified parents, and all other active staff logins |
| All parents | Every parent with a verified link. A parent with several children is counted once |
| Parents of one class | Verified parents of students now in that class |
| Parents of one student | Verified parents of that student. The message shows only under that child |
| All staff | Every active staff login except you |
| All teachers | Staff with the Teacher role, or with a current teaching assignment |
| One staff member | That person only |

**Text under the form:** "Always shown in the parent portal." / "Staff read it in My Messages when they sign in." / "Parents read it in the parent portal. Staff read it in My Messages.", then "SMS and WhatsApp are not connected yet, so messages cannot go there."

**Counting line:** "Goes to **1 parent**. 1 parent can open the parent portal now." If some have not joined: "; the others will see it after they join". With email ticked it adds "1 will get an email."

**Buttons**

| Button | What it does |
|---|---|
| Send message | Sends at once. There is no second question. Greyed out until there is a message and at least one person |
| Send failed emails again | Inside an opened sent message, only when an email failed (or waited more than 10 minutes) |
| Save | Keeps the message under the typed name. It is not sent |
| Use | Puts a saved message in the form |

### Section: Saved messages

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Save the message above as | Text | Yes, to save | 2 to 64 characters. Placeholder "For example: Fee reminder". The same name again changes the saved message. A saved message can have at most 4,000 characters | Fee reminder |

### Section: Sent messages
Each line shows the subject (or the first 60 letters), date and time, who it went to, how many people, and for staff "Read by 1 of 5 staff". With email: "Emails: 1 sent, 0 waiting, 0 failed" (zero parts are left out). Press the line to read the text. `{student_name}` stays in brackets here, because each parent got a different text.

### Section: Automatic absence alerts
Confirmed absences go to eligible guardians of the affected child. Refresh alerts reloads delivery history. Delivered to portal means the message is available in the inbox and does not confirm that the guardian has read it. Messages wait until school quiet hours end. A correction cancels a waiting alert or posts a correction for a visible one. Historical test records stay separate under their original statuses. Processing the legacy test outbox cannot send portal alerts.

### What is really sent

| Thing | Parent portal / My Messages | Email | SMS / WhatsApp |
|---|---|---|---|
| Message written here | Yes, at once | Only if **Also send by email** is ticked | No |
| New or changed calendar event, circular, trip, parent-teacher meeting, booking | Yes, automatically | No | No |
| Confirmed absence or correction | Yes, automatically for eligible guardians after quiet hours | No | No |
| Parent or staff invitation | No. You copy the link yourself | No | No |
| Leave decision, new homework, result, fee bill, receipt | No message. The parent sees the change on their own page | No | No |

Email goes out directly from the server a moment after you press Send. It does not need the separate worker program.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| NOT-01 | As owner choose **Parents of one student**, Find student `Sarim`, choose Sarim Khan. Do not write anything yet | "Goes to 1 parent." **Send message** stays grey | Nowhere |
| NOT-02 | Subject `Fee reminder`, message with {student_name} and {school_name}. Press **Send message** | Green note "Sent to 1 parent." Form becomes empty. New line under Sent messages: "Parents of Sarim Khan" | Imran Khan's portal, card **Messages from the school**, with "Sarim Khan" and "Green Valley School" filled in. Audit History: `message.sent` |
| NOT-03 | Choose **Parents of one class** but no class | "Choose who to send it to." Send is grey | Nowhere |
| NOT-04 | Choose **Parents of one student** and a student with no verified parent, for example Hamza Iqbal before his parent is linked | "No verified parent is linked here yet. Link and verify one on the Guardians page." Send is grey | Nowhere |
| NOT-05 | Choose **One staff member**, Sana Tariq. Message `Please bring your lesson plan on Monday.` Send | "Sent to 1 staff member." Line shows "Read by 0 of 1 staff" | Sana: note "You have a new message from the school" on Teaching Today, and the text on My Messages with a "New" mark |
| NOT-06 | Sign in as Sana, open My Messages. Return as owner and refresh | "Read by 1 of 1 staff" | Sana's note on Teaching Today is gone |
| NOT-07 | Choose **All teachers** and send a short message | Sent to Sana and Bilal | My Messages of Sana and Bilal. Not Hina, not Omar |
| NOT-08 | Choose **Everyone (parents and staff)** and send | "Sent to X parents and Y staff members." You are not counted | Every parent portal, every My Messages. The principal sees it under **Messages to you** on this page |
| NOT-09 | Send with **Also send by email** ticked, to Sarim's parent who has `<parent email>` | "1 email(s) are being sent now; see the result under Sent messages." The line changes from "1 waiting" to "1 sent" in a few seconds | The inbox (or spam folder) of `<parent email>`. School name at the end. Also in the portal |
| NOT-10 | Send by email to a parent with no email address | Counting line says "0 will get an email." The message is still sent | Portal only |
| NOT-11 | Write a message, name it `Fee reminder`, press **Save** | `Saved as "Fee reminder". It has not been sent.` | Only in Saved messages |
| NOT-12 | Press **Use** at Fee reminder, change the text, press **Save** with the same name | One saved message, with the new text | Nowhere else |
| NOT-13 | Name it `F` (one letter) | **Save** is grey | Nowhere |
| NOT-14 | Send one message in Urdu | Text runs right to left | Same in the parent portal |
| NOT-15 | Enable guardian notifications, then submit a new absence outside quiet hours as an assigned teacher. Open Notifications as principal. | One portal delivery per eligible guardian without dispatch. Replaying the submission creates no duplicates. | Check the affected child’s messages in the guardian portal. Other children do not see it. |
| NOT-16 | Correct that absence to Present. Approve it if required. | One correction appears after the change takes effect. Pending or rejected changes produce none. | The guardian sees the original date and a correction without internal staff notes. |
| NOT-17 | Confirm an absence during quiet hours and correct it before release. | Scheduled changes to Cancelled before delivery. | Neither message appears in the guardian inbox. |
| NOT-18 | Sign in as Sana or Omar and open the address | "Access Denied (403)" | Not in their menu |
| NOT-19 | Sign in as receptionist Hina | The page opens, but shows "Could not count the people. Refresh the page." and nothing can be sent | Known problem, see the limits |

### Limits to know
- A sent message cannot be edited, deleted or taken back.
- Nobody can reply. The parent portal and My Messages are read-only.
- "Read by" is counted for staff only. There is no read mark for parents.
- A saved message cannot be deleted. There is no button for it.
- No separate worker or manual dispatch is needed. Check notification settings, guardian link verification, alert permission and portal consent if no alert appears.
- Training students (admission no. starting TRAIN-) never make an absence alert, but their sample guardian is counted in "All parents".
- "1 sent" for email means the mail server accepted it. A wrong address can still bounce later.
- Contact preferences (language, channel, permission to email) have no screen.

## Calendar & Circulars (`/office/communications`)

**Who can open it:** every staff member. Changing things needs `setup.manage` or `attendance.correct`: owner and principal. Teachers, receptionist and accountant only read, confirm circulars, see trips of their classes, and manage their own meeting times. Parents see the same things in the Family Portal.

**What must exist first:** campus, school year, classes and sections. For meetings: staff profiles, best with teaching assignments. For answers: a verified, joined parent.

**What is on the page:** four buttons: **Calendar**, **Circulars**, **Trip Consent**, **PTM**. The open one stays in the address (`?tab=calendar`, `circulars`, `trips`, `ptm`). A green or red message at the top tells the result of each action.

**Automatic portal messages:** they go to parents with a verified link and to staff the item is for. The person who did the action is not told. Nothing goes by email or SMS.

### The two choices "Who is it for?" and "Where?"
Used by events and circulars.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Who is it for? | List | Yes | **Parents and staff** (default), **Parents only**, **All staff only**, **Teachers only** | Parents and staff |
| Where? | List | Yes | **Whole school** (default), **One campus** (only when the school has two or more campuses), **Chosen classes** | Chosen classes |
| Campus | List | Yes, when shown | Shows for **One campus** | Main Campus |
| Classes (n chosen) | Tick boxes | At least one, when shown | Shows for **Chosen classes**. Buttons **Choose all** / **Choose none** | Grade 7 - A |

With **Chosen classes**, staff means only the teachers who now teach those classes.

### Tab: Calendar
**On the tab:** list **Show** (Everything, Event, Holiday, Exam, Meeting, Trip, Fee deadline), button **Add event** (owner, principal), the month with **Previous**, **Today**, **Next**, and the entries of the chosen day below it.

#### Form: Add event / Edit event

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Type of event | List | Yes | **Event** (default), **Holiday**, **Exam**, **Meeting**, **Trip**, **Fee deadline** | Event |
| Title | Text | Yes | 2 to 200 characters | Sports Day |
| First day | Date | Yes | Default today. A past date is accepted | 2027-01-12 |
| Last day | Date | Yes | Not before First day | 2027-01-12 |
| All day | Tick box | No | Default on. Hidden for Holiday | Off |
| Starts at | Time | Yes, when shown | Shows when All day is off. Default 09:00 | 09:00 |
| Ends at (optional) | Time | No | After the start when it is one day | 13:00 |
| Description (optional) | Long text | No | At most 2,000 characters | Parents are welcome on the ground. |
| Who is it for? / Where? | See above | Yes | For Holiday the first is locked: "A holiday is always for everyone." | Parents and staff / Whole school |
| Tell these people in their portal messages | Tick box | No | Default on | On |

**Buttons:** **Add to calendar** / **Save changes**. On an entry: **Edit**, **Cancel event** (asks "Cancel this event and tell people?" Yes / No).

**Entries you cannot edit here:** Guided Setup holidays ("From the school calendar in Guided Setup."), trips ("From Trip Consent."), meeting days ("From PTM.").

#### Tests: Calendar

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| CAL-01 | Add Sports Day with the values above | "The event is on the calendar." Go to January 2027, choose the 12th: entry with "9:00 AM – 1:00 PM • Parents and staff: Whole school" | Portal: **School calendar**, **Notices and dates** (Coming up), and **Messages from the school**. Staff: My Messages and their Calendar tab |
| CAL-02 | Title with one letter | **Add to calendar** is grey | Nowhere |
| CAL-03 | One day, Starts at 13:00, Ends at 09:00 | "The end time must be after the start time." Button is grey | Nowhere |
| CAL-04 | Set First day later than Last day | Last day moves to the same day by itself | Nowhere |
| CAL-05 | Where? = Chosen classes, tick nothing | Button is grey | Nowhere |
| CAL-06 | Add type Exam, `Maths test`, 2027-01-13, Chosen classes: Grade 7 - A | Saved | Seen by Imran Khan and by Sana. Not by a parent of Grade 7 B, and not by Bilal unless he also teaches Grade 7 A |
| CAL-07 | Add type Meeting, `Staff meeting`, 2027-01-14, Who = All staff only | Saved | My Messages of staff. Not in any parent portal |
| CAL-08 | Add type Holiday, `Kashmir Day`, 2027-02-05 to 2027-02-05, Whole school | Blue note: "The chosen classes have no school on these days, so attendance does not wait for a register." Saved | Principal Overview with date 2027-02-05: "Not a school day (weekend, holiday or outside the school year)". Portal calendar |
| CAL-09 | Edit Sports Day to 2027-01-19 | "The event was changed." | Parent message "This event was changed. It is now 19 January 2027, 9:00 AM – 1:00 PM." |
| CAL-10 | Edit something with **Tell these people...** off | Saved | Calendar changes. No new message |
| CAL-11 | **Cancel event** then **Yes** | "The event was cancelled." It disappears | Message "This event was cancelled. It was on ...". Gone from the portal calendar |
| CAL-12 | Set **Show** to Holiday | Only holidays, also those from Guided Setup | Nowhere |
| CAL-13 | As Sana open the tab | No **Add event**, no **Edit** | Only entries for her are shown |

### Tab: Circulars
**On the tab:** for owner and principal the list **Show** (**All in use**, Published, Scheduled, Draft, Waiting for approval, Not approved, Withdrawn) and the button **Write a circular**. Then one card per circular.

#### Form: Write a circular / Edit circular

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Title | Text | Yes | 2 to 200 characters | Winter uniform |
| Message | Long text | Yes | 2 to 4,000 characters | Students must wear the winter uniform from 4 January 2027. |
| Priority | List | Yes | **Normal** (default), **Important**, **Urgent** | Important |
| Language of the message | List | Yes | **English** (default), **Urdu**. It only labels the text; nothing is translated | English |
| Who is it for? / Where? | See above | Yes | Parents and staff / Whole school | Parents and staff / Whole school |
| Attach files (optional) | Files | No | "PDF, JPG or PNG, up to 5 files of 5 MB each." | A small PDF |
| Ask people to confirm that they have read it | Tick box | No | Default **on** | On |
| When? | List | Yes | **As soon as I publish it** (default), **At a later time**. Hidden when editing a published circular | As soon as I publish it |
| Show it from | Date and time | Yes, when shown | Shows for **At a later time**. A past time gives "This time has passed, so it is shown at once." | A time 5 minutes from now |

**Buttons in the form:** **Publish** (or **Schedule**, or **Save changes**), **Save as draft** (not for a published one), **Remove** beside each file.

**Buttons on a card**

| Button | When it shows | What it does |
|---|---|---|
| I have read this | You are a reader (not the writer), it asks for confirmation, and you have not confirmed | Records your confirmation. Then "You confirmed this" |
| Publish / Schedule | Draft, for owner and principal | Publishes the draft |
| See who (n) / Who gets it (n) | Owner and principal | List of people with "Confirmed ..." or "Not yet", and **Remind the n not yet confirmed** |
| Edit | Owner and principal, no change waiting for approval | Opens the form |
| Withdraw / Discard | Owner and principal | Asks "Take it away from everyone?" or "Discard this draft?" |

**Statuses**

| On screen | Meaning | Who sees it |
|---|---|---|
| Draft | Saved only | Owner, principal |
| Waiting for approval | The active Announcements rule requires review for this writer | Owner, principal, approvers |
| Published | Out now | The chosen readers |
| Scheduled | Published, with a later time. It appears by itself | Owner, principal until then |
| Not approved | Rejected. "The reason is on the Approvals page. Edit it to send it again." | Owner, principal |
| Withdrawn | Taken away. Find it with **Show** = Withdrawn | Owner, principal |

#### Tests: Circulars

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| CIR-01 | Write Winter uniform with the values above and press **Publish** (no approval rule on) | "Published to X people." Badges Important and Published, "0 of X confirmed" | Portal: yellow box **Needs your reply**, and a message "There is a new circular from the school. Please open it and confirm that you have read it." Staff: this tab and My Messages |
| CIR-02 | As Imran press **I have read this** | It moves to **Notices and dates**, "From the school" | Owner sees "1 of X confirmed", and in **See who** "Confirmed" with the time |
| CIR-03 | As Sana press **I have read this** here | "Thank you. The school can see that you have read it." | Owner's count goes up |
| CIR-04 | As owner: **See who**, then **Remind the ... not yet confirmed** | "A reminder was sent to X people." | Message "Reminder: Winter uniform" only for those who did not confirm |
| CIR-05 | **Edit** the published circular, change the text, **Save changes** | Yellow warning first. Then "changed 1 time", confirmations are 0 again | It returns to **Needs your reply**. Message "This circular was changed. Please read it again..." |
| CIR-06 | Open **Edit** and save without a change | "Nothing was changed" | Nowhere |
| CIR-07 | Write `Draft test`, press **Save as draft** | "Saved as a draft. Nobody else can see it." | Not in the portal, not for Sana |
| CIR-08 | **Publish** on the draft card | Published | Portal and staff |
| CIR-09 | Write one with **At a later time**, 5 minutes ahead, **Schedule** | "It will be shown from ...". Badge Scheduled | Not in the portal before the time. After it, refresh: it is there, with its message |
| CIR-10 | Attach a PDF and a JPG, publish | File buttons with name and size | The parent can open both files. They are also in Files & Exports, Stored Files |
| CIR-11 | Attach a Word file, or a PDF over 5 MB | "... PDF, JPG and PNG files up to 5 MB can be attached." It is not added. The file window normally hides other types | A rejected line stays in Files & Exports |
| CIR-12 | Choose 6 files | "Attach at most 5 files." | Nowhere |
| CIR-13 | Where? = Chosen classes, Grade 7 - B | "Parents and staff: Grade 7 - B" | Not visible to Imran (Grade 7 A) |
| CIR-14 | Turn off **Ask people to confirm...**, publish | No counting bar | Portal: directly in **Notices and dates** |
| CIR-15 | Priority Urgent | Red badge Urgent | Portal message title starts "Urgent: " |
| CIR-16 | **Withdraw**, **Yes** | "The circular was withdrawn." It leaves "All in use" | Gone from the portal. The old message about it stays |
| CIR-17 | Enable Announcements with owner approval for principals. Publish as principal | "Sent for approval. People see it once it is approved." | Approvals page. After Approve it is in the portal |
| CIR-18 | With the rule on, reject one with a reason | Badge Not approved | The reason is on Approvals |
| CIR-19 | As principal with owner review required, edit a published circular | "The change was sent for approval. People see the old wording until then." | Portal shows the old text until approval |
| CIR-19a | As owner with the rule on, publish a circular and edit it | Both versions publish directly | No pending approval. Scheduled circulars still wait for their date |
| CIR-19b | As owner, clear **Require owner approval for principal circulars** and save the Announcements rule | A new principal circular publishes directly | Existing requests keep their original approvers |
| CIR-19c | As owner, open an existing waiting circular, choose Edit and Publish | Published immediately when no future date is set | The previous request is withdrawn |
| CIR-20 | As Sana | No **Write a circular**, no **See who** | Only circulars for her |

Turn the approval rule off again after CIR-19 if you do not want it.

### Tab: Trip Consent
**On the tab:** button **Plan a trip** (owner, principal), then one card per trip.

#### Form: Plan a trip / Edit trip

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Name of the trip | Text | Yes | 2 to 200 characters | Lahore Museum visit |
| Date of the trip | Date | Yes | Today or later | 2027-01-21 |
| Parents answer by (optional) | Date | No | Today up to the trip day. "Without a date they can answer until the day of the trip." | 2027-01-18 |
| Leaves at (optional) | Time | No | Needed if "Back at" is filled | 08:30 |
| Back at (optional) | Time | No | After "Leaves at" | 14:00 |
| Where to? (optional) | Text | No | At most 200 characters | Lahore Museum |
| Meeting point (optional) | Text | No | At most 200 characters | School main gate |
| Transport (optional) | Text | No | At most 200 characters | School bus |
| Teacher in charge (optional) | Text | No | At most 200 characters. Free text, not a list | Sana Tariq |
| What to bring (optional) | Text | No | At most 200 characters | Lunch and water |
| Fee for one pupil in PKR (optional) | Number, in **rupees** | No | 0 or more, up to 1,000,000. "Shown to parents. It is not added to their fee challan." | 500 |
| More details (optional) | Long text | No | Keep it under 2,000 characters (the box lets you type 4,000, but the server refuses it) | Students return by school bus. |
| Who may go? | List | Yes | **Chosen classes** (default), **Whole school** | Chosen classes |
| Classes (n chosen) | Tick boxes | At least one, for Chosen classes | | Grade 7 - A |

**Buttons**

| Button | What it does |
|---|---|
| Send to parents / Save and ask again | Saves. After an edit all earlier answers stop counting |
| See answers | List of pupils with Allowed, Not allowed or No answer yet, the parent's name and note. Filter **Show** |
| Remind parents without an answer | In See answers, while the trip takes answers |
| Edit | Until the trip day |
| Close answers | "Take no more answers?" The trip stays |
| Cancel trip | "Cancel the trip and tell people?" |

**Statuses:** **Taking answers**, **Answers closed** (closed by you, or the last day is over), **Cancelled**.

#### Tests: Trip Consent

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| TRI-01 | Plan the trip above | "Sent. Parents see it in their portal." Counts: 0 allowed, 0 not allowed, 2 no answer yet (Sarim and Zara) | Portal **Needs your reply** with all details and "Fee PKR 500". School calendar on 2027-01-21. A message. Teachers of Grade 7 A get it in My Messages |
| TRI-02 | As Imran type the note `He is allergic to nuts` and press **Allow** | "Your answer was saved." | Owner: "1 allowed". See answers: Sarim Khan, "answered by Imran Khan", the note |
| TRI-03 | As Imran open "Details, or change your answer" and press **Do not allow** | Badge Not allowed | Owner: 0 allowed, 1 not allowed |
| TRI-04 | As owner: See answers, **Remind parents without an answer** | "A reminder was sent to 1 parent." or "No parent with a login is left to remind." | "Reminder: Lahore Museum visit" for parents without an answer |
| TRI-05 | **Edit** the time, **Save and ask again** | Warning first. "Changed. Parents are asked again." All pupils: no answer yet | The trip returns to **Needs your reply** |
| TRI-06 | Back at 08:00, Leaves at 08:30 | "The trip must end after it starts." | Nowhere |
| TRI-07 | Fill only **Back at** and send | Red message "Choose a start time too" | Nowhere |
| TRI-08 | Try a past trip date | The date field does not accept it | Nowhere |
| TRI-09 | No class ticked | **Send to parents** is grey | Nowhere |
| TRI-10 | **Close answers**, **Yes** | "No more answers are taken." | A parent without an answer no longer sees the question. The trip stays in the calendar |
| TRI-11 | **Cancel trip**, **Yes** | "The trip was cancelled and people were told." | Message "This trip was cancelled...". Gone from the calendar. A parent who had answered sees it as Cancelled |
| TRI-12 | As Sana (Grade 7 A) | She sees the trip and **See answers** for her classes. No Edit | Bilal does not see it unless he teaches Grade 7 A |
| TRI-13 | Look at Fees & Finance after TRI-01 | No new charge | Correct: the trip fee is never billed |

### Tab: PTM
**On the tab:** button **Plan a meeting day** (owner, principal), then one card per meeting day. A teacher sees only days with times of their own.

#### Form: Plan a meeting day

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Title | Text | Yes | 2 to 200 characters. Default "Parent-teacher meeting" | Parent-teacher meeting |
| Classes (n chosen) | Tick boxes | At least one | | Grade 7 - A and Grade 7 - B |
| Teachers (n chosen) | Tick boxes | At least one | Shows after a class is ticked. Teachers of these classes are ticked by themselves. Others show "does not teach these classes" | Leave as it is |
| Date | Date | Yes | Today or later; the start must not be past | 2027-01-15 |
| Parents book by (optional) | Date | No | Today up to the meeting day | 2027-01-13 |
| From | Time | Yes | Default 09:00 | 09:00 |
| To | Time | Yes | Default 12:00, after From | 12:00 |
| Minutes for each parent | Number | Yes | 5 to 120, default 10 | 10 |
| Minutes between parents | Number | Yes | 0 to 60, default 0 | 0 |
| Leave time for a break | Tick box | No | Default off | On |
| Break from | Time | Yes, when shown | Default 10:30 | 10:30 |
| Break to | Time | Yes, when shown | Default 10:45, after Break from | 10:45 |
| Place (optional) | Text | No | At most 200 characters | Main hall |
| Note for parents (optional) | Long text | No | At most 2,000 characters | Please come five minutes early. |

The blue line counts for you. With the values above and two teachers: "This makes 16 times for each teacher, 32 in all."

**Button:** **Make times and tell parents**. On a card: **See all times** (teachers: **See my times**), **Cancel day** ("Cancel the whole day and tell people?").

#### Window: the times of a day
List **Show**: All times, Booked only, Free only. Each time is Free, Booked or Done.

| Button | When | What it does |
|---|---|---|
| Book for a parent | Free; owner, principal | Opens **Search a pupil** (type 2 letters), **Pupil**, **Book** |
| Remove | Free | "Nobody can book it then. Sure?" |
| Notes | Booked or Done | Opens the notes form |
| Cancel booking | Booked | "Cancel and tell the parents?" The time is free again |

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Search a pupil | Text | Yes, to find one | At least 2 letters | Zara |
| Pupil | List | Yes | "Choose", or "Nobody found" | Zara Ali (GV-002) |
| What was agreed (parents see this) | Long text | No | At most 2,000 characters | Sarim will practise fractions daily. |
| Notes for the school only | Long text | No | At most 2,000 characters. Parents never see it | Check progress in February. |
| Follow up on (optional) | Date | No | Any date | 2027-02-15 |

Button in the notes form: **Save and mark as done**.

#### Tests: PTM

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| PTM-01 | Plan the day above | "32 times for 2 teachers are ready. Parents can book now." Badge Planned, "0 of 32 booked" | Portal card **Parent-teacher meetings**, a message, School calendar. Sana and Bilal: My Messages and this tab |
| PTM-02 | As Imran (Sarim, Grade 7 A) press 9:00 AM under Sana Tariq | "Your meeting is booked." "Your time: 9:00 AM – 9:10 AM" | Owner: "1 of 32 booked". Sana's list shows Sarim Khan, and she gets a message |
| PTM-03 | As Imran look for Bilal Hussain | Not shown, if Bilal teaches only Grade 7 B | Correct |
| PTM-04 | Another parent opens the same teacher | 9:00 AM is not offered. If two press at once, the second sees "This time was just taken. Choose another one" | Never two bookings for one time |
| PTM-05 | As owner: **Book for a parent** for Sarim with Sana again | "A time with this teacher is already booked. Cancel it first to change it" | Nowhere |
| PTM-06 | As owner: book Zara Ali with Sana at 9:10 AM | "Booked for Zara Ali. The parents and the teacher were told." | Zara's parent portal |
| PTM-07 | Book Hamza Iqbal (Grade 7 B) with Sana, who teaches only Grade 7 A | "This teacher does not teach your child" | Nowhere |
| PTM-08 | Plan a second day at the same date and time with Sana | "Sana Tariq already has meetings at this time on that day" | Nowhere |
| PTM-09 | From 09:00, To 09:05, 10 minutes | "The time is too short for one appointment." Button is grey | Nowhere |
| PTM-10 | As Imran **Cancel booking**, **Yes** | "The booking was cancelled." | The time is Free again. Sana gets a message |
| PTM-11 | Book again. As Sana: **See my times**, **Notes**, fill the three fields, save | "The notes were saved." Badge Done | Portal: "Agreed: Sarim will practise fractions daily." and "Follow up on ...". The school-only note is **not** there |
| PTM-12 | **Remove** a free time | "This time was taken away." | Parents cannot choose it |
| PTM-13 | **Cancel day**, **Yes** | "The meeting day was cancelled and people were told." Badge Cancelled | Portal: chip Cancelled, a message. Gone from the calendar |
| PTM-14 | As Hina or Omar | "No meeting days yet" and no plan button | Correct: they have no times |

### Limits to know
- Nothing here sends email or SMS. To email people, write a message on Notifications.
- A meeting day cannot be edited. Cancel it and plan a new one.
- A trip or event cannot be deleted, only cancelled. A cancelled event disappears; a cancelled trip and meeting day stay visible.
- A holiday stops the school from expecting a register. It does not block a teacher from taking one.
- A holiday in the calendar and a holiday in Guided Setup both count. Edit each where it was made.
- For a trip of the **Whole school** only parents get a message, not staff. Staff still see it.
- Clicking outside a form or pressing Escape closes it, and what you typed is lost.
- Homework due dates do not show in this calendar.
- The person who writes a circular is not asked to confirm it and is not counted.

## Family Portal (`/family`)

**Who can open it:** parents only (guardian context). They get here after opening the invite link from the Guardians page and setting a password. Their menu has only **Family Portal** and **School Context**. Staff get "Access Denied (403)".

**What must exist first:** guardian profile, a link to the child that is **verified**, an accepted invitation. To see fees the link must have **View Fees** ticked when it was made. Attendance and academics are always on for new links.

**What is on the page, in order**

| # | English title | Urdu title | Shows when | Staff page that feeds it |
|---|---|---|---|---|
| 1 | Green header: school name and logo, language buttons, child's name, class, "Roll no.", "Admission no.", and one button per child | رول نمبر / داخلہ نمبر | Always. Child buttons only with two or more children | Students, Guardians, Guided Setup (branding) |
| 2 | Four tiles: Attendance, Homework to do, Latest result, Fees due | حاضری، باقی ہوم ورک، تازہ ترین نتیجہ، واجب الادا فیس | Each only with that right. Press one to jump to its card | Same as the cards |
| 3 | Needs your reply (yellow) | آپ کے جواب کا انتظار ہے | A trip without an answer, or a circular not confirmed | Calendar & Circulars: Trip Consent, Circulars |
| 4 | Parent-teacher meetings | والدین اور اساتذہ کی ملاقات | A meeting day for the child's class | Calendar & Circulars: PTM |
| 5 | Messages from the school | اسکول کے پیغامات | At least one message | Notifications, and automatic notices |
| 6 | Messages about behaviour | رویے کے بارے میں پیغامات | Something was shared | Conduct & Wellbeing (only the part shared with the guardian) |
| 7 | Homework | ہوم ورک | Academic right | Teaching Today (homework) |
| 8 | Results | نتائج | Academic right | Exams & Results, after **publishing** |
| 9 | Notices and dates | اطلاعات اور تاریخیں | Always | Calendar, Circulars, answered trips |
| 10 | School calendar | اسکول کیلنڈر | Always | Calendar, Guided Setup holidays, trips, meeting days |
| 11 | Attendance | حاضری | Attendance right | Teaching Today (attendance), corrections |
| 12 | Fees | فیس | Fee right | Fees & Finance |
| 13 | Ask for leave | چھٹی کی درخواست | Always | The parent sends it; it goes to Approvals |
| 14 | What you can see | آپ کیا دیکھ سکتے ہیں | Always | Guardians (rights), Guided Setup (contact) |
| 15 | Add another child (closed line at the bottom) | ایک اور بچہ شامل کریں | Always | Guardians (invitation) |

On a wide screen cards 7 to 10 are on the left and 11 to 14 on the right. On a phone they are in one column, in this order.

### What each card shows

| Card | Contents |
|---|---|
| Attendance | Percentage ("Late counts as present, and a half day as half."), "Last n recorded days" (60 at most), counts of Present, Half day, Late, Leave, Absent, one coloured square for each of the last 30 days, and **Show the list of days** |
| Homework | Buttons **To do (n)** and **Earlier (n)**. Each item: title, text, Starts, Due, Marks, teacher's comment, and a status: Not started yet, Due today, Due tomorrow, n days left, Not checked yet, Completed, Late, Not done, Excused, Cancelled |
| Results | Latest percentage and grade, one bar per paper ("42 of 50 marks", or "No marks", "Absent"), teacher's comment, **Report cards** with **Download PDF** |
| Fees | Fees due or "All paid", "PKR 5,000 paid of PKR 10,000", the newest 6 bills (Paid, Partly paid, Unpaid, Overdue), **Receipts** (6) with **Download PDF** |
| Messages from the school | The newest 3, then "Older messages (n)". At most 20 |
| Notices and dates | "Coming up": the next 6 events and the answered trips. "From the school": the newest 6 circulars already read, or that need no confirmation |
| What you can see | Yes or No for Attendance; Homework, Results; Fees; Collect from school. "The school office sets this." |

### Language
Buttons **English** and **اردو** in the header. Urdu turns the page right to left and changes all card texts. Text written by the school (messages, circulars, homework) stays in the language it was written in. The first language comes from the school's own language setting. The choice is **not** remembered: after a refresh or after choosing another child it goes back. Refusal messages from the server stay in English.

### Form: Ask for leave

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| First day | Date | Yes | Default today. A past date is accepted | 2026-12-29 |
| Last day | Date | Yes | Default today, not before First day | 2026-12-30 |
| Reason | Text | Yes | 2 to 300 characters. Placeholder "For example: fever" | Fever |

Button: **Send request**.

### Form: answer to a trip

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Note for the school (optional) | Text | No | Keep it under 300 characters (the box lets you type 500, but the server refuses more than 300) | He is allergic to nuts |

Buttons: **Allow**, **Do not allow**.

### Form: Add another child

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Paste the invite token from the school. | Text | Yes | The last part of the invite link, starts with `tlm_ginv_`. The button needs at least 10 characters | The token from a new invite link |

Button: **Add child**.

**All parent actions:** switch child, switch language, confirm a circular (**I have read this**), answer or change a trip, book or cancel a meeting, ask for leave, open attached files, download report cards and receipts, add a child. Nothing else can be changed by a parent.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| FAM-01 | Sign in as Imran Khan | "Sarim Khan", "Grade 7 - A • Roll no. 1 • Admission no. GV-001" | Guardians page: Account "Linked" |
| FAM-02 | Press **اردو** | Page turns right to left. Titles as in the table | Refresh: back to the school's language |
| FAM-03 | Teacher marks Sarim Present and submits. Refresh as Imran | Attendance shows today as Present and a percentage | Principal Overview |
| FAM-04 | Teacher marks Late with 10 minutes | "Late, 10 min late" | Same |
| FAM-05 | Correct that day to Absent (approved if a rule is on) | The day changes to Absent, the percentage goes down | Audit History: `attendance.corrected` |
| FAM-06 | Sana publishes homework `Fractions worksheet` for Grade 7 A, due tomorrow | In **To do**, "Due tomorrow". Tile Homework to do = 1 | Not visible to a parent of Grade 7 B |
| FAM-07 | Sana marks it Completed with marks and a comment | Moves to **Earlier**, Completed, marks, "Teacher: ..." | Teaching Today |
| FAM-08 | Marks are entered but the result is not published | "Results appear here after the school publishes a report card." | Exams & Results |
| FAM-09 | Principal approves and publishes Sarim's result | Percentage, grade, bars, one report card. **Download PDF** opens it | Exams & Results: Published |
| FAM-10 | Accountant or owner bills Sarim PKR 5,000 | Fees due PKR 5,000, bill Unpaid | Fees & Finance |
| FAM-11 | A payment of PKR 2,000 is recorded | "Partly paid", "PKR 3,000 left to pay". Receipt with **Download PDF** | Fees & Finance |
| FAM-12 | Use a parent link made without **View Fees** | No Fees tile and no Fees card. What you can see: Fees No | Guardians page: Fees: No |
| FAM-13 | Ask for leave 2026-12-29 to 2026-12-30, `Fever`, **Send request** | "Leave request sent. The school will review it." | Approvals: "Leave for Sarim Khan" with student, class, dates, reason |
| FAM-14 | Send the same request again before it is decided | "Leave for these dates is already waiting for approval" | Still one request |
| FAM-15 | Principal approves it | Nothing changes on this page, and no message comes | Teaching Today on 2026-12-29: Sarim is set to Leave with "Approved leave: Fever". After the register is submitted the portal shows Leave |
| FAM-16 | Reason with one letter | **Send request** is grey | Nowhere |
| FAM-17 | A conduct case for Sarim is saved without sharing, then with a message for the guardian shared | First nothing, then the card **Messages about behaviour** with only the shared text | The private text is never here |
| FAM-18 | Link a second child to Imran and verify it. Refresh | Two child buttons. Each child has its own data | Guardians page |
| FAM-19 | Paste `wrong-token-123` in Add another child | "Guardian invitation not found" | Nowhere |
| FAM-20 | Paste a token already used | "Guardian invitation already redeemed" | Nowhere |
| FAM-20a | Sign in with only a pending, unexpired child link. Check English and Urdu, then have the school verify the link and refresh. | The portal explains that verification is pending and hides child details until approval. After verification the child appears. | Guardians shows PENDING, then VERIFIED |
| FAM-21 | School revokes the link on Guardians. Refresh | The child is gone. With no other verified or pending child: "No child is linked to your account yet" | Guardians: REVOKED |
| FAM-22 | As Imran type `/office/students` in the address | "Access Denied (403)" | Correct |
| FAM-23 | Open the page at phone width | One column, nothing cut off | Same |

The circular, trip and meeting tests are CIR-01 to CIR-16, TRI-01 to TRI-11 and PTM-01 to PTM-13.

### Limits to know
- A parent cannot see the list or the result of leave requests. The answer is only visible as "Leave" in attendance.
- A leave request cannot be changed or taken back by the parent.
- Parents cannot pay online, write to a teacher or make a complaint here. There is no screen for this.
- Homework attachments are not shown on the page.
- If the attendance policy "Notify guardians on register submission" is off in Guided Setup, the parent never sees attendance. Keep it on.
- After "Parents book by" has passed, a parent cannot cancel a booking on the page. The office can.
- A student who joins the class after homework was set does not get that homework.
- The page does not refresh by itself. Refresh after a change by the school.

## Files & Exports (`/office/files`)

The page heading is **Files, Exports & Retention**.

**Who can open it:** `files.read`, `files.upload`, `records.export` or `setup.manage`: owner, principal and accountant. The accountant can only work with exports.

**What must exist first:** nothing. Have a small PDF, a JPG and a Word file ready.

**What is on the page:** header with two buttons, **Stored Files**, **Export Jobs**, **Retention Policies**.

### Form or section: the header

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Upload File | File, sent at once | Yes | One file. PDF, PNG, JPG, CSV or plain text. At most 5 MB (5,242,880 bytes). The real contents must match the type. Not empty | test.pdf |

**Buttons:** **Upload File**; **Create Portability Export** (see the known problem in the limits); **Download** on an approved file; **Download ZIP** and **Revoke** on an export.

### Section: Stored Files
The newest 100 files: name, type, size in bytes (B), and APPROVED or REJECTED. Files come from here **and** from other pages, for example circular attachments. "No files uploaded yet." when empty.

### Section: Retention Policies

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| `audit_events` / `stored_files` / `export_jobs` (days) | Number | Yes | 1 to 3650; `audit_events` at least 30. Each has a **Save** button | See the limits: for a new school this section is empty |

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| FIL-01 | Upload test.pdf | `File "test.pdf" scanned (approved).` New line, APPROVED | Audit History: `file.uploaded` |
| FIL-02 | **Download** it | The same file opens | Audit History: `file.downloaded` |
| FIL-03 | Upload a Word file | "Request failed (422)". The reason is not shown | After a refresh: a REJECTED line without Download. Audit History: `file.rejected` |
| FIL-04 | Rename a Word file to fake.pdf and upload it | "Request failed (422)": the contents are checked, not only the name | REJECTED line |
| FIL-05 | Upload a PDF over 5 MB | "Request failed (422)" | REJECTED line |
| FIL-06 | Publish a circular with a PDF (CIR-10), then open this page | The PDF is in Stored Files | The circular |
| FIL-07 | Press **Create Portability Export** | It should say "Export bundle created (completed)." In the present version expect the error "Field required" | Nothing is made. Known problem |
| FIL-08 | If an export exists: **Download ZIP** | A ZIP with `manifest.json` and `data/school_export.json` | Audit History: `export.downloaded` |
| FIL-09 | If an export exists: **Revoke** | "Export download revoked." REVOKED, no buttons | Audit History: `export.revoked` |
| FIL-10 | As Omar (accountant) upload a file | "Permission denied: files.upload" | Nowhere |
| FIL-11 | As Sana open the address | "Access Denied (403)" | Not in the menu |

### Limits to know
- **Known problem:** the export button does not work in the present version, so FIL-08 and FIL-09 cannot be tested yet.
- **Known problem:** Retention Policies is empty for a new school, and no button adds a policy.
- The export, when it works, holds only the set-up (campuses, roles, years, sections, settings) and counts. It does **not** hold students, fees or results. It works for 24 hours, but the page does not show that.
- Files cannot be deleted on this page.
- Retention does nothing by itself. A technical person must start it. It never deletes audit history, whatever number is set.
- The accountant sees "No files uploaded yet." even when files exist, because they have no right to read them.

## Forms & Reports (`/office/forms-reports`)

The page heading is **Custom Forms & Safe Report Builder**.

**Who can open it:** `setup.manage` or `records.export`: owner, principal, accountant.

**What must exist first:** nothing for a form. For reports: students, fee bills, or published results.

**What is on the page:** left **Versioned Form Definitions** (answer a form, make a form, list), right **Allowlisted Report Builder**.

### Section: Versioned Form Definitions
The fields have no labels above them, only grey text inside.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Select form to submit... | List | Yes, to answer | All versions: "title (v1)", archived ones too | Transport survey (v1) |
| Response notes | Text | Yes, to answer | Any text | Needs the van from Model Town |
| Form key | Text | Yes, to make a form | 2 to 64 characters. Default `transport_survey`. The same key makes the next version | transport_survey |
| Form title | Text | No | 2 to 160 characters. Empty becomes "Custom School Form" | Transport survey |

**Buttons:** **Submit Response**; **Save Form Version**.

### Section: Allowlisted Report Builder

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| (list without a label) | List | Yes | **Students (Safe Fields)** (default), **Fee Invoices**, **Published Exam Results** | Students (Safe Fields) |

**Button:** **Run Report**.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| FOR-01 | Key `transport_survey`, title `Transport survey`, **Save Form Version** | `Saved form "Transport survey" v1.` Line: Active | Nowhere else. Not in Audit History |
| FOR-02 | Same key, title `Transport survey new`, save | v2 Active, v1 Archived | Nowhere |
| FOR-03 | Choose the form, type a note, **Submit Response** | "Form submission recorded." | Nowhere: there is no screen that shows the answers |
| FOR-04 | No form chosen, or no note | **Submit Response** is grey | Nowhere |
| FOR-05 | Key `x` (one letter), save | Nothing happens and no message shows. Known problem | Nothing is saved |
| FOR-06 | Students, **Run Report** | "Returned 3 row(s) for students (admission_no, full_name, status)." More if you added others, 200 at most | The rows are not shown and cannot be downloaded |
| FOR-07 | As owner: Fee Invoices, **Run Report** | "Returned n row(s) for fee_invoices (...)" | Compare the number with Fees & Finance |
| FOR-08 | As principal: Fee Invoices | "Permission denied: fees.collect" | Correct |
| FOR-09 | As Omar: Students | "Permission denied: students.read" | Correct |
| FOR-10 | As Sana open the address | "Access Denied (403)" | Not in the menu |

### Limits to know
- Every form has only one question, "Notes". The page cannot add other questions.
- Answers are saved but cannot be read on any screen.
- A report gives only the number of rows, not the rows.
- Parents and teachers never see these forms.
- The accountant's form list is empty and Save does nothing for them, without a message.

## Audit History (`/office/audit`)

The page heading is **School Audit History**.

**Who can open it:** `audit.read`: owner and principal.

**What must exist first:** some work in the school.

**What is on the page:** a filter box and a table with **Time**, **Action**, **Target**, **Context**, **Metadata**. The newest 100 entries. Nothing can be changed or deleted. Context is STAFF, GUARDIAN, PUBLIC (a visitor of the school website) or SYSTEM.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Filter by action (e.g. student.created) | Text | No | Meant to filter by action. It does not work in the present version | student.created |

### Which actions are recorded

| Area | Actions, as the page writes them |
|---|---|
| Students | `student.created`, `student.updated`, `enrolment.created`, `student.transfer`, `student.withdrawal`, `student.readmission`, `student.graduation`, `students.register` (a register was made) |
| Guardians | `guardian.created`, `guardian_link.created`, `.updated`, `.verified`, `.revoked`, `guardian_invitation.issued`, `.redeemed`, `guardian_preferences.updated` |
| Admissions, school website | `website.draft`, `website.publish`, `enquiry.recorded`, `enquiry.assigned`, `application.configured`, `.submitted`, `.assessment`, `.review`, `.admitted`, `document.approved`, `document.rejected`, `document.downloaded` |
| Roster Import | `import.staged`, `import.approved`, `import.committed` |
| Scanned register | `ocr.uploaded`, `ocr.discarded`, `ocr.row_added`, `ocr.row_removed`, `ocr.approved`, `ocr.reopened`, `ocr.committed`, `ocr.page_read`, `ocr.page_failed`, `ocr.row_saved`, `ocr.row_verified` |
| Staff, roles | `staff.created`, `teaching_assignment.created`, `.revoked`, `role.created`, `role.permissions_updated`, `membership.grants_replaced`, `staff_invitation.created`, `.redeemed` |
| Attendance | `attendance.confirmed` (or `attendance.submitted`), `attendance.corrected`, `.correction_requested`, `.correction_approved`, `.correction_rejected`, `attendance.report_exported`, `device.enrolled` |
| Pupil leave | `student_leave.requested`, `student_leave.approved`, `student_leave.rejected` |
| Staff attendance, leave | `staff_ops.attendance.recorded`, `.corrected`, `staff_ops.leave.requested`, `.approved`, `.rejected`, `.cancelled` |
| Timetable | `timetable.slot.published`, `timetable.slot.changed`, `timetable.slot.removed`, `timetable.cover.assigned`, `.cancelled` |
| Homework | `homework.created` |
| Exams | `exams.assessment_weights.updated`, `exams.result_snapshot.submitted`, `.approved`, `.rejected`, `.published` |
| Planning | `planning.lesson_plans.saved`, `.submitted`, `planning.lesson_plan.` + the decision, `planning.support_flag.created`, `planning.syllabus_topic.deleted` |
| Conduct | `conduct.case.created`, `conduct.case.guardian_message_changed` |
| Templates & Cards | `documents.template.created`, `documents.certificate.issued`, `documents.id_cards.batch_issued` |
| Fees & Finance | `finance.fee_rule.created`, `finance.billing_run.issued`, `finance.payment.collected`, `finance.payment.refunded`, `finance.concession.created` and its decision, `finance.cashbook.created`, `.approved`, `.rejected`, `finance.period.closed`, `.reopened` |
| Payroll | `payroll.run.approved`, `payroll.run.reopened`, `payroll.legacy.reversed` |
| Approvals | `approval_policy.created`, `approval_policy.turned_off`, `approval_request.created`, `.approved`, `.rejected`, `.returned`, `.cancelled` |
| Messages | `message.sent`, `notification_delivery.reconciled` |
| Calendar | `calendar_event.new`, `calendar_event.changed`, `calendar_event.cancelled` |
| Circulars | `circular.created`, `.changed`, `.withdrawn`, `.reminded`, `.approved`, `.rejected` |
| Trips | `trip_consent.created`, `.changed`, `.closed`, `.cancelled`, `trip_consent.answered` |
| Meetings | `parent_meeting.created`, `parent_meeting.cancelled`, `meeting_slot.booked`, `.cancelled`, `.removed` |
| Files | `file.uploaded`, `file.rejected`, `file.downloaded`, `export.created`, `.downloaded`, `.revoked`, `retention.updated`, `retention.enforced` |
| Setup, year end | `setting.updated`, `rollover.batch.committed` |
| Pilot & Support | `rehearsal.seeded`, `pilot_gate.updated`, `pilot.school_core_gate.executed`, `pilot.operations_gate.executed`, `pilot.extension_gate.executed`, `pilot.full_handoff_gate.executed` |
| Transport | `operations.transport.delay_alert` |
| Platform admin | `school.registration_approved` or `school.provisioned`, `school.owner_activated`, `school.owner_activation_reissued`, `subscription.updated`, `module.toggled`, `outbox.requeued` |

**Not recorded** (so do not report it as missing): sign-in and sign-out; adding campuses, years, terms, classes, sections, subjects and holidays in Guided Setup; checking homework; entering marks; creating exams; actions on a conduct case; books, loans, stock and assets; custom forms and answers; support cases, service notices and votes; saved messages; trip reminders; confirming a circular; meeting notes; **Reset Training Data**.

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| AUD-01 | Add a student, then open this page | First line `student.created`, Target `student:` and a long id, Context STAFF | Students |
| AUD-02 | As Imran answer a trip, then look here | `trip_consent.answered`, Context GUARDIAN, Metadata shows the decision | Trip Consent |
| AUD-03 | Send a message | `message.sent`, Metadata shows `sent_to`, parents, staff, by_email. Not the text | Notifications |
| AUD-04 | Record a payment | `finance.payment.collected` | Fees & Finance |
| AUD-05 | Type `student.created` in the filter | It should show only that action. In the present version the list stays the same. Known problem | Nowhere |
| AUD-06 | Look for an edit or delete button | There is none | Correct |
| AUD-07 | As Sana, Hina or Omar open the address | "Access Denied (403)" | Not in the menu |

### Limits to know
- Only the newest 100 entries can be seen. There is no next page, date choice or download.
- The page does **not** show who did it, only STAFF or GUARDIAN, and it does not show the reason that was typed.
- Target is a technical id, not a name.

## Pilot & Support (`/pilot`)

The page heading is **School Rehearsal, Pilot Gate & Support**.

**Who can open it:** `setup.manage` or `attendance.correct`: owner and principal. All buttons that change something need `setup.manage`.

**What must exist first:** a campus and a school year. If they are missing, the training button makes them itself.

**Warning:** **Seed Training Data (7-R)** puts sample pupils in your real school lists. Do these tests last, or in a test school. Do not take attendance for 7-R if you want to reset it later.

**What is on the page, in order:** six buttons; five numbers (**Students**, **Verified Links**, **Confirmed Registers**, **Failed Deliveries**, **Live Rollout Gate** APPROVED or PENDING); **Live-Pilot Checklist**; **Training Guide** (12 fixed lines of text); **Support Cases**; **Service Notices**; **Feature Requests & Voting**.

**Buttons**

| Button | What it does |
|---|---|
| Seed Training Data (7-R) | Makes class "Training Grade 7", section "7-R (Training)", pupils TRAIN-001 to TRAIN-003, and "Training Guardian (Sample)" with two verified links |
| Run R2 School Core Gate | Looks for double fee bills and results published without approval |
| Run R3 Operations Gate | Looks for double staff leave days, payroll months and rollovers |
| Run R4 Extension Gate | Looks for scanned rows and weekly summaries used without a person checking them |
| Run Full Handoff Gate | Looks for double receipts, payroll, rollovers and unchecked scans |
| Reset Training Data | Deletes the training pupils and guardian. The class and section stay |
| Submit Support Case / Resolve | Saves a case / marks it resolved |
| Publish Notice | Saves a notice |
| Vote | One vote per school for a request |

### Section: Live-Pilot Checklist
Each tick is saved at once.

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| School approved real student & guardian data import | Tick box | No | Default off | On |
| School approved live contact channels & templates | Tick box | No | Default off | On |
| Pilot cycle reviewed & signed off | Tick box | No | Default off. All three on = APPROVED | On |

### Sections: Support Cases and Service Notices

| Field (exact label) | Type | Required | Options / rules / default | Enter for testing |
|---|---|---|---|---|
| Subject | Text | Yes | 3 to 200 characters | Printer problem |
| Describe issue (no pupil lists required)... | Long text | Yes | 5 to 4,000 characters | The receipt does not print on A5 paper. |
| Notice title | Text | Yes | 3 to 200 characters | Server maintenance |
| Maintenance or operational notice... | Long text | Yes | 3 to 4,000 characters | The system is off on Sunday from 8 to 9 PM. |

### Tests

| ID | Do this | Expected on this page | Where else it must appear |
|---|---|---|---|
| PIL-01 | Compare **Students** and **Verified Links** with the lists | Students counts all students, training pupils too | Students, Guardians |
| PIL-02 | Tick the three boxes one by one | "Pilot gate checklist updated.", after the third "Live pilot gate approved." and APPROVED | Audit History: `pilot_gate.updated`. It switches nothing on or off |
| PIL-03 | Untick one | PENDING | Nowhere |
| PIL-04 | Submit the support case above | "Support case submitted." Line with OPEN | Nowhere else. It is **not** sent to the TaleemOS team |
| PIL-05 | Subject `ab`, some description, submit | "String should have at least 3 characters" | Nothing is saved |
| PIL-06 | **Resolve** | RESOLVED, the button goes | Nowhere |
| PIL-07 | Publish the notice above | "Service notice published." Line "[MAINTENANCE] Server maintenance" | Nowhere else: staff and parents do not see it |
| PIL-08 | Leave a box empty | **Publish Notice** / **Submit Support Case** is grey | Nowhere |
| PIL-09 | **Run R2 School Core Gate** | "R2 School Core Gate PASSED (4 checks verified)." | Audit History, with the details |
| PIL-10 | **Run R3 Operations Gate** | "R3 Operations Gate PASSED (4 checks verified)." | Audit History |
| PIL-11 | **Run R4 Extension Gate** | "R4 Extension Rollout Gate PASSED (7 extensions assessed; deferred: ai_assistant, lms)." | Audit History |
| PIL-12 | **Run Full Handoff Gate** | "R4 Full Product Handoff Gate PASSED (5 checks verified)." | Audit History |
| PIL-13 | **Seed Training Data (7-R)** | "Seeded 3 training pupil(s) in 7-R (no external messages)." Students goes up by 3 | Students, class lists, Dashboards, Guardians |
| PIL-14 | Press it again | "Seeded 0 training pupil(s)..." | No doubles |
| PIL-15 | **Reset Training Data** straight after | "Reset 3 training pupil(s)." | Pupils and guardian are gone. "7-R (Training)" stays in class lists |
| PIL-16 | As Sana, Hina or Omar open the address | "Access Denied (403)" | Not in the menu |

### Limits to know
- The gates look for wrong data only. They also pass in an empty school, so "PASSED" does not prove that everything works.
- When a gate fails, the page does not say which check. Look at Metadata in Audit History.
- The description of a support case is not shown again after saving.
- Every case is saved as "onboarding" and every notice as "maintenance". There is no choice.
- **Feature Requests & Voting** has no form to add a request, so the list is normally empty. A second vote says "Vote recorded." but the number does not change.
- The "Rollback procedure" line is a technical command. Do not run it.
- If a register was taken for 7-R, **Reset Training Data** fails with "Request failed (500)".

## Operations 0070 verification

Use a disposable school with Billing and the applicable operations modules enabled. Run migrations before opening the updated pages. Use a funded test account.

1. In Stock & Inventory receive two units at PKR 3,000 each as a purchase with Payment pending. Verify the inventory increases once and the cashbook balance stays unchanged.
2. In Finance → Cashbook → Outstanding purchases and repairs select Record or link payment. Attempt PKR 5,000 for that receipt. Confirm the mismatch is refused. Submit PKR 6,000. Verify the row says Awaiting approval and cannot be paid twice.
3. Approve in Finance or through the configured expense rule. Check one deduction of PKR 6,000, a paid receipt and unchanged stock. Repeat using rejection on a different purchase. Confirm no deduction and that a replacement payment is possible. If an expense is reversed, verify its operational status and audit trail.
4. Repeat for an asset purchase and a completed repair. Link a posted unused expense of the correct amount. Verify no second expense is posted and that the selected expense disappears from the picker. Try an unchanged retry after a lost response within the same page. Verify one cashbook entry.
5. As owner, configure Inventory, Stock write-offs and Asset write-offs under Approvals → Approval rules. Select principal review. Have a principal submit a stock loss and an asset retirement. Check the owner receives both. Approve one and reject the other. Only the approved action changes the original record. Verify a sole owner submitting to an owner-only rule receives guidance about missing independent reviewers.
6. Create a room assigned to Campus B in Timetable settings. Verify Campus A staff cannot select or modify its stock, assign its equipment or process its borrowers’ loans. Test a shared room separately. Verify a teacher can still request supplies and report problems with their own equipment.
