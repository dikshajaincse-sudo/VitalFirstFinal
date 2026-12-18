import { useEffect, useRef, useState } from "react";
import {
  AnimatePresence,
  LayoutGroup,
  MotionConfig,
  motion as Motion,
  useInView,
  useReducedMotion,
} from "motion/react";
import {
  Activity,
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  AudioLines,
  BellRing,
  BrainCircuit,
  ChevronRight,
  CircleCheck,
  ClipboardList,
  Clock3,
  FlaskConical,
  HeartPulse,
  Languages,
  LayoutDashboard,
  Radio,
  ShieldCheck,
  Stethoscope,
  UsersRound,
  Workflow,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Brand } from "./ui";

const steps = [
  {
    title: "The waiting room",
    headline: "A queue can change while everyone is still waiting.",
    body: "In a traditional OPD, the list follows arrival time. Staff must also find out when a patient’s condition changes.",
    icon: UsersRound,
  },
  {
    title: "Smart intake",
    headline: "Give patients a simple way to speak up.",
    body: "Record or type a complaint in English, Hindi or Telugu. Confirm the transcript, answer follow-up questions and add readings.",
    icon: AudioLines,
  },
  {
    title: "Safety-first assessment",
    headline: "Safety rules get the first and final say.",
    body: "Validation checks the report. MiniLM and CatBoost can support an assessment when available. Uncertain cases go to staff review.",
    icon: ShieldCheck,
  },
  {
    title: "Condition changes",
    headline: "Same token. A different kind of attention.",
    body: "In this synthetic scenario, VF-104 submits a changed complaint and reading. The visit leaves routine waiting and the nurse receives an urgent alert.",
    icon: BellRing,
  },
  {
    title: "Doctor routing",
    headline: "Match the case to an available doctor.",
    body: "A nurse confirms the assignment. A staffing shortage stays visible alongside active alerts while staff decide how to proceed.",
    icon: Stethoscope,
  },
  {
    title: "Real-time updates",
    headline: "One saved change reaches both screens.",
    body: "The API commits the update and sends authorized WebSocket notifications. The patient and nurse each fetch their own current view.",
    icon: Radio,
  },
  {
    title: "Digital twin",
    headline: "Replay the same day with a different queue.",
    body: "Compare arrival order and dynamic prioritization under two staffing levels with the isolated SimPy operator lab.",
    icon: FlaskConical,
  },
];

const visitors = [
  {
    initials: "AR",
    token: "VF-102",
    label: "Persistent cough",
    time: "18 min",
    color: "mint",
  },
  {
    initials: "MK",
    token: "VF-103",
    label: "Headache",
    time: "12 min",
    color: "blue",
  },
  {
    initials: "SP",
    token: "VF-104",
    label: "Mild discomfort",
    time: "8 min",
    color: "sand",
  },
  {
    initials: "KD",
    token: "VF-105",
    label: "Follow-up",
    time: "4 min",
    color: "lilac",
  },
];

function QueueRow({ item, urgent = false, minutes = null, moving = false }) {
  const content = (
    <>
      <span className={"avatar " + item.color}>{item.initials}</span>
      <span className="queue-person">
        <b>{item.token}</b>
        <small>{urgent ? "Severe breathing difficulty" : item.label}</small>
      </span>
      <span className={"queue-time" + (urgent ? " urgent" : "")}>
        {urgent ? "Urgent review" : (minutes ?? item.time)}
      </span>
    </>
  );
  return moving ? (
    <Motion.div
      className={"demo-row" + (urgent ? " demo-urgent" : "")}
      layoutId="demo-vf104"
      layout="position"
      transition={{ type: "spring", stiffness: 250, damping: 31 }}
    >
      {content}
    </Motion.div>
  ) : (
    <div className={"demo-row" + (urgent ? " demo-urgent" : "")}>{content}</div>
  );
}

