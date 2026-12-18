import "@fontsource-variable/manrope";
import "@fontsource-variable/inter";
import "./styles.css";
import { Component, lazy, useRef, Suspense } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Link,
  Navigate,
  useLocation,
  Outlet,
  Route,
  Routes,
  useNavigate,
} from "react-router-dom";
import { ArrowLeft, LogOut, Menu } from "lucide-react";
import { SessionProvider, homes, useSession } from "./session";
import { Brand, Empty, Skeleton } from "./ui";
import Login from "./login";

const Admin = lazy(() => import("./admin"));
const Services = lazy(() => import("./services"));
const Landing = lazy(() => import("./landing"));
const Patient = lazy(() => import("./patient"));
const Command = lazy(() => import("./command"));
const Nurse = lazy(() => import("./nurse"));
const Doctor = lazy(() => import("./doctor"));
const Analytics = lazy(() => import("./analytics"));
const Operator = lazy(() => import("./operator"));
const Report = lazy(() => import("./report"));
const Assistance = lazy(() => import("./assistance"));

const links = {
  admin: [
    "Dashboard",
    "User Management",
    "Doctor Management",
    "Nurse Management",
    "Patient Management",
    "Roles and Permissions",
    "Department Management",
    "Queue Monitoring",
    "Digital Twin",
    "Activity and Audit Logs",
    "System Settings",
  ].map((name, i) => [
    i ? "/admin/" + name.toLowerCase().replaceAll(" ", "-") : "/admin",
    name,
  ]),
  patient: [
    ["/patient", "My visit"],
    ["/patient/inpatient", "Inpatient"],
    ["/patient/transactions", "Transaction Status"],
    ["/patient/history", "History"],
  ],
  nurse: [
    ["/nurse/queue", "Live queue"],
    ["/nurse/walk-in", "Walk-in desk"],
    ["/nurse/staffing", "Staffing"],
    ["/nurse/analytics", "Analytics"],
  ],
  doctor: [["/doctor", "My consultation"]],
  operator: [["/operator", "Simulation lab"]],
};

class Boundary extends Component {
  state = { broken: false };
  static getDerivedStateFromError() {
    return { broken: true };
  }
  render() {
    if (this.state.broken)
      return (
        <main className="app-main">
          <Empty title="This page could not be displayed.">
            <a href="/">Return to VitalFirst 360</a>
          </Empty>
        </main>
      );
    return this.props.children;
  }
}

function Guard({ role }) {
  const { user, connection, logout } = useSession();
  const navigate = useNavigate();
  const sidebar = useRef(null);
  const { pathname } = useLocation();
  if (!user) return <Navigate to="/login" replace />;
  if (user.role_code !== role)
    return <Navigate to={homes[user.role_code]} replace />;
  if (role === "doctor")
    return (
      <Suspense fallback={<Skeleton />}>
        <Outlet />
      </Suspense>
    );
  if (role === "nurse")
    return (
      <Suspense fallback={<Skeleton />}>
        <Command />
      </Suspense>
    );
  const items = links[role].filter(
    ([, label]) => label !== "Analytics" || !user.denied?.includes("analytics"),
  );
  const active = items.find(([path]) => path === pathname)?.[0] || items[0][0];
  return (
    <>
      <header className="app-header">
        <div className="app-header-inner">
          {role !== "operator" && (
            <button
              className="icon-button"
              aria-label="Toggle navigation"
              popoverTarget="workspace"
            >
              <Menu size={20} />
            </button>
          )}
          <Brand />
          <nav
            ref={sidebar}
            id="workspace"
            popover={role === "operator" ? undefined : "auto"}
            className={role === "operator" ? "app-nav" : "workspace-menu"}
            aria-label="Workspace"
          >
            {items.map(([to, label]) => (
              <Link
                key={to}
                to={to}
                aria-current={active === to ? "page" : undefined}
                className={active === to ? "active" : ""}
                onClick={() => {
                  if (role !== "operator") sidebar.current.hidePopover();
                }}
              >
                {label}
              </Link>
            ))}
            {role === "admin" && (
              <button onClick={logout}>
                <LogOut size={16} /> Logout
              </button>
            )}
          </nav>
          <div className="app-controls">
            {role !== "operator" && (
              <span
                className={
                  "connection " + (connection === "Live" ? "connected" : "")
                }
                role="status"
              >
                {connection}
              </span>
            )}
            <button
              className="icon-button"
              aria-label="Sign out"
              title="Sign out"
              onClick={async () => {
                await logout();
                navigate("/login", { replace: true });
              }}
            >
              <LogOut size={19} />
            </button>
          </div>
        </div>
      </header>
      <main className="app-main" key={user.account_id}>
        <Suspense fallback={<Skeleton />}>
          {pathname === "/nurse/analytics" &&
          user.denied?.includes("analytics") ? (
            <Navigate to="/nurse/queue" replace />
          ) : (
            <Outlet />
          )}
        </Suspense>
      </main>
      <footer className="app-footer">
        <Menu size={13} /> VitalFirst 360 · Synthetic OPD workspace
      </footer>
    </>
  );
}

