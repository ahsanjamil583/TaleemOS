import type { CSSProperties, ReactNode } from "react";
import type { FormConfig, PublicSite } from "../../generated/schema";
import { Icon } from "../../shared/ui";
import {
  asList,
  contactLines,
  facilityIcon,
  feeTable,
  lines,
  readableAccent,
  splitIntro,
} from "./siteContent";
import "./site.css";

/** Drawn in the school's own colour, so no stock photo stands in for the real school. */
function SchoolDrawing() {
  const windows = (x: number) =>
    [0, 1, 2].flatMap((col) =>
      [0, 1].map((row) => (
        <g key={`${col}-${row}`}>
          <rect x={x + col * 38} y={206 + row * 52} width="24" height="34" rx="3" className="d-window" />
          <path d={`M${x + 12 + col * 38} ${206 + row * 52}v34`} className="d-line" />
        </g>
      ))
    );
  return (
    <svg viewBox="0 0 560 370" className="site-drawing" aria-hidden="true">
      <circle cx="446" cy="84" r="38" className="d-sun" />
      <path d="M52 110h70a17 17 0 0 0-5-33 26 26 0 0 0-49-6 20 20 0 0 0-16 39Z" className="d-cloud" />
      <path d="M352 64h52a13 13 0 0 0-4-25 20 20 0 0 0-37-4 15 15 0 0 0-11 29Z" className="d-cloud" />
      <rect x="70" y="180" width="420" height="150" className="d-wall" />
      <path d="M58 180 76 158H484L502 180Z" className="d-roof" />
      {windows(88)}
      {windows(372)}
      <rect x="212" y="140" width="136" height="190" className="d-front" />
      <path d="M198 142 280 84 362 142Z" className="d-roof" />
      <circle cx="280" cy="168" r="19" className="d-clock" />
      <path d="M280 157v11l8 5" className="d-hand" />
      <path d="M250 330v-72a30 30 0 0 1 60 0v72Z" className="d-door" />
      <path d="M280 229v101" className="d-line" />
      <path d="M280 86V34" className="d-pole" />
      <path d="M280 36c14-8 24 8 40 0v24c-16 8-26-8-40 0Z" className="d-sun" />
      <path d="M232 330h96l14 16H218Z" className="d-step" />
      <path d="M36 330v-40" className="d-trunk" />
      <ellipse cx="36" cy="262" rx="27" ry="38" className="d-tree" />
      <path d="M524 330v-36" className="d-trunk" />
      <ellipse cx="524" cy="268" rx="25" ry="34" className="d-tree" />
      <path d="M0 346h560" className="d-ground" />
    </svg>
  );
}

function Prose({ text, className }: { text: string; className?: string }) {
  return (
    <p dir="auto" className={`site-prose ${className ?? ""}`}>
      {text}
    </p>
  );
}

