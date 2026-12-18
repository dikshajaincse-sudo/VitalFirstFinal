import { useState, useEffect, createElement } from "react";
import {
  Link,
  Navigate,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  Activity,
  LayoutDashboard,
  ListOrdered,
  Siren,
  ClipboardList,
  FolderClock,
  Users,
  Clock3,
  ChartColumn,
  PanelLeft,
  LogOut,
  RefreshCw,
} from "lucide-react";
import { ClinicalSnapshot, TimelineEntry } from "./snapshot";
import "./command.css";
import { api } from "./api";
import NurseIntake from "./nurse-intake";
import {
  ActionDialog,
  Banner,
  Content,
  Empty,
  PageTitle,
  Status,
  displayTime,
  useQuery,
} from "./ui";
import { useSession } from "./session";

function AssignedVisit({ id, assignment }) {
  const navigate = useNavigate();
  const { user, refresh } = useSession();
  const [notice, setNotice] = useState("");
  const query = useQuery(
    "assigned:" + id,
    (signal) =>
      Promise.all([
        api.get("/visits/" + id + "/clinical", { signal }),
        api.get("/doctor/visits/" + id + "/assessment", { signal }),
      ]),
    assignment,
  );
  const destinations = useQuery(
    "transfer:" + id,
    (signal) =>
      user.denied?.includes("transfer")
        ? Promise.resolve({ items: [] })
        : api.get("/doctor/visits/" + id + "/transfer-departments", { signal }),
    assignment,
  );

  return (
    <Content query={query}>
      {([visit, details]) => {
        const called = !details.assignment.started_at;
        const route = "/doctor/visits/" + id + "/actions";
        const submit = (action, form) =>
          api
            .post(route, {
              action,
              expected_revision: visit.revision_no,
              follow_up: form?.get("Follow-up")?.trim() || undefined,
              ...(form?.get("reason") ? { reason: form.get("reason") } : {}),
              ...(form?.get("department")
                ? { department_id: form.get("department") }
                : {}),
            })
            .catch((error) => {
              if (error.response?.status === 409) refresh();
              throw error;
            });
        const saved = () => {
          setNotice("Change saved.");
          refresh();
        };
        const leave = () => {
          navigate("/doctor");
          refresh();
        };
        return (
          <>
            <PageTitle
              title={visit.token}
              description={
                "Assigned consultation · Arrived " +
                displayTime(visit.arrived_at)
              }
            >
              <Status state={visit.visit_state} />
            </PageTitle>
            <Banner kind="success">{notice}</Banner>
            <ClinicalSnapshot
              visit={visit}
              details={details}
              history={[...details.timeline].reverse()}
            />
            {details.open_alerts.map((alert) => (
              <section className="panel" key={alert.id}>
                <Banner>
                  Open {alert.alert_kind} alert · {displayTime(alert.opened_at)}
                  {" — "}{alert.reason} {alert.rule_code}
                </Banner>
                {alert.handover_note && <p>Handover · {alert.handover_note}</p>}
                {!called && (
                  <ActionDialog
                    title={`Resolve ${alert.alert_kind} alert`}
                    label="Review and resolve"
                    description={alert.reason + " Resolve only after clinical review and appropriate action. The consultation will remain open."}
                    submit={(form) =>
                      api.post(`/visits/${id}/alerts/${alert.id}/resolve`, {
                        expected_revision: alert.revision_no,
                        reason: form.get("reason").trim(),
                        ...(alert.alert_kind === "emergency" ? { next_state: "consulting" } : {}),
                      }).catch((error) => {
                        if (error.response?.status === 409) refresh();
                        throw error;
                      })
                    }
                    onSuccess={saved}
                  >
                    <label>Review findings and reason for resolution
                      <textarea name="reason" required maxLength={4000} />
                    </label>
                  </ActionDialog>
                )}
              </section>
            ))}
            <section className="panel">
              <h2>Consultation actions</h2>
              <p>
                Original complaint:{" "}
                {visit.reports.findLast((r) => r.confirmed_text)
                  ?.confirmed_text || "No complaint text recorded"}
              </p>
              <p>
                Wait to consultation:{" "}
                {mean([
                  minutes(
                    visit.arrived_at,
                    details.assignment.started_at || new Date().toISOString(),
                  ),
                ])}
                {called && " (still waiting)"}
              </p>
              <p>
                {called
                  ? "Allocated. Start consultation when the patient arrives."
                  : "Started " + displayTime(details.assignment.started_at)}
              </p>
              <p>
                Confirmed priority{" "}
                {visit.priority_level ?? "pending nurse assessment"}
              </p>
              <div className="button-row">
                {called ? (
                  <ActionDialog
                    title="Start consultation"
                    label="Start consultation"
                    description="Confirm that the patient has arrived."
                    submit={() => submit("start")}
                    onSuccess={saved}
                  />
                ) : details.open_alerts.length ? (
                  <span>Resolve each open alert above before completing.</span>
                ) : (
                  <ActionDialog
                    title="Complete consultation"
                    label="Complete consultation"
                    description="Close this visit and release the consultation slot."
                    submit={() => submit("complete")}
                    onSuccess={leave}
                  />
                )}
                <ActionDialog
                  title="Add consultation note"
                  label="Add notes"
                  description="Save your observation in the visit record."
                  submit={(form) => {
                    const entries = [
                      "Observation",
                      "Assessment",
                      "Treatment",
                      "Follow-up",
                    ]
                      .map((name) => [name, form.get(name)?.trim()])
                      .filter(([, text]) => text);
                    form.set(
                      "reason",
                      entries
                        .map(([name, text]) => name + " - " + text)
                        .join("\n"),
                    );
                    return submit("note", form);
                  }}
                  onSuccess={saved}
                >
                  {["Observation", "Assessment", "Treatment", "Follow-up"].map(
                    (name) => (
                      <label key={name}>
                        {name}
                        {name === "Follow-up" &&
                          " (shared with patient after completion)"}
                        <textarea name={name} maxLength={960} />
                      </label>
                    ),
                  )}
                </ActionDialog>
                <ActionDialog
                  title="Request nurse reassessment"
                  label="Request reassessment"
                  description="Send an alert to the nurse while keeping this consultation open."
                  submit={(form) => submit("reassess", form)}
                  onSuccess={saved}
                >
                  <label>
                    Reason
                    <textarea name="reason" required />
                  </label>
                </ActionDialog>
                {destinations.data?.items.length > 0 && (
                  <ActionDialog
                    title="Transfer this patient"
                    label="Transfer patient"
                    description="Move the same visit and token to a different department."
                    submit={(form) => submit("transfer", form)}
                    onSuccess={leave}
                  >
                    <label>
                      Receiving department
                      <select name="department" required defaultValue="">
                        <option value="">Choose a department</option>
                        {destinations.data.items.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.department_name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Transfer reason
                      <textarea name="reason" required />
                    </label>
                  </ActionDialog>
                )}
              </div>
            </section>
            <NurseIntake visit={visit} closed details={details} />
            <section className="panel" id="timeline">
              <h2>Clinical timeline</h2>
              {details.timeline.map((e) => (
                <TimelineEntry key={e.id} event={e} />
              ))}
            </section>
            <section className="panel">
              <h2>Consultation notes</h2>
              {details.notes.length ? (
                details.notes.map((note, i) => (
                  <p key={i}>
                    {note.reason} · {displayTime(note.event_at)}
                  </p>
                ))
              ) : (
                <Empty title="No notes yet" />
              )}
            </section>
          </>
        );
      }}
    </Content>
  );
}

const menu = [
  ["overview", "Overview", LayoutDashboard],
  ["mine", "My Patient Queue", ListOrdered],
  ["urgent", "Emergency Fast Lane", Siren],
  ["consult", "Consultation Workspace", ClipboardList],
  ["records", "Patient Records", FolderClock],
  ["department", "Department Queue", Users],
  ["duty", "My Availability", Clock3],
  ["analytics", "Clinical Analytics", ChartColumn],
];
const minutes = (a, b) =>
  a && b ? Math.max(0, (Date.parse(b) - Date.parse(a)) / 60000) : null;
const mean = (values) => {
  const valid = values.filter((v) => v != null);
  return valid.length
    ? (valid.reduce((s, v) => s + v, 0) / valid.length).toFixed(1) + "m"
    : "—";
};
const day = (t) =>
  new Date(t).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata" });
const indicator = (r) => r?.reason?.match(/RF_[A-Z_]+/g)?.join(", ") || "—";
function Record({ id }) {
  const query = useQuery("record:" + id, (signal) =>
    api.get("/doctor/records/" + id, { signal }),
  );
  return (
    <Content query={query}>
      {(r) => (
        <section className="cc-card">
          <h2>
            {r.token} · {r.name} · Completed {displayTime(r.completed_at)}
          </h2>
          <p>
            {r.department_name} · Duration{" "}
            {mean([minutes(r.started_at, r.completed_at)])}
          </p>
          {r.timeline.map((e) => (
            <TimelineEntry event={e} key={e.id} />
          ))}
        </section>
      )}
    </Content>
  );
}
const isEmergency = (r) =>
  Boolean(r.opened_at || r.visit_state === "emergency");

function Clinic({ data: d, view, record, now }) {
  const { refresh } = useSession();
  const navigate = useNavigate();
  const [q, search] = useState("");
  const [filter, choose] = useState("");
  const dept = d.departments[0];
  const assignment = d.assignment;
  const id = assignment?.visit_id;
  const mine = useQuery(
    "current:" + id,
    async (signal) => {
      if (!id) return {};
      const [visit, details] = await Promise.all([
        api.get("/visits/" + id + "/clinical", { signal }),
        api.get("/doctor/visits/" + id + "/assessment", { signal }),
      ]);
      const reg =
        details.registration?.nurse_correction || details.registration;
      return {
        visit,
        reg,
        latest: details.assessments[0],
        vitals: details.reports[0]?.vitals || [],
        complaint: visit.reports.find((r) => r.confirmed_text)?.confirmed_text,
      };
    },
    assignment ?? null,
  );
  const own = mine.data || {};
  const personal = (r) => r.token === own.visit?.token;
  const today = d.records.filter((r) => day(r.completed_at) === day(now));
  const emergencies = d.signals.filter(isEmergency);
  const overdue = (r) => r.review_due_at && Date.parse(r.review_due_at) <= now;
  const wait = (r) =>
    Math.max(0, Math.floor((now - Date.parse(r.arrived_at)) / 60000)) + "m";
  const open = (
    <Link className="button primary" to={"/doctor/visits/" + id}>
      Open consultation
    </Link>
  );
  const call = !id &&
    !d.emergency.length &&
    d.self?.available &&
    d.waiting.length > 0 && (
      <ActionDialog
        label="Call next patient"
        title="Call next patient"
        description="Allocate the next eligible patient in department order."
        submit={async () => {
          const result = await api.post("/doctor/call-next", {
            department_id: dept.id,
          });
          navigate("/doctor/visits/" + result.visit_id);
        }}
        onSuccess={refresh}
      />
    );
  const kpis = (
    <div className="cc-stats">
      {[
        ["My assigned", id ? 1 : 0],
        ["Dept emergencies", emergencies.length],
        ["My completed today", today.length],
        [
          "Dept avg wait",
          d.average_wait_minutes == null
            ? "—"
            : Number(d.average_wait_minutes).toFixed(1) + "m",
        ],
        ["Dept waiting", d.waiting.length],
      ].map(([name, value]) => (
        <div className="cc-card" key={name}>
          {name}
          <b>{value}</b>
        </div>
      ))}
    </div>
  );
  const emergency = (
    <section className="cc-lane">
      <h2>
        <Siren size={18} />
        Emergency Fast Lane · {emergencies.length}
      </h2>
      {!emergencies.length && "No active department emergencies"}
      {emergencies.map((r) => (
        <div key={r.token} className="cc-between">
          <div>
            <b>{r.token}</b> · {r.rule_code || "Emergency review"} · {wait(r)}{" "}
            since arrival
            <p>
              {r.acknowledged_at
                ? "Acknowledged, still open"
                : "Immediate review required"}
            </p>
            {personal(r) && (
              <p>
                {own.latest?.reason}{" "}
                {own.vitals
                  ?.map(
                    (v) => v.vital_name + " " + v.raw_value + " " + v.unit_text,
                  )
                  .join(", ")}
              </p>
            )}
          </div>
          {personal(r) ? (
            open
          ) : (
            <span>{r.phase || "Awaiting nurse allocation"}</span>
          )}
        </div>
      ))}
    </section>
  );
  const queueRows = [
    ...emergencies,
    ...d.waiting.map((r) => d.signals.find((s) => s.token === r.token)),
    ...d.signals.filter(
      (r) => !["waiting", "emergency"].includes(r.visit_state) && !r.opened_at,
    ),
  ].filter(Boolean);
  const match = (...fields) =>
    fields.join(" ").toLowerCase().includes(q.trim().toLowerCase());
  const list = queueRows.filter(
    (r) =>
      (view !== "mine" || personal(r)) &&
      match(
        r.token,
        personal(r) ? own.reg?.patient_name : "",
        personal(r) ? own.complaint : "",
      ) &&
      (!filter ||
        filter === r.phase ||
        (filter === "waiting" && r.phase === "Allocated") ||
        filter === r.visit_state ||
        (!isEmergency(r) && filter === String(r.priority_level)) ||
        (filter === "overdue" && overdue(r)) ||
        (filter === "emergency" && isEmergency(r))),
  );
  const table = (
    <section className="cc-card">
      <div className="cc-between">
        <h2>
          {view === "mine" ? "My assigned patients" : "Department queue"} ·{" "}
          {list.length}
        </h2>
        {call}
      </div>
      <div className="cc-tools">
        <input
          type="search"
          placeholder="Token or assigned patient"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        <select
          aria-label="Queue filter"
          value={filter}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="">All cases</option>
          {[
            "emergency",
            "overdue",
            "waiting",
            "Allocated",
            "Started",
            "review",
            1,
            2,
            3,
            4,
            5,
          ].map((x) => (
            <option key={x} value={x}>
              {typeof x === "number"
                ? "Level " + x
                : x === "Started"
                  ? "In consultation"
                  : x === "Allocated"
                    ? "Allocated - awaiting start"
                    : x}
            </option>
          ))}
        </select>
      </div>
      <div className="cc-table">
        <table>
          <thead>
            <tr>
              {[
                "Token / Patient",
                "Complaint",
                "Priority",
                "Flags",
                "Wait",
                "Status",
                "Action",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {list.map((r) => (
              <tr key={r.token}>
                <td>
                  <b>{r.token}</b>
                  <small>
                    {personal(r)
                      ? [
                          own.reg?.patient_name,
                          own.reg?.age,
                          "Mine",
                          dept.department_name,
                        ].join(" · ")
                      : dept.department_name}
                  </small>
                </td>
                <td>{personal(r) ? own.complaint || "—" : "Restricted"}</td>
                <td>
                  <span
                    className={
                      "cc-pill p" +
                      (r.opened_at || r.visit_state === "emergency"
                        ? 1
                        : r.priority_level)
                    }
                  >
                    {r.opened_at || r.visit_state === "emergency"
                      ? "Emergency"
                      : r.priority_level
                        ? "L" + r.priority_level
                        : "Pending"}
                  </span>
                </td>
                <td>
                  {r.rule_code || (personal(r) ? indicator(own.latest) : "—")}
                </td>
                <td>
                  {personal(r) && assignment?.started_at
                    ? mean([minutes(r.arrived_at, assignment.started_at)])
                    : r.phase === "Started"
                      ? "In care"
                      : wait(r)}
                </td>
                <td>
                  {r.phase || r.visit_state}{" "}
                  {overdue(r) && <b className="cc-warn">⚠ Overdue</b>}
                </td>
                <td>
                  {personal(r) ? (
                    <Link className="cc-review" to={"/doctor/visits/" + id}>
                      Review
                    </Link>
                  ) : (
                    "Department"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!list.length && <p>No matching visits</p>}
      <small>
        Only assigned charts can be opened. One active assignment per doctor.
      </small>
    </section>
  );
  const current = (
    <section className="cc-card">
      <h2>Current consultation</h2>
      {id ? (
        <Content query={mine}>
          {(a) => (
            <>
              <b>
                {a.visit.token} ·{" "}
                {assignment.started_at ? "In progress" : "Ready to start"}
              </b>
              <p>{a.complaint}</p>
              {open}
            </>
          )}
        </Content>
      ) : (
        <p>No current assignment</p>
      )}
    </section>
  );
  const alerts = (
    <section className="cc-card">
      <h2>Clinical alerts</h2>
      <p>
        {d.doctors.filter((x) => x.available).length} of {d.doctors.length}{" "}
        doctors available
      </p>
      {id && <b>Assigned · {own.visit?.token}</b>}
      {d.signals
        .filter((r) => r.latest_event)
        .sort((a, b) => Date.parse(b.event_at) - Date.parse(a.event_at))
        .slice(0, 6)
        .map((r) => (
          <p key={r.token}>
            {r.token} · {r.latest_event.replaceAll("_", " ")} -{" "}
            {displayTime(r.event_at)}
          </p>
        ))}
    </section>
  );
  if (view === "records")
    return record ? (
      <>
        <Link to="/doctor?view=records">← Patient Records</Link>
        <Record id={record} />
      </>
    ) : (
      <section className="cc-card">
        <h2>My completed consultations</h2>
        <div className="cc-tools">
          <input
            type="search"
            placeholder="Token, name or department"
            onChange={(e) => search(e.target.value)}
          />
          <input
            type="date"
            aria-label="Completion date"
            onChange={(e) => choose(e.target.value)}
          />
        </div>
        {d.records
          .filter(
            (r) =>
              match(r.token, r.name, r.department_name) &&
              (!filter || day(r.completed_at) === day(filter)),
          )
          .map((r) => (
            <Link
              className="cc-between"
              key={r.id}
              to={"/doctor?view=records&record=" + r.id}
            >
              <b>
                {r.token} {r.name}
              </b>
              {r.department_name} · {displayTime(r.completed_at)} ·{" "}
              {mean([minutes(r.started_at, r.completed_at)])}{" "}
              <span>Review →</span>
            </Link>
          ))}
        {!d.records.length && "No completed consultations"}
      </section>
    );
  if (view === "analytics") {
    const trends = {};
    for (const r of d.records) {
      const date = day(r.completed_at);
      trends[date] = (trends[date] || 0) + 1;
    }
    return (
      <>
        {kpis}
        <section className="cc-card">
          <h2>My consultations · today (IST)</h2>Mean duration{" "}
          {mean(today.map((r) => minutes(r.started_at, r.completed_at)))} · Mean
          waiting {mean(today.map((r) => minutes(r.arrived_at, r.started_at)))}{" "}
          · Emergency cases {today.filter((r) => r.critical).length} · In
          progress {assignment?.started_at ? 1 : 0}
          <h2>
            Department · {d.workload} active ·{" "}
            {d.signals.filter(overdue).length} overdue ·{" "}
            {d.signals.filter((r) => r.phase === "Started").length} consulting
          </h2>
          {[1, 2, 3, 4, 5].map((l) => {
            const count = d.signals.filter(
              (r) => r.priority_level === l,
            ).length;
            return (
              <div className="cc-between" key={l}>
                Level {l}
                <meter min="0" max={d.workload || 1} value={count} />
                {count}
              </div>
            );
          })}
          <h2>My daily completions</h2>
          {Object.entries(trends)
            .slice(0, 14)
            .map(([date, n]) => (
              <div className="cc-between" key={date}>
                {date}
                <meter
                  min="0"
                  max={Math.max(...Object.values(trends))}
                  value={n}
                />
                {n}
              </div>
            ))}
          <small>
            — means no measured duration. Department mean covers completed
            visits.
          </small>
        </section>
      </>
    );
  }
  if (view === "duty")
    return (
      <>
        {kpis}
        <section className="cc-card">
          <h2>
            {dept.department_name} · {d.status}
          </h2>
          <p>{d.workload} active department visits</p>
          {id ? (
            "Finish or transfer your assignment before changing status."
          ) : (
            <div className="button-row">
              {Object.entries({
                available: "Available",
                break: "On break",
                off: "Off duty",
              }).map(([status, name]) => (
                <ActionDialog
                  key={status}
                  label={name}
                  title={"Set " + name}
                  description="This changes eligibility for new assignments."
                  submit={() => api.patch("/doctor/availability", { status })}
                  onSuccess={refresh}
                />
              ))}
            </div>
          )}
        </section>
        {current}
      </>
    );
  if (view === "consult")
    return (
      <>
        {emergency}
        {current}
        {!id && call}
      </>
    );
  if (view === "urgent") return emergency;
  return (
    <>
      {view === "overview" && (
        <>
          {kpis}
          <small>
            My waiting {id && !assignment.started_at ? 1 : 0} / In progress{" "}
            {assignment?.started_at ? 1 : 0} / Mean duration today{" "}
            {mean(today.map((r) => minutes(r.started_at, r.completed_at)))} /
            Department workload {d.workload}
          </small>
        </>
      )}
      {emergency}
      {table}
      <div className="cc-grid">
        {current}
        {alerts}
      </div>
    </>
  );
}

export default function Doctor() {
  const { visitId } = useParams();
  const [params] = useSearchParams();
  const { user, connection, logout, refresh } = useSession();
  const [mini, toggle] = useState(false);
  const [now, set] = useState(Date.now);
  useEffect(() => {
    const id = setInterval(() => set(Date.now()), 15000);
    return () => clearInterval(id);
  }, []);
  const view = visitId ? "consult" : params.get("view") || "overview";
  const query = useQuery(
    "department-board:" + (visitId || "home"),
    async (signal) => {
      const [d, records] = await Promise.all([
        api.get("/doctor/department", { signal }),
        api.get("/doctor/records", { signal }),
      ]);
      const self = d.doctors.find((x) => x.account_id === user.account_id);
      const status = d.assignment?.started_at
        ? "In consultation"
        : d.assignment
          ? "Allocated"
          : self?.available
            ? "Available"
            : d.on_break
              ? "On break"
              : "Off duty";
      return {
        ...d,
        self,
        status,
        records: records.items,
        at: new Date().toLocaleTimeString(),
      };
    },
  );
  return (
    <div className={"cc doc" + (mini ? " cc-mini" : "")}>
      <aside>
        <div className="cc-brand">
          <Activity />
          <span>
            VitalFirst 360<small>Doctor workspace</small>
          </span>
        </div>
        <nav id="workspace">
          {menu.map(([k, label, icon]) => (
            <Link
              key={k}
              title={label}
              aria-label={label}
              aria-current={k === view ? "page" : undefined}
              to={
                k === "consult" && query.data?.assignment
                  ? "/doctor/visits/" + query.data.assignment.visit_id
                  : "/doctor?view=" + k
              }
            >
              {createElement(icon, { size: 17 })}
              <span>{label}</span>
            </Link>
          ))}
        </nav>
        <footer>
          <div className={connection === "Live" ? "connected" : ""}>
            <i />
            <span>{connection}</span>
          </div>
          <button aria-label="Sign out" onClick={logout}>
            <LogOut size={17} />
            <span>Sign out</span>
          </button>
        </footer>
      </aside>
      <main>
        <header className="cc-head">
          <button aria-label="Toggle navigation" onClick={() => toggle(!mini)}>
            <PanelLeft size={18} />
          </button>
          <div>
            <h1>Clinical Workspace</h1>
            <small>
              {user.full_name} · {query.data?.departments[0].department_name} ·{" "}
              {connection} {query.data?.at}
            </small>
          </div>
          <div className="cc-actions">
            <button aria-label="Refresh" onClick={refresh}>
              <RefreshCw size={16} />
            </button>
            <Link
              aria-label="Emergency Fast Lane"
              className="cc-danger"
              to="/doctor?view=urgent"
            >
              <Siren size={16} />
              {query.data?.signals.filter(isEmergency).length}
            </Link>
            <Link to="/doctor?view=duty">
              {query.data?.status || "Loading"}
            </Link>
          </div>
        </header>
        {connection !== "Live" && (
          <Banner>Connection interrupted. Clinical data may be stale.</Banner>
        )}
        <div role="status" aria-live="polite">
          {query.data?.signals.some(isEmergency) &&
            (visitId || ["records", "analytics", "duty"].includes(view)) && (
              <Link className="cc-lane cc-between" to="/doctor?view=urgent">
                <strong>
                  Emergency Fast Lane -{" "}
                  {query.data.signals.filter(isEmergency).length} active
                </strong>
                <span>Review alerts</span>
              </Link>
            )}
        </div>
        <Content query={query}>
          {(data) =>
            visitId ? (
              data.assignment?.visit_id === visitId ? (
                <AssignedVisit
                  key={visitId}
                  id={visitId}
                  assignment={data.assignment}
                />
              ) : (
                <Navigate to="/doctor" replace />
              )
            ) : (
              <Clinic
                key={view}
                data={data}
                view={view}
                now={now}
                record={params.get("record")}
              />
            )
          }
        </Content>
        <small>Synthetic OPD · Clinician-entered decisions only</small>
      </main>
    </div>
  );
}
