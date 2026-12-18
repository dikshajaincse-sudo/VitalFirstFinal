import { useRef, useState } from "react";
import { api } from "./api";
import { useSession } from "./session";
import {
  ActionDialog,
  Banner,
  Content,
  Empty,
  displayTime,
  useQuery,
} from "./ui";

const labels = {
  duration: "Duration",
  age_months: "Age in months",
  pregnant: "Pregnancy",
  arrival_mode: "Arrival mode",
  conditions: "Known conditions",
  additional_symptoms: "Additional symptoms",
  medical_history: "Medical history",
  medications: "Current medications",
  allergies: "Allergies",
};
const readingNames = {
  SpO2: "SpO₂",
  pulse: "Pulse",
  blood_pressure: "Blood pressure",
  temperature: "Temperature",
};
const units = {
  SpO2: "%",
  pulse: "bpm",
  blood_pressure: "mmHg",
  temperature: "°C",
};

export function RecordVitals({ visit, onSuccess }) {
  const request = useRef(null);
  return (
    <ActionDialog
      title="Record staff measurements"
      label="Enter vitals"
      description="Enter available readings. Use systolic/diastolic for blood pressure and the units shown."
      submit={async (form) => {
        const values = Object.keys(units).map((name) => [
          name,
          form.get(name)?.trim(),
        ]);
        const signature = JSON.stringify(values);
        if (request.current?.signature !== signature)
          request.current = {
            signature,
            id: crypto.randomUUID(),
            at: new Date().toISOString(),
          };
        if (!values.some(([, value]) => value)) {
          throw {
            response: {
              data: {
                error: { message: "Enter at least one available measurement." },
              },
            },
          };
        }
        await api.post("/visits/" + visit.id + "/portal-report", {
          request_id: request.current.id,
          input_mode: "vitals",
          vitals: values
            .filter(([, value]) => value)
            .map(([name, value]) => ({
              vital_name: name,
              raw_value: value,
              unit_text: units[name],
              measured_at: request.current.at,
            })),
        });
        request.current = null;
      }}
      onSuccess={onSuccess}
    >
      {Object.keys(units).map((name) => (
        <label key={name}>
          {readingNames[name]} ({units[name]})
          <input name={name} maxLength={100} />
        </label>
      ))}
    </ActionDialog>
  );
}
const languages = { en: "English", hi: "Hindi", te: "Telugu" };
const sexes = {
  female: "Female",
  male: "Male",
  intersex: "Intersex",
  not_disclosed: "Not disclosed",
};

function localInputDate(value) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}

function NurseReading({ visit, reading, origin, onSuccess, closed }) {
  const { refresh } = useSession();
  const name = readingNames[reading.vital_name] || reading.vital_name;
  return (
    <li className="nurse-reading">
      <div>
        <strong>{name}</strong>
        <div>
          {origin} · {reading.raw_value ?? "Missing"} {reading.unit_text} ·{" "}
          {reading.validation_state}
        </div>
        {reading.verified_at && (
          <div className="nurse-verified">
            Nurse verified · {reading.verified_value} {reading.verified_unit} ·{" "}
            {displayTime(reading.verified_at)}
          </div>
        )}
      </div>
      {!closed && (
        <ActionDialog
          title={"Verify " + name}
          label={reading.verified_at ? "Update verification" : "Verify reading"}
          description="Confirm the measurement or enter the corrected reading. The original stays in the record."
          onSuccess={onSuccess}
          submit={(form) =>
            api
              .put(
                "/visits/" +
                  visit.id +
                  "/vitals/" +
                  reading.id +
                  "/verification",
                {
                  expected_revision: visit.revision_no,
                  vital_name: reading.vital_name,
                  raw_value: form.get("value"),
                  unit_text: form.get("unit"),
                  measured_at: new Date(form.get("measured")).toISOString(),
                  reason: form.get("reason"),
                },
              )
              .catch((error) => {
                if (error.response?.status === 409) refresh();
                throw error;
              })
          }
        >
          <label>
            Verified value
            <input
              name="value"
              defaultValue={reading.verified_value ?? reading.raw_value ?? ""}
              required
              maxLength={100}
            />
          </label>
          <label>
            Verified unit
            <input
              name="unit"
              defaultValue={reading.verified_unit ?? reading.unit_text ?? ""}
              required
              maxLength={32}
            />
          </label>
          <label>
            Measured at
            <input
              name="measured"
              type="datetime-local"
              defaultValue={localInputDate(
                reading.verified_measured_at || reading.measured_at,
              )}
              required
            />
          </label>
          <label>
            Verification reason
            <textarea name="reason" required maxLength={4000} />
          </label>
        </ActionDialog>
      )}
    </li>
  );
}

