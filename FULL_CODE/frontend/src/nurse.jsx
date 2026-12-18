import { useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { BellRing, Search, UserRoundPlus } from "lucide-react";
import { AssessmentClock, ClinicalSnapshot, TimelineEntry } from "./snapshot";
import { api, errorText } from "./api";
import { useSession } from "./session";
import NurseIntake, { ConfirmTriage, RecordVitals } from "./nurse-intake";
import {
  ActionDialog,
  Banner,
  Content,
  Empty,
  LinkButton,
  PageTitle,
  Status,
  displayTime,
  useQuery,
} from "./ui";

const path = (id) => "/nurse/visits/" + id;
function QuickWalkIn() {
  const [error, fail] = useState("");
  const [busy, setBusy] = useState(false);
  const [infant, setInfant] = useState(false);
  const request = useRef(null);
  const navigate = useNavigate();
  async function submit(e) {
    e.preventDefault();
    if (request.current?.busy) return;
    const f = Object.fromEntries(new FormData(e.currentTarget));
    request.current ??= {
      id: crypto.randomUUID(),
      time: new Date().toISOString(),
    };
    const r = request.current;
    r.busy = true;
    setBusy(true);
    fail("");
    try {
      const vitals = Object.entries({
        SpO2: "%",
        pulse: "bpm",
        temperature: "\u00b0C",
        blood_pressure: "mmHg",
      })
        .filter(([k]) => f[k].trim())
        .map(([k, unit_text]) => ({
          vital_name: k,
          raw_value: f[k].trim(),
          unit_text,
          measured_at: r.time,
        }));
      const result = await api.post("/nurse/walk-ins", {
        registration: {
          registration_id: r.id,
          patient_name: f.name,
          age: Number(f.age),
          sex: f.sex,
        },
        report: {
          request_id: r.id,
          input_mode: "text",
          confirmed_text: f.complaint,
          language_tag: f.language,
          vitals,
          context: {
            conditions: f.conditions || null,
            medications: f.medications || null,
            pregnant: f.pregnant,
            age_months: f.months ? Number(f.months) : undefined,
          },
        },
      });
      navigate("/nurse/queue?patient=" + result.visit_id);
    } catch (ex) {
      fail(errorText(ex));
      r.busy = false;
      setBusy(false);
    }
  }
  return (
    <form className="panel" onSubmit={submit}>
      <h2>New walk-in without login</h2>
      <Banner>{error}</Banner>
      <div className="form-grid">
        <label>
          Patient name
          <input name="name" required maxLength={120} />
        </label>
        <label>
          Age in years
          <input name="age" required type="number" min="0" max="130"
            onChange={(e) => setInfant(e.target.value === "0")} />
        </label>
        {infant && (
          <label>Completed months (if known)
            <input name="months" type="number" min="0" max="11" />
          </label>
        )}
        <label>
          Sex
          <select name="sex">
            <option value="not_disclosed">Not disclosed</option>
            <option value="female">Female</option>
            <option value="male">Male</option>
            <option value="intersex">Intersex</option>
          </select>
        </label>
        <label>
          Pregnancy
          <select name="pregnant">
            <option value="unknown">Unknown</option>
            <option value="Y">Yes</option>
            <option value="N">No</option>
          </select>
        </label>
        <label>
          Complaint language
          <select name="language">
            <option value="en">English</option>
            <option value="hi">Hindi</option>
            <option value="te">Telugu</option>
          </select>
        </label>
        <label>
          Chief complaint
          <textarea name="complaint" required maxLength={4000} />
        </label>
        {Object.entries({
          SpO2: "SpO2 (%)",
          pulse: "Pulse (bpm)",
          temperature: "Temperature (C)",
          blood_pressure: "BP (systolic/diastolic)",
          conditions: "Known conditions",
          medications: "Current medications",
        }).map(([key, text]) => (
          <label key={key}>
            {text}
            <input
              name={key}
              maxLength={
                ["conditions", "medications"].includes(key) ? 4000 : 100
              }
            />
          </label>
        ))}
      </div>
      <p>
        Enter current measurements only. Leave missing readings blank for
        review.
      </p>
      <button disabled={busy} className="button primary">
        {busy ? "Registering..." : "Register and assess"}
      </button>
    </form>
  );
}

function WalkIn() {
  const [account, setAccount] = useState(null);
  const [checked, setChecked] = useState("");
  const [lookupMissing, setLookupMissing] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const key = useRef(null);
  const navigate = useNavigate();

  async function run(action) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageTitle
        title="Walk-in desk"
        description="Register a synthetic walk-in or look up an existing patient below."
      />
      <QuickWalkIn />
      <div className="panel">
        <Banner>{error}</Banner>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const login = new FormData(event.currentTarget)
              .get("login_name")
              .trim();
            setAccount(null);
            setChecked(login);
            setLookupMissing(false);
            key.current = null;
            run(async () => {
              try {
                setAccount(
                  await api.get("/patients/lookup", {
                    params: { login_name: login },
                  }),
                );
              } catch (failure) {
                if (failure.response?.status === 404) setLookupMissing(true);
                else throw failure;
              }
            });
          }}
        >
          <label>
            Exact patient login
            <input name="login_name" maxLength={100} required />
          </label>
          <button
            className="button secondary justify-self-start"
            disabled={busy}
          >
            <Search size={16} /> Find patient
          </button>
        </form>
      </div>
      {lookupMissing && (
        <div className="panel">
          <h2>Create synthetic account</h2>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              run(async () => {
                setAccount(
                  await api.post("/patients", {
                    login_name: checked,
                    password: form.get("password"),
                  }),
                );
                setLookupMissing(false);
              });
            }}
          >
            <label>
              Verified login
              <input readOnly value={checked} />
            </label>
            <label>
              Private demo password
              <input
                name="password"
                type="password"
                autoComplete="new-password"
                minLength={12}
                required
              />
            </label>
            <button
              className="button primary justify-self-start"
              disabled={busy}
            >
              <UserRoundPlus size={16} /> Create account
            </button>
          </form>
        </div>
      )}
      {account && (
        <div className="panel">
          <h2>Register a visit</h2>
          <p className="subtle">
            Verified synthetic account · {account.login_name}
          </p>
          <div className="button-row">
            <button
              className="button primary"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  key.current ||= crypto.randomUUID();
                  const result = await api.post("/visits", {
                    registration_id: key.current,
                    patient_id: account.patient_id,
                  });
                  navigate(path(result.id) + "/report");
                })
              }
            >
              Register visit
            </button>
          </div>
        </div>
      )}
    </>
  );
}

