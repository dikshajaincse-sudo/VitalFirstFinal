import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Mic, Square, Upload } from "lucide-react";
import { api, errorText } from "./api";
import { Banner, Content, Empty, PageTitle, Status, useQuery } from "./ui";
import {
  patientLanguage,
  portalText,
  savePatientLanguage,
} from "./patient-language";

function ReportForm({ visit, nurse }) {
  const [language, setLanguage] = useState(() =>
    nurse ? "en" : patientLanguage(),
  );
  const [complaint, setComplaint] = useState("");
  const symptoms = portalText[language].choices.filter((s) =>
    complaint.toLowerCase().includes(s.toLowerCase()),
  );
  const [voiceLanguage, setVoiceLanguage] = useState("");
  const [transcript, setTranscript] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState("");
  const [recording, setRecording] = useState(false);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [readings, setReadings] = useState([]);
  const navigate = useNavigate();
  const recorder = useRef(null);
  const recordingTimeout = useRef(null);
  const stream = useRef(null);
  const submission = useRef(null);
  const mounted = useRef(false);
  const base = (nurse ? "/nurse" : "/patient") + "/visits/" + visit.id;

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      window.clearTimeout(recordingTimeout.current);
      if (recorder.current?.state === "recording") recorder.current.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  async function upload(file) {
    if (!file) return;
    setNotice("");
    setVoiceBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("audio", file);
      if (voiceLanguage) form.append("language_tag", voiceLanguage);
      const result = await api.post("/transcriptions", form, {
        timeout: 90000,
      });
      if (!mounted.current) return;
      setLanguage(result.language_tag);
      setComplaint(result.transcript);
      setTranscript(true);
      setConfirmed(false);
      setNotice("Review the editable transcript before submitting.");
    } catch (failure) {
      setError(errorText(failure) + " You can still type the complaint.");
    } finally {
      setVoiceBusy(false);
    }
  }

  async function startRecording() {
    setError("");
    try {
      if (
        !navigator.mediaDevices?.getUserMedia ||
        !window.MediaRecorder?.isTypeSupported("audio/webm")
      ) {
        throw new Error("unsupported");
      }
      stream.current = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });
      if (!mounted.current) {
        stream.current.getTracks().forEach((track) => track.stop());
        return;
      }
      const chunks = [];
      recorder.current = new MediaRecorder(stream.current, {
        mimeType: "audio/webm",
      });
      recorder.current.ondataavailable = (event) => chunks.push(event.data);
      recorder.current.onstop = () => {
        window.clearTimeout(recordingTimeout.current);
        stream.current.getTracks().forEach((track) => track.stop());
        if (!mounted.current) return;
        setRecording(false);
        upload(new File(chunks, "complaint.webm", { type: "audio/webm" }));
      };
      recorder.current.start();
      setRecording(true);
      recordingTimeout.current = window.setTimeout(
        () => recorder.current?.stop(),
        57000,
      );
    } catch {
      stream.current?.getTracks().forEach((track) => track.stop());
      setError(
        "Microphone access is unavailable. Type the complaint or upload a WAV or WebM recording.",
      );
    }
  }

  async function save(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const vitals = readings.map((key) => {
      const measured = form.get("measured-" + key);
      return {
        vital_name: form.get("vital-" + key),
        raw_value: form.get("value-" + key) || null,
        unit_text: form.get("unit-" + key) || null,
        measured_at: measured ? new Date(measured).toISOString() : null,
      };
    });
    const answers = {};
    for (const question of visit.follow_up_questions) {
      const value = form.get("answer-" + question.key)?.trim();
      if (value)
        answers[question.key] =
          question.answer_type === "boolean" ? value === "yes" : value;
    }
    const text = complaint.trim();
    if (!text && !vitals.length && !Object.keys(answers).length) {
      setError("Enter a complaint, answer a question or add a reading.");
      return;
    }
    if (transcript && !confirmed) {
      setError("Confirm the transcript before submitting.");
      return;
    }
    const payload = {
      input_mode: transcript
        ? "voice"
        : text || !vitals.length
          ? "text"
          : "vitals",
      language_tag: language,
      confirmed_text: text || null,
      answers,
      vitals,
      context: Object.fromEntries(
        [
          "duration",
          "medical_history",
          "additional_symptoms",
          "conditions",
          "medications",
          "allergies",
          "age_months",
          "pregnant",
          "arrival_mode",
        ]
          .map((key) => [key, form.get(key)?.trim()])
          .filter(([, value]) => value),
      ),
    };
    const signature = JSON.stringify(payload);
    if (submission.current?.signature !== signature)
      submission.current = { signature, id: crypto.randomUUID() };
    setBusy(true);
    setError("");
    try {
      const result = await api.post("/visits/" + visit.id + "/portal-report", {
        ...payload,
        request_id: submission.current.id,
      });
      if (result.field_warnings.length) {
        setNotice("Report saved. " + result.field_warnings.join(" "));
        setComplaint("");
        setReadings([]);
        setTranscript(false);
        setConfirmed(false);
        submission.current = null;
      } else {
        navigate(base, { replace: true });
      }
    } catch (failure) {
      setError(
        errorText(failure) +
          " The save could not be confirmed. For an urgent concern, contact OPD staff immediately.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel">
      <div className="field-row">
        <strong>{visit.token}</strong>
        <Status state={visit.visit_state} />
      </div>
      <Banner>{error}</Banner>
      <Banner kind="info">{notice}</Banner>
      {!nurse && (
        <Link to="/assistance" className="back-link patient-help-link">
          Emergency assistance
        </Link>
      )}
      <form onSubmit={save}>
        <label>
          Speech language
          <select
            value={voiceLanguage}
            disabled={recording || voiceBusy}
            onChange={(e) => setVoiceLanguage(e.target.value)}
          >
            <option value="">Auto Detect</option>
            <option value="en">English</option>
            <option value="hi">Hindi</option>
            <option value="te">Telugu</option>
          </select>
        </label>
        <label>
          Intake language
          <select
            value={language}
            onChange={(event) => {
              setLanguage(event.target.value);
              if (!nurse) savePatientLanguage(event.target.value);
            }}
          >
            <option value="en">English</option>
            <option value="hi">हिन्दी</option>
            <option value="te">తెలుగు</option>
          </select>
        </label>
        <fieldset>
          <legend>{portalText[language].symptoms}</legend>
          <div className="symptom-chips" lang={language}>
            {portalText[language].choices.map((symptom) => {
              const lines = complaint.split("\n");
              const chosen = lines.includes(symptom);
              return (
                <button
                  key={symptom}
                  className="symptom-chip"
                  type="button"
                  aria-pressed={chosen}
                  onClick={() => {
                    setComplaint(
                      chosen
                        ? lines.filter((line) => line !== symptom).join("\n")
                        : [complaint.trim(), symptom]
                            .filter(Boolean)
                            .join("\n"),
                    );
                    if (transcript) setConfirmed(false);
                  }}
                >
                  {symptom}
                </button>
              );
            })}
          </div>
        </fieldset>
        <label>
          Describe the symptoms
          <textarea
            disabled={voiceBusy || recording}
            value={complaint}
            onChange={(event) => {
              setComplaint(event.target.value);
              if (transcript) setConfirmed(false);
            }}
            placeholder="What changed, and when did you notice it?"
            lang={language}
            maxLength={4000}
          />
        </label>
        <div className="button-row">
          <button
            className="button secondary"
            type="button"
            onClick={recording ? () => recorder.current.stop() : startRecording}
            disabled={voiceBusy}
          >
            {recording ? <Square size={15} /> : <Mic size={15} />}
            {recording ? "Stop recording" : "Record voice"}
          </button>
          <label
            className="button secondary"
            style={{ display: "inline-flex", cursor: "pointer" }}
          >
            <Upload size={15} />
            {voiceBusy ? "Transcribing…" : "Upload audio"}
            <input
              className="sr-only"
              type="file"
              accept=".wav,.webm,audio/wav,audio/webm"
              disabled={recording || voiceBusy}
              onChange={(event) => {
                upload(event.target.files[0]);
                event.target.value = "";
              }}
            />
          </label>
        </div>
        {transcript && (
          <label>
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(event) => setConfirmed(event.target.checked)}
            />
            I confirm the transcript matches what I want to report.
          </label>
        )}
        <fieldset>
          <legend>Additional information (optional)</legend>
          <div className="form-grid">
            <label>
              {symptoms.length
                ? symptoms.join(", ") +
                  " - " +
                  {
                    en: "When did this start and how has it changed?",
                    hi: "\u092f\u0939 \u0915\u092c \u0936\u0941\u0930\u0942 \u0939\u0941\u0906?",
                    te: "\u0c0e\u0c2a\u0c4d\u0c2a\u0c41\u0c21\u0c41 \u0c2e\u0c4a\u0c26\u0c32\u0c48\u0c02\u0c26\u0c3f?",
                  }[language]
                : "How long have you had these symptoms?"}
              <input name="duration" maxLength={4000} />
            </label>
            <label>
              Additional symptoms
              <input name="additional_symptoms" maxLength={4000} />
            </label>
            <label>
              Relevant medical history
              <input name="medical_history" maxLength={4000} />
            </label>
            <label>
              Known medical conditions
              <input name="conditions" maxLength={4000} />
            </label>
            <label>
              Current medications
              <input name="medications" maxLength={4000} />
            </label>
            <label>
              Age in months (under 2 years)
              <input type="number" name="age_months" min="0" max="23" />
            </label>
            <label>
              Pregnancy
              <select name="pregnant" defaultValue="">
                <option value="">Not recorded</option>
                <option value="Y">Yes</option>
                <option value="N">No</option>
                <option value="unknown">Unknown</option>
              </select>
            </label>
            <label>
              Arrival mode
              <select name="arrival_mode" defaultValue="">
                <option value="">Not recorded</option>
                <option value="walk-in">Walk-in</option>
                <option value="brought by family">Brought by family</option>
                <option value="ambulance-referred">Ambulance referral</option>
              </select>
            </label>
            <label>
              Allergies
              <input name="allergies" maxLength={4000} />
            </label>
          </div>
        </fieldset>
        {visit.follow_up_questions.map((question) => (
          <label key={question.key}>
            {question.prompt}
            {question.answer_type === "boolean" ? (
              <select name={"answer-" + question.key} defaultValue="">
                <option value="">Select an answer</option>
                <option value="yes">Yes</option>
                <option value="no">No</option>
              </select>
            ) : (
              <input name={"answer-" + question.key} maxLength={4000} />
            )}
          </label>
        ))}
        {readings.map((key) => (
          <fieldset key={key}>
            <legend>
              {nurse ? "Staff-entered reading" : "Patient-entered reading"}
            </legend>
            <div className="form-grid">
              <label>
                Measurement
                <select name={"vital-" + key}>
                  <option value="SpO2">SpO₂</option>
                  <option value="pulse">Pulse</option>
                  <option value="temperature">Temperature</option>
                  <option value="blood_pressure">Blood pressure</option>
                </select>
              </label>
              <label>
                Recorded value
                <input
                  name={"value-" + key}
                  placeholder="For blood pressure, enter both values as top/bottom"
                  maxLength={100}
                />
              </label>
              <label>
                Unit
                <input
                  name={"unit-" + key}
                  placeholder="% / bpm / °C / mmHg"
                  maxLength={32}
                />
              </label>
              <label>
                Measured at
                <input name={"measured-" + key} type="datetime-local" />
              </label>
            </div>
            <button
              type="button"
              className="button secondary compact mt-2"
              onClick={() =>
                setReadings((items) => items.filter((item) => item !== key))
              }
            >
              Remove reading
            </button>
          </fieldset>
        ))}
        <div className="button-row">
          <button
            type="button"
            className="button secondary"
            onClick={() =>
              setReadings((items) => [...items, crypto.randomUUID()])
            }
          >
            Add reading
          </button>
          <button
            className="button primary"
            disabled={busy || recording || voiceBusy}
          >
            {busy ? "Saving…" : "Save report"}
          </button>
        </div>
      </form>
    </div>
  );
}

export default function Report({ nurse = false }) {
  const { visitId } = useParams();
  const query = useQuery("report:" + visitId, (signal) =>
    api.get("/visits/" + visitId, { signal }),
  );
  const base = (nurse ? "/nurse" : "/patient") + "/visits/" + visitId;
  return (
    <>
      <Link className="back-link" to={base}>
        <ArrowLeft size={15} /> Back to visit
      </Link>
      <PageTitle
        title={nurse ? "Assisted intake" : "Symptoms and updates"}
        description="Synthetic data only. Recommendations require nurse review. This prototype cannot diagnose patients."
      />
      <Content query={query}>
        {(visit) =>
          ["completed", "cancelled", "no_show"].includes(visit.visit_state) ? (
            <Empty title="This visit is closed" />
          ) : (
            <ReportForm key={visit.id} visit={visit} nurse={nurse} />
          )
        }
      </Content>
    </>
  );
}