function Facilities({ text }: { text: string }) {
  const items = asList(text);
  if (!items) return <Prose text={text} />;
  return (
    <ul className="site-facilities">
      {items.map((item, i) => (
        <li key={i} dir="auto">
          <Icon name={facilityIcon(item)} size={22} />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

function Fees({ text }: { text: string }) {
  const { rows, notes } = feeTable(text);
  if (!rows.length) return <Prose text={text} />;
  return (
    <div className="site-fees">
      <table>
        <thead className="sr-only">
          <tr>
            <th scope="col">Class or fee</th>
            <th scope="col">Amount</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <th scope="row" dir="auto">
                {r.label}
              </th>
              <td dir="auto">{r.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {notes.map((n, i) => (
        <p key={i} dir="auto" className="site-note">
          {n}
        </p>
      ))}
    </div>
  );
}

function Contact({ text }: { text: string }) {
  return (
    <dl className="site-contact">
      {contactLines(text).map((c, i) => (
        <div key={i} dir="auto">
          <dt className={c.label ? "" : "sr-only"}>{c.label || "School"}</dt>
          <dd>{c.href ? <a href={c.href}>{c.value}</a> : c.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** What really happens to an application, from the school's own form settings. */
function Steps({ definition }: { definition: FormConfig["definition"] }) {
  const docs = definition.documents;
  return (
    <ol className="site-steps">
      <li>
        <h3>Fill in the form</h3>
        <p>You will get a private reference number. Keep it safe.</p>
      </li>
      {docs.length > 0 ? (
        <li>
          <h3>Upload the documents</h3>
          <p>Clear photos or PDFs, straight after you submit:</p>
          <ul dir="auto">
            {docs.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </li>
      ) : null}
      <li>
        <h3>The school reviews it</h3>
        <p>
          Planned within {definition.review_days} {definition.review_days === 1 ? "day" : "days"} of
          applying.
        </p>
      </li>
    </ol>
  );
}

/**
 * The published school website. Without `apply` and `enquire` it is the
 * editor's draft preview: same design, no page landmarks and no live forms.
 */
export function SchoolSite({
  name,
  page,
  form,
  apply,
  enquire,
}: PublicSite & { form?: FormConfig["definition"]; apply?: ReactNode; enquire?: ReactNode }) {
  const live = Boolean(apply);
  const id = (value: string) => (live ? value : undefined);
  const { lead, rest } = splitIntro(page.information);
  const [headline, ...notices] = lines(page.notices);
  const phone = contactLines(page.contact).find((c) => c.href?.startsWith("tel:"));
  const links = [
    rest && ["about", "About"],
    page.facilities && ["facilities", "Facilities"],
    page.fees && ["fees", "Fees"],
    ["apply", "Admissions"],
    ["contact", "Contact"],
  ].filter(Boolean) as [string, string][];

  return (
    <div className="site" style={{ "--accent": readableAccent(page.color) } as CSSProperties}>
      {live ? (
        <>
          <a href="#main" className="site-skip">
            Skip to main content
          </a>
          <header className="site-header">
            <div className="site-wrap">
              <a href="#top" className="site-brand" dir="auto">
                <span aria-hidden="true">{[...name.trim()][0]}</span>
                {name}
              </a>
              <nav aria-label="Page sections">
                {links.map(([to, label]) => (
                  <a key={to} href={`#${to}`}>
                    {label}
                  </a>
                ))}
              </nav>
              <a href="#apply" className="site-button site-header-apply">
                Apply now
              </a>
            </div>
          </header>
        </>
      ) : null}

      <div id={id("main")} role={live ? "main" : undefined}>
        <section className="site-hero" id={id("top")}>
          <div className="site-wrap">
            <div className="site-hero-text">
              <h1 dir="auto">{name}</h1>
              <p dir="auto">{lead}</p>
              {live ? (
                <div className="site-actions">
                  <a href="#apply" className="site-button site-button-light">
                    Apply for admission
                  </a>
                  <a href="#contact" className="site-button site-button-ghost">
                    Ask a question
                  </a>
                </div>
              ) : null}
            </div>
            <SchoolDrawing />
          </div>
        </section>

        {headline ? (
          <section className="site-wrap site-noticeboard" aria-label="Notices">
            <div>
              <Icon name="notifications" size={24} />
              <h2 dir="auto">{headline}</h2>
            </div>
            {notices.length ? (
              <ul>
                {notices.map((n, i) => (
                  <li key={i} dir="auto">
                    {n}
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        ) : null}

        {rest ? (
          <section className="site-wrap site-section site-about" id={id("about")}>
            <h2>About our school</h2>
            <Prose text={rest} />
          </section>
        ) : null}

        {page.facilities ? (
          <section className="site-wrap site-section" id={id("facilities")}>
            <h2>Facilities</h2>
            <Facilities text={page.facilities} />
          </section>
        ) : null}

        {page.fees ? (
          <section className="site-band" id={id("fees")}>
            <div className="site-wrap site-section site-split">
              <div>
                <h2>Fees</h2>
                <p className="site-muted">Questions about fees? Ask the school office.</p>
              </div>
              <Fees text={page.fees} />
            </div>
          </section>
        ) : null}

        {live ? (
          <section className="site-wrap site-section" id="apply">
            <h2>Apply for admission</h2>
            <div className="site-apply">
              {form ? <Steps definition={form} /> : null}
              <div className="site-form">{apply}</div>
            </div>
          </section>
        ) : null}

        <section className="site-band" id={id("contact")}>
          <div className="site-wrap site-section site-split">
            <div>
              <h2>Visit or contact us</h2>
              <Contact text={page.contact} />
            </div>
            {enquire ? <div className="site-form">{enquire}</div> : null}
          </div>
        </section>
      </div>

      {live ? (
        <>
          <footer className="site-footer">
            <div className="site-wrap">
              <strong dir="auto">{name}</strong>
              <span>
                Already part of the school? <a href="/login">Sign in</a>
              </span>
              <span>Website by TaleemOS</span>
            </div>
          </footer>
          <div className="site-mobile-bar">
            {phone ? (
              <a href={phone.href} className="site-button site-button-outline">
                Call school
              </a>
            ) : null}
            <a href="#apply" className="site-button">
              Apply now
            </a>
          </div>
        </>
      ) : null}
    </div>
  );
}