function HeroVisual() {
  const [updated, setUpdated] = useState(false);
  const reduced = useReducedMotion();
  return (
    <div
      className="hero-art"
      aria-label="Interactive synthetic OPD queue demonstration"
    >
      <span className="hero-grid" aria-hidden="true" />
      <div className="mock-dash">
        <div className="mock-top">
          <div className="browser-dots">
            <i />
            <i />
            <i />
          </div>
          <span>OPD WORKSPACE</span>
          <span className="mock-live">
            <i /> DEMO
          </span>
        </div>
        <div className="mock-body">
          <aside className="mock-nav" aria-hidden="true">
            <div className="mini-brand">
              <Activity size={18} />
            </div>
            <LayoutDashboard />
            <UsersRound />
            <BellRing />
            <Stethoscope />
          </aside>
          <div className="mock-content">
            <div className="mock-heading">
              <div>
                <span>CARE COORDINATION</span>
                <h2>OPD live queue</h2>
              </div>
              <span className="on-duty">
                <i /> 2 on duty
              </span>
            </div>
            <div className="mock-metrics">
              <div>
                <span>
                  <UsersRound size={14} /> Waiting
                </span>
                <strong>{updated ? "03" : "04"}</strong>
              </div>
              <div>
                <span>
                  <HeartPulse size={14} /> In consultation
                </span>
                <strong>02</strong>
              </div>
              <div className={updated ? "alert-metric" : ""}>
                <span>
                  <BellRing size={14} /> Urgent review
                </span>
                <strong>{updated ? "01" : "00"}</strong>
              </div>
            </div>
            <div className="demo-table-label">
              <span>VISIT / REPORTED CONCERN</span>
              <span>WAITING</span>
            </div>
            <div className="demo-rows">
              {updated && (
                <QueueRow item={visitors[2]} urgent moving={!reduced} />
              )}
              {visitors
                .filter((item) => !updated || item.token !== "VF-104")
                .map((item) => (
                  <QueueRow
                    key={item.token}
                    item={item}
                    moving={item.token === "VF-104" && !reduced}
                  />
                ))}
            </div>
          </div>
        </div>
      </div>
      <svg className="hero-connector" viewBox="0 0 650 500" aria-hidden="true">
        <path
          d="M465 342 C526 342 485 440 583 440"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeDasharray="4 5"
        />
        <circle cx="465" cy="342" r="3" fill="currentColor" />
      </svg>
      <div className={"demo-callout" + (updated ? " callout-alert" : "")}>
        <div className="callout-top">
          <span className="callout-icon">
            {updated ? <BellRing size={17} /> : <BrainCircuit size={17} />}
          </span>
          <div>
            <b>{updated ? "Urgent alert received" : "Assessment preview"}</b>
            <small>VF-104 · Synthetic fixture</small>
          </div>
        </div>
        <div className="callout-reading">
          <span>SpO₂</span>
          <strong>{updated ? "82%" : "98%"}</strong>
          <button onClick={() => setUpdated(!updated)} type="button">
            {updated ? "Reset" : "Run update"}
            <ChevronRight size={14} />
          </button>
        </div>
      </div>
    </div>
  );
}

