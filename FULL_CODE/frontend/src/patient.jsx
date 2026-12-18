import { useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  BellRing,
  ChevronRight,
  ClipboardPlus,
  Ticket,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { api, errorText } from "./api";
import { useSession } from "./session";
import PatientHome from "./patient-home";
import PatientJourney from "./patient-journey";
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

const terminal = ["completed", "cancelled", "no_show"];

function PatientRegistration() {
  const query = useQuery("active-visits", (signal) =>
    api.get("/me/visits", { signal }),
  );
  const navigate = useNavigate();
  const request = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [caregiver, setCaregiver] = useState(false);

  async function start(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const payload = {
      patient_name: form.get("patient_name").trim(),
      age: Number(form.get("age")),
      sex: form.get("sex"),
      contact: form.get("contact").trim() || null,
      caregiver_name: form.get("caregiver_name")?.trim() || null,
    };
    const signature = JSON.stringify(payload);
    if (request.current?.signature !== signature)
      request.current = { signature, id: crypto.randomUUID() };
    setBusy(true);
    setError("");
    try {
      const visit = await api.post("/portal/registrations", {
        ...payload,
        registration_id: request.current.id,
      });
      navigate("/patient/visits/" + visit.id + "/report");
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Link className="back-link" to="/patient">
        <ArrowLeft size={16} />
        Patient portal
      </Link>
      <PageTitle
        title="OPD registration"
        description="Enter your demo details to receive a token and share your symptoms."
      />
      <Content query={query}>
        {({ items }) => (
          <>
            {items.map((v) => (
              <div className="panel" key={v.id}>
                <Status state={v.visit_state} /> {v.token}
                <LinkButton
                  to={
                    "/patient/visits/" +
                    v.id +
                    (v.visit_state === "intake" ? "/report" : "")
                  }
                >
                  {v.visit_state === "intake"
                    ? "Continue intake"
                    : "Open existing visit"}
                </LinkButton>
              </div>
            ))}
            <section className="panel patient-form-panel">
              <h2>
                {items.length
                  ? "Start a separate OPD visit"
                  : "Patient details"}
              </h2>
              <Banner>{error}</Banner>
              <form onSubmit={start}>
                <label>
                  Patient name
                  <input name="patient_name" required maxLength={120} />
                </label>
                <div className="form-grid">
                  <label>
                    Age in years
                    <input
                      name="age"
                      type="number"
                      min="0"
                      max="130"
                      required
                    />
                  </label>
                  <label>
                    Sex
                    <select name="sex" defaultValue="" required>
                      <option value="" disabled>
                        Select an option
                      </option>
                      <option value="female">Female</option>
                      <option value="male">Male</option>
                      <option value="intersex">Intersex</option>
                      <option value="not_disclosed">Prefer not to say</option>
                    </select>
                  </label>
                </div>
                <label>
                  Contact number (optional)
                  <input name="contact" type="tel" maxLength={32} />
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={caregiver}
                    onChange={(event) => setCaregiver(event.target.checked)}
                  />
                  A caregiver is helping with this registration
                </label>
                {caregiver && (
                  <label>
                    Caregiver name
                    <input name="caregiver_name" maxLength={120} required />
                  </label>
                )}
                <div className="button-row">
                  <button className="button primary" disabled={busy}>
                    <ClipboardPlus size={17} />
                    {busy ? "Registering…" : "Start OPD registration"}
                  </button>
                </div>
              </form>
            </section>
          </>
        )}
      </Content>
      <Link className="back-link patient-help-link" to="/assistance">
        Emergency assistance
      </Link>
    </>
  );
}

function TrackVisit() {
  const query = useQuery("active-visits", (signal) =>
    api.get("/me/visits", { signal }),
  );
  return (
    <>
      <PageTitle title="Track my queue" />
      <Content query={query}>
        {({ items }) =>
          items.length ? (
            items.map((v) => (
              <div className="panel" key={v.id}>
                <Status state={v.visit_state} />
                <div className="token">{v.token}</div>
                <LinkButton to={"/patient/visits/" + v.id}>
                  Open visit
                </LinkButton>
              </div>
            ))
          ) : (
            <div className="panel">
              <Empty title="You have no active visit">
                Register for OPD to receive a token and track your visit.
              </Empty>
              <div className="button-row">
                <LinkButton to="/patient/registration">
                  Start OPD registration
                </LinkButton>
              </div>
            </div>
          )
        }
      </Content>
    </>
  );
}

function PatientHistory() {
  const [offset, setOffset] = useState(0);
  const query = useQuery("history:" + offset, (signal) =>
    api.get("/portal/history", { params: { limit: 25, offset }, signal }),
  );
  return (
    <>
      <PageTitle
        title="My visits"
        description="See your saved OPD tokens, departments and consultation status."
      />
      <Content query={query}>
        {({ items }) => (
          <div className="panel">
            {items.length ? (
              <ul className="patient-visit-list">
                {items.map((visit) => (
                  <li key={visit.id}>
                    <Link to={"/patient/visits/" + visit.id}>
                      <span>
                        <b>{visit.token}</b>
                        <small>{displayTime(visit.arrived_at)}</small>
                        {visit.completed_at && (
                          <small>
                            Completed {displayTime(visit.completed_at)}
                          </small>
                        )}
                        <small>
                          {visit.department_name || "Department not confirmed"}
                        </small>
                        {visit.follow_up && (
                          <small>Follow-up: {visit.follow_up}</small>
                        )}
                      </span>
                      <Status state={visit.visit_state} />
                      <ChevronRight size={16} />
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty title="No visits on this page" />
            )}
            <div className="button-row">
              {offset > 0 && (
                <button
                  className="button secondary"
                  onClick={() => setOffset(offset - 25)}
                >
                  Previous
                </button>
              )}
              {items.length === 25 && (
                <button
                  className="button secondary"
                  onClick={() => setOffset(offset + 25)}
                >
                  Next
                </button>
              )}
            </div>
          </div>
        )}
      </Content>
    </>
  );
}

function VisitActions({ visit, details, urgent }) {
  const { refresh } = useSession();
  const request = useRef(null);
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const base = "/visits/" + visit.id;
  const reassessmentStatus = details?.reassessment_status;
  const pending =
    reassessmentStatus === "received" ||
    reassessmentStatus === "acknowledged" ||
    details?.reassessment_pending ||
    (sent && !details);
  async function reassess() {
    setSubmitting(true);
    setError("");
    request.current ||= crypto.randomUUID();
    try {
      await api.post(base + "/reassessment-requests", {
        request_id: request.current,
      });
      request.current = null;
      setSent(true);
      refresh();
    } catch (failure) {
      setError(
        errorText(failure) +
          " If you need immediate help, tell the nearest nurse.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  if (urgent || terminal.includes(visit.visit_state)) return null;
  return (
    <>
      <Banner>{error}</Banner>
      {(pending || sent || reassessmentStatus) && (
        <Banner kind="info">
          {reassessmentStatus === "resolved"
            ? "The nurse reviewed your reassessment request."
            : reassessmentStatus === "acknowledged"
              ? "The nurse acknowledged your reassessment request."
              : pending
                ? "Your reassessment request is with the nurse."
                : "Your reassessment request was saved."}
        </Banner>
      )}
      <div className="button-row">
        <LinkButton to={"/patient/visits/" + visit.id + "/report"}>
          {visit.visit_state === "intake"
            ? "Continue intake"
            : "Report a change"}
        </LinkButton>
        {["intake", "waiting", "review", "consulting"].includes(
          visit.visit_state,
        ) && (
          <button
            className="button danger"
            disabled={submitting || pending}
            onClick={reassess}
          >
            <BellRing size={16} />
            {submitting ? "Sending request…" : "My symptoms have worsened"}
          </button>
        )}
        {["intake", "waiting"].includes(visit.visit_state) && (
          <ActionDialog
            title="Cancel this visit?"
            label="Cancel visit"
            danger
            description="Staff may need to review outstanding information before the visit can close."
            submit={(form) =>
              api
                .post(base + "/withdraw", {
                  expected_revision: visit.revision_no,
                  reason: form.get("reason"),
                  visit_state: "cancelled",
                })
                .catch((error) => {
                  refresh();
                  throw error;
                })
            }
            onSuccess={refresh}
          >
            <label>
              Reason
              <textarea name="reason" required />
            </label>
          </ActionDialog>
        )}
      </div>
    </>
  );
}

const nextSteps = {
  intake: "Share your symptoms so the nurse can review your visit.",
  review: "A nurse will review your visit. Keep your token handy.",
  waiting:
    "Keep your token handy. Patients who need urgent care may be seen first.",
  consulting:
    "Your consultation is in progress. Follow the directions from your care team.",
  completed:
    "Your consultation is complete. You can find this token in My visits.",
  cancelled: "This visit has been cancelled.",
  no_show: "This visit was closed when you were marked absent.",
};

function PatientVisit() {
  const { visitId } = useParams();
  const { connection } = useSession();
  const tracker = useQuery("tracker:" + visitId, (signal) =>
    api.get("/visits/" + visitId + "/portal", { signal }),
  );
  return (
    <>
      <Link to="/patient" className="back-link">
        <ArrowLeft size={16} />
        Patient portal
      </Link>
      <PageTitle
        title="Visit status"
        description="Your token stays with you throughout this visit."
      />
      <Content query={tracker}>
        {(visit) => {
          const details = visit;
          const urgent =
            visit.visit_state === "emergency" || details?.has_urgent_review;
          return (
            <>
              <section
                className={
                  "panel patient-token-panel" +
                  (urgent ? " patient-emergency" : "")
                }
              >
                <div className="patient-token-head">
                  <div>
                    <div className="patient-token-label">
                      <Ticket size={17} />
                      Digital OPD token
                    </div>
                    <div className="token">{visit.token}</div>
                    <div role="status">
                      <Status
                        state={urgent ? "emergency" : visit.visit_state}
                      />
                    </div>
                  </div>
                  <div className="patient-token-qr">
                    <QRCodeSVG
                      value={visit.token}
                      title="QR code for your OPD token"
                      size={84}
                      marginSize={2}
                    />
                  </div>
                </div>
                <div className="button-row no-print">
                  {terminal.includes(visit.visit_state) && (
                    <>
                      <LinkButton to="/patient/registration">
                        Register new visit
                      </LinkButton>
                      <Link to="/patient/history">My visits</Link>
                    </>
                  )}
                  <button
                    className="button secondary"
                    onClick={() => window.print()}
                  >
                    Print OPD token
                  </button>
                </div>
                <p className="subtle no-print" role="status">
                  {connection === "Live"
                    ? "Live OPD tracking"
                    : "Live connection interrupted. Queue information may be outdated."}
                </p>
                <dl className="patient-token-details">
                  <div className="data-pair patient-account-id">
                    <dt>Patient ID</dt>
                    <dd>{details.patient_id}</dd>
                  </div>
                  <div className="data-pair">
                    <dt>Registration status</dt>
                    <dd>Registered</dd>
                  </div>
                  <div className="data-pair">
                    <dt>Assessment status</dt>
                    <dd>
                      {urgent
                        ? "Immediate staff review"
                        : {
                            pending: "Assessment in progress",
                            awaiting_nurse: "Awaiting nurse confirmation",
                            confirmed: "Confirmed",
                            closed: "Closed",
                          }[details.assessment_status]}
                    </dd>
                  </div>
                  <div className="data-pair">
                    <dt>Department</dt>
                    <dd>
                      {details.department_name || "Awaiting confirmation"}
                    </dd>
                  </div>
                </dl>
                {details.priority_changed_at && (
                  <Banner kind="info">
                    The nurse updated your queue priority at{" "}
                    {displayTime(details.priority_changed_at)}.
                  </Banner>
                )}
                {urgent ? (
                  <>
                    <Banner>
                      Go directly to the nearest nurse or emergency desk for
                      immediate assessment.
                    </Banner>
                    <LinkButton to="/assistance" variant="danger">
                      Emergency assistance
                    </LinkButton>
                  </>
                ) : (
                  <>
                    <p className="patient-queue-note">
                      {details.consultation_phase === "called"
                        ? "Your token has been called. Please go to the assigned department now."
                        : nextSteps[visit.visit_state]}
                    </p>
                    <dl className="patient-token-details">
                      <div className="data-pair">
                        <dt>Arrival</dt>
                        <dd>{displayTime(visit.arrived_at)}</dd>
                      </div>
                      {visit.visit_state === "waiting" && (
                        <>
                          <div className="data-pair">
                            <dt>Estimated wait</dt>
                            <dd>
                              {visit.estimated_wait_minutes == null
                                ? "Estimate unavailable"
                                : visit.estimated_wait_minutes === 0
                                  ? "A slot may be available now"
                                  : "About " +
                                    visit.estimated_wait_minutes +
                                    " minutes"}
                            </dd>
                          </div>
                          {details?.patients_ahead != null && (
                            <div className="data-pair">
                              <dt>Patients ahead</dt>
                              <dd>{details.patients_ahead}</dd>
                            </div>
                          )}
                        </>
                      )}
                    </dl>
                    {visit.follow_up_questions.length > 0 && (
                      <Banner kind="info">
                        The care team requested more information. Open a report
                        to answer.
                      </Banner>
                    )}
                  </>
                )}
                <VisitActions
                  key={visit.id}
                  visit={visit}
                  details={details}
                  urgent={urgent}
                />
              </section>
              {!urgent && (
                <PatientJourney
                  state={visit.visit_state}
                  department={details?.department_name}
                />
              )}
              {!urgent && (
                <Link to="/assistance" className="back-link patient-help-link">
                  Emergency assistance
                </Link>
              )}
            </>
          );
        }}
      </Content>
    </>
  );
}

export default function Patient({ screen }) {
  if (screen === "home") return <PatientHome />;
  if (screen === "registration") return <PatientRegistration />;
  if (screen === "track") return <TrackVisit />;
  if (screen === "history") return <PatientHistory />;
  return <PatientVisit />;
}