function App() {
  return (
    <BrowserRouter>
      <SessionProvider>
        <Boundary>
          <Routes>
            <Route
              path="/"
              element={
                <Suspense
                  fallback={
                    <main className="app-main">
                      <Skeleton />
                    </main>
                  }
                >
                  <Landing />
                </Suspense>
              }
            />
            <Route path="/login" element={<Login />} />
            <Route
              path="/assistance"
              element={
                <Suspense fallback={<Skeleton />}>
                  <Assistance />
                </Suspense>
              }
            />
            <Route element={<Guard role="admin" />}>
              {links.admin.map(([path, title]) => (
                <Route
                  key={path}
                  path={path}
                  element={
                    title === "Digital Twin" ? (
                      <Operator twin />
                    ) : (
                      <Admin key={path} title={title} />
                    )
                  }
                />
              ))}
            </Route>
            <Route element={<Guard role="patient" />}>
              <Route path="/patient/inpatient" element={<Services records />} />
              <Route path="/patient/transactions" element={<Services />} />
              <Route path="/patient" element={<Patient screen="home" />} />
              <Route
                path="/patient/registration"
                element={<Patient screen="registration" />}
              />
              <Route
                path="/patient/track"
                element={<Patient screen="track" />}
              />
              <Route
                path="/patient/history"
                element={<Patient screen="history" />}
              />
              <Route
                path="/patient/visits/:visitId"
                element={<Patient screen="visit" />}
              />
              <Route
                path="/patient/visits/:visitId/report"
                element={<Report />}
              />
            </Route>
            <Route element={<Guard role="nurse" />}>
              <Route path="/nurse/queue" element={null} />
              <Route path="/nurse/analytics" element={<Analytics />} />
              <Route
                path="/nurse/walk-in"
                element={<Nurse screen="walk-in" />}
              />
              <Route
                path="/nurse/staffing"
                element={<Nurse screen="staffing" />}
              />
              <Route
                path="/nurse/visits/:visitId"
                element={<Nurse screen="visit" />}
              />
              <Route
                path="/nurse/visits/:visitId/report"
                element={<Report nurse />}
              />
            </Route>
            <Route element={<Guard role="doctor" />}>
              <Route path="/doctor" element={<Doctor />} />
              <Route path="/doctor/visits/:visitId" element={<Doctor />} />
            </Route>
            <Route element={<Guard role="operator" />}>
              <Route path="/operator" element={<Operator />} />
            </Route>
            <Route
              path="*"
              element={
                <main className="app-main">
                  <Empty title="Page unavailable">
                    <Link to="/">
                      <ArrowLeft size={14} /> Return home
                    </Link>
                  </Empty>
                </main>
              }
            />
          </Routes>
        </Boundary>
      </SessionProvider>
    </BrowserRouter>
  );
}

createRoot(document.getElementById("root")).render(<App />);
