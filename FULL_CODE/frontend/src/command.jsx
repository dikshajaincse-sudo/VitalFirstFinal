import Hologram from "./hologram";
import { createElement, useState, useEffect, Suspense } from "react";
import {
  Link,
  Outlet,
  Navigate,
  useLocation,
  useSearchParams,
} from "react-router-dom";
import * as Dialog from "@radix-ui/react-dialog";
import {
  LayoutDashboard,
  ListOrdered,
  Siren,
  Clock3,
  UserRoundPlus,
  Users,
  ChartColumn,
  ClipboardList,
  LogOut,
  PanelLeft,
  RefreshCw,
  X,
  TriangleAlert,
  Search,
  Activity,
} from "lucide-react";
import { useSession } from "./session";
import { api } from "./api";
import { useQuery, Content, Skeleton, displayTime } from "./ui";
import { VisitScreen } from "./nurse";
import { TimelineEntry } from "./snapshot";
import "./command.css";

const home = "/nurse/queue";
export default function Command() {
  const { user, connection, refresh, logout } = useSession();
  const { pathname } = useLocation();
  const [params, setParams] = useSearchParams();
  const selected = params.get("patient");
  const [collapsed, toggle] = useState(false);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 10000);
    return () => clearInterval(id);
  }, []);
  const query = useQuery("command", load);
  const view =
    pathname === home
      ? params.get("view") || "overview"
      : pathname === "/nurse/staffing"
        ? "staff"
        : "other";
  const active =
    pathname + (pathname === home && params.has("view") ? "?view=" + view : "");
  const stale = connection !== "Live" || !!query.error;
  const review = (id, a) => (
    <button
      className="cc-review"
      onClick={() => {
        const p = new URLSearchParams(params);
        p.set("patient", id);
        if (a) {
          p.set("alert", a.id);
          if (a.report_id) p.set("report", a.report_id);
        }
        setParams(p);
      }}
    >
      Review
    </button>
  );
  const forbidden = user.denied?.includes("analytics");
  if (forbidden && pathname === "/nurse/analytics")
    return <Navigate to={home} replace />;
  return (
    <div className={"cc " + (collapsed ? "cc-mini" : "")}>
      <aside>
        <div className="cc-brand">
          <Activity />
          <span>
            VitalFirst 360<small>Nurse workspace</small>
          </span>
        </div>
        <nav id="workspace" aria-label="Nurse workspace">
          {nav
            .filter(([, name]) => !forbidden || name !== "Analytics")
            .map(([to, name, Icon]) => (
              <Link
                key={to}
                title={name}
                aria-label={name}
                aria-current={active === to ? "page" : undefined}
                to={to}
              >
                {createElement(Icon, { size: 17 })}
                <span>{name}</span>
              </Link>
            ))}
        </nav>
        <footer>
          <div className={stale ? "" : "connected"} title={connection}>
            <i />
            <span>
              {connection === "Live" ? "System connected" : connection}
            </span>
          </div>
          <button aria-label="Sign out" onClick={logout}>
            <LogOut size={17} />
            <span>Sign out</span>
          </button>
        </footer>
      </aside>
      <main>
        <header className="cc-head">
          <button
            aria-label="Toggle navigation"
            onClick={() => toggle(!collapsed)}
          >
            <PanelLeft size={19} />
          </button>
          <div>
            <h1>Clinical Command Centre</h1>
            <small>
              Live OPD ·{" "}
              {query.data ? "Updated " + stamp(query.data.updated) : "Loading"}{" "}
              · {connection}
            </small>
          </div>
          <Hologram variant="nurse" />
          <div className="cc-actions">
            <button
              title="Refresh data"
              aria-label="Refresh data"
              onClick={refresh}
            >
              <RefreshCw size={16} />
            </button>
            <Link
              to={home + "?view=live"}
              title="Search patients"
              aria-label="Search patients"
            >
              <Search size={18} />
            </Link>
            <Link
              to={home + "?view=urgent"}
              className="cc-danger"
              title="Emergency Fast Lane"
              aria-label="Emergency Fast Lane"
            >
              <Siren size={18} />
              {
                query.data?.alerts.filter((a) => a.alert_kind === "emergency")
                  .length
              }
            </Link>
            <Link to="/nurse/walk-in">+ Register patient</Link>
          </div>
        </header>
        {stale && (
          <div className="cc-lane" role="alert">
            <TriangleAlert size={16} /> Data may be stale · {connection}. Verify
            before acting.
          </div>
        )}
        {view !== "other" && (
          <Content query={query}>
            {(data) => (
              <Board
                key={view + params.get("group") + params.get("dept")}
                {...{ data, view, review, now }}
              />
            )}
          </Content>
        )}
        <Suspense fallback={<Skeleton />}>
          <Outlet />
        </Suspense>
        <small>Synthetic OPD · Clinical decision support only</small>
      </main>
      <Dialog.Root
        open={!!selected}
        onOpenChange={(open) => {
          if (!open) {
            const p = new URLSearchParams(params);
            for (const key of ["patient", "alert", "report"]) p.delete(key);
            setParams(p, { replace: true });
          }
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="cc-shade" />
          <Dialog.Content className="cc-drawer" aria-describedby={undefined}>
            <div className="cc-between cc-top">
              <Dialog.Title>Patient review</Dialog.Title>
              <small>{stale ? "⚠ Data may be stale" : connection}</small>
              <Dialog.Close aria-label="Close review">
                <X size={18} />
              </Dialog.Close>
            </div>
            {selected && <VisitScreen selected={selected} />}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
const nav = [
  [home, "Overview", LayoutDashboard],
  [home + "?view=live", "Live Priority Queue", ListOrdered],
  [home + "?view=urgent", "Emergency Fast Lane", Siren],
  [home + "?view=safe", "Reassessment & SafeWait", Clock3],
  ["/nurse/walk-in", "Walk-in Registration", UserRoundPlus],
  ["/nurse/staffing", "Staffing & Routing", Users],
  ["/nurse/analytics", "Analytics", ChartColumn],
  [home + "?view=audit", "Clinical Audit", ClipboardList],
];
const stamp = (t) => new Date(t).toLocaleTimeString();
const state = (a) =>
  a.handed_over_at
    ? "Under review · handed over"
    : a.review_started_at
      ? "Under review"
      : a.acknowledged_at
        ? "Acknowledged"
        : "New";
const flags = (r) =>
  [...new Set((r.reason || "").match(/RF_[A-Z_]+/g))]
    .join(", ")
    .replaceAll("RF_", "")
    .replaceAll("_", " ");
async function load(signal) {
  const [queue, info, alerts, doctors, depts] = await Promise.all(
    [
      "/queue",
      "/nurse/overview",
      "/nurse/notifications",
      "/doctors",
      "/departments",
    ].map((path) => api.get(path, { signal })),
  );
  const lookup = new Map(info.items.map((r) => [r.id, r]));
  const rows = [
    "emergency",
    "review",
    "intake",
    "waiting",
    "consulting",
  ].flatMap((k) => queue[k].map((v) => ({ ...lookup.get(v.id), ...v })));
  const units = depts.items.map((d) => {
    const docs = doctors.items.filter((x) => x.department_id === d.id);
    const cases = rows.filter((v) => v.department_id === d.id);
    return {
      ...d,
      free: docs.filter((x) => x.available).length,
      total: docs.length,
      load: cases.length,
      busy: cases.filter((x) => x.visit_state === "consulting").length,
    };
  });
  return {
    rows,
    units,
    alerts: alerts.items,
    events: info.events,
    updated: Date.now(),
  };
}
function Board({ data, view, review, now }) {
  const { rows, alerts, units, events } = data;
  const [q, search] = useState("");
  const [level, filter] = useState("");
  const [params] = useSearchParams();
  const [dept, choose] = useState(params.get("dept") || "");
  const [category, select] = useState(params.get("group") || "");
  const [phase, setPhase] = useState("");
  const wait = (v) => Math.max(0, (now - Date.parse(v.arrived_at)) / 60000);
  const waiting = rows.filter((v) => v.visit_state === "waiting");
  const critical = rows.filter(
    (v) =>
      v.visit_state === "emergency" ||
      alerts.some((a) => a.visit_id === v.id && a.alert_kind === "emergency"),
  );
  const overdue = alerts.filter((a) => a.alert_kind === "overdue");
  const short = units.filter((u) => u.load && !u.free);
  const cards = [
    ["Waiting", waiting.length, "live"],
    ["Critical", critical.length, "urgent"],
    ["Overdue", overdue.length, "safe"],
    ["Doctors free", units.reduce((n, u) => n + u.free, 0), "staff"],
    [
      "Avg wait",
      waiting.length
        ? Math.round(
            waiting.reduce((n, v) => n + wait(v), 0) / waiting.length,
          ) + "m"
        : "—",
      "live",
    ],
  ];
  const categories = {
    Emergency: (a) => a.alert_kind === "emergency",
    Deterioration: (a) => a.source === "health_change",
    "Overdue review": (a) => a.alert_kind === "overdue",
    "AI / safety abstentions": (a) =>
      rows.find((v) => v.id === a.visit_id)?.abstained &&
      a.alert_kind === "review",
    "Staff review": (a) =>
      a.alert_kind === "review" &&
      a.source !== "health_change" &&
      !rows.find((v) => v.id === a.visit_id)?.abstained,
  };
  const matches = (v) =>
    [v.token, v.name, v.complaint, flags(v)]
      .join(" ")
      .toLowerCase()
      .includes(q.trim().toLowerCase());
  const priority = (v) =>
    critical.includes(v)
      ? v.outcome === "emergency"
        ? v.suggested_level || 1
        : 1
      : v.priority_level;
  const shown = rows.filter(
    (v) =>
      matches(v) &&
      (!dept || v.department_id === dept) &&
      (!level ||
        (level === "pending" ? !priority(v) : String(priority(v)) === level)),
  );
  const lane = (
    <section className="cc-lane">
      <h2>
        <Siren size={19} /> Emergency Fast Lane <small>{critical.length}</small>
      </h2>
      {!critical.length && <span>No active emergency reviews</span>}
      <div className="cc-scroll">
        {critical.map((v) => (
          <div className="cc-between" key={v.id}>
            <span>
              <b>{v.token}</b> · {v.complaint || v.reason || "Immediate review"}{" "}
              {flags(v)}
            </span>
            {review(v.id)}
          </div>
        ))}
      </div>
    </section>
  );
  const table = (
    <section className="cc-card">
      <h2>
        Live Priority Queue <small>{shown.length}</small>
      </h2>
      <div className="cc-tools">
        <input
          id="cc-search"
          type="search"
          placeholder="Search patient, token or complaint"
          aria-label="Search patient"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        <select
          aria-label="Urgency"
          value={level}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">All priorities</option>
          {[1, 2, 3, 4, 5].map((n) => (
            <option key={n} value={n}>
              Level {n}
            </option>
          ))}
          <option value="pending">Unscored</option>
        </select>
        <select
          aria-label="Department"
          value={dept}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="">All departments</option>
          {units.map((u) => (
            <option key={u.id} value={u.id}>
              {u.department_name}
            </option>
          ))}
        </select>
      </div>
      <div className="cc-table">
        <table>
          <thead>
            <tr>
              {[
                "Token / Complaint",
                "Urgency",
                "Wait",
                "Status",
                "Department",
                "Red flags",
                "Action",
              ].map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((v) => {
              const urgent = critical.includes(v);
              const unit = units.find((u) => u.id === v.department_id);
              return (
                <tr key={v.id}>
                  <td>
                    <b>{v.token}</b>
                    <small>{v.name}</small>
                    <span title={v.complaint}>
                      {v.complaint || "No complaint recorded"}
                    </span>
                  </td>
                  <td>
                    <strong
                      className={"cc-pill p" + (urgent ? 1 : v.priority_level)}
                    >
                      {urgent
                        ? "⚠ Emergency"
                        : v.priority_level
                          ? "L" + v.priority_level
                          : "Unscored"}
                    </strong>
                  </td>
                  <td>
                    {v.visit_state === "consulting"
                      ? "—"
                      : Math.floor(wait(v)) + "m"}
                  </td>
                  <td>
                    {v.visit_state}
                    {overdue.some((a) => a.visit_id === v.id) && (
                      <b
                        className="cc-warn"
                        title={overdue.find((a) => a.visit_id === v.id)?.reason}
                      >
                        {" "}
                        SafeWait overdue
                      </b>
                    )}
                  </td>
                  <td>{unit?.department_name || "Unassigned"}</td>
                  <td className="cc-danger">{flags(v) || "—"}</td>
                  <td>{review(v.id)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {!shown.length && <p>No matching patients</p>}
    </section>
  );
  const availability = (
    <section className="cc-card">
      <div className="cc-between">
        <h2>Department & Doctor Availability</h2>
        <Link to="/nurse/staffing">Manage staffing →</Link>
      </div>
      <div className="cc-units">
        {units
          .filter((u) => u.total || u.load || view === "staff")
          .map((u) => (
            <Link key={u.id} to={home + "?view=live&dept=" + u.id}>
              <b>{u.department_name}</b>
              <span className={u.free ? "" : "cc-warn"}>
                {u.free} of {u.total} free · {u.load} active · {u.busy}{" "}
                consulting
              </span>
            </Link>
          ))}
      </div>
    </section>
  );
  const centre = (
    <section className="cc-card cc-centre">
      <h2>Action Centre</h2>
      {Object.entries(categories).map(([name, match]) => (
        <Link
          className={category === name ? "selected" : ""}
          key={name}
          to={home + "?view=safe&group=" + encodeURIComponent(name)}
        >
          {name}
          <b>{alerts.filter(match).length}</b>
        </Link>
      ))}
      <Link to="/nurse/staffing">
        Staffing gaps<b>{short.length}</b>
      </Link>
    </section>
  );
  if (view === "audit")
    return (
      <section className="cc-card">
        <h2>Clinical Audit · latest 100 events</h2>
        <input
          type="search"
          placeholder="Search token or event"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        {events
          .filter((e) =>
            (e.token + " " + e.event_kind + " " + e.reason)
              .toLowerCase()
              .includes(q.toLowerCase()),
          )
          .map((e) => (
            <div className="cc-between" key={e.id}>
              <b>{e.token}</b>
              <TimelineEntry event={e} />
              {review(e.visit_id)}
            </div>
          ))}
      </section>
    );
  if (view === "staff") return availability;
  if (view === "urgent") return lane;
  if (view === "safe") {
    const list = alerts.filter(
      (a) =>
        (!category || categories[category]?.(a)) &&
        (!phase || state(a).startsWith(phase)),
    );
    return (
      <div className="cc-grid">
        <section className="cc-card">
          <h2>Reassessment & SafeWait</h2>
          <div className="cc-tools">
            <select
              aria-label="Alert group"
              value={category}
              onChange={(e) => select(e.target.value)}
            >
              <option value="">All alerts</option>
              {Object.keys(categories).map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            <select
              aria-label="Alert state"
              value={phase}
              onChange={(e) => setPhase(e.target.value)}
            >
              <option value="">Open</option>
              {["New", "Acknowledged", "Under review", "Resolved"].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </div>
          {phase === "Resolved" ? (
            <>
              <p>Resolutions in the latest 100 events</p>
              {events
                .filter((e) => e.event_kind === "alert_resolved")
                .map((e) => (
                  <div className="cc-between" key={e.id}>
                    {e.token}
                    <TimelineEntry event={e} />
                    {review(e.visit_id)}
                  </div>
                ))}
            </>
          ) : list.length ? (
            list.map((a) => (
              <div className="cc-between" key={a.id}>
                <div>
                  <strong>
                    {a.patient_token} · {a.alert_kind} · {state(a)}
                  </strong>
                  <div>{a.reason}</div>
                  {rows.find((v) => v.id === a.visit_id) && (
                    <small>
                      {Math.floor(wait(rows.find((v) => v.id === a.visit_id)))}{" "}
                      min since arrival{" "}
                    </small>
                  )}
                  <small>{displayTime(a.opened_at)}</small>
                </div>
                {review(a.visit_id, a)}
              </div>
            ))
          ) : (
            <p>No matching alerts</p>
          )}
          <h2>Scheduled reviews</h2>
          {rows
            .filter((v) => v.review_due_at)
            .sort((a, b) => a.review_due_at.localeCompare(b.review_due_at))
            .map((v) => (
              <div className="cc-between" key={v.id}>
                {v.token} · {displayTime(v.review_due_at)}
                {review(v.id)}
              </div>
            ))}
        </section>
        {centre}
      </div>
    );
  }
  if (view === "live") return table;
  return (
    <>
      <div className="cc-stats">
        {cards.map(([title, n, target]) => (
          <Link
            key={title}
            to={
              target === "staff" ? "/nurse/staffing" : home + "?view=" + target
            }
          >
            <span>{title}</span>
            <b>{n}</b>
          </Link>
        ))}
      </div>
      {lane}
      <div className="cc-grid">
        {table}
        {centre}
      </div>
      {availability}
    </>
  );
}
