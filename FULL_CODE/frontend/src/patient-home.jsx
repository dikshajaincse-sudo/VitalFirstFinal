import { useState } from "react";
import {
  ArrowRight,
  ClipboardPlus,
  History,
  ListOrdered,
  Siren,
} from "lucide-react";
import { Link } from "react-router-dom";
import { ServiceLinks } from "./services";
import { api } from "./api";
import { PatientLanguageSelect } from "./assistance";
import Hologram from "./hologram";
import { patientLanguage, portalText } from "./patient-language";
import {
  Content,
  Empty,
  LinkButton,
  Status,
  displayTime,
  useQuery,
} from "./ui";

function PortalLink({ icon, to, title, description, variant = "" }) {
  const Icon = icon;
  return (
    <Link to={to} className={"patient-shortcut " + variant}>
      <span className="patient-shortcut-icon">
        <Icon size={22} />
      </span>
      <span>
        <strong>{title}</strong>
        <small>{description}</small>
      </span>
      <ArrowRight size={19} aria-hidden="true" />
    </Link>
  );
}

export default function PatientHome() {
  const [language, setLanguage] = useState(patientLanguage);
  const text = portalText[language];
  const active = useQuery("active-visits", (signal) =>
    api.get("/me/visits", { signal }),
  );
  const history = useQuery("patient:recent-visits", (signal) =>
    api.get("/portal/history", { params: { limit: 3 }, signal }),
  );
  const visit = active.data?.items[0];
  const visitPath =
    active.data?.items.length === 1
      ? "/patient/visits/" + visit.id
      : "/patient/track";

  return (
    <div className="patient-home" lang={language}>
      <header className="patient-welcome">
        <div>
          <h1>{text.home}</h1>
          <p>{text.subtitle}</p>
        </div>
        <Hologram variant="patient" />
        <PatientLanguageSelect language={language} onChange={setLanguage} />
      </header>
      <nav className="patient-shortcuts" aria-label={text.home}>
        <PortalLink
          icon={ClipboardPlus}
          to="/patient/registration"
          title={visit?.visit_state === "intake" ? text.resume : text.start}
          description={text.register}
          variant="patient-shortcut-main"
        />
        <PortalLink
          icon={ListOrdered}
          to={visitPath}
          title={text.track}
          description={text.trackHint}
        />
        <PortalLink
          icon={Siren}
          to="/assistance"
          title={text.help}
          description={text.helpHint}
          variant="patient-shortcut-urgent"
        />
      </nav>
      <div className="patient-home-columns">
        <section className="panel patient-current">
          <h2>{text.now}</h2>
          <Content query={active}>
            {({ items }) =>
              items.length ? (
                <>
                  <div className="patient-current-token">
                    <span className="token">{items[0].token}</span>
                    <Status state={items[0].visit_state} />
                  </div>
                  <div className="button-row">
                    <LinkButton to={visitPath}>Open visit</LinkButton>
                  </div>
                </>
              ) : (
                <Empty title={text.noActive} />
              )
            }
          </Content>
        </section>
        <section className="panel patient-recent">
          <h2>
            <History size={19} />
            {text.visits}
          </h2>
          <Content query={history}>
            {({ items }) =>
              items.length ? (
                <ul className="patient-visit-list">
                  {items.map((item) => (
                    <li key={item.id}>
                      <Link to={"/patient/visits/" + item.id}>
                        <span>
                          <b>{item.token}</b>
                          <small>{displayTime(item.arrived_at)}</small>
                          <small>{item.department_name}</small>
                        </span>
                        <Status state={item.visit_state} />
                        <ArrowRight size={15} />
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty title={text.noVisits} />
              )
            }
          </Content>
          <div className="button-row">
            <Link to="/patient/history" className="back-link">
              {text.all}
              <ArrowRight size={15} />
            </Link>
          </div>
        </section>
      </div>
      <ServiceLinks records />
      <ServiceLinks />
    </div>
  );
}