export function ConfirmTriage({ visit, details, submit, onSuccess }) {
  const ai = details.raw_ai;
  const limit = details.urgent_limit || 5;
  const departments = useQuery("departments", (signal) =>
    api.get("/departments", { signal }),
  );
  // Prefill only an eligible, non-abstaining recommendation. Staff still
  // choose the final level, document their review and submit explicitly.
  const [choice, setLevel] = useState(null);
  const recommendation = details.assessments[0];
  const level = choice ?? (ai && !ai.abstained && !details.urgent_limit &&
    recommendation?.source_kind === "model" && recommendation.suggested_level === ai.level
    ? String(ai.level) : "");
  const urgent = level === "1" || level === "2";
  return (
    <Content query={departments}>
      {({ items }) => (
        <ActionDialog
          label="Review and confirm triage"
          title="Confirm priority and department"
          description={details.urgent_limit
            ? "Urgent review remains active. Confirmation does not resolve the safety alert."
            : "Document the final clinical decision. Level 1 opens immediate staff review."}
          onSuccess={() => {
            setLevel(null);
            onSuccess();
          }}
          submit={(form) =>
            submit("/triage-confirmation", {
              priority_level: Number(form.get("priority")),
              department_id: form.get("department") || null,
              reason: form.get("reason"),
            })
          }
        >
          <label>
            Final priority
            <select
              name="priority"
              value={level}
              onChange={(event) => setLevel(event.target.value)}
              required
            >
              <option value="">Select a priority</option>
              {[1, 2, 3, 4, 5].filter((v) => v <= limit).map((value) => (
                <option value={value} key={value}>
                  Level {value}{value === 1 && " · Immediate assessment"}
                  {ai && !ai.abstained && (ai.level === value ? " · Accept AI" : " · Override AI")}
                </option>
              ))}
            </select>
          </label>
          <label>
            Department
            <select
              name="department"
              key={String(urgent)}
              defaultValue={
                urgent
                  ? items.find(
                      (d) => d.department_name === "Emergency/Casualty",
                    )?.id ||
                    visit.department_id ||
                    ""
                  : visit.department_id || (!ai?.abstained && items.find((d) => d.department_name === ai?.department)?.id) || ""
              }
              required={level !== "1"}
            >
              <option value="">Select a department</option>
              {items
                .filter(
                  (d) =>
                    !urgent ||
                    d.department_name === "Emergency/Casualty" ||
                    !items.some(
                      (x) => x.department_name === "Emergency/Casualty",
                    ),
                )
                .map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.department_name}
                  </option>
                ))}
            </select>
          </label>
          <label>
            {ai && level && Number(level) !== ai.level ? "Required override reason" : "Clinical decision and reason"}
            <textarea name="reason" required maxLength={4000} />
          </label>
        </ActionDialog>
      )}
    </Content>
  );
}

