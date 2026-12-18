import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect

from .auth import AuthService
from .config import allowed_origins
from .db import Repository, engine
from .errors import ApiError

LOG = logging.getLogger(__name__)


class Hub:
    def __init__(self):
        self.loop = None
        self.listeners = set()

    def publish(self, events):
        if events and self.loop and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._broadcast, tuple(events))

    def _broadcast(self, events):
        for queue in self.listeners:
            try:
                queue.put_nowait(events)
            except asyncio.QueueFull:
                # Reconnect to recover a current HTTP snapshot.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)

    async def connect(self, socket: WebSocket):
        if socket.headers.get("origin") not in allowed_origins():
            await socket.close(code=1008)
            return
        await socket.accept()
        queue = asyncio.Queue(maxsize=32)
        try:
            frame = await asyncio.wait_for(socket.receive_json(), timeout=5)
            if (
                not isinstance(frame, dict)
                or set(frame) != {"type", "ticket"}
                or frame["type"] != "authenticate"
                or not isinstance(frame["ticket"], str)
                or len(frame["ticket"]) > 100
            ):
                await socket.close(code=1008)
                return
            _, session = await asyncio.to_thread(consume_ticket, frame["ticket"])
            session_id = session["id"]
            self.listeners.add(queue)
            await socket.send_json({"type": "ready"})
            reader = asyncio.create_task(socket.receive())
            try:
                while not reader.done():
                    pending = asyncio.create_task(queue.get())
                    done, _ = await asyncio.wait(
                        {pending, reader}, timeout=2, return_when=asyncio.FIRST_COMPLETED
                    )
                    if pending not in done:
                        pending.cancel()
                    if reader in done:
                        if reader.result()["type"] != "websocket.disconnect":
                            await socket.close(code=1008)
                        return
                    events = pending.result() if pending in done else ()
                    if events is None:
                        await socket.close(code=1011)
                        return
                    for event in await asyncio.to_thread(scoped_events, session_id, events):
                        await socket.send_json(event)
            finally:
                reader.cancel()
        except ApiError:
            await socket.send_json(
                {
                    "type": "error",
                    "error": {
                        "code": "INVALID_TICKET",
                        "message": "Request a fresh ticket.",
                    },
                }
            )
            await socket.close(code=1008)
        except (ValueError, TimeoutError):
            await socket.close(code=1008)
        except WebSocketDisconnect:
            return
        except Exception as error:
            LOG.error("Live connection failed (%s)", type(error).__name__)
            await socket.close(code=1011)
        finally:
            self.listeners.discard(queue)


def consume_ticket(ticket):
    with engine().begin() as connection:
        return AuthService(Repository(connection)).consume(ticket)


def scoped_events(session_id, events):
    with engine().begin() as connection:
        repo = Repository(connection)
        user, _ = AuthService(repo).from_session(session_id)
        role = user["role_code"]
        if role == "admin" and events:
            return [{"type": "workspace.changed"}]
        output = []
        for kind, resource in dict.fromkeys(events):
            if kind == "staffing" and role == "nurse":
                output.append({"type": "staffing.changed"})
            if kind == "assignments" and role == "doctor" and resource == user["id"]:
                output.append({"type": "assignments.changed"})
            if kind == "visit":
                visit = repo.one("visits", id=resource)
                if not visit:
                    continue
                if (
                    role == "nurse"
                    or (role == "patient" and visit["patient_id"] == user["id"])
                    or (
                        role == "doctor"
                        and repo.one("active_assignments", visit_id=resource, doctor_id=user["id"])
                    )
                ):
                    output.append(
                        {
                            "type": "visit.changed",
                            "visit_id": str(resource),
                            "revision_no": visit["revision_no"],
                        }
                    )
        if role == "doctor" and any(kind in ("staffing", "visit") for kind, _ in events):
            output.append({"type": "department.changed"})
        if role == "patient" and any(kind in ("staffing", "visit") for kind, _ in events):
            visits = repo.table("visits")
            active_visit = (
                repo.matching("visits", patient_id=user["id"])
                .where(visits.c.visit_state.not_in(("completed", "cancelled", "no_show")))
                .limit(1)
            )
            if repo.rows(active_visit):
                output.append({"type": "estimates.changed"})
        return output
