"""Messaging: loopholes closed, requests/block/report, encrypted files, live delivery."""
from datetime import datetime, timedelta

import pytest

from app.infrastructure import chat_files
from app.infrastructure.orm import (
    ApplicationORM,
    ChatAttachmentORM,
    ChatGroupORM,
    ChatMessageORM,
    GroupParticipantORM,
    NotificationORM,
    UserORM,
)
from app.presentation.routers import chat as chat_router

PW = "password123"
STUDENT = "amina@makerere.ac.ug"
SEEKER = "brian@example.com"
EMPLOYER = "hiring@lumenlabs.example"
ADMIN = "office@makerere.ac.ug"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n%%EOF"


@pytest.fixture(autouse=True)
def _storage(tmp_path):
    store = chat_files.LocalStorage(str(tmp_path / "blobs"))
    chat_files.set_storage(store)
    chat_router.rate_limiter.hits.clear()
    yield store
    chat_files.set_storage(None)


def _h(client, email):
    r = client.post("/auth/login", json={"username": email, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _ids(session):
    return {u.email: u.id for u in session.query(UserORM).all()}


def _dm(client, h, to, text="Hello", **extra):
    return client.post("/chat/direct", json={"recipient_id": to, "content": text, **extra}, headers=h)


def test_message_validation_and_spoofing(client, session):
    st, ids = _h(client, STUDENT), _ids(session)
    admin_id = ids[ADMIN]
    assert _dm(client, st, admin_id, "   ").status_code == 422
    assert _dm(client, st, admin_id, "x" * 4001).status_code == 422
    assert _dm(client, st, admin_id, "You are suspended", type="system").status_code == 422
    assert _dm(client, st, admin_id, "javascript:alert(1)", type="file").status_code == 422  # needs a real attachment
    assert _dm(client, st, "nobody-here").status_code == 404
    assert _dm(client, st, ids[STUDENT]).status_code == 422
    r = _dm(client, st, admin_id, "Hi office")
    assert r.status_code == 200 and r.json()["request"] is False  # placement office: always reachable


def test_rate_limit(client, session):
    st, ids = _h(client, STUDENT), _ids(session)
    codes = [_dm(client, st, ids[ADMIN], f"m{i}").status_code for i in range(22)]
    assert codes.count(200) == 20 and codes[-1] == 429


def test_requests_accept_decline_and_block(client, session):
    st, seeker, ids = _h(client, STUDENT), _h(client, SEEKER), _ids(session)
    # Strangers: first message is a request, capped until accepted.
    r = _dm(client, seeker, ids[STUDENT], "Hi, can we talk?")
    assert r.status_code == 200 and r.json()["request"] is True
    tid = r.json()["thread_id"]
    _dm(client, seeker, ids[STUDENT], "2")
    _dm(client, seeker, ids[STUDENT], "3")
    assert _dm(client, seeker, ids[STUDENT], "4").status_code == 429
    t = next(x for x in client.get("/chat/threads", headers=st).json()["threads"] if x["id"] == tid)
    assert t["request"] == {"from_me": False} and t["unread_count"] == 3
    # Opening a request doesn't show 'read' to the sender.
    client.post(f"/chat/threads/{tid}/read", headers=st)
    msgs = client.get(f"/chat/threads/{tid}/messages", headers=seeker).json()["messages"]
    assert msgs[-1]["status"] == "delivered"
    # Decline: it disappears for her, and he can't write any more.
    assert client.post(f"/chat/requests/{tid}/decline", headers=st).status_code == 200
    assert all(x["id"] != tid for x in client.get("/chat/threads", headers=st).json()["threads"])
    assert _dm(client, seeker, ids[STUDENT], "again?").status_code == 403
    # She can still choose to write back, which re-opens it.
    assert _dm(client, st, ids[SEEKER], "Sorry, what is it about?").status_code == 200
    # Block works both ways for DMs.
    assert client.post("/chat/blocks", json={"user_id": ids[SEEKER]}, headers=st).status_code == 200
    assert _dm(client, seeker, ids[STUDENT], "hello?").status_code == 403
    r = _dm(client, st, ids[SEEKER], "hi")
    assert r.status_code == 403 and "Unblock" in r.json()["detail"]
    assert client.post("/chat/blocks", json={"user_id": ids[ADMIN]}, headers=st).status_code == 409
    client.delete(f"/chat/blocks/{ids[SEEKER]}", headers=st)
    assert _dm(client, st, ids[SEEKER], "unblocked").status_code == 200


def test_employer_and_applicant_are_linked_not_requests(client, session):
    emp, ids = _h(client, EMPLOYER), _ids(session)
    session.add(ApplicationORM(id="app-chat", user_id=ids[STUDENT], placement_id="p13", status="Submitted",
                               statement="hi", created_at="2026-12-01T00:00:00"))
    session.commit()
    r = _dm(client, emp, ids[STUDENT], "Thanks for applying!")
    assert r.json()["request"] is False
    contacts = client.get("/chat/contacts", headers=emp).json()["contacts"]
    amina = next(c for c in contacts if c["id"] == ids[STUDENT])
    assert amina["context"].startswith(("Applied to", "Recent chat"))


def test_contacts_are_not_a_directory(client, session):
    st, ids = _h(client, STUDENT), _ids(session)
    contacts = client.get("/chat/contacts", headers=st).json()["contacts"]
    assert {c["role"] for c in contacts} <= {"admin", "employer"}  # office + employers she applied to
    assert all(c["id"] != ids[SEEKER] for c in contacts)
    found = client.get("/chat/contacts?q=bri", headers=st).json()["contacts"]
    assert any(c["id"] == ids[SEEKER] and c["needs_request"] for c in found)
    assert client.get("/chat/contacts?q=br", headers=st).json()["contacts"] == [] or all(
        c["id"] != ids[SEEKER] for c in client.get("/chat/contacts?q=br", headers=st).json()["contacts"])


def test_edit_delete_reply_and_admin_cannot_rewrite(client, session):
    st, adm, seeker, ids = _h(client, STUDENT), _h(client, ADMIN), _h(client, SEEKER), _ids(session)
    m = _dm(client, st, ids[ADMIN], "I accept the offer").json()["message"]
    assert client.patch(f"/chat/messages/{m['id']}", json={"content": "I decline"}, headers=adm).status_code == 403
    r = client.patch(f"/chat/messages/{m['id']}", json={"content": "I accept the offer!"}, headers=st)
    assert r.status_code == 200 and r.json()["message"]["is_edited"]
    # Edit window
    session.query(ChatMessageORM).filter_by(id=m["id"]).update({"created_at": (datetime.utcnow() - timedelta(minutes=20)).isoformat()})
    session.commit()
    assert client.patch(f"/chat/messages/{m['id']}", json={"content": "late"}, headers=st).status_code == 409
    # Replies stay inside their conversation
    other = _dm(client, seeker, ids[STUDENT], "hey").json()
    assert _dm(client, st, ids[ADMIN], "quote", reply_to_id=other["message"]["id"]).status_code == 422
    rr = _dm(client, st, ids[ADMIN], "quoting myself", reply_to_id=m["id"])
    assert rr.status_code == 200 and rr.json()["message"]["reply_to"]["preview"] == "I accept the offer!"
    # Delete for everyone leaves a placeholder; deleted messages can't be edited
    assert client.delete(f"/chat/messages/{m['id']}", headers=st).status_code == 200
    tid = rr.json()["thread_id"]
    msgs = client.get(f"/chat/threads/{tid}/messages", headers=adm).json()["messages"]
    gone = next(x for x in msgs if x["id"] == m["id"])
    assert gone["type"] == "deleted" and gone["content"] == ""
    assert client.patch(f"/chat/messages/{m['id']}", json={"content": "back"}, headers=st).status_code == 409
    # Strangers can't touch messages in conversations they're not part of
    assert client.delete(f"/chat/messages/{rr.json()['message']['id']}", headers=seeker).status_code == 404


def _group(session, ids, *, members):
    g = ChatGroupORM(id="g1", name="Design club", type="student", created_by=ids[ADMIN], created_at="2026-12-01", updated_at="2026-12-01", is_active=True)
    session.add(g)
    for i, (email, role) in enumerate(members):
        session.add(GroupParticipantORM(id=f"gp{i}", group_id="g1", user_id=ids[email], role=role, joined_at=f"2026-12-0{i + 1}"))
    session.commit()


def test_channel_privacy_roles_and_mentions(client, session):
    ids = _ids(session)
    _group(session, ids, members=[(STUDENT, "owner"), (SEEKER, "admin")])
    st, seeker, emp = _h(client, STUDENT), _h(client, SEEKER), _h(client, EMPLOYER)
    assert client.get("/chat/groups/g1/members", headers=emp).status_code == 404  # not a member
    assert client.get("/chat/groups/g1/messages", headers=emp).status_code == 404
    # A channel admin can't make themselves owner or add owners/admins
    assert client.patch(f"/chat/groups/g1/members/{ids[SEEKER]}", json={"role": "admin"}, headers=seeker).status_code == 403
    assert client.post("/chat/groups/g1/members", json={"user_id": ids[EMPLOYER], "role": "owner"}, headers=seeker).status_code == 422
    assert client.post("/chat/groups/g1/members", json={"user_id": ids[EMPLOYER], "role": "admin"}, headers=seeker).status_code == 403
    assert client.post("/chat/groups/g1/members", json={"user_id": ids[EMPLOYER]}, headers=seeker).status_code == 200
    # @mentions notify and are counted
    text = f"@[Brian]({ids[SEEKER]}) can you share the slides?"
    r = client.post("/chat/threads/g1/messages", json={"content": text}, headers=st)
    assert r.status_code == 200 and r.json()["message"]["mentions"] == [ids[SEEKER]]
    t = next(x for x in client.get("/chat/threads", headers=seeker).json()["threads"] if x["id"] == "g1")
    assert t["mention_count"] == 1 and t["unread_count"] >= 1
    session.expire_all()
    assert session.query(NotificationORM).filter_by(user_id=ids[SEEKER], kind="message").count() == 1
    # Channel admins can moderate (remove) messages; owner leaving hands over to an admin
    mid = r.json()["message"]["id"]
    assert client.delete(f"/chat/messages/{mid}", headers=seeker).status_code == 200
    assert client.post("/chat/groups/g1/leave", headers=st).status_code == 200
    session.expire_all()
    assert session.query(GroupParticipantORM).filter_by(group_id="g1", user_id=ids[SEEKER]).first().role == "owner"


def test_reactions_search_and_receipts(client, session):
    st, adm, ids = _h(client, STUDENT), _h(client, ADMIN), _ids(session)
    r = _dm(client, st, ids[ADMIN], "Where do I submit the logbook?")
    mid, tid = r.json()["message"]["id"], r.json()["thread_id"]
    assert r.json()["message"]["status"] == "sent"
    client.get("/chat/threads", headers=adm)  # admin's device syncs -> delivered
    assert client.get(f"/chat/threads/{tid}/messages", headers=st).json()["messages"][-1]["status"] == "delivered"
    client.post(f"/chat/threads/{tid}/read", headers=adm)
    assert client.get(f"/chat/threads/{tid}/messages", headers=st).json()["messages"][-1]["status"] == "read"
    # Turning read receipts off hides blue ticks (both ways, like WhatsApp)
    client.patch("/chat/settings", json={"read_receipts": False}, headers=adm)
    assert client.get(f"/chat/threads/{tid}/messages", headers=st).json()["messages"][-1]["status"] == "delivered"
    # Reactions: one per person, from the allowed set
    assert client.put(f"/chat/messages/{mid}/reaction", json={"emoji": "💩"}, headers=adm).status_code == 422
    client.put(f"/chat/messages/{mid}/reaction", json={"emoji": "👍"}, headers=adm)
    client.put(f"/chat/messages/{mid}/reaction", json={"emoji": "❤️"}, headers=adm)
    m = next(x for x in client.get(f"/chat/threads/{tid}/messages", headers=st).json()["messages"] if x["id"] == mid)
    assert m["reactions"] == [{"emoji": "❤️", "count": 1, "mine": False, "names": [m["reactions"][0]["names"][0]]}]
    # Search finds it for people in the chat only
    res = client.get("/chat/search?q=logbook", headers=adm).json()["results"]
    assert res and res[0]["message_id"] == mid and res[0]["thread_id"] == tid
    assert client.get("/chat/search?q=logbook", headers=_h(client, SEEKER)).json()["results"] == []
    around = client.get(f"/chat/threads/{tid}/messages?around={mid}", headers=adm).json()["messages"]
    assert any(x["id"] == mid for x in around)


def test_encrypted_attachments_only_for_the_conversation(client, session, _storage):
    st, adm, seeker, ids = _h(client, STUDENT), _h(client, ADMIN), _h(client, SEEKER), _ids(session)
    assert client.post("/chat/upload", files={"file": ("x.html", b"<script>", "text/html")}, data={"kind": "file"}, headers=st).status_code == 415
    assert client.post("/chat/upload", files={"file": ("fake.png", b"<svg/>", "image/png")}, data={"kind": "image"}, headers=st).status_code == 415
    up = client.post("/chat/upload", files={"file": ("photo.png", PNG, "image/png")}, data={"kind": "image"}, headers=st)
    assert up.status_code == 200, up.text
    att_id = up.json()["attachment_id"]
    # What's stored is ciphertext, not the image.
    row = session.get(ChatAttachmentORM, att_id)
    raw = _storage.get(row.storage_key)
    assert PNG not in raw and raw != PNG
    # Someone else can't send my file, and I can't send it as the wrong type.
    assert _dm(client, seeker, ids[ADMIN], "", type="image", attachment_id=att_id).status_code == 404
    assert _dm(client, st, ids[ADMIN], "", type="file", attachment_id=att_id).status_code == 422
    r = _dm(client, st, ids[ADMIN], "my badge", type="image", attachment_id=att_id)
    assert r.status_code == 200 and r.json()["message"]["attachment"]["url"] == f"/chat/attachments/{att_id}"
    # Members open it (decrypted); outsiders and logged-out people can't.
    ok = client.get(f"/chat/attachments/{att_id}", headers=adm)
    assert ok.status_code == 200 and ok.content == PNG and ok.headers["cache-control"] == "private, no-store"
    assert client.get(f"/chat/attachments/{att_id}", headers=seeker).status_code == 404
    assert client.get(f"/chat/attachments/{att_id}").status_code == 401
    # Can't reuse the same file in another chat
    assert _dm(client, st, ids[EMPLOYER], "", type="image", attachment_id=att_id).status_code == 409
    # Deleting the message deletes the file
    client.delete(f"/chat/messages/{r.json()['message']['id']}", headers=st)
    assert client.get(f"/chat/attachments/{att_id}", headers=adm).status_code == 404
    with pytest.raises(FileNotFoundError):
        _storage.get(row.storage_key)


def test_report_and_admin_review(client, session):
    st, seeker, adm, ids = _h(client, STUDENT), _h(client, SEEKER), _h(client, ADMIN), _ids(session)
    r = _dm(client, seeker, ids[STUDENT], "Send me 50,000 UGX to get the placement")
    mid = r.json()["message"]["id"]
    assert client.post(f"/chat/messages/{mid}/report", json={"reason": "scam"}, headers=seeker).status_code == 422  # own message
    assert client.post(f"/chat/messages/{mid}/report", json={"reason": "scam"}, headers=_h(client, EMPLOYER)).status_code == 404
    rep = client.post(f"/chat/messages/{mid}/report", json={"reason": "scam", "note": "asking for money", "block": True}, headers=st)
    assert rep.status_code == 200
    assert _dm(client, seeker, ids[STUDENT], "hello?").status_code == 403  # blocked as part of the report
    assert client.get("/chat/reports", headers=st).status_code == 403
    queue = client.get("/chat/reports", headers=adm).json()
    item = next(x for x in queue["reports"] if x["message_id"] == mid)
    assert item["snapshot"].startswith("Send me") and item["reason"] == "scam" and any(c["reported"] for c in item["context"])
    assert client.post(f"/chat/reports/{item['id']}/resolve", json={"action": "remove", "note": "Scam"}, headers=adm).status_code == 200
    session.expire_all()
    assert session.get(ChatMessageORM, mid).deleted_by == "admin"
    assert session.query(NotificationORM).filter_by(user_id=ids[STUDENT], title="We reviewed your report").count() == 1


def test_live_delivery_typing_and_presence(app, client, session, session_factory, monkeypatch):
    monkeypatch.setattr(chat_router, "SessionLocal", session_factory)
    ids = _ids(session)
    st_h, adm_h = _h(client, STUDENT), _h(client, ADMIN)
    tid = _dm(client, st_h, ids[ADMIN], "first").json()["thread_id"]
    st_token, adm_token = st_h["Authorization"].split()[1], adm_h["Authorization"].split()[1]

    with client.websocket_connect("/chat/ws") as bad:
        bad.send_json({"type": "auth", "token": "nope"})
        with pytest.raises(Exception):
            bad.receive_json()

    with client.websocket_connect("/chat/ws") as adm_ws, client.websocket_connect("/chat/ws") as st_ws:
        adm_ws.send_json({"type": "auth", "token": adm_token})
        assert adm_ws.receive_json()["type"] == "ready"
        st_ws.send_json({"type": "auth", "token": st_token})
        # admin learns the student came online
        ev = adm_ws.receive_json()
        assert ev["type"] == "presence" and ev["user_id"] == ids[STUDENT] and ev["online"] is True
        assert st_ws.receive_json()["type"] == "ready"

        st_ws.send_json({"type": "typing", "thread_id": tid})
        ev = adm_ws.receive_json()
        assert ev == {**ev, "type": "typing", "thread_id": tid, "user_id": ids[STUDENT]}

        r = _dm(client, st_h, ids[ADMIN], "live one")
        assert r.json()["message"]["status"] == "delivered"  # admin was online
        got = adm_ws.receive_json()
        assert got["type"] == "message.new" and got["message"]["content"] == "live one" and got["message"]["is_mine"] is False
        echo = st_ws.receive_json()
        assert echo["type"] == "message.new" and echo["message"]["is_mine"] is True

        client.post(f"/chat/threads/{tid}/read", headers=adm_h)
        receipt = st_ws.receive_json()
        assert receipt["type"] == "receipt" and receipt["kind"] == "read"
