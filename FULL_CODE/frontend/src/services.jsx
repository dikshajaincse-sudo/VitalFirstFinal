import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ClipboardList,
  FlaskConical,
  Mail,
  ListOrdered,
  Pill,
  CalendarDays,
  PackageCheck,
  ArrowLeft,
  Download,
} from "lucide-react";
import { api } from "./api";
import { useSession } from "./session";
import {
  Content,
  Empty,
  PageTitle,
  Status,
  Banner,
  displayTime,
  useQuery,
} from "./ui";

const inpatient = {
  prescriptions: ["Prescriptions", ClipboardList, "Prescription"],
  labs: ["Lab Reports", FlaskConical, "Report"],
  referrals: ["Referral Letters", Mail, "Referral Letter"],
};
const transactions = {
  opd: ["OPD Queue", ListOrdered],
  pharmacy: ["Pharmacy Queue", Pill],
  appointments: ["Appointment Status", CalendarDays],
  medicines: ["Medicines Received", PackageCheck],
};
const fields = {
  prescriptions: {
    reference: "Prescription ID",
    recorded_at: "Date",
    doctor: "Doctor",
    medicine: "Prescribed medicines",
    dosage: "Dosage",
    instructions: "Instructions",
  },
  referrals: {
    reference: "Referral ID",
    recorded_at: "Referral date",
    doctor: "Referring doctor",
    department: "Referred department or hospital",
    status: "Referral status",
  },
  labs: {
    sample: "Lab/Sample number",
    test_name: "Test name",
    recorded_at: "Date",
    status: "Report status",
  },
  opd: {
    reference: "Token number",
    department: "Department",
    doctor: "Assigned doctor",
    position: "Queue position",
    status: "Current status",
  },
  pharmacy: {
    reference: "Pharmacy token",
    prescription_id: "Prescription ID",
    position: "Queue position",
    status: "Current status",
  },
  appointments: {
    reference: "Appointment ID",
    doctor: "Doctor",
    department: "Department",
    recorded_at: "Appointment date and time",
    status: "Current status",
  },
  medicines: {
    medicine: "Medicine",
    prescription_id: "Prescription ID",
    prescribed: "Prescribed quantity",
    received: "Received quantity",
    status: "Collection status",
  },
};

export function ServiceLinks({ records, selected }) {
  const list = records ? inpatient : transactions;
  return (
    <section className="panel service-links">
      {records && <h2>Inpatient</h2>}
      <h3>{records ? "Health Records & Referrals" : "Transaction Status"}</h3>
      <nav
        className="workspace-grid"
        aria-label={
          records ? "Health Records & Referrals" : "Transaction Status"
        }
      >
        {Object.entries(list).map(([id, [label, icon]]) => {
          const Icon = icon;
          return (
            <Link
              key={id}
              className="button secondary"
              aria-current={selected === id ? "page" : undefined}
              to={
                "/patient/" +
                (records ? "inpatient" : "transactions") +
                "?view=" +
                id
              }
            >
              <Icon size={19} />
              {label}
            </Link>
          );
        })}
      </nav>
    </section>
  );
}

