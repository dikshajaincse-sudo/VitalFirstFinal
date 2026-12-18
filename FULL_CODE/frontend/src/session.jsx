import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { api, liveUrl, setToken } from "./api";

const Session = createContext(null);

export const homes = {
  admin: "/admin",
  patient: "/patient",
  nurse: "/nurse/queue",
  doctor: "/doctor",
  operator: "/operator",
};

export function SessionProvider({ children }) {
  const [restoring, restore] = useState(
    () => !!sessionStorage.getItem("vf-session"),
  );
  const [offline, setOffline] = useState(false);
  const [user, setUser] = useState(null);
  const [notice, setNotice] = useState("");
  const [connection, setConnection] = useState("Connecting");
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision((value) => value + 1), []);
  const clear = useCallback((message = "") => {
    sessionStorage.removeItem("vf-session");
    setToken(null);
    setUser(null);
    setNotice(message);
  }, []);

  useEffect(() => {
    const expired = () =>
      clear("Your session ended. Sign in to recover your saved visit.");
    window.addEventListener("vital:expired", expired);
    return () => window.removeEventListener("vital:expired", expired);
  }, [clear]);

  useEffect(() => {
    const saved = sessionStorage.getItem("vf-session");
    if (!saved) return;
    const controller = new AbortController();
    setToken(saved);
    api
      .get("/auth/session", { signal: controller.signal })
      .then((identity) => {
        if (!controller.signal.aborted) {
          setUser(identity);
          restore(false);
        }
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error.response?.status === 401) {
          clear("Your session expired. Sign in again.");
          restore(false);
        } else setOffline(true);
      });
    return () => controller.abort();
  }, [clear]);
  useEffect(() => {
    if (!user) return undefined;
    const delay = Math.max(0, new Date(user.expires_at).getTime() - Date.now());
    const timeout = window.setTimeout(
      () => clear("Your session ended. Sign in to continue."),
      delay,
    );
    return () => window.clearTimeout(timeout);
  }, [user, clear]);

  useEffect(() => {
    if (!user || user.role_code === "operator") return undefined;
    let stopped = false;
    let socket;
    let reconnect;
    let failures = 0;
    let refreshTimer;
    const queueRefresh = () => {
      if (!stopped && !refreshTimer)
        refreshTimer = window.setTimeout(() => {
          refreshTimer = null;
          if (!stopped) refresh();
        }, 60);
    };
    const goOffline = () => {
      if (stopped) return;
      setConnection("Reconnecting · data may be stale");
      window.clearTimeout(reconnect);
      reconnect = window.setTimeout(
        connect,
        Math.min(15000, 700 * 2 ** failures++),
      );
    };
    async function connect() {
      try {
        const { ticket } = await api.post("/auth/socket-ticket");
        if (stopped) return;
        socket = new WebSocket(liveUrl);
        socket.onopen = () =>
          socket.send(JSON.stringify({ type: "authenticate", ticket }));
        socket.onmessage = ({ data }) => {
          if (stopped) return;
          const event = JSON.parse(data);
          if (event.type === "ready") {
            failures = 0;
            setConnection("Live");
          }
          if (event.type !== "error") queueRefresh();
        };
        socket.onclose = goOffline;
      } catch {
        goOffline();
      }
    }
    connect();
    window.addEventListener("focus", queueRefresh);
    return () => {
      stopped = true;
      window.clearTimeout(reconnect);
      window.clearTimeout(refreshTimer);
      socket?.close();
      window.removeEventListener("focus", queueRefresh);
    };
  }, [user, refresh]);

  async function login(credentials) {
    const session = await api.post("/auth/login", credentials);
    const { session_token, ...identity } = session;
    sessionStorage.setItem("vf-session", session_token);
    setToken(session_token);
    setNotice("");
    setConnection("Connecting");
    setUser(identity);
    return identity;
  }

  async function logout() {
    try {
      await api.post("/auth/logout");
      clear();
    } catch {
      clear("Local access ended. Server sign-out could not be confirmed.");
    }
  }

  if (restoring)
    return (
      <main className="app-main" role="status">
        {offline ? (
          <div className="panel">
            Cannot verify your session.{" "}
            <button
              className="button primary"
              onClick={() => location.reload()}
            >
              Retry
            </button>
            <button
              className="button secondary"
              onClick={() => {
                clear();
                restore(false);
              }}
            >
              Sign out locally
            </button>
          </div>
        ) : (
          "Checking session..."
        )}
      </main>
    );
  return (
    <Session.Provider
      value={{ user, notice, connection, revision, refresh, login, logout }}
    >
      {children}
    </Session.Provider>
  );
}

export const useSession = () => useContext(Session);