function SceneVisual({ index, latest }) {
  const [single, setSingle] = useState(false);
  if (index === 0)
    return (
      <div className="scene-queue">
        <div className="scene-top">
          <span>
            <Clock3 size={18} /> Arrival-order waiting
          </span>
          <span className="status">2 doctors occupied</span>
        </div>
        {visitors.map((item, i) => (
          <QueueRow
            key={item.token}
            item={item}
            minutes={18 - i * 4 + latest * 2 + " min"}
          />
        ))}
      </div>
    );
  if (index === 1)
    return (
      <div className="scene-intake">
        <div className="scene-top">
          <span>
            <ClipboardList size={18} /> Symptom intake
          </span>
          <span className="status">
            <Languages size={14} /> EN / HI / TE
          </span>
        </div>
        <div className="wave" aria-label="Voice waveform">
          {[
            3, 7, 5, 11, 14, 9, 17, 8, 13, 5, 9, 4, 6, 3, 7, 5, 11, 14, 9, 17,
            8, 13, 5, 9, 4,
          ].map((bar, i) => (
            <i
              key={i}
              style={{ height: bar * 2.5, animationDelay: i * 47 + "ms" }}
            />
          ))}
        </div>
        <p className="scene-input">
          “I’ve been waiting, and breathing has become harder.”
        </p>
        <div className="scene-detail">
          <CircleCheck size={17} /> Transcript confirmed
        </div>
        <div className="scene-detail">
          <HeartPulse size={17} /> Follow-up answer and vital sign attached
        </div>
      </div>
    );
  if (index === 2)
    return (
      <div className="scene-pipeline">
        <div className="scene-top">
          <span>
            <BrainCircuit size={18} /> Assessment pipeline
          </span>
          <span className="status">Illustrative</span>
        </div>
        {[
          ["Data validation", "Check the reported fields"],
          ["Multilingual MiniLM", "Encode the confirmed complaint"],
          ["CatBoost", "Suggest urgency and department"],
          ["Python safety rules", "Rules take precedence"],
          ["Staff review", "Review uncertainty and urgent reports"],
        ].map(([label, description], i) => (
          <Motion.div
            className={"pipeline-row" + (i === 3 ? " pipeline-safety" : "")}
            key={label}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: i * 0.1 }}
          >
            <CircleCheck size={17} />
            <b>{label}</b>
            <span>{description}</span>
          </Motion.div>
        ))}
      </div>
    );
  if (index === 3) return <Deterioration />;
  if (index === 4)
    return (
      <div className="scene-route">
        <div className="scene-top">
          <span>
            <Stethoscope size={18} /> Route VF-104
          </span>
          <button
            type="button"
            className="button secondary compact"
            onClick={() => setSingle(!single)}
          >
            {single ? "Show available staffing" : "Show shortage"}
          </button>
        </div>
        <div className="scene-detail">
          <Workflow size={18} /> Demo OPD · Department suggested
        </div>
        <div className="route-doctors">
          <div>
            <b>Doctor A</b>
            <span className="status">In consultation</span>
          </div>
          <div>
            <b>Doctor B</b>
            <span className={"status " + (single ? "" : "state-waiting")}>
              {single ? "Off duty" : "Available"}
            </span>
          </div>
        </div>
        <div
          className={"scenario-alert " + (!single ? "scenario-success" : "")}
        >
          {single ? <BellRing size={18} /> : <CircleCheck size={18} />}
          {single
            ? "No eligible doctor. Urgent alert remains open."
            : "Staff confirms the assignment. Patient status updates."}
        </div>
      </div>
    );
  if (index === 5)
    return (
      <div>
        <div className="scene-top">
          <span>
            <Radio size={18} /> Authorized live updates
          </span>
          <span className="status state-waiting">Committed</span>
        </div>
        <div className="sync-grid">
          <div>
            <b>Patient portal</b>
            <strong>VF-104</strong>
            <span>Consultation in progress</span>
          </div>
          <Radio size={24} aria-hidden="true" />
          <div>
            <b>Nurse queue</b>
            <strong>VF-104</strong>
            <span>Assigned · urgent alert open</span>
          </div>
        </div>
        <div className="scene-detail">
          <CircleCheck size={17} /> Secure WebSocket notification · Authorized
          HTTP refresh
        </div>
      </div>
    );
  return (
    <div>
      <div className="scene-top">
        <span>
          <FlaskConical size={18} /> Digital twin
        </span>
        <span className="status">Illustrative timeline</span>
      </div>
      {[
        "Two doctors · arrival order",
        "Two doctors · dynamic queue",
        "One doctor · arrival order",
        "One doctor · dynamic queue",
      ].map((label, i) => (
        <div key={label} className="timeline-row">
          <span>{label}</span>
          <div>
            <Motion.i
              initial={{ width: 0 }}
              animate={{ width: [62, 32, 96, 56][i] + "%" }}
              transition={{ delay: i * 0.1, duration: 0.55 }}
            />
          </div>
        </div>
      ))}
      <div className="scene-detail">
        <ShieldCheck size={17} /> Synthetic inputs replayed in isolation
      </div>
    </div>
  );
}

function Deterioration() {
  const [urgent, setUrgent] = useState(false);
  const reduced = useReducedMotion();
  const ref = useRef(null);
  const visible = useInView(ref, { amount: 0.4, once: true });
  useEffect(() => {
    if (!visible) return undefined;
    const timer = window.setTimeout(() => setUrgent(true), reduced ? 0 : 850);
    return () => window.clearTimeout(timer);
  }, [reduced, visible]);
  return (
    <div className="scene-deterioration" ref={ref}>
      <div className="scene-top">
        <span>
          <HeartPulse size={18} /> Condition changed
        </span>
        <span className="status">Synthetic VF-104</span>
      </div>
      <div className="scenario-reading">
        <span>Reported SpO₂</span>
        <strong className={urgent ? "urgent" : ""}>
          {urgent ? "82%" : "98%"}
        </strong>
      </div>
      <div className="scene-lane">
        <span>ROUTINE WAITING</span>
        <QueueRow item={visitors[0]} />
        {!urgent && <QueueRow item={visitors[2]} moving={!reduced} />}
      </div>
      <div className={"scene-lane " + (urgent ? "scene-urgent-lane" : "")}>
        <span>
          <BellRing size={13} /> URGENT STAFF REVIEW
        </span>
        {urgent ? (
          <QueueRow item={visitors[2]} urgent moving={!reduced} />
        ) : (
          <small>Waiting for a submitted change</small>
        )}
      </div>
      <div className="scene-detail">
        {urgent
          ? "Nurse dashboard alerted · original token retained"
          : "VF-104 reports severe breathing difficulty"}
      </div>
    </div>
  );
}

