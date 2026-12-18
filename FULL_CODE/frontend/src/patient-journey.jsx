import { Check, CircleDot } from "lucide-react";

const steps = [
  "Registration",
  "Nurse assessment",
  "Triage confirmation",
  "Department assignment",
  "Waiting for consultation",
  "Consultation",
  "Completed",
];
const stages = {
  intake: 0,
  review: 1,
  waiting: 4,
  consulting: 5,
  completed: 6,
};

export default function PatientJourney({ state, department }) {
  if (state === "emergency") return null;
  const current = stages[state];
  if (current == null) return null;
  return (
    <section className="panel patient-journey">
      <h2>Your visit journey</h2>
      <ol className="patient-journey-steps">
        {steps.map((label, index) => {
          // Waiting can begin before a department is assigned in the approved workflow.
          const complete =
            index < current &&
            ((index !== 3 && index !== 2) || Boolean(department));
          return (
            <li
              key={label}
              aria-current={index === current ? "step" : undefined}
            >
              <span
                className={
                  complete
                    ? "journey-complete"
                    : index === current
                      ? "journey-current"
                      : ""
                }
                aria-hidden="true"
              >
                {complete ? (
                  <Check size={14} />
                ) : index === current ? (
                  <CircleDot size={14} />
                ) : (
                  index + 1
                )}
              </span>
              {label}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
