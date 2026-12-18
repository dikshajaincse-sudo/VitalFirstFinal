import { useState } from "react";
import { FlaskConical } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, errorText } from "./api";
import { Banner, Content, Empty, PageTitle, useQuery } from "./ui";

export default function Operator({ twin = false }) {
  const query = useQuery("fixtures", (signal) =>
    api.get("/simulations/fixtures", { signal }),
  );
  const [results, setResults] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <>
      <PageTitle
        title={twin ? "Digital Twin" : "Simulation lab"}
        description="Compare two queue policies at two staffing levels using the same synthetic arrivals."
      />
      <div className="content-grid">
        <section className="panel">
          <h2>Scenario</h2>
          <Content query={query}>
            {({ items }) => (
              <form
                onSubmit={async (event) => {
                  event.preventDefault();
                  const form = new FormData(event.currentTarget);
                  const counts = [
                    Number(form.get("normal")),
                    Number(form.get("shortage")),
                  ];
                  if (counts[0] === counts[1]) {
                    setError("Select two different staffing counts.");
                    return;
                  }
                  setBusy(true);
                  setError("");
                  setResults(null);
                  try {
                    const result = await api.post("/simulations/compare", {
                      department_queues: twin,
                      fixture_code: form.get("fixture"),
                      doctor_counts: counts,
                      seed: Number(form.get("seed")),
                      volume: Number(form.get("volume") || 100),
                      surge: Number(form.get("surge") || 1),
                    });
                    setDepartments(result.departments || []);
                    setResults(result.results);
                  } catch (failure) {
                    setError(errorText(failure));
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <Banner>{error}</Banner>
                <label>
                  Fixture
                  <select
                    name="fixture"
                    required
                    defaultValue={
                      items.some((i) => i.fixture_code === "h1_validation")
                        ? "h1_validation"
                        : "demo_day"
                    }
                  >
                    {items
                      .filter(
                        (i) =>
                          !twin ||
                          i.fixture_code === "h1_validation" ||
                          !items.some(
                            (x) => x.fixture_code === "h1_validation",
                          ),
                      )
                      .map((item) => (
                        <option
                          key={item.fixture_code}
                          value={item.fixture_code}
                        >
                          {item.label}
                        </option>
                      ))}
                  </select>
                </label>
                <div className="form-grid">
                  <label>
                    Normal staffing
                    <input
                      name="normal"
                      type="number"
                      min="1"
                      max="10"
                      defaultValue="2"
                      required
                    />
                  </label>
                  <label>
                    Reduced staffing
                    <input
                      name="shortage"
                      type="number"
                      min="1"
                      max="10"
                      defaultValue="1"
                      required
                    />
                  </label>
                </div>
                {twin ? (
                  <>
                    <label>
                      Patient volume (% of official arrivals)
                      <input
                        required
                        type="number"
                        name="volume"
                        min="25"
                        max="150"
                        defaultValue="100"
                      />
                    </label>
                    <label>
                      Arrival pattern
                      <select name="surge">
                        <option value="1">Original spacing</option>
                        <option value="2">Surge - half the spacing</option>
                      </select>
                    </label>
                    <p>
                      Simulation only. Uniform sampling or replication by
                      arrival order. Both policies share arrivals and service
                      times. H1 queues drain to completion. Department
                      simulations use a fixed observation window.
                    </p>
                    {!items.some((i) => i.fixture_code === "h1_validation") && (
                      <Banner>Official replay missing on this server.</Banner>
                    )}
                  </>
                ) : (
                  <label>
                    Random seed
                    <input
                      name="seed"
                      type="number"
                      defaultValue="42"
                      min="0"
                      max="2147483647"
                      required
                    />
                  </label>
                )}
                <button
                  className="button primary"
                  disabled={!items.length || busy}
                >
                  <FlaskConical size={16} />
                  {busy ? "Running…" : "Run comparison"}
                </button>
              </form>
            )}
          </Content>
        </section>
        <section className="panel">
          <h2>Critical mean wait</h2>
          {results ? (
            <div className="chart">
              <ResponsiveContainer>
                <BarChart
                  data={results.map((row) => ({
                    ...row,
                    label: row.doctors + " · " + row.policy,
                  }))}
                  accessibilityLayer
                >
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="label" fontSize={10} />
                  <YAxis fontSize={11} />
                  <Tooltip
                    formatter={(value) => [value + " min", "Mean wait"]}
                  />
                  <Bar
                    dataKey="critical_mean_minutes"
                    fill="#32866b"
                    radius={[5, 5, 0, 0]}
                    isAnimationActive={
                      !window.matchMedia("(prefers-reduced-motion: reduce)")
                        .matches
                    }
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty
              title={
                busy ? "Running four comparisons" : "No comparison run yet"
              }
            />
          )}
        </section>
      </div>
      {results && (
        <section className="panel mt-3">
          <h2>Measured synthetic simulation outcomes</h2>
          {departments.length > 0 && (
            <>
              <h3>Department queues - independent synthetic scenarios</h3>
              <p>
                Each department has its own doctor pool. Queue and idle doctors
                are measured 90 minutes after its final arrival. Mean wait
                covers patients whose consultation started.
              </p>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {[
                        "Department",
                        "Policy",
                        "Idle / total",
                        "Arrivals",
                        "Emergencies",
                        "Waiting",
                        "Mean wait (min)",
                      ].map((h) => (
                        <th key={h}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {departments.map((r) => (
                      <tr key={[r.department, r.policy, r.doctors].join("-")}>
                        <td>{r.department}</td>
                        <td>{r.policy === "arrival" ? "FCFS" : "Priority"}</td>
                        <td>
                          {r.available} / {r.doctors}
                        </td>
                        <td>{r.arrivals}</td>
                        <td>{r.emergency}</td>
                        <td>{r.queue}</td>
                        <td>{r.mean_wait ?? "Unavailable"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          {results[0]?.overall_minutes && (
            <p>
              H1 held-out days · {results[0].visits} visits. Predictions set
              queue order. Emergency labels are used only to measure waits. The
              two policies use identical workloads.
            </p>
          )}
          {results.some((row) => row.unserved_critical > 0) && (
            <Banner kind="info">
              Some critical cases were unserved. Compare the counts with
              served-case waits.
            </Banner>
          )}
          {results[0]?.overall_minutes && (
            <div className="workspace-grid metrics">
              {results
                .filter((r) => r.policy === "dynamic")
                .map((r) => (
                  <div className="panel" key={r.doctors}>
                    <b>{r.doctors} doctors</b>
                    <p>
                      Emergency wait reduction{" "}
                      {r.percent_reduction.emergency_minutes_mean == null
                        ? "Unavailable"
                        : r.percent_reduction.emergency_minutes_mean + "%"}
                    </p>
                  </div>
                ))}
            </div>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Doctors</th>
                  <th>Queue policy</th>
                  <th>Mean critical wait</th>
                  <th>Overdue visits</th>
                  <th>Unserved critical</th>
                  {results[0]?.overall_minutes && (
                    <>
                      <th>Overall mean</th>
                      <th>Emergency p95</th>
                      <th>Overall p95</th>
                      <th>Peak backlog</th>
                      <th>Utilization</th>
                      <th>Visits/h</th>
                      <th>Max wait (min)</th>
                      <th>Mean by predicted level (min)</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {results.map((row) => (
                  <tr key={row.doctors + row.policy}>
                    <td>{row.doctors}</td>
                    <td>
                      {row.policy === "arrival" ? "Arrival order" : "Dynamic"}
                    </td>
                    <td>
                      {row.critical_mean_minutes == null
                        ? "—"
                        : row.critical_mean_minutes + " min"}
                    </td>
                    <td>{row.overdue_visits}</td>
                    <td>{row.unserved_critical}</td>
                    {row.overall_minutes && (
                      <>
                        <td>{row.overall_minutes.mean} min</td>
                        <td>
                          {row.emergency_minutes?.p95 ?? "Unavailable"} min
                        </td>
                        <td>{row.overall_minutes.p95} min</td>
                        <td>{row.peak_backlog}</td>
                        <td>{(row.utilization * 100).toFixed(1)}%</td>
                        <td>{row.visits_per_hour}</td>
                        <td>{row.overall_minutes.maximum}</td>
                        <td>
                          {Object.entries(row.by_level).map(([k, s]) => (
                            <span key={k}>
                              {k === "0" ? "Review" : "L" + k} {s.mean}{" "}
                            </span>
                          ))}
                        </td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