function Staffing() {
  const [department, setDepartment] = useState("");
  const [availability, setAvailability] = useState("");
  const { refresh } = useSession();
  const departments = useQuery("departments", (signal) =>
    api.get("/departments", { signal }),
  );
  const doctors = useQuery(
    "staffing:" + department + ":" + availability,
    (signal) =>
      api.get("/doctors", {
        signal,
        params: {
          department_id: department || undefined,
          available: availability || undefined,
        },
      }),
  );
  return (
    <>
      <PageTitle
        title="Staffing"
        description="Inspect doctor availability and record duty changes."
      />
      <div className="panel form-grid">
        <Content query={departments}>
          {({ items }) => (
            <label>
              Department
              <select
                value={department}
                onChange={(event) => setDepartment(event.target.value)}
              >
                <option value="">All departments</option>
                {items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.department_name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </Content>
        <label>
          Availability
          <select
            value={availability}
            onChange={(event) => setAvailability(event.target.value)}
          >
            <option value="">Any availability</option>
            <option value="true">Available</option>
            <option value="false">Unavailable</option>
          </select>
        </label>
      </div>
      <Content query={doctors}>
        {({ items }) => (
          <div className="panel">
            {items.length ? (
              <div className="panel-list">
                {items.map((doctor) => (
                  <div className="list-row" key={doctor.account_id}>
                    <div>
                      <b>
                        {doctor.name} - {doctor.department_name} /{" "}
                        {doctor.specialty || "Specialisation not listed"} (
                        {doctor.account_id.slice(0, 8)})
                      </b>
                      <p className="subtle">
                        {doctor.available
                          ? "Available"
                          : doctor.on_duty
                            ? "On duty · unavailable"
                            : doctor.on_break
                              ? "On break"
                              : "Off duty"}
                      </p>
                    </div>
                    <ActionDialog
                      label={doctor.on_duty ? "Set off duty" : "Set on duty"}
                      title="Change duty status"
                      description="Availability will refresh after the change is saved."
                      submit={() =>
                        api.patch("/doctors/" + doctor.account_id + "/duty", {
                          on_duty: !doctor.on_duty,
                        })
                      }
                      onSuccess={refresh}
                    />
                  </div>
                ))}
              </div>
            ) : (
              <Empty title="No doctors match these filters" />
            )}
          </div>
        )}
      </Content>
    </>
  );
}

export function ClinicalFacts({ visit, showReports = true }) {
  return (
    <div className={showReports ? "content-grid" : ""}>
      {showReports && (
        <section className="panel">
          <h2>Reports and readings</h2>
          {visit.reports.length ? (
            visit.reports.map((report) => (
              <div className="list-row" key={report.id}>
                <div>
                  <b>
                    {report.confirmed_text || "Vital signs or follow-up report"}
                  </b>
                  <p className="subtle">{displayTime(report.reported_at)}</p>
                  {report.vitals.map((reading, index) => (
                    <p key={index}>
                      {reading.vital_name} · {reading.raw_value ?? "Missing"}{" "}
                      {reading.unit_text}
                      {" · "}
                      {reading.validation_state} ·{" "}
                      {displayTime(reading.measured_at)}
                    </p>
                  ))}
                </div>
              </div>
            ))
          ) : (
            <Empty title="No reports saved" />
          )}
        </section>
      )}
      <section className="panel">
        <h2>Assessments and routing</h2>
        {visit.routing_reason && (
          <Banner kind="info">{visit.routing_reason}</Banner>
        )}
        {visit.assessments.length ? (
          visit.assessments.map((item, index) => (
            <div className="list-row" key={index}>
              <div>
                <b>
                  {item.outcome} · {item.source_kind}
                  {item.suggested_level
                    ? " · Suggested level " + item.suggested_level
                    : ""}
                </b>
                <p>{item.reason}</p>
                <p className="subtle">{displayTime(item.assessed_at)}</p>
              </div>
            </div>
          ))
        ) : (
          <Empty title="No assessments saved" />
        )}
        {visit.assessments.length > 0 &&
          !visit.assessments.some((item) => item.source_kind === "model") && (
            <p className="subtle">
              No model recommendation is recorded. Use the documented safety
              result and staff assessment.
            </p>
          )}
      </section>
    </div>
  );
}

function Routing({ visit, submit, onSuccess }) {
  const [department, setDepartment] = useState(visit.department_id || "");
  const departments = useQuery("departments", (signal) =>
    api.get("/departments", { signal }),
  );
  const doctors = useQuery("routing:" + department, (signal) =>
    department
      ? api.get("/doctors", {
          signal,
          params: { department_id: department },
        })
      : Promise.resolve({ items: [] }),
  );
  return (
    <section className="panel">
      <h2>Doctor routing</h2>
      <p>
        Only available doctors in this department are eligible. Use Staffing
        &amp; Routing to set duty status.
      </p>
      <Content query={departments}>
        {({ items }) => (
          <label>
            Department
            <select
              value={department}
              disabled={Boolean(visit.department_id)}
              onChange={(event) => setDepartment(event.target.value)}
            >
              <option value="">Select department</option>
              {items.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.department_name}
                </option>
              ))}
            </select>
          </label>
        )}
      </Content>
      {department && (
        <Content query={doctors}>
          {({ items: doctors }) => {
            const items = doctors
              .filter((d) => d.available)
              .sort(
                (a, b) =>
                  (a.assigned_last_day ?? 0) - (b.assigned_last_day ?? 0),
              );
            return items.length ? (
              <div className="button-row">
                <ActionDialog
                  title="Confirm consultation assignment"
                  label="Assign doctor"
                  description="The API rechecks the slot when you confirm."
                  submit={(form) =>
                    submit("/assignment", {
                      department_id: department,
                      doctor_id: form.get("doctor_id"),
                      reason: form.get("reason"),
                    })
                  }
                  onSuccess={onSuccess}
                >
                  <label>
                    Available doctor
                    <select
                      name="doctor_id"
                      required
                      defaultValue={items[0].account_id}
                    >
                      <option value="">Choose a doctor</option>
                      {items.map((doctor) => (
                        <option
                          value={doctor.account_id}
                          key={doctor.account_id}
                        >
                          Available - {doctor.name} - {doctor.department_name} /{" "}
                          {doctor.specialty || "Specialisation not listed"} (
                          {doctor.account_id.slice(0, 8)})
                          {doctor.assigned_last_day != null &&
                            ` · ${doctor.assigned_last_day} assigned in 24h`}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Assignment reason
                    <textarea name="reason" required />
                  </label>
                </ActionDialog>
              </div>
            ) : (
              <Banner kind="info">
                <span role="alert">
                  No available doctor. Patient remains queued.{" "}
                  {doctors.length
                    ? "All department doctors are busy, on break or off duty."
                    : "No enabled doctor is registered in this department."}
                </span>
                <LinkButton to="/nurse/staffing" variant="secondary">
                  Review staffing
                </LinkButton>
              </Banner>
            );
          }}
        </Content>
      )}
    </section>
  );
}

function VisitDetail({ visit }) {
  const { refresh } = useSession();
  const savedRevision = useRef(null);
  const [selection] = useSearchParams();
  const [notice, setNotice] = useState("");
  const [offset, setOffset] = useState(0);
  const id = visit.id;
  const clock = useQuery(
    "assessment-clock:" + id + ":" + visit.revision_no,
    async (signal) => {
      const result = await api.post(
        "/visits/" + id + "/assessment-clock",
        {},
        { signal },
      );
      return { ...result, offset: Date.parse(result.server_time) - Date.now() };
    },
  );
  const details = useQuery("review-details:" + id, (signal) =>
    api.get("/visits/" + id + "/nurse-intake", { signal }),
  );
  const alerts = useQuery("alerts:" + id, (signal) =>
    api.get("/nurse/notifications", { signal, params: { visit_id: id } }),
  );
  const history = useQuery("audit:" + id + ":" + offset, (signal) =>
    api.get("/visits/" + id + "/audit", {
      signal,
      params: { offset, limit: 25 },
    }),
  );
  const terminal = ["completed", "cancelled", "no_show"].includes(
    visit.visit_state,
  );
  const status = visit.visit_state;
  const onSuccess = (result) => {
    if (result?.revision_no)
      savedRevision.current = { id, revision: result.revision_no };
    setNotice("Change saved.");
    refresh();
  };
  async function submit(action, body, revision = visit.revision_no) {
    try {
      const own = savedRevision.current;
      const result = await api.post("/visits/" + id + action, {
        ...body,
        expected_revision: Math.max(
          revision,
          own?.id === id ? own.revision : 0,
        ),
      });
      if (result?.revision_no)
        savedRevision.current = { id, revision: result.revision_no };
      return result;
    } catch (error) {
      if (error.response?.status === 409) refresh();
      throw error;
    }
  }
  return (
    <>
      <PageTitle
        title={visit.token}
        description={
          "Patient details · Arrived " + displayTime(visit.arrived_at)
        }
      >
        <Status state={status} />
        {!terminal && <RecordVitals visit={visit} onSuccess={onSuccess} />}
        {!terminal && (
          <LinkButton to={path(id) + "/report"} variant="secondary">
            Add report
          </LinkButton>
        )}
      </PageTitle>
      <Banner kind="success">{notice}</Banner>
      <Content query={clock}>
        {(data) => <AssessmentClock clock={data} />}
      </Content>
      <Content query={details}>
        {(data) =>
          data.revision_no === visit.revision_no ? (
            <ClinicalSnapshot
              visit={visit}
              details={data}
              history={offset === 0 ? history.data?.items : null}
              nurseReview
              reviewAction={["intake", "review", "waiting", "emergency"].includes(status) && (
                <ConfirmTriage key={visit.revision_no} visit={visit} details={data}
                  submit={submit} onSuccess={onSuccess} />
              )}
              evidenceAction={!terminal && data.reports.length > 0 && (
                <ActionDialog
                  label="Run raw AI"
                  title="Request current model evidence"
                  description="Uses the latest recorded information. Clinical priority and safety alerts stay unchanged."
                  submit={async () => {
                    await submit("/model-review?evidence_only=true", {});
                    setNotice("Raw AI requested. Safety decisions remain in effect.");
                    refresh();
                  }}
                />
              )}
            />
          ) : (
            <Banner kind="info">
              Updating patient record. Refresh if this message persists.
            </Banner>
          )
        }
      </Content>
      {selection.has("alert") && (
        <Banner kind="info">
          {selection.has("report")
            ? "The reported change is highlighted in this patient’s intake."
            : "You opened this patient’s record from a reassessment or clinical alert."}
        </Banner>
      )}
      <section className="panel">
        <h2>Open alerts</h2>
        <Content query={alerts}>
          {({ items }) =>
            items.length ? (
              <div className="alert-list">
                {items.map((alert) => (
                  <div
                    className={
                      "alert-card alert-" +
                      alert.alert_kind +
                      (selection.get("alert") === alert.id
                        ? " selected-change"
                        : "")
                    }
                    key={alert.id}
                  >
                    <BellRing size={16} />
                    <div>
                      <strong>{alert.alert_kind}</strong>
                      {alert.reason}
                      {alert.rule_code && <p>Safety rule {alert.rule_code}</p>}
                      <p className="subtle">
                        Created {displayTime(alert.opened_at)}
                      </p>
                      {alert.acknowledged_at && (
                        <p className="subtle">
                          Acknowledged {displayTime(alert.acknowledged_at)} ·
                          Staff {alert.acknowledged_by?.slice(0, 8)}
                        </p>
                      )}
                      {alert.handed_over_at && (
                        <p className="subtle">
                          Handed over {displayTime(alert.handed_over_at)} ·
                          Staff {alert.handed_over_by?.slice(0, 8)} ·{" "}
                          {alert.handover_note}
                        </p>
                      )}
                    </div>
                    <div className="button-row">
                      {alert.review_started_at && (
                        <b>
                          Under review since{" "}
                          {displayTime(alert.review_started_at)}
                        </b>
                      )}
                      {alert.acknowledged_at &&
                        !alert.review_started_at &&
                        !alert.handed_over_at && (
                          <ActionDialog
                            title="Start clinical review"
                            label="Start review"
                            description="Keeps this alert open while you reassess the patient."
                            onSuccess={onSuccess}
                            submit={() =>
                              submit(
                                "/alerts/" + alert.id + "/staff-action",
                                { action: "start_review" },
                                alert.revision_no,
                              )
                            }
                          />
                        )}
                      {!alert.acknowledged_at && (
                        <ActionDialog
                          title="Acknowledge alert"
                          label="Acknowledge"
                          description="Record that you received this alert. It stays open for review."
                          submit={() =>
                            submit(
                              "/alerts/" + alert.id + "/staff-action",
                              { action: "acknowledge" },
                              alert.revision_no,
                            )
                          }
                          onSuccess={onSuccess}
                        />
                      )}
                      {alert.alert_kind === "emergency" &&
                        alert.acknowledged_at &&
                        !alert.handed_over_at && (
                          <ActionDialog
                            title="Record emergency handover"
                            label="Record handover"
                            description="Record the receiving team and the handover details."
                            submit={(form) =>
                              submit(
                                "/alerts/" + alert.id + "/staff-action",
                                {
                                  action: "handover",
                                  note: form.get("handover"),
                                },
                                alert.revision_no,
                              )
                            }
                            onSuccess={onSuccess}
                          >
                            <label>
                              Handover details
                              <textarea name="handover" required />
                            </label>
                          </ActionDialog>
                        )}
                      <ActionDialog
                        title="Record staff review"
                        label="Review alert"
                        description="Record the action taken for this alert."
                        onSuccess={onSuccess}
                        submit={(form) =>
                          submit(
                            "/alerts/" + alert.id + "/resolve",
                            {
                              reason: form.get("reason"),
                              ...(alert.alert_kind === "emergency"
                                ? { next_state: form.get("next_state") }
                                : {}),
                            },
                            alert.revision_no,
                          )
                        }
                      >
                        <label>
                          Review reason
                          <textarea name="reason" required />
                        </label>
                        {alert.alert_kind === "emergency" && (
                          <label>
                            Next state
                            <select name="next_state" required>
                              {status === "consulting" ? (
                                <option value="consulting">
                                  Continue consultation
                                </option>
                              ) : (
                                <>
                                  <option value="review">Staff review</option>
                                  {!alert.rule_code &&
                                    visit.priority_level > 1 && (
                                      <option value="waiting">
                                        Routine waiting
                                      </option>
                                    )}
                                </>
                              )}
                            </select>
                          </label>
                        )}
                      </ActionDialog>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <Empty title="No open alerts" />
            )
          }
        </Content>
      </section>
      <section className="panel">
        <h2>Staff actions</h2>
        <p className="subtle">
          Last recorded priority {visit.priority_level ?? "unscored"} · Review
          due {displayTime(visit.review_due_at)}
        </p>
        <div className="button-row">
          {["intake", "review", "waiting"].includes(status) &&
            !alerts.data?.items.some(
              (alert) => alert.alert_kind === "emergency",
            ) && (
              <ActionDialog
                label="Request AI recommendation"
                title="Request assessment support"
                description="The recommendation is advisory. Verify the readings before relying on it."
                submit={async () => {
                  const result = await submit("/model-review", {});
                  setNotice(
                    result.assessment_status === "abstained"
                      ? "Unable to assess reliably. Immediate nurse assessment required."
                      : "Recommendation requested.",
                  );
                  refresh();
                }}
              />
            )}
          {status === "consulting" && !alerts.data?.items.length && (
            <ActionDialog
              title="Complete consultation"
              label="Complete consultation"
              description="This releases the doctor’s slot and preserves history."
              onSuccess={onSuccess}
              submit={() => submit("/complete", {})}
            />
          )}
          {["intake", "waiting"].includes(status) &&
            !alerts.data?.items.length &&
            (status === "intake"
              ? ["cancelled"]
              : ["cancelled", "no_show"]
            ).map((state) => {
              const label =
                state === "cancelled" ? "Cancel visit" : "Record no-show";
              return (
                <ActionDialog
                  key={state}
                  title={label}
                  label={label}
                  danger
                  description="Confirm the reason for closing this active visit."
                  onSuccess={onSuccess}
                  submit={(form) =>
                    submit("/withdraw", {
                      reason: form.get("reason"),
                      visit_state: state,
                    })
                  }
                >
                  <label>
                    Reason
                    <textarea name="reason" required />
                  </label>
                </ActionDialog>
              );
            })}
        </div>
      </section>
      {status === "review" && (
        <Banner kind="info">
          Confirm triage before allocating a routine doctor.
        </Banner>
      )}
      {["waiting", "emergency"].includes(status) && (
        <Routing
          key={id + ":" + visit.department_id}
          visit={visit}
          submit={submit}
          onSuccess={onSuccess}
        />
      )}
      {details.data && (
        <NurseIntake
          details={details.data}
          visit={visit}
          closed={terminal}
          onSuccess={onSuccess}
          highlightedReport={selection.get("report")}
        />
      )}
      <div className="mt-3">
        <ClinicalFacts visit={visit} showReports={false} />
      </div>
      <section className="panel mt-3">
        <h2 id="timeline">Clinical timeline</h2>
        <Content query={history}>
          {({ items }) =>
            items.length ? (
              <>
                <div className="panel-list">
                  {items.map((event) => (
                    <TimelineEntry event={event} key={event.id} />
                  ))}
                </div>
              </>
            ) : (
              <Empty title="No events on this page" />
            )
          }
        </Content>
        <div className="button-row">
          {offset > 0 && (
            <button
              className="button secondary"
              onClick={() => setOffset(offset - 25)}
            >
              Previous
            </button>
          )}
          {history.data?.items.length === 25 && (
            <button
              className="button secondary"
              onClick={() => setOffset(offset + 25)}
            >
              Next
            </button>
          )}
        </div>
      </section>
    </>
  );
}

export function VisitScreen({ selected }) {
  const params = useParams();
  const visitId = selected || params.visitId;
  const query = useQuery("clinical:" + visitId, (signal) =>
    api.get("/visits/" + visitId + "/clinical", { signal }),
  );
  return (
    <Content query={query}>
      {(visit) => <VisitDetail key={visitId} visit={visit} />}
    </Content>
  );
}

export default function Nurse({ screen }) {
  if (screen === "walk-in") return <WalkIn />;
  if (screen === "staffing") return <Staffing />;
  if (screen === "visit") return <VisitScreen />;
  return null;
}
