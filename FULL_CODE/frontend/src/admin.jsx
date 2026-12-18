import { useEffect, useState } from "react";
import { api, errorText } from "./api";
import { Banner, Content, Empty, PageTitle, displayTime, useQuery } from "./ui";
import { useSession } from "./session";

const roles = ["admin", "doctor", "nurse", "patient", "operator"];
const capabilities = {
  analytics: "View analytics",
  transfer: "Transfer patients",
  download: "Download issued documents",
};

function Table({ head, rows }) {
  return rows.length ? (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {head.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([id, ...cells]) => (
            <tr key={id}>
              {cells.map((cell, i) => (
                <td key={head[i]}>{cell || "—"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty title="No matching entries" />
  );
}

function Accounts({ data, scope, save, busy }) {
  const { user } = useSession();
  const [search, find] = useState("");
  const [role, filter] = useState(scope || "");
  const [status, setStatus] = useState("");
  const [draft, edit] = useState(null);
  const dept = (id) =>
    data.departments.find((d) => d.id === id)?.department_name;
  const shown = data.users.filter(
    (a) =>
      (!role || a.role_code === role) &&
      (!status || status === (a.enabled ? "Active" : "Inactive")) &&
      [a.id, a.login_name, a.full_name, a.contact, dept(a.department_id)]
        .join(" ")
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  const self = draft?.id === user.account_id;
  const patient = draft?.role_code === "patient";
  return (
    <>
      {draft && (
        <form
          className="panel"
          onSubmit={(e) => {
            e.preventDefault();
            const {
              login_name,
              full_name,
              contact,
              password,
              enabled,
              department_id,
              role_code,
            } = draft;
            save(
              "accounts",
              draft.id,
              {
                login_name,
                full_name,
                contact,
                password,
                enabled,
                department_id: department_id || null,
                ...(role_code === "doctor"
                  ? { specialty: draft.specialty?.trim() || null }
                  : {}),
                role_code,
              },
              () => edit(null),
            );
          }}
        >
          <h2>{draft.id ? "Edit account" : "Create staff account"}</h2>
          <div className="workspace-grid">
            {Object.entries({
              login_name: "Login name",
              full_name: "Full name",
              contact: "Email or registered contact",
              ...(!draft.id ? { password: "Password (12+ characters)" } : {}),
            }).map(([key, label]) => (
              <label key={key}>
                {label}
                <input
                  type={key === "password" ? "password" : "text"}
                  autoComplete={key === "password" ? "new-password" : "off"}
                  required={
                    key !== "contact" && !(draft.id && key === "full_name")
                  }
                  minLength={key === "password" ? 12 : undefined}
                  maxLength={
                    {
                      login_name: 100,
                      full_name: 120,
                      contact: 160,
                      password: 256,
                    }[key]
                  }
                  value={draft[key] || ""}
                  onChange={(e) => edit({ ...draft, [key]: e.target.value })}
                />
              </label>
            ))}
            <label>
              Assigned role
              <select
                disabled={patient || self}
                value={draft.role_code}
                onChange={(e) =>
                  edit({
                    ...draft,
                    role_code: e.target.value,
                    department_id: null,
                  })
                }
              >
                {roles
                  .filter((r) => patient || r !== "patient")
                  .map((r) => (
                    <option key={r}>{r}</option>
                  ))}
              </select>
            </label>
            {["doctor", "nurse"].includes(draft.role_code) && (
              <label>
                Department
                <select
                  required={draft.role_code === "doctor"}
                  value={draft.department_id || ""}
                  onChange={(e) =>
                    edit({ ...draft, department_id: e.target.value })
                  }
                >
                  <option value="">Unassigned</option>
                  {data.departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.department_name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {draft.role_code === "doctor" && (
              <label>
                Specialisation
                <input
                  maxLength={120}
                  value={draft.specialty || ""}
                  onChange={(e) =>
                    edit({ ...draft, specialty: e.target.value })
                  }
                />
              </label>
            )}
            <label>
              Account status
              <select
                disabled={self}
                value={String(draft.enabled)}
                onChange={(e) =>
                  edit({ ...draft, enabled: e.target.value === "true" })
                }
              >
                <option value="true">Active</option>
                <option value="false">Inactive</option>
              </select>
            </label>
          </div>
          <div className="button-row">
            <button disabled={busy} className="button primary">
              Save account
            </button>
            <button
              type="button"
              className="button secondary"
              onClick={() => edit(null)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
      <section className="panel">
        <div className="workspace-grid">
          <label>
            Search users
            <input
              type="search"
              value={search}
              onChange={(e) => find(e.target.value)}
            />
          </label>
          {!scope && (
            <label>
              Role
              <select value={role} onChange={(e) => filter(e.target.value)}>
                <option value="">All roles</option>
                {roles.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            </label>
          )}
          <label>
            Status
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All accounts</option>
              <option>Active</option>
              <option>Inactive</option>
            </select>
          </label>
          {!draft && scope !== "patient" && (
            <button
              className="button primary"
              onClick={() =>
                edit({
                  role_code: scope || "nurse",
                  enabled: true,
                  login_name: "",
                  contact: "",
                  full_name: "",
                })
              }
            >
              Create staff account
            </button>
          )}
        </div>
        <Table
          head={[
            "User ID",
            "Full name",
            "Contact",
            "Role",
            "Department",
            "Status",
            "Date created",
            "Actions",
          ]}
          rows={shown.map((a) => [
            a.id,
            <>
              <b>{a.login_name}</b>
              <small className="block">{a.id}</small>
            </>,
            a.full_name,
            a.contact,
            a.role_code,
            dept(a.department_id),
            !a.enabled
              ? "Inactive"
              : a.role_code !== "doctor"
                ? "Active"
                : a.occupied
                  ? "Assigned"
                  : a.on_duty
                    ? "Available"
                    : a.on_break
                      ? "On break"
                      : "Off duty",
            a.created_at && displayTime(a.created_at),
            <button
              disabled={!!draft}
              className="button secondary"
              onClick={() =>
                edit({
                  ...a,
                  full_name: a.full_name ?? "",
                  contact: a.contact ?? "",
                })
              }
            >
              Edit
            </button>,
          ])}
        />
      </section>
    </>
  );
}

function Departments({ items, save, busy }) {
  const [item, set] = useState({});
  return (
    <section className="panel">
      <form
        className="workspace-grid"
        onSubmit={(e) => {
          e.preventDefault();
          save(
            "departments",
            item.id,
            { department_name: item.department_name },
            () => set({}),
          );
        }}
      >
        <label>
          Department name
          <input
            required
            maxLength={100}
            value={item.department_name || ""}
            onChange={(e) => set({ ...item, department_name: e.target.value })}
          />
        </label>
        <button className="button primary" disabled={busy}>
          {item.id ? "Save department" : "Add department"}
        </button>
        {item.id && (
          <button
            type="button"
            className="button secondary"
            onClick={() => set({})}
          >
            Cancel
          </button>
        )}
      </form>
      <Table
        head={["Department", "Actions"]}
        rows={items.map((d) => [
          d.id,
          d.department_name,
          <button className="button secondary" onClick={() => set(d)}>
            Rename
          </button>,
        ])}
      />
    </section>
  );
}

export default function Admin({ title }) {
  const query = useQuery("admin", (signal) => api.get("/admin", { signal }));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [interval, change] = useState(
    () => Number(localStorage.getItem("queueSeconds")) || 15,
  );
  const { refresh } = useSession();
  useEffect(() => {
    if (title !== "Queue Monitoring") return;
    const timer = setInterval(refresh, interval * 1000);
    return () => clearInterval(timer);
  }, [title, interval, refresh]);
  async function save(path, id, body, done) {
    setError("");
    setBusy(true);
    try {
      if (id) await api.put("/admin/" + path + "/" + id, body);
      else await api.post("/admin/" + path, body);
      done?.();
      refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageTitle title={title} description="Administration">
        <button className="button secondary" onClick={refresh}>
          Refresh
        </button>
      </PageTitle>
      <Banner>{error}</Banner>
      <Content query={query}>
        {(data) => {
          const { users, permissions, departments, events, queues } = data;
          const active = users.filter((a) => a.enabled).length;
          switch (title) {
            case "Dashboard":
              return (
                <dl className="workspace-grid metrics">
                  {[
                    ["Total registered users", users.length],
                    [
                      "Assessments within 60s",
                      data.assessments.total
                        ? `${(100 * data.assessments.timely / data.assessments.total).toFixed(1)}% (${data.assessments.timely}/${data.assessments.total})`
                        : "No confirmations",
                    ],
                    [
                      "Mean assessment time",
                      data.assessments.mean_seconds == null
                        ? "No assessments"
                        : data.assessments.mean_seconds + "s",
                    ],
                    ...["doctor", "nurse", "patient"].map((r) => [
                      "Total " + r + "s",
                      users.filter((a) => a.role_code === r).length,
                    ]),
                    ["Active accounts", active],
                    ["Inactive accounts", users.length - active],
                  ].map(([label, count]) => (
                    <div className="panel" key={label}>
                      <dt>{label}</dt>
                      <dd>{count}</dd>
                    </div>
                  ))}
                </dl>
              );
            case "Roles and Permissions":
              return (
                <section className="panel">
                  <p>
                    Changes end current sessions for that role. Core role
                    boundaries are fixed.
                  </p>
                  <Table
                    head={["Role", "Permission", "Access"]}
                    rows={permissions.map((p) => [
                      p.role_code + p.permission,
                      p.role_code,
                      capabilities[p.permission],
                      <select
                        aria-label={capabilities[p.permission]}
                        disabled={busy}
                        value={String(p.allowed)}
                        onChange={(e) =>
                          save(
                            "permissions",
                            p.role_code + "/" + p.permission,
                            { allowed: e.target.value === "true" },
                          )
                        }
                      >
                        <option value="true">Allowed</option>
                        <option value="false">Disabled</option>
                      </select>,
                    ])}
                  />
                </section>
              );
            case "Department Management":
              return (
                <Departments items={departments} save={save} busy={busy} />
              );
            case "Queue Monitoring":
              return (
                <section className="panel">
                  <Table
                    head={["Department", "Queue status", "Visits"]}
                    rows={queues.map((q) => [
                      q.department + q.visit_state,
                      q.department,
                      q.visit_state,
                      q.total,
                    ])}
                  />
                </section>
              );
            case "Activity and Audit Logs":
              return (
                <section className="panel">
                  <h2>Latest 200 administrative events</h2>
                  <Table
                    head={["Time", "Administrator", "Action", "Target"]}
                    rows={events.map((e) => [
                      e.id,
                      displayTime(e.occurred_at),
                      e.login_name,
                      e.action,
                      e.target,
                    ])}
                  />
                </section>
              );
            case "System Settings":
              return (
                <section className="panel">
                  {data.inference && (
                    <p>
                      H1 models {data.inference.models} / Whisper{" "}
                      {data.inference.whisper}
                    </p>
                  )}
                  <label>
                    Queue monitoring refresh interval on this device
                    <select
                      value={interval}
                      onChange={(e) => {
                        localStorage.setItem("queueSeconds", e.target.value);
                        change(Number(e.target.value));
                      }}
                    >
                      {[15, 30, 60].map((s) => (
                        <option key={s} value={s}>
                          {s} seconds
                        </option>
                      ))}
                    </select>
                  </label>
                </section>
              );
            default:
              return (
                <Accounts
                  data={data}
                  scope={
                    title === "User Management"
                      ? ""
                      : title.split(" ")[0].toLowerCase()
                  }
                  save={save}
                  busy={busy}
                />
              );
          }
        }}
      </Content>
    </>
  );
}