function Details({ kind, item }) {
  return (
    <dl className="workspace-grid record-fields">
      {Object.entries(fields[kind]).map(([key, label]) => (
        <div key={key}>
          <dt>{label}</dt>
          <dd>
            {key === "recorded_at" ? (
              displayTime(item[key])
            ) : kind === "opd" && key === "status" ? (
              <Status state={item[key]} />
            ) : (
              (item[key] ?? "—")
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function DocumentPreview({ id }) {
  const [url, setUrl] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let source;
    api
      .get("/me/documents/" + id, {
        responseType: "blob",
        signal: controller.signal,
      })
      .then((file) => {
        if (!controller.signal.aborted) {
          source = URL.createObjectURL(file);
          setUrl(source);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => {
      controller.abort();
      if (source) URL.revokeObjectURL(source);
    };
  }, [id]);
  if (failed) return <Banner>Document preview unavailable.</Banner>;
  return url ? (
    <object
      type="application/pdf"
      data={url}
      width="100%"
      height="500"
      aria-label="Document preview"
    >
      Use Download to view this PDF.
    </object>
  ) : (
    <p>Loading document…</p>
  );
}

function Record({ kind, item, track }) {
  const { user } = useSession();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const name = inpatient[kind]?.[2];
  const [open, setOpen] = useState(false);
  const accessible = item.available && !user.denied?.includes("download");
  async function download() {
    setBusy(true);
    setError("");
    try {
      const file = await api.get("/me/documents/" + item.id, {
        responseType: "blob",
      });
      const url = URL.createObjectURL(file);
      const a = document.createElement("a");
      a.href = url;
      a.download = kind + "-" + item.id + ".pdf";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch {
      setError("This document could not be downloaded. Refresh and try again.");
    } finally {
      setBusy(false);
    }
  }
  if (!name)
    return (
      <article className="panel">
        <Details kind={kind} item={item} />
      </article>
    );
  return (
    <article className="panel">
      <h2>
        {kind === "labs"
          ? track
            ? item.test_name || item.sample
            : "Lab/Sample No. " + item.sample
          : name + " · " + item.reference}
      </h2>
      {kind === "labs" ? (
        <Details kind={kind} item={item} />
      ) : (
        <p>
          {displayTime(item.recorded_at)} · {item.doctor} {item.status}
        </p>
      )}
      <div className="button-row">
        <details
          className="record-view"
          onToggle={(e) => setOpen(e.currentTarget.open)}
        >
          <summary className="button secondary">View {name}</summary>
          <p>
            {item.description ||
              (kind === "labs" && item.status !== "Report Generated"
                ? "Report pending."
                : "No additional notes available.")}
          </p>
          {kind === "labs" && <p>Reference · {item.reference}</p>}
          {kind !== "labs" && <Details kind={kind} item={item} />}
          {open && accessible && <DocumentPreview id={item.id} />}
        </details>
        {accessible && (
          <button disabled={busy} className="button primary" onClick={download}>
            <Download size={16} />
            {kind === "labs" ? "Download" : "Download " + name}
          </button>
        )}
      </div>
      <Banner>{error}</Banner>
    </article>
  );
}

function Labs({ items }) {
  const [track, toggle] = useState(false);
  const [term, search] = useState("");
  const [status, filter] = useState("");
  const [day, date] = useState("");
  const filtered = items.filter(
    (i) =>
      (track || i.status === "Report Generated") &&
      (!status || i.status === status) &&
      (!day || new Date(i.recorded_at).toLocaleDateString("sv-SE") === day) &&
      [i.sample, i.test_name]
        .join(" ")
        .toLowerCase()
        .includes(term.trim().toLowerCase()),
  );
  return (
    <>
      <section className="panel">
        <div className="button-row" role="group" aria-label="Lab Reports">
          {["Smart Lab Reports", "Track & Download Report"].map(
            (label, index) => (
              <button
                key={label}
                aria-pressed={track === !!index}
                className={
                  "button " + (track === !!index ? "primary" : "secondary")
                }
                onClick={() => {
                  toggle(!!index);
                  filter("");
                }}
              >
                {label}
              </button>
            ),
          )}
        </div>
        <div className="workspace-grid">
          <label>
            Search by Lab/Sample number or test name
            <input
              type="search"
              value={term}
              onChange={(e) => search(e.target.value)}
            />
          </label>
          <label>
            Report or collection date
            <input
              type="date"
              value={day}
              onChange={(e) => date(e.target.value)}
            />
          </label>
          {track && (
            <label>
              Report status
              <select value={status} onChange={(e) => filter(e.target.value)}>
                <option value="">All statuses</option>
                {[
                  "Requisition Raised",
                  "Sample Collected",
                  "Processing",
                  "Report Generated",
                ].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
          )}
        </div>
        <strong>Total Reports · {filtered.length}</strong>
      </section>
      {filtered.length ? (
        filtered.map((item) => (
          <Record
            key={String(track) + item.id}
            kind="labs"
            item={item}
            track={track}
          />
        ))
      ) : (
        <Empty title="No matching lab reports" />
      )}
    </>
  );
}

function Results({ kind }) {
  const query = useQuery("services:" + kind, (signal) =>
    api.get("/me/services/" + kind, { signal }),
  );
  return (
    <>
      <PageTitle title={(inpatient[kind] || transactions[kind])[0]}>
        <button className="button secondary" onClick={query.retry}>
          Refresh
        </button>
      </PageTitle>
      <Content query={query}>
        {(items) =>
          kind === "labs" ? (
            <Labs items={items} />
          ) : items.length ? (
            items.map((item) => (
              <Record key={item.id} kind={kind} item={item} />
            ))
          ) : (
            <Empty
              title={
                kind === "medicines"
                  ? "No dispensing records available"
                  : kind === "opd"
                    ? "No active OPD visit"
                    : "No records available"
              }
            />
          )
        }
      </Content>
    </>
  );
}

export default function Services({ records }) {
  const [params] = useSearchParams();
  const kind = params.get("view");
  return (
    <div className="service-page">
      <Link className="back-link" to="/patient">
        <ArrowLeft size={15} /> My visit
      </Link>
      <ServiceLinks records={records} selected={kind} />
      {Object.hasOwn(records ? inpatient : transactions, kind) && (
        <Results key={kind} kind={kind} />
      )}
    </div>
  );
}