export default function NurseIntake({
  visit,
  closed,
  onSuccess,
  highlightedReport,
  details: supplied,
}) {
  const query = useQuery("nurse-intake:" + visit.id, (signal) =>
    supplied
      ? Promise.resolve(supplied)
      : api.get("/visits/" + visit.id + "/nurse-intake", { signal }),
  );
  return (
    <section className="panel">
      <h2>Patient registration and intake</h2>
      <Content query={supplied ? { data: supplied } : query}>
        {({
          patient_id,
          registration,
          reports,
          reassessment_pending,
          assessments,
          nurse_observations,
        }) => {
          const source = new Map(reports.map((report) => [report.id, report]));
          const checked = registration?.nurse_correction;
          const profile = checked || registration;
          const medical = ["conditions", "medications", "medical_history"];
          const valueFor = (key) =>
            checked && key in checked
              ? checked[key]
              : reports.find((r) => r.context?.[key])?.context[key];
          const latestReport = reports[0]?.id;
          const known = new Set(
            reports
              .flatMap((report) => report.vitals)
              .filter((reading) => reading.verified_at)
              .map((reading) => reading.vital_name),
          );
          const missing = Object.keys(units).filter((name) => !known.has(name));
          return (
            <>
              {medical.map(
                (key) =>
                  valueFor(key) && (
                    <p key={key}>
                      <b>{labels[key]}</b> {valueFor(key)}
                    </p>
                  ),
              )}
              {reassessment_pending && (
                <Banner kind="info">The patient requested reassessment.</Banner>
              )}
              <dl className="patient-token-details">
                <div className="data-pair patient-account-id">
                  <dt>Patient ID</dt>
                  <dd>{patient_id}</dd>
                </div>
                {registration && (
                  <>
                    <div className="data-pair">
                      <dt>Patient name</dt>
                      <dd>{registration.patient_name}</dd>
                    </div>
                    <div className="data-pair">
                      <dt>Age and sex</dt>
                      <dd>
                        {registration.age} years · {sexes[registration.sex]}
                      </dd>
                    </div>
                    {registration.contact && (
                      <div className="data-pair">
                        <dt>Contact</dt>
                        <dd>{registration.contact}</dd>
                      </div>
                    )}
                    {registration.caregiver_name && (
                      <div className="data-pair">
                        <dt>Caregiver</dt>
                        <dd>{registration.caregiver_name}</dd>
                      </div>
                    )}
                  </>
                )}
              </dl>
              {!registration && (
                <p className="subtle">
                  This visit has no additional registration details.
                </p>
              )}
              {!closed && (
                <div className="button-row">
                  {!supplied && (
                    <RecordVitals visit={visit} onSuccess={onSuccess} />
                  )}
                  {missing.length > 0 && (
                    <p className="subtle">
                      Awaiting nurse verification ·{" "}
                      {missing.map((name) => readingNames[name]).join(", ")}
                    </p>
                  )}
                </div>
              )}
              {checked && (
                <Banner kind="info">
                  Nurse-verified details · {checked.patient_name} ·{" "}
                  {checked.age} years · {sexes[checked.sex]}
                  {checked.contact && " · " + checked.contact}
                </Banner>
              )}
              {!closed && (
                <ActionDialog
                  title="Verify or correct patient information"
                  label="Verify patient details"
                  description="Save nurse-verified details and observations alongside the original registration."
                  submit={(form) =>
                    api.put("/visits/" + visit.id + "/nurse-intake", {
                      expected_revision: visit.revision_no,
                      patient_name: form.get("name"),
                      age: Number(form.get("age")),
                      sex: form.get("sex"),
                      contact: form.get("contact")?.trim() || null,
                      ...Object.fromEntries(
                        medical.map((key) => [
                          key,
                          form.get(key)?.trim() || null,
                        ]),
                      ),
                      observations: form.get("observations"),
                    })
                  }
                  onSuccess={onSuccess}
                >
                  <label>
                    Patient name
                    <input
                      name="name"
                      defaultValue={profile?.patient_name}
                      required
                      maxLength={120}
                    />
                  </label>
                  <label>
                    Age in years
                    <input
                      name="age"
                      type="number"
                      min="0"
                      max="130"
                      defaultValue={profile?.age}
                      required
                    />
                  </label>
                  <label>
                    Sex
                    <select
                      name="sex"
                      defaultValue={profile?.sex || "not_disclosed"}
                    >
                      {Object.entries(sexes).map(([key, label]) => (
                        <option value={key} key={key}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Contact number
                    <input
                      name="contact"
                      type="tel"
                      defaultValue={profile?.contact || ""}
                      maxLength={32}
                    />
                  </label>
                  {medical.map((key) => (
                    <label key={key}>
                      {labels[key]}
                      <textarea
                        name={key}
                        defaultValue={valueFor(key) || ""}
                        maxLength={4000}
                      />
                    </label>
                  ))}
                  <label>
                    Clinical observations
                    <textarea name="observations" required maxLength={4000} />
                  </label>
                </ActionDialog>
              )}
              {nurse_observations?.length > 0 && (
                <div className="nurse-report">
                  <h3>Nurse observations</h3>
                  {nurse_observations.map((note, index) => (
                    <p key={index}>
                      {note.reason} · {displayTime(note.event_at)}
                    </p>
                  ))}
                </div>
              )}
              {!visit.reports.length && (
                <Empty title="No symptom reports yet" />
              )}
              {visit.reports
                .toSorted(
                  (a, b) =>
                    Number(b.id === highlightedReport) -
                    Number(a.id === highlightedReport),
                )
                .map((report) => {
                  const details = source.get(report.id);
                  const origin =
                    details?.role_code === "patient"
                      ? "Patient-entered"
                      : "Staff-entered";
                  return (
                    <article
                      key={report.id}
                      className={
                        "nurse-report" +
                        (report.id === highlightedReport
                          ? " selected-change"
                          : "")
                      }
                    >
                      {report.id === highlightedReport && (
                        <h3>Reported health change</h3>
                      )}
                      <h3>Original complaint</h3>
                      <p className="nurse-original">
                        {report.confirmed_text ||
                          "Reading or follow-up response"}
                      </p>
                      <p className="subtle">
                        {languages[details?.language_tag] ||
                          "Language unspecified"}{" "}
                        · {displayTime(report.reported_at)}
                      </p>
                      {details?.language_tag &&
                        details.language_tag !== "en" && (
                          <p className="subtle">
                            A verified translation is unavailable.
                          </p>
                        )}
                      {details?.context && (
                        <dl className="patient-token-details">
                          {Object.entries(details.context).map(
                            ([key, value]) => (
                              <div className="data-pair" key={key}>
                                <dt>{labels[key]}</dt>
                                <dd>{value}</dd>
                              </div>
                            ),
                          )}
                        </dl>
                      )}
                      {details?.vitals.length > 0 && (
                        <ul className="nurse-readings">
                          {details.vitals.map((reading) => (
                            <NurseReading
                              key={reading.id}
                              visit={visit}
                              reading={reading}
                              origin={origin}
                              onSuccess={onSuccess}
                              closed={closed}
                            />
                          ))}
                        </ul>
                      )}
                    </article>
                  );
                })}
              <section className="nurse-report">
                <h3>Assessment evidence</h3>
                {assessments?.length ? (
                  assessments.map((item) => (
                    <div className="clinical-evidence" key={item.id}>
                      <strong>
                        {item.report_id === latestReport
                          ? "Current"
                          : "Earlier"}{" "}
                        assessment · {item.source_kind}
                      </strong>
                      <p>{item.reason}</p>
                      {item.suggested_level && (
                        <p>
                          Suggested level {item.suggested_level} ·{" "}
                          {item.department_name || "Department unavailable"}
                        </p>
                      )}
                      {item.source_kind === "model" && (
                        <p>
                          Model confidence{" "}
                          {item.uncertainty == null
                            ? "unavailable"
                            : ((1 - item.uncertainty) * 100).toFixed(1) + "%"}
                          {" · "}Model uncertainty{" "}
                          {item.uncertainty == null
                            ? "unavailable"
                            : (item.uncertainty * 100).toFixed(1) + "%"}
                        </p>
                      )}
                      {item.rule_code && (
                        <p>
                          Triggered safety rule {item.rule_code} · Red flag and
                          immediate review recorded
                        </p>
                      )}
                      {item.abstained && (
                        <p>
                          Unable to assess reliably. Immediate nurse assessment
                          required.
                        </p>
                      )}
                    </div>
                  ))
                ) : (
                  <p className="subtle">
                    Assessment evidence will appear after intake.
                  </p>
                )}
              </section>
            </>
          );
        }}
      </Content>
    </section>
  );
}