function Chapter({ step, index, activate }) {
  const ref = useRef(null);
  const inView = useInView(ref, { margin: "-40% 0px -37% 0px" });
  useEffect(() => {
    if (inView) activate(index);
  }, [inView, index, activate]);
  const Icon = step.icon;
  return (
    <article className="chapter" id={"scene-" + (index + 1)} ref={ref}>
      <div className="chapter-icon">
        <Icon size={24} />
      </div>
      <span className="eyebrow">{step.title}</span>
      <h3>{step.headline}</h3>
      <p>{step.body}</p>
      <div className="mobile-scene">
        <LayoutGroup id="mobile">
          <SceneVisual index={index} latest={index} />
        </LayoutGroup>
      </div>
    </article>
  );
}

export default function Landing() {
  const [active, setActive] = useState(0);
  const [latest, setLatest] = useState(0);
  useEffect(() => {
    if (active !== 0) return undefined;
    const timer = window.setInterval(
      () => setLatest((value) => (value + 1) % 5),
      1600,
    );
    return () => window.clearInterval(timer);
  }, [active]);
  return (
    <MotionConfig reducedMotion="user">
      <div className="landing">
        <header className="landing-nav">
          <div className="landing-nav-inner">
            <Brand />
            <nav aria-label="Public navigation">
              <a href="#workflow">Workflow</a>
              <a href="#simulation">Simulation</a>
            </nav>
            <Link to="/login" className="button nav-launch">
              Launch platform <ArrowUpRight size={16} />
            </Link>
          </div>
        </header>
        <main>
          <section className="hero wrap">
            <div className="hero-text">
              <span className="hero-kicker">
                <span>
                  <Activity size={14} />
                </span>{" "}
                REAL-TIME OPD COORDINATION
              </span>
              <h1>
                Care can’t wait <em>its turn.</em>
              </h1>
              <p>
                VitalFirst 360 helps outpatient teams reassess a changing
                condition, flag urgent cases and coordinate the next
                consultation in real time.
              </p>
              <div className="hero-actions">
                <Link to="/login" className="button primary">
                  Launch platform <ArrowUpRight size={18} />
                </Link>
                <a href="#workflow" className="button explore">
                  Explore workflow <ArrowDown size={17} />
                </a>
              </div>
              <div className="hero-disclosure">
                <ShieldCheck size={16} /> Synthetic demonstration · For
                portfolio and hackathon use
              </div>
            </div>
            <LayoutGroup id="hero">
              <HeroVisual />
            </LayoutGroup>
          </section>
          <div className="principles">
            <div className="wrap principle-grid">
              <span>
                <ShieldCheck size={21} /> Safety rules first
              </span>
              <span>
                <Radio size={20} /> Live queue updates
              </span>
              <span>
                <Languages size={21} /> Multilingual intake
              </span>
              <span>
                <FlaskConical size={21} /> Isolated simulation
              </span>
            </div>
          </div>
          <section id="workflow" className="workflow wrap">
            <header className="workflow-head">
              <span className="eyebrow">The OPD workflow</span>
              <h2>
                From first report
                <br />
                to the right care.
              </h2>
              <p>
                Follow an illustrative visit from intake through reassessment,
                staff review and consultation.
              </p>
            </header>
            <div className="story-grid">
              <div className="chapters">
                {steps.map((step, index) => (
                  <Chapter
                    key={step.title}
                    step={step}
                    index={index}
                    activate={setActive}
                  />
                ))}
              </div>
              <aside
                className="sticky-scene"
                aria-label="Illustrative workflow preview"
              >
                <div className="scene-progress">
                  {steps.map((step, index) => (
                    <a
                      key={step.title}
                      aria-current={index === active ? "step" : undefined}
                      href={"#scene-" + (index + 1)}
                      aria-label={step.title}
                      className={index <= active ? "progress-current" : ""}
                    />
                  ))}
                </div>
                <div className="scene-frame">
                  <AnimatePresence mode="wait" initial={false}>
                    <Motion.div
                      key={active}
                      initial={{ opacity: 0, y: 12 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0 }}
                    >
                      <LayoutGroup id="desktop">
                        <SceneVisual index={active} latest={latest} />
                      </LayoutGroup>
                    </Motion.div>
                  </AnimatePresence>
                </div>
              </aside>
            </div>
          </section>
          <section className="landing-cta" id="simulation">
            <div className="wrap">
              <div>
                <span className="eyebrow">Simulation lab</span>
                <h2>Test the queue before the rush.</h2>
                <p>
                  Run an isolated comparison with the operator account, or sign
                  in to explore the working OPD flow.
                </p>
              </div>
              <Link to="/login" className="button">
                Open demo workspace <ArrowRight size={18} />
              </Link>
            </div>
          </section>
        </main>
        <footer className="landing-footer wrap">
          <Brand />
          <span>VitalFirst 360 · Synthetic healthcare prototype</span>
          <a href="#workflow">
            Explore workflow <ArrowUpRight size={14} />
          </a>
        </footer>
      </div>
    </MotionConfig>
  );
}
