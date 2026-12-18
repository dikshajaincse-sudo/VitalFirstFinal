import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Activity, ArrowUpRight, CircleAlert, X } from "lucide-react";
import { Link } from "react-router-dom";
import { errorText } from "./api";
import { useSession } from "./session";

export function Brand({ dark = false }) {
  return (
    <Link
      to="/"
      className={"brand " + (dark ? "brand-light" : "")}
      aria-label="VitalFirst 360 home"
    >
      <span className="brand-mark">
        <Activity size={22} strokeWidth={2.7} />
      </span>
      <span>
        VitalFirst<span className="brand-number">360</span>
      </span>
    </Link>
  );
}

export const stateLabels = {
  intake: "Visit started",
  waiting: "Waiting for consultation",
  review: "Staff review requested",
  emergency: "Urgent staff review requested",
  consulting: "Consultation in progress",
  completed: "Consultation complete",
  cancelled: "Visit cancelled",
  no_show: "Recorded as absent",
};

export function Status({ state }) {
  return (
    <span className={"status state-" + state}>
      {stateLabels[state] || state}
    </span>
  );
}

export function Banner({ children, kind = "error" }) {
  if (!children) return null;
  return (
    <div
      className={"banner banner-" + kind}
      role={kind === "error" ? "alert" : "status"}
    >
      {kind === "error" && <CircleAlert size={17} />}
      <span>{children}</span>
    </div>
  );
}

export function PageTitle({ title, description, children }) {
  return (
    <header className="page-title">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {children}
    </header>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <Activity size={22} />
      <strong>{title}</strong>
      {children && <p>{children}</p>}
    </div>
  );
}

export function Skeleton() {
  return (
    <div className="panel skeleton" role="status" aria-label="Loading">
      <i />
      <i />
      <i />
    </div>
  );
}

export function Content({ query, children }) {
  if (query.error)
    return (
      <div className="panel">
        <Banner>{errorText(query.error)}</Banner>
        <button className="button secondary" onClick={query.retry}>
          Try again
        </button>
      </div>
    );
  return query.data == null ? <Skeleton /> : children(query.data);
}

export function useQuery(key, loader, parentRevision) {
  const { revision: liveRevision } = useSession();
  // Dependent reads must wait for the parent to revalidate access on live updates.
  const revision = parentRevision === undefined ? liveRevision : parentRevision;
  const [retry, setRetry] = useState(0);
  const [value, setValue] = useState({});
  useEffect(() => {
    const controller = new AbortController();
    loader(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setValue({ key, data });
      },
      (error) => {
        if (!controller.signal.aborted) setValue({ key, error });
      },
    );
    return () => controller.abort();
    // loader is represented by key and the live revision.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, revision, retry]);
  return {
    ...(value.key === key ? value : {}),
    retry: () => setRetry((count) => count + 1),
  };
}

export function ActionDialog({
  title,
  description,
  label,
  children,
  submit,
  onSuccess,
  danger = false,
}) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!busy) {
          setOpen(next);
          setError("");
        }
      }}
    >
      <Dialog.Trigger className={"button " + (danger ? "danger" : "secondary")}>
        {label}
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className="dialog-content">
          <div className="dialog-heading">
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close className="icon-button" aria-label="Close dialog">
              <X size={19} />
            </Dialog.Close>
          </div>
          <Dialog.Description>{description}</Dialog.Description>
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              setBusy(true);
              setError("");
              try {
                const result = await submit(new FormData(event.currentTarget));
                setOpen(false);
                onSuccess?.(result);
              } catch (failure) {
                setError(errorText(failure));
              } finally {
                setBusy(false);
              }
            }}
          >
            <Banner>{error}</Banner>
            {children}
            <div className="button-row">
              <Dialog.Close className="button secondary" disabled={busy}>
                Back
              </Dialog.Close>
              <button
                className={"button " + (danger ? "danger" : "primary")}
                disabled={busy}
              >
                {busy ? "Saving…" : label}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function LinkButton({ to, children, variant = "primary" }) {
  return (
    <Link to={to} className={"button " + variant}>
      {children}
      <ArrowUpRight size={16} />
    </Link>
  );
}

export const displayTime = (value) =>
  value ? new Date(value).toLocaleString() : "—";
