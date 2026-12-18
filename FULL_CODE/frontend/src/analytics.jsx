import { useState } from "react";
import { api } from "./api";
import { Content, Empty, PageTitle, useQuery } from "./ui";

function Distribution({ title, values }) {
  const max = Math.max(1, ...values.map(([, value]) => value));
  return (
    <section className="panel">
      <h2>{title}</h2>
      {values.length ? (
        <ul className="analytics-bars">
          {values.map(([label, value]) => (
            <li key={label}>
              <span>{label}</span>
              <meter min={0} max={max} value={value} aria-label={label} />
              <b>{value}</b>
            </li>
          ))}
        </ul>
      ) : (
        <Empty title="No cases to display" />
      )}
    </section>
  );
}

const percentage = (value) =>
  value == null ? "Unavailable" : (value * 100).toFixed(1) + "%";
const minutes = (value) => (value == null ? "Unavailable" : value + " min");

export default function Analytics() {
  const [filters, setFilters] = useState({});
  const departments = useQuery("analytics-departments", (signal) =>
    api.get("/departments", { signal }),
  );
  const query = useQuery("analytics:" + JSON.stringify(filters), (signal) =>
    api.get("/analytics", { signal, params: filters }),
  );
  return (
    <>
      <PageTitle
        title="Hospital analytics"
        description="Measures calculated from recorded OPD activity."
      />
      <section className="panel">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            setFilters(
              Object.fromEntries(
                [...new FormData(event.currentTarget)].filter(
                  ([, value]) => value,
                ),
              ),
            );
          }}
        >
          <div className="form-grid">
            <label>
              From
              <input name="start" type="date" />
            </label>
            <label>
              To
              <input name="end" type="date" />
            </label>
            <label>
              Department
              <select name="department_id">
                <option value="">All departments</option>
                {departments.data?.items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.department_name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button className="button secondary">Apply filters</button>
        </form>
      </section>
      <Content query={query}>
        {(data) => (
          <>
            <section
              className="nurse-overview"
              aria-label="Recorded OPD measures"
            >
              {[
                ["Registered patients", data.unique_patients],
                ["Visits", data.registrations],
                ["Emergency visits", data.emergency_cases],
                [
                  "Visits flagged emergency",
                  percentage(data.emergency_detection_rate),
                ],
                ["Average waiting time", minutes(data.average_wait_minutes)],
                [
                  "Average nurse assessment time",
                  minutes(data.average_assessment_minutes),
                ],
                ["Recorded abstention rate", percentage(data.abstention_rate)],
                ["Safety-rule escalations", data.rule_escalations],
                [
                  "Routine priorities overridden by safety rules",
                  data.safety_overrides,
                ],
              ].map(([label, value]) => (
                <div className="panel nurse-metric" key={label}>
                  <span>{label}</span>
                  <strong>{value}</strong>
                </div>
              ))}
            </section>
            <div className="content-grid">
              <Distribution
                title="Triage levels"
                values={Object.entries(data.triage)}
              />
              <Distribution
                title="Department visits"
                values={[
                  ...data.departments.map((dept) => [
                    dept.department_name,
                    dept.registrations,
                  ]),
                  ["Unassigned", data.unassigned],
                ]}
              />
              <Distribution
                title="Active department workload"
                values={data.departments.map((dept) => [
                  dept.department_name,
                  dept.active,
                ])}
              />
              <section className="panel">
                <h2>Model evaluation</h2>
                <p>
                  {data.h1_evaluation
                    ? `H1 chronological validation (synthetic). Primary score ${data.h1_evaluation.primary_score}. Emergency recall ${percentage(data.h1_evaluation.emergency_recall)} including review, ${percentage(data.h1_evaluation.direct_recall)} direct. Missed emergencies ${data.h1_evaluation.n_missed_emergencies}.`
                    : "H1 validation results unavailable."}
                </p>
              </section>
            </div>
            <section className="panel">
              <h2>Simulated FCFS and priority comparison</h2>
              <p>
                {data.simulation[0]?.overall_minutes
                  ? "H1 held-out arrivals and predicted priorities."
                  : "Synthetic demo-day fixture."}{" "}
                These estimates are independent of the visit filters.
              </p>
              <table className="analytics-table">
                <thead>
                  <tr>
                    <th>Doctors</th>
                    <th>Queue</th>
                    <th>Mean critical wait</th>
                    <th>Critical visits not seen</th>
                  </tr>
                </thead>
                <tbody>
                  {data.simulation.map((row) => (
                    <tr key={row.doctors + row.policy}>
                      <td>{row.doctors}</td>
                      <td>{row.policy === "arrival" ? "FCFS" : "Priority"}</td>
                      <td>{minutes(row.critical_mean_minutes)}</td>
                      <td>{row.unserved_critical}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {[...new Set(data.simulation.map((row) => row.doctors))].map(
                (count) => {
                  const pair = data.simulation.filter(
                    (row) => row.doctors === count,
                  );
                  const baseline = pair.find((row) => row.policy === "arrival");
                  const priority = pair.find((row) => row.policy === "dynamic");
                  const change =
                    baseline?.unserved_critical === 0 &&
                    priority?.unserved_critical === 0 &&
                    baseline?.critical_mean_minutes != null &&
                    priority?.critical_mean_minutes != null
                      ? baseline.critical_mean_minutes -
                        priority.critical_mean_minutes
                      : null;
                  return (
                    <p key={count} className="subtle">
                      {count} {count === 1 ? "doctor" : "doctors"} · Estimated
                      critical wait reduction{" "}
                      {minutes(
                        change == null ? null : Math.round(change * 10) / 10,
                      )}
                    </p>
                  );
                },
              )}
            </section>
          </>
        )}
      </Content>
    </>
  );
}
