from uuid import uuid4

from sqlalchemy import text
from test_api_postgres import PREFIX, client, login, pytestmark  # noqa: F401

from app.db import engine


def test_workspace(client):  # noqa: F811
    from test_api_postgres import PASSWORD

    from app.auth import PASSWORDS
    from app.db import Repository

    with engine().begin() as conn:
        repo = Repository(conn)
        admin = repo.insert(
            "accounts",
            login_name="test_" + uuid4().hex,
            role_code="admin",
            password_hash=PASSWORDS.hash(PASSWORD),
        )
        owner = repo.one("accounts", login_name="demo_patient")
        ids = [uuid4(), uuid4()]
        for uid, status in zip(ids, ["Processing", "Report Generated"], strict=True):
            conn.execute(
                text("""
                INSERT INTO opd.portal_records(id,patient_id,kind,reference,sample,recorded_at,status,document)
                VALUES (:id,:owner,'labs','test','synthetic',now(),:status,:pdf)
            """),
                dict(id=uid, owner=owner["id"], status=status, pdf=b"%PDF-test"),
            )
    auth = login(client, admin["login_name"])
    patient = login(client, "demo_patient")
    other = login(client, "demo_patient_b")
    base = PREFIX + "/admin"
    assert client.get(base, headers=patient).status_code == 403
    assert client.get(PREFIX + "/me/services/labs", headers=auth).status_code == 403
    assert client.get(PREFIX + "/queue", headers=auth).status_code == 403
    data = client.get(base, headers=auth).json()
    assert "password_hash" not in str(data)
    body = dict(
        login_name=admin["login_name"],
        role_code="admin",
        full_name="Test",
        contact="",
        enabled=False,
    )
    assert (
        client.put(base + "/accounts/" + str(admin["id"]), headers=auth, json=body).status_code
        == 409
    )
    body.update(
        login_name="test_" + uuid4().hex, role_code="nurse", password=PASSWORD, enabled=True
    )
    assert client.post(base + "/accounts", headers=patient, json=body).status_code == 403
    account = client.post(base + "/accounts", headers=auth, json=body).json()["id"]
    nurse = login(client, body["login_name"])
    body.pop("password")
    body.update(role_code="doctor", department_id=data["departments"][0]["id"])
    assert client.put(base + "/accounts/" + account, headers=auth, json=body).status_code == 200
    assert client.get(PREFIX + "/queue", headers=nurse).status_code == 401
    assert client.get(base, headers=auth).json()["events"][0]["target"] == account
    dept = client.post(
        base + "/departments", headers=auth, json={"department_name": uuid4().hex}
    ).json()["id"]
    assert (
        client.put(
            base + "/departments/" + dept, headers=auth, json={"department_name": uuid4().hex}
        ).status_code
        == 200
    )
    body.update(department_id=dept, enabled=False)
    assert client.put(base + "/accounts/" + account, headers=auth, json=body).status_code == 200
    assert (
        client.post(
            PREFIX + "/auth/login", json={"login_name": body["login_name"], "password": PASSWORD}
        ).status_code
        == 401
    )
    body.update(role_code="nurse", enabled=True)
    assert client.put(base + "/accounts/" + account, headers=auth, json=body).status_code == 200
    assert (
        client.get(PREFIX + "/queue", headers=login(client, body["login_name"])).status_code == 200
    )
    labs = PREFIX + "/me/services/labs"
    assert len(client.get(labs, headers=patient).json()) >= 2
    assert not client.get(labs, headers=other).json()
    docs = PREFIX + "/me/documents/"
    assert client.get(docs + str(ids[0]), headers=patient).status_code == 404
    assert client.get(docs + str(ids[1]), headers=other).status_code == 404
    assert client.get(docs + str(ids[1]), headers=patient).content == b"%PDF-test"
    for kind in ("prescriptions", "referrals", "appointments", "pharmacy", "medicines"):
        uid = uuid4()
        with engine().begin() as conn:
            conn.execute(
                text("""INSERT INTO opd.portal_records(id,patient_id,kind,reference,recorded_at,document)
                VALUES (:id,:owner,:kind,'test',now(),:pdf)"""),
                dict(id=uid, owner=owner["id"], kind=kind, pdf=b"%PDF-test"),
            )
        endpoint = PREFIX + "/me/services/" + kind
        assert client.get(endpoint, headers=patient).json()[0]["id"] == str(uid)
        assert not client.get(endpoint, headers=other).json()
        assert client.get(docs + str(uid), headers=patient).status_code == (
            200 if kind in ("prescriptions", "referrals") else 404
        )
    for enabled in (False, True):
        assert (
            client.put(
                base + "/permissions/patient/download", headers=auth, json={"allowed": enabled}
            ).status_code
            == 204
        )
        if not enabled:
            assert (
                client.get(docs + str(ids[1]), headers=login(client, "demo_patient")).status_code
                == 403
            )
