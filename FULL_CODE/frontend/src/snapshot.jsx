import { useState, useEffect } from "react";
import { displayTime } from "./ui";

export function TimelineEntry({ event: e }) {
  const d = e.details || {};
  return (
    <div className="cc-event">
      <strong>{e.event_kind.replaceAll("_", " ")}</strong> ·{" "}
      {displayTime(e.event_at)}
      {e.new_level != null && (
        <b>
          {" "}
          · {e.old_level ?? "Unscored"} → Level {e.new_level}
        </b>
      )}
      {d.from_queue && (
        <b>
          {" "}
          · {d.from_queue} → {d.to_queue}
        </b>
      )}
      <div>
        {e.reason} {d.rule_code}{" "}
        {d.doctor_id && " · Doctor " + d.doctor_id.slice(0, 8)}
      </div>
      <small>
        {e.actor_id ? "Staff / user " + e.actor_id.slice(0, 8) : "System"}
      </small>
    </div>
  );
}
export function AssessmentClock({ clock }) {
  const [tick, setTick] = useState(Date.now);
  useEffect(() => {
    if (!clock.started_at || clock.completed_at) return;
    const timer = setInterval(() => setTick(Date.now()), 250);
    return () => clearInterval(timer);
  }, [clock.started_at, clock.completed_at]);
  if (!clock.started_at) return null;
  if (clock.completed_at)
    return (
      <strong className={clock.within_target ? "" : "cc-warn"}>
        Assessment complete - {clock.seconds.toFixed(1)}s / 60s -{" "}
        {clock.within_target ? "Within target" : "Over target"}
      </strong>
    );
  const seconds = Math.max(
    0,
    Math.floor((tick + clock.offset - Date.parse(clock.started_at)) / 1000),
  );
  return (
    <strong className={seconds >= 50 ? "cc-warn" : ""} role="timer">
      Nurse assessment -{" "}
      {seconds < 60
        ? 60 - seconds + "s remaining"
        : "Overdue · " + seconds + "s elapsed · Review still required"}{" "}
      / 60s
    </strong>
  );
}
export function ClinicalSnapshot({ visit: v, details, evidenceAction, nurseReview, reviewAction }) {
  const panel = (kind) => nurseReview ? "cc-review-step cc-review-" + kind : "";
  const a = details?.assessments?.[0];
  const escalation = details.assessments.find((x) => x.outcome === "emergency");
  const reportRules = details.assessments.filter(
    (entry) => entry.source_kind === "rules" && entry.report_id === details.reports[0]?.id,
  );
  const ruleAssessment = reportRules.at(-1);
  const ruleReason = ruleAssessment?.reason.replace(
    "Automated assessment pending. Staff review remains available.", "",
  ).trim();
  const profile =
    details?.registration?.nurse_correction || details?.registration;
  const report = details?.reports?.[0];
  const readings = details?.reports?.flatMap((r) => r.vitals) || [];
  const emergency = v.visit_state === "emergency";
  function value(r) {
    if (!r) return "—";
    return (
      <span title={displayTime(r.verified_measured_at || r.measured_at)}>
        {r.verified_value ?? r.raw_value ?? "Missing"}{" "}
        {r.verified_unit ?? r.unit_text}{" "}
        {r.verified_at
          ? "✓"
          : r.validation_state !== "valid"
            ? "⚠ " + r.validation_state
            : ""}
      </span>
    );
  }
  return (
    <section className="cc-summary">
      <div className="cc-between">
        <b>
          {profile
            ? [profile.patient_name, profile.age, profile.sex].join(" · ")
            : v.token}
        </b>
        <a
          href="#timeline"
          onClick={(e) => {
            e.preventDefault();
            document.getElementById("timeline")?.scrollIntoView();
          }}
        >
          Timeline ↓
        </a>
      </div>

      <p>{v.reports.find((r) => r.confirmed_text)?.confirmed_text}</p>
      <div className={panel("ai")}>
        <strong>{nurseReview ? "1. AI Recommendation" : "AI - raw model output"}</strong>
        {details.raw_ai ? (
          <>
            <div>
              Level {details.raw_ai.level} - {details.raw_ai.department} -{" "}
              {(100 * details.raw_ai.confidence).toFixed(1)}% class confidence
            </div>
            <div>
              Model red flags:{" "}
              {details.raw_ai.flags.join(", ") || "None detected"}
            </div>
            {details.raw_ai.abstained && (
              <b>Abstained - nurse review required</b>
            )}
          </>
        ) : (
          <div>
            {!details.ai_ready
              ? "AI unavailable \u2014 safety-rule fallback"
              : a?.abstained
                ? "Insufficient information - nurse review"
                : "No saved model output for this report."}
            {!v.assessment_pending && evidenceAction}
          </div>
        )}
        {a?.source_kind === "model" && a.report_id === report?.id && (
          <div>
            Risk-adjusted recommendation: Level {a.suggested_level} -{" "}
            {a.department_name} {a.reason}
          </div>
        )}
      </div>
      <div className={panel("safety") + (details.safety_alert || emergency ? " cc-danger" : "")}>
        <strong>{nurseReview ? "2. Python Safety Assessment" : "Safety override"}</strong>
        {nurseReview && details.urgent_limit && (
          <div><b>⚠ Urgent review required · Emergency queue protected</b>
            {Object.values(readings.reduce((latest, r) => {
              latest[r.vital_name] ??= r;
              return latest;
            }, {})).map((r) => (
              <div key={r.id}>{r.vital_name} · {value(r)} · {displayTime(r.verified_measured_at || r.measured_at)}</div>
            ))}
          </div>
        )}
        {details.safety_alert ? (
          <div>
            {details.safety_alert.rule_code === "H1_MODEL"
              ? "AI emergency escalation"
              : "Triggered"}{" "}
            {(details.urgent_limit || escalation?.suggested_level) &&
              " - Level " + (details.urgent_limit || escalation.suggested_level)}{" "}
            - {details.safety_alert.reason}{" "}
            {!details.safety_alert.reason.includes(details.safety_alert.rule_code) &&
              details.safety_alert.rule_code}
          </div>
        ) : (
          <div>
            {emergency
              ? "Emergency review required"
              : "No open emergency override"}{" "}
            {nurseReview ? ruleReason : a?.source_kind === "rules" && a.reason}
          </div>
        )}
      </div>
      <div className={panel("human")}>
        <strong>{nurseReview ? "3. Human Clinical Review" : "Nurse-confirmed"}</strong>
        {nurseReview && details.confirmed && report && Date.parse(report.reported_at) > Date.parse(details.confirmed.event_at) &&
          <div>Updated report awaiting review · Previous decision below</div>}
        <div>
          {details.confirmed
            ? "Level " +
              details.confirmed.new_level +
              " - " +
              details.confirmed.reason
            : "Awaiting confirmation"}
        </div>
        {reviewAction}
        {details.current_department && (
          <div>Current route: {details.current_department}</div>
        )}
        {details.assigned_note && (
          <div>Assignment note: {details.assigned_note}</div>
        )}
      </div>
      <table>
        <thead>
          <tr>
            <th>Recorded vitals</th>
            <th>Previous</th>
            <th>Latest recorded</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries({
            SpO2: "SpO₂",
            pulse: "Pulse",
            blood_pressure: "BP",
            temperature: "Temp",
          }).map(([key, label]) => {
            const latest = report?.vitals
              .filter((r) => r.vital_name === key)
              .at(-1);
            const prior = readings.find(
              (r) => r.vital_name === key && !report?.vitals.includes(r),
            );
            const falling =
              key === "SpO2" &&
              latest &&
              prior &&
              Number(latest.verified_value ?? latest.raw_value) <
                Number(prior.verified_value ?? prior.raw_value);
            return (
              <tr key={key}>
                <td>{label}</td>
                <td>{value(prior)}</td>
                <td
                  className={
                    !latest || latest.validation_state !== "valid"
                      ? "cc-warn"
                      : emergency
                        ? "cc-danger"
                        : ""
                  }
                >
                  {latest ? (
                    value(latest)
                  ) : prior ? (
                    <>{value(prior)} (previous reading)</>
                  ) : (
                    "Not recorded"
                  )}{" "}
                  {falling ? "↓ lower" : ""}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
