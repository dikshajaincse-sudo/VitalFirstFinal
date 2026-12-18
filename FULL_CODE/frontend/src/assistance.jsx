import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Phone, Siren } from "lucide-react";
import { Brand, PageTitle } from "./ui";
import { useSession } from "./session";
import {
  patientLanguage,
  portalText,
  savePatientLanguage,
} from "./patient-language";

export function PatientLanguageSelect({ language, onChange }) {
  return (
    <label className="patient-language">
      {portalText[language].language}
      <select
        value={language}
        onChange={(event) => {
          const value = event.target.value;
          savePatientLanguage(value);
          onChange(value);
        }}
      >
        <option value="en">English</option>
        <option value="hi">हिन्दी</option>
        <option value="te">తెలుగు</option>
      </select>
    </label>
  );
}

export default function Assistance() {
  const [language, setLanguage] = useState(patientLanguage);
  const { user } = useSession();
  const text = portalText[language];
  return (
    <main className="app-main" lang={language}>
      <div className="patient-assistance-header">
        <Brand />
        <PatientLanguageSelect language={language} onChange={setLanguage} />
      </div>
      <Link
        to={user?.role_code === "patient" ? "/patient" : "/login"}
        className="back-link"
      >
        <ArrowLeft size={17} /> {text.back}
      </Link>
      <section className="panel patient-emergency">
        <Siren size={32} aria-hidden="true" />
        <PageTitle title={text.helpTitle} description={text.onsite} />
        <p>{text.offsite}</p>
        <div className="button-row">
          <a className="button danger" href="tel:112">
            <Phone size={17} />
            {text.call}
          </a>
        </div>
        <a
          className="back-link"
          href="https://www.mha.gov.in/emergency-response-support-system-erss"
        >
          Ministry of Home Affairs · ERSS
        </a>
      </section>
    </main>
  );
}
