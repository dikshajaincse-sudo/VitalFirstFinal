import Hologram from "./hologram";
import { useState } from "react";
import { Navigate, Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Eye,
  EyeOff,
  LockKeyhole,
} from "lucide-react";
import { errorText } from "./api";
import { homes, useSession } from "./session";
import { Banner, Brand } from "./ui";

export default function Login() {
  const { user, login, notice } = useSession();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  const navigate = useNavigate();
  if (user) return <Navigate to={homes[user.role_code]} replace />;
  return (
    <main className="login-layout">
      <div className="login-form">
        <Brand />
        <div className="login-inner">
          <Link to="/" className="back-link">
            <ArrowLeft size={15} /> Back to overview
          </Link>
          <h1>Sign in to your workspace</h1>
          <p>Use the synthetic account issued for your demo role.</p>
          <Banner kind="info">{notice}</Banner>
          <Banner>{error}</Banner>
          <form
            onSubmit={async (event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              setBusy(true);
              setError("");
              try {
                const identity = await login(Object.fromEntries(form));
                navigate(homes[identity.role_code], { replace: true });
              } catch (failure) {
                setError(errorText(failure));
              } finally {
                setBusy(false);
              }
            }}
          >
            <label>
              Login name
              <input
                name="login_name"
                autoComplete="username"
                maxLength={100}
                required
              />
            </label>
            <label>
              Password
              <span className="password-field">
                <input
                  name="password"
                  type={show ? "text" : "password"}
                  autoComplete="current-password"
                  required
                />
                <button
                  className="icon-button"
                  type="button"
                  onClick={() => setShow(!show)}
                  aria-label={show ? "Hide password" : "Show password"}
                >
                  {show ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </span>
            </label>
            <button className="button primary" disabled={busy}>
              {busy ? "Signing in…" : "Sign in"} <ArrowRight size={17} />
            </button>
          </form>
          <small>
            <LockKeyhole size={13} /> Access is limited to your assigned demo
            role.
          </small>
          <Link className="back-link patient-help-link" to="/assistance">
            Emergency assistance
          </Link>
        </div>
      </div>
      <aside className="login-aside">
        <Hologram variant="login" />
        <h2>Care that keeps up with change.</h2>
        <p>One shared view for intake, staff review, and consultation.</p>
      </aside>
    </main>
  );
}
