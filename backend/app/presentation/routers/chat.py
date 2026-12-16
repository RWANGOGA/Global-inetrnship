"""Messaging: channels and direct chats, WhatsApp/Mattermost style.

What this module guarantees
- Only people in a conversation can read it, see its members, open its files,
  react, reply or report. Replies can only quote messages from the same
  conversation.
- Messages are validated (no empty or 4,000+ character text, no fake "system"
  messages, attachments must be the sender's own uploaded file) and rate
  limited.
- Strangers can write once: the chat lands in the recipient's *Requests*
  until accepted. Blocking stops direct messages both ways. Messages can be
  reported to the placement office, who can remove them.
- Senders can edit text for 15 minutes and delete for everyone for 48 hours;
  deleted messages leave a "This message was deleted" placeholder. Admins
  moderate by removing messages — they can never rewrite someone's words.
- Live delivery over one WebSocket per tab (see chat_hub), ✓ sent /
  ✓✓ delivered / read receipts, typing, online / last seen with privacy
  settings, reactions, @mentions, search.
"""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.application.chat import ChatService
from app.application.notifications import NotificationService
from app.application.ports import TranslationClient, UserRepository
from app.core.security import decode_access_token
from app.core.uploads import safe_filename
from app.domain.entities import GroupType, User
from app.infrastructure import chat_files
from app.infrastructure.db import SessionLocal, get_session
from app.infrastructure.orm import (
    ApplicationORM,
    ChatAttachmentORM,
    ChatBlockORM,
    ChatGroupORM,
    ChatMessageORM,
    ChatReactionORM,
    ChatReportORM,
    DirectChatORM,
    GroupParticipantORM,
    JobApplicationORM,
    JobORM,
    PlacementORM,
    UserChatSettingsORM,
    UserORM,
)
from app.infrastructure.repositories import (
    SqlAlchemyChatGroupRepository,
    SqlAlchemyChatMessageRepository,
    SqlAlchemyDirectChatRepository,
    SqlAlchemyGroupParticipantRepository,
    SqlAlchemyUserChatSettingsRepository,
)
from app.presentation.chat_hub import hub
from app.presentation.deps import get_current_user, get_translation_client, get_user_repository, require_roles

router = APIRouter(prefix="/chat", tags=["chat"])

MAX_TEXT = 4000
MAX_CAPTION = 1000
EDIT_WINDOW = timedelta(minutes=15)
DELETE_WINDOW = timedelta(hours=48)
REQUEST_MESSAGE_LIMIT = 3
MAX_FILE_BYTES = 10 * 1024 * 1024
REACTIONS = ("👍", "❤️", "😂", "😮", "😢", "🙏", "🎉", "✅")
RECEIPT_GROUP_LIMIT = 50  # beyond this, group read ticks are not computed/pushed
MENTION = re.compile(r"@\[([^\]\n]{1,80})\]\(([A-Za-z0-9_\-]{1,64})\)")

# ---------------------------------------------------------------- helpers

def _now() -> str:
    return datetime.utcnow().isoformat()


def _parse(ts: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(ts) if ts else None
    except ValueError:
        return None


def _initials(name: str) -> str:
    parts = [p for p in (name or "").split() if p]
    if not parts:
        return "··"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def _names(session: Session, ids: set[str]) -> dict[str, str]:
    if not ids:
        return {}
    return {u.id: (u.name or u.email or "Member") for u in session.query(UserORM).filter(UserORM.id.in_(list(ids))).all()}


def _active_user(session: Session, user_id: str) -> UserORM | None:
    u = session.get(UserORM, user_id)
    if u is None or not u.is_active or getattr(u, "deleted", False):
        return None
    return u


def _settings(session: Session, user_id: str) -> UserChatSettingsORM:
    row = session.get(UserChatSettingsORM, user_id)
    if row is None:
        row = UserChatSettingsORM(user_id=user_id, created_at=_now(), updated_at=_now())
        session.add(row)
        session.flush()
    return row


class _RateLimiter:
    """At most ``limit`` messages per ``window`` seconds per user (in-process)."""

    def __init__(self, limit: int = 20, window: float = 30.0):
        self.limit, self.window = limit, window
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, user_id: str) -> None:
        now = time.monotonic()
        q = self.hits[user_id]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(429, "You're sending messages too fast. Wait a few seconds.")
        q.append(now)


rate_limiter = _RateLimiter()


# ---------------------------------------------------------------- conversations

class _Viewer:
    """The bits of a user that rendering a message needs."""

    def __init__(self, id: str, role: str = "member", name: str = "", email: str = "", org_id: str | None = None):
        self.id, self.role, self.name, self.email, self.org_id = id, role, name, email, org_id


def _viewer(u: UserORM) -> _Viewer:
    return _Viewer(u.id, u.role or "", u.name or "", u.email or "", u.org_id)


class Conv:
    """A resolved conversation the current user belongs to."""

    def __init__(self, kind: str, row, me: str, other_id: str | None = None):
        self.kind = kind  # "group" | "direct"
        self.row = row
        self.me = me
        self.other_id = other_id

    @property
    def id(self) -> str:
        return self.row.id

    @property
    def key(self) -> str:
        return self.row.id if self.kind == "group" else f"dm:{self.row.id}"

    def message_filter(self):
        if self.kind == "group":
            return ChatMessageORM.group_id == self.row.id
        a, b = self.row.user1_id, self.row.user2_id
        return and_(
            ChatMessageORM.group_id.is_(None),
            or_(
                and_(ChatMessageORM.sender_id == a, ChatMessageORM.recipient_id == b),
                and_(ChatMessageORM.sender_id == b, ChatMessageORM.recipient_id == a),
            ),
        )

    def member_ids(self, session: Session) -> list[str]:
        if self.kind == "direct":
            return [self.row.user1_id, self.row.user2_id]
        return [p.user_id for p in session.query(GroupParticipantORM).filter_by(group_id=self.row.id).all()]


def _direct_between(session: Session, a: str, b: str) -> DirectChatORM | None:
    return (
        session.query(DirectChatORM)
        .filter(or_(and_(DirectChatORM.user1_id == a, DirectChatORM.user2_id == b),
                    and_(DirectChatORM.user1_id == b, DirectChatORM.user2_id == a)))
        .first()
    )


def _side(dc: DirectChatORM, user_id: str) -> str:
    return "user1" if dc.user1_id == user_id else "user2"


def _other_side(dc: DirectChatORM, user_id: str) -> str:
    return "user2" if dc.user1_id == user_id else "user1"


def _conv(session: Session, user: User, thread_id: str, *, admin_ok: bool = True) -> Conv:
    """The conversation ``thread_id`` (a group id or a direct chat id) — 404 unless the user is in it."""
    group = session.get(ChatGroupORM, thread_id)
    if group is not None and group.is_active:
        member = session.query(GroupParticipantORM).filter_by(group_id=group.id, user_id=user.id).first()
        if member is None and not (admin_ok and user.role == "admin"):
            raise HTTPException(404, "Conversation not found")
        return Conv("group", group, user.id)
    dc = session.get(DirectChatORM, thread_id)
    if dc is not None and user.id in (dc.user1_id, dc.user2_id):
        return Conv("direct", dc, user.id, dc.user2_id if dc.user1_id == user.id else dc.user1_id)
    raise HTTPException(404, "Conversation not found")


def _conv_of_message(session: Session, user: User, msg: ChatMessageORM) -> Conv:
    if msg.group_id:
        return _conv(session, user, msg.group_id)
    if user.id not in (msg.sender_id, msg.recipient_id):
        raise HTTPException(404, "Message not found")
    dc = _direct_between(session, msg.sender_id, msg.recipient_id or "")
    if dc is None:
        raise HTTPException(404, "Message not found")
    return Conv("direct", dc, user.id, dc.user2_id if dc.user1_id == user.id else dc.user1_id)


def _blocked_pair(session: Session, a: str, b: str) -> ChatBlockORM | None:
    return (
        session.query(ChatBlockORM)
        .filter(or_(and_(ChatBlockORM.blocker_id == a, ChatBlockORM.blocked_id == b),
                    and_(ChatBlockORM.blocker_id == b, ChatBlockORM.blocked_id == a)))
        .first()
    )


def _blocked_ids(session: Session, me: str) -> tuple[set[str], set[str]]:
    """(people I blocked, people who blocked me)."""
    mine = {b.blocked_id for b in session.query(ChatBlockORM).filter_by(blocker_id=me).all()}
    theirs = {b.blocker_id for b in session.query(ChatBlockORM).filter_by(blocked_id=me).all()}
    return mine, theirs


def _context(session: Session, me: UserORM | User, other: UserORM) -> str:
    """Why these two may talk without a request ('' when they're strangers)."""
    if me.role == "admin" or other.role == "admin":
        return "Placement office"
    if me.role == "employer" and other.role == "employer" and me.org_id and me.org_id == other.org_id:
        return "Your team"
    emp, cand = (me, other) if me.role == "employer" else (other, me) if other.role == "employer" else (None, None)
    if emp is not None and emp.org_id:
        p = (
            session.query(PlacementORM.title)
            .join(ApplicationORM, ApplicationORM.placement_id == PlacementORM.id)
            .filter(PlacementORM.org_id == emp.org_id, ApplicationORM.user_id == cand.id)
            .first()
        )
        if p:
            return f"Applied to {p[0]}"
        j = (
            session.query(JobORM.title)
            .join(JobApplicationORM, JobApplicationORM.job_id == JobORM.id)
            .filter(JobORM.org_id == emp.org_id, JobApplicationORM.user_id == cand.id)
            .first()
        )
        if j:
            return f"Applied to {j[0]}"
    return ""


# ---------------------------------------------------------------- serialisation

def _attachment_out(att: ChatAttachmentORM | None) -> dict | None:
    if att is None or att.deleted_at:
        return None
    return {
        "id": att.id,
        "kind": att.kind,
        "file_name": att.file_name,
        "content_type": att.content_type,
        "size_bytes": att.size_bytes,
        "url": f"/chat/attachments/{att.id}",
    }


def _preview(msg: ChatMessageORM | None) -> str:
    if msg is None:
        return ""
    if msg.deleted_at:
        return "This message was deleted"
    if msg.type == "voice":
        return "🎤 Voice message"
    if msg.type == "image":
        return "📷 Photo" + (f": {msg.content}" if msg.content else "")
    if msg.type == "file":
        return f"📄 {msg.file_name or 'File'}"
    return MENTION.sub(lambda m: f"@{m.group(1)}", msg.content or "")[:140]


class _Receipts:
    """Who has received / read up to when, for computing a message's ticks."""

    def __init__(self, session: Session, conv: Conv):
        self.conv = conv
        self.read: list[str] = []
        self.delivered: list[str] = []
        self.enabled = True
        me = conv.me
        if conv.kind == "direct":
            dc = conv.row
            other = _other_side(dc, me)
            mine = _settings(session, me)
            theirs = _settings(session, conv.other_id) if conv.other_id else None
            # Like WhatsApp: read receipts only when both people share them, and never for pending requests.
            self.enabled = bool(mine.read_receipts and (theirs.read_receipts if theirs else True) and dc.status == "active")
            self.read = [getattr(dc, f"{other}_last_read_at") or ""]
            self.delivered = [max(getattr(dc, f"{other}_delivered_at") or "", self.read[0])]
        else:
            parts = session.query(GroupParticipantORM).filter(
                GroupParticipantORM.group_id == conv.id, GroupParticipantORM.user_id != me
            ).all()
            if len(parts) > RECEIPT_GROUP_LIMIT:
                parts = []  # big channels show ✓ only, like large broadcast lists
            self.read = [p.last_read_at or "" for p in parts]
            self.delivered = [max(p.last_delivered_at or "", p.last_read_at or "") for p in parts]

    def status(self, created_at: str) -> str:
        if not self.delivered:
            return "sent"
        if self.enabled and min(self.read) >= created_at:
            return "read"
        if min(self.delivered) >= created_at:
            return "delivered"
        return "sent"


def _out(
    session: Session,
    msg: ChatMessageORM,
    me: User,
    *,
    names: dict[str, str],
    receipts: Optional[_Receipts] = None,
    reactions: Optional[dict[str, list[ChatReactionORM]]] = None,
    replies: Optional[dict[str, ChatMessageORM]] = None,
    attachments: Optional[dict[str, ChatAttachmentORM]] = None,
    translated: Optional[str] = None,
    thread_id: Optional[str] = None,
) -> dict:
    deleted = bool(msg.deleted_at)
    mine = msg.sender_id == me.id
    created = _parse(msg.created_at) or datetime.utcnow()
    age = datetime.utcnow() - created
    reply = None
    if msg.reply_to_id:
        r = (replies or {}).get(msg.reply_to_id) or session.get(ChatMessageORM, msg.reply_to_id)
        if r is not None:
            reply = {"id": r.id, "sender_id": r.sender_id, "sender_name": names.get(r.sender_id) or _names(session, {r.sender_id}).get(r.sender_id, "Member"),
                     "type": "deleted" if r.deleted_at else r.type, "preview": _preview(r)}
    rx = (reactions or {}).get(msg.id)
    if rx is None and reactions is None:
        rx = session.query(ChatReactionORM).filter_by(message_id=msg.id).all()
    grouped: dict[str, list[str]] = defaultdict(list)
    for r in rx or []:
        grouped[r.emoji].append(r.user_id)
    att = None
    if msg.attachment_id and not deleted:
        a = (attachments or {}).get(msg.attachment_id) or session.get(ChatAttachmentORM, msg.attachment_id)
        att = _attachment_out(a)
    legacy_url = msg.content if (not msg.attachment_id and msg.type in ("image", "file", "voice") and (msg.content or "").startswith("/chat/files/")) else ""
    content = "" if deleted else ("" if legacy_url else msg.content or "")
    return {
        "id": msg.id,
        "thread_id": thread_id or msg.group_id,
        "group_id": msg.group_id,
        "recipient_id": msg.recipient_id,
        "sender_id": msg.sender_id,
        "sender_name": names.get(msg.sender_id, "Member"),
        "type": "deleted" if deleted else msg.type,
        "content": content,
        "translated_content": None if deleted else translated,
        "original_language": msg.original_language,
        "attachment": att,
        "legacy_file_url": legacy_url or None,
        "file_name": msg.file_name,
        "file_size": msg.file_size,
        "mime_type": msg.mime_type,
        "duration_seconds": msg.duration_seconds,
        "waveform_data": msg.waveform_data,
        "created_at": msg.created_at,
        "updated_at": msg.updated_at,
        "deleted_at": msg.deleted_at,
        "deleted_by": msg.deleted_by or ("sender" if deleted else ""),
        "is_edited": bool(msg.is_edited) and not deleted,
        "reply_to_id": msg.reply_to_id,
        "reply_to": reply,
        "mentions": list(msg.mentions or []),
        "mentions_me": me.id in (msg.mentions or []),
        "reactions": [
            {"emoji": e, "count": len(u), "mine": me.id in u, "names": [names.get(x) or "Member" for x in u][:10]}
            for e, u in grouped.items()
        ],
        "is_mine": mine,
        "status": (receipts.status(msg.created_at) if receipts else "sent") if mine else None,
        "read": (receipts.status(msg.created_at) == "read") if (mine and receipts) else False,
        "can_edit": mine and not deleted and msg.type == "text" and age <= EDIT_WINDOW,
        "can_delete": not deleted and ((mine and age <= DELETE_WINDOW) or me.role == "admin"),
    }


def _publish_message(session: Session, conv: Conv, msg: ChatMessageORM, event: str = "message.new") -> None:
    """Push a message (new or changed) to everyone in the conversation who is online,
    each with their own view of it (ticks, 'mine', mentions)."""
    members = conv.member_ids(session)
    online = [m for m in members if hub.online(m)]
    if not online:
        return
    names = _names(session, {msg.sender_id} | ({msg.recipient_id} if msg.recipient_id else set()))
    for uid in online:
        viewer = _Viewer(uid)
        view_conv = Conv(conv.kind, conv.row, uid, None)
        if conv.kind == "direct":
            view_conv.other_id = conv.row.user2_id if conv.row.user1_id == uid else conv.row.user1_id
        receipts = _Receipts(session, view_conv) if uid == msg.sender_id else None
        hub.publish([uid], {"type": event, "thread_id": conv.id, "message": _out(session, msg, viewer, names=names, receipts=receipts, thread_id=conv.id)})


def _publish_receipt(session: Session, conv: Conv, reader: str, kind: str) -> None:
    """Tell the other people in a conversation that ``reader`` received/read up to now."""
    if conv.kind == "group":
        members = conv.member_ids(session)
        if len(members) > RECEIPT_GROUP_LIMIT:
            return
        others = [m for m in members if m != reader]
    else:
        if conv.row.status != "active":
            return
        others = [conv.row.user2_id if conv.row.user1_id == reader else conv.row.user1_id]
        if kind == "read":
            if not (_settings(session, reader).read_receipts and _settings(session, others[0]).read_receipts):
                kind = "delivered"
    hub.publish(others, {"type": "receipt", "thread_id": conv.id, "user_id": reader, "kind": kind})


def _mark_delivered_everywhere(session: Session, user_id: str) -> None:
    """The user's device just synced: everything sent to them so far is delivered."""
    now = _now()
    session.query(GroupParticipantORM).filter(GroupParticipantORM.user_id == user_id).update(
        {GroupParticipantORM.last_delivered_at: now}, synchronize_session=False
    )
    session.query(DirectChatORM).filter(DirectChatORM.user1_id == user_id).update(
        {DirectChatORM.user1_delivered_at: now}, synchronize_session=False
    )
    session.query(DirectChatORM).filter(DirectChatORM.user2_id == user_id).update(
        {DirectChatORM.user2_delivered_at: now}, synchronize_session=False
    )
    session.commit()


# ---------------------------------------------------------------- service (groups, auto-join)

def get_chat_service(
    session: Session = Depends(get_session),
    translator: TranslationClient = Depends(get_translation_client),
) -> ChatService:
    return ChatService(
        groups=SqlAlchemyChatGroupRepository(session),
        participants=SqlAlchemyGroupParticipantRepository(session),
        messages=SqlAlchemyChatMessageRepository(session),
        direct_chats=SqlAlchemyDirectChatRepository(session),
        settings_repo=SqlAlchemyUserChatSettingsRepository(session),
        translator=translator,
    )


# ---------------------------------------------------------------- WebSocket

def _presence_targets(session: Session, user_id: str) -> list[str]:
    """People who see this user's online status: their direct-chat partners (not blocked)."""
    rows = session.query(DirectChatORM).filter(or_(DirectChatORM.user1_id == user_id, DirectChatORM.user2_id == user_id)).all()
    mine, theirs = _blocked_ids(session, user_id)
    out = []
    for dc in rows:
        other = dc.user2_id if dc.user1_id == user_id else dc.user1_id
        if other not in mine and other not in theirs and dc.status == "active":
            out.append(other)
    return out


def _presence_event(session: Session, user_id: str, online: bool) -> dict:
    s = _settings(session, user_id)
    return {"type": "presence", "user_id": user_id, "online": online,
            "last_seen": s.last_seen_at if (s.show_last_seen and not online) else None}


_typing_cache: dict[tuple[str, str], tuple[float, list[str]]] = {}


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Live events. The token is sent as the first message, never in the URL
    (URLs end up in server and proxy logs):  {"type": "auth", "token": "..."}"""
    await websocket.accept()
    try:
        first = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        token = first.get("token") if isinstance(first, dict) and first.get("type") == "auth" else None
        payload = decode_access_token(token or "")
        user_id = payload["sub"]
        from app.application.sessions import is_revoked

        with SessionLocal() as check:
            if is_revoked(check, payload) or _active_user(check, user_id) is None:
                raise ValueError("signed out")
    except Exception:
        await websocket.close(code=4001, reason="Invalid token")
        return

    came_online = hub.add(user_id, websocket)
    with SessionLocal() as s:
        _mark_delivered_everywhere(s, user_id)
        if came_online:
            targets = _presence_targets(s, user_id)
            event = _presence_event(s, user_id, True)
            s.commit()
            await hub.send(targets, event)
    await websocket.send_json({"type": "ready", "user_id": user_id})

    try:
        while True:
            data = await websocket.receive_json()
            kind = data.get("type") if isinstance(data, dict) else None
            if kind == "ping":
                await websocket.send_json({"type": "pong"})
            elif kind == "typing":
                thread_id = str(data.get("thread_id") or "")[:64]
                key = (user_id, thread_id)
                cached = _typing_cache.get(key)
                if cached is None or time.monotonic() - cached[0] > 60:
                    with SessionLocal() as s:
                        try:
                            me = s.get(UserORM, user_id)
                            conv = _conv(s, _viewer(me), thread_id, admin_ok=False)
                            members = conv.member_ids(s)
                            if conv.kind == "direct" and (conv.row.status != "active" or _blocked_pair(s, user_id, conv.other_id or "")):
                                members = []
                        except HTTPException:
                            members = []
                    cached = (time.monotonic(), [m for m in members if m != user_id][:RECEIPT_GROUP_LIMIT])
                    _typing_cache[key] = cached
                await hub.send(cached[1], {"type": "typing", "thread_id": thread_id, "user_id": user_id,
                                           "state": "recording" if data.get("recording") else "typing"})
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        went_offline = hub.remove(user_id, websocket)
        if went_offline:
            with SessionLocal() as s:
                st = _settings(s, user_id)
                st.last_seen_at = _now()
                s.commit()
                targets = _presence_targets(s, user_id)
                event = _presence_event(s, user_id, False)
            await hub.send(targets, event)


@router.get("/presence")
def presence(
    ids: str = Query(..., description="comma-separated user ids"),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Online / last seen. Like WhatsApp: if you hide your last seen, you can't see others'."""
    mine_blocked, blocked_me = _blocked_ids(session, current_user.id)
    my_settings = _settings(session, current_user.id)
    out = []
    for uid in [i for i in ids.split(",") if i][:50]:
        if uid in mine_blocked or uid in blocked_me or _active_user(session, uid) is None:
            out.append({"user_id": uid, "online": False, "last_seen": None})
            continue
        s = _settings(session, uid)
        show = s.show_last_seen and my_settings.show_last_seen
        out.append({"user_id": uid, "online": hub.online(uid) and show, "last_seen": s.last_seen_at if show else None})
    session.commit()
    return {"presence": out}


# ---------------------------------------------------------------- schemas

class GroupCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    type: str
    description: str = Field("", max_length=500)
    placement_id: Optional[str] = None
    org_id: Optional[str] = None
    member_ids: list[str] = []


class GroupUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=80)
    description: Optional[str] = Field(None, max_length=500)


class MemberAdd(BaseModel):
    user_id: str
    role: Literal["member", "admin"] = "member"


class MemberUpdate(BaseModel):
    role: Literal["member", "admin"]


class OwnerTransfer(BaseModel):
    user_id: str


class MessageIn(BaseModel):
    content: str = Field("", max_length=MAX_TEXT)
    type: Literal["text", "voice", "image", "file"] = "text"
    attachment_id: Optional[str] = None
    reply_to_id: Optional[str] = None
    duration_seconds: Optional[int] = Field(None, ge=0, le=900)
    waveform_data: Optional[str] = Field(None, max_length=2000)


class DirectMessageIn(MessageIn):
    recipient_id: str


class MessageEdit(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_TEXT)


class ReactionIn(BaseModel):
    emoji: str


class ReportIn(BaseModel):
    reason: Literal["spam", "harassment", "scam", "inappropriate", "other"] = "other"
    note: str = Field("", max_length=1000)
    block: bool = False


class ResolveIn(BaseModel):
    action: Literal["remove", "dismiss"]
    note: str = Field("", max_length=1000)


class BlockIn(BaseModel):
    user_id: str


class SettingsUpdate(BaseModel):
    preferred_language: Optional[str] = Field(None, min_length=2, max_length=2)
    auto_translate: Optional[bool] = None
    show_original: Optional[bool] = None
    notification_sound: Optional[bool] = None
    desktop_notifications: Optional[bool] = None
    theme: Optional[Literal["light", "dark"]] = None
    font_size: Optional[int] = Field(None, ge=11, le=22)
    show_last_seen: Optional[bool] = None
    read_receipts: Optional[bool] = None


# ---------------------------------------------------------------- channels (groups)

def _participant(session: Session, group_id: str, user_id: str) -> GroupParticipantORM | None:
    return session.query(GroupParticipantORM).filter_by(group_id=group_id, user_id=user_id).first()


def _require_group(session: Session, group_id: str) -> ChatGroupORM:
    g = session.get(ChatGroupORM, group_id)
    if g is None or not g.is_active:
        raise HTTPException(404, "Channel not found")
    return g


def _can_manage(me: GroupParticipantORM | None, user: User) -> bool:
    return user.role == "admin" or (me is not None and me.role in ("owner", "admin"))


def _is_owner(me: GroupParticipantORM | None, user: User) -> bool:
    return user.role == "admin" or (me is not None and me.role == "owner")


def _system_message(session: Session, group_id: str, actor: str, text: str) -> None:
    session.add(ChatMessageORM(id=f"msg_{uuid.uuid4().hex[:12]}", group_id=group_id, sender_id=actor, type="system",
                               content=text[:300], created_at=_now(), translations={}, mentions=[]))


@router.post("/groups", response_model=dict)
def create_group(
    payload: GroupCreate,
    service: ChatService = Depends(get_chat_service),
    users: UserRepository = Depends(get_user_repository),
    current_user: User = Depends(require_roles("admin")),
):
    try:
        group_type = GroupType(payload.type)
    except ValueError:
        raise HTTPException(400, "Invalid channel type")
    group = service.create_group(
        name=payload.name.strip(), group_type=group_type, created_by=current_user.id,
        description=payload.description.strip(), placement_id=payload.placement_id, org_id=payload.org_id,
        member_ids=payload.member_ids,
    )
    try:
        from app.domain.entities import USER_ROLES

        roles = [r for r in USER_ROLES if r != "admin"] if group.type.value == "mixed" else (
            [group.type.value] if group.type.value in USER_ROLES and group.type.value != "admin" else [])
        service.ensure_members_in_group(group.id, {u.id for role in roles for u in users.list_by_role(role)})
        service.ensure_admins_in_group(group.id, [u.id for u in users.list_by_role("admin")])
    except Exception:
        pass
    return {"group": group}


@router.get("/groups", response_model=dict)
def list_my_groups(service: ChatService = Depends(get_chat_service), current_user: User = Depends(get_current_user)):
    return {"groups": service.list_user_groups(current_user.id)}


@router.get("/groups/{group_id}", response_model=dict)
def get_group(group_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    conv = _conv(session, current_user, group_id)
    if conv.kind != "group":
        raise HTTPException(404, "Channel not found")
    g = conv.row
    return {"group": {"id": g.id, "name": g.name, "type": g.type, "description": g.description or "",
                      "created_at": g.created_at, "member_count": len(conv.member_ids(session))}}


@router.patch("/groups/{group_id}", response_model=dict)
def update_group(group_id: str, payload: GroupUpdate, session: Session = Depends(get_session),
                 current_user: User = Depends(get_current_user)):
    g = _require_group(session, group_id)
    if not _can_manage(_participant(session, group_id, current_user.id), current_user):
        raise HTTPException(403, "Only channel admins can change the channel")
    if payload.name is not None:
        g.name = payload.name.strip()
    if payload.description is not None:
        g.description = payload.description.strip()
    g.updated_at = _now()
    session.commit()
    return {"group": {"id": g.id, "name": g.name, "description": g.description}}


@router.delete("/groups/{group_id}", response_model=dict)
def delete_group(group_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    g = _require_group(session, group_id)
    if not _is_owner(_participant(session, group_id, current_user.id), current_user):
        raise HTTPException(403, "Only the owner or an admin can delete a channel")
    g.is_active = False  # archived: history is kept for moderation
    g.updated_at = _now()
    session.commit()
    return {"deleted": True}


@router.get("/groups/{group_id}/members", response_model=dict)
def get_members(group_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    conv = _conv(session, current_user, group_id)  # members or admins only
    if conv.kind != "group":
        raise HTTPException(404, "Channel not found")
    parts = session.query(GroupParticipantORM).filter_by(group_id=group_id).all()
    names = _names(session, {p.user_id for p in parts})
    roles = {u.id: u.role for u in session.query(UserORM).filter(UserORM.id.in_([p.user_id for p in parts] or [""])).all()}
    order = {"owner": 0, "admin": 1, "member": 2}
    return {"participants": sorted([
        {"id": p.id, "group_id": p.group_id, "user_id": p.user_id, "role": p.role, "joined_at": p.joined_at,
         "is_muted": p.is_muted if p.user_id == current_user.id else False,
         "name": names.get(p.user_id, "Member"), "initials": _initials(names.get(p.user_id, "Member")),
         "account_role": roles.get(p.user_id, ""), "online": hub.online(p.user_id)}
        for p in parts
    ], key=lambda x: (order.get(x["role"], 3), x["name"].lower()))}


@router.post("/groups/{group_id}/members", response_model=dict)
def add_member(group_id: str, payload: MemberAdd, session: Session = Depends(get_session),
               current_user: User = Depends(get_current_user)):
    _require_group(session, group_id)
    me = _participant(session, group_id, current_user.id)
    if not _can_manage(me, current_user):
        raise HTTPException(403, "Only channel admins can add people")
    if payload.role == "admin" and not _is_owner(me, current_user):
        raise HTTPException(403, "Only the owner can add channel admins")
    target = _active_user(session, payload.user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    existing = _participant(session, group_id, target.id)
    if existing is None:
        existing = GroupParticipantORM(id=f"gp_{uuid.uuid4().hex[:12]}", group_id=group_id, user_id=target.id,
                                       role=payload.role, joined_at=_now())
        session.add(existing)
        _system_message(session, group_id, current_user.id, f"{current_user.name or 'An admin'} added {target.name or target.email}")
    session.commit()
    return {"participant": {"user_id": existing.user_id, "role": existing.role}}


@router.patch("/groups/{group_id}/members/{user_id}", response_model=dict)
def update_member(group_id: str, user_id: str, payload: MemberUpdate, session: Session = Depends(get_session),
                  current_user: User = Depends(get_current_user)):
    _require_group(session, group_id)
    if not _is_owner(_participant(session, group_id, current_user.id), current_user):
        raise HTTPException(403, "Only the owner can change roles")
    target = _participant(session, group_id, user_id)
    if target is None:
        raise HTTPException(404, "Not a member of this channel")
    if target.role == "owner":
        raise HTTPException(409, "Transfer ownership instead")
    target.role = payload.role
    session.commit()
    return {"participant": {"user_id": target.user_id, "role": target.role}}


@router.post("/groups/{group_id}/owner", response_model=dict)
def transfer_owner(group_id: str, payload: OwnerTransfer, session: Session = Depends(get_session),
                   current_user: User = Depends(get_current_user)):
    _require_group(session, group_id)
    if not _is_owner(_participant(session, group_id, current_user.id), current_user):
        raise HTTPException(403, "Only the owner can hand over the channel")
    target = _participant(session, group_id, payload.user_id)
    if target is None:
        raise HTTPException(404, "Not a member of this channel")
    for p in session.query(GroupParticipantORM).filter_by(group_id=group_id, role="owner").all():
        p.role = "admin"
    target.role = "owner"
    session.commit()
    return {"owner": target.user_id}


@router.delete("/groups/{group_id}/members/{user_id}", response_model=dict)
def remove_member(group_id: str, user_id: str, session: Session = Depends(get_session),
                  current_user: User = Depends(get_current_user)):
    _require_group(session, group_id)
    me = _participant(session, group_id, current_user.id)
    if not _can_manage(me, current_user):
        raise HTTPException(403, "Only channel admins can remove people")
    target = _participant(session, group_id, user_id)
    if target is None:
        return {"removed": False}
    if target.role == "owner":
        raise HTTPException(403, "The owner can't be removed")
    if target.role == "admin" and not _is_owner(me, current_user):
        raise HTTPException(403, "Only the owner can remove a channel admin")
    session.delete(target)
    name = _names(session, {user_id}).get(user_id, "a member")
    _system_message(session, group_id, current_user.id, f"{current_user.name or 'An admin'} removed {name}")
    session.commit()
    return {"removed": True}


@router.post("/groups/{group_id}/leave", response_model=dict)
def leave_group(group_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    _require_group(session, group_id)
    me = _participant(session, group_id, current_user.id)
    if me is None:
        raise HTTPException(404, "You are not in this channel")
    if me.role == "owner":
        others = session.query(GroupParticipantORM).filter(
            GroupParticipantORM.group_id == group_id, GroupParticipantORM.user_id != current_user.id
        ).all()
        if not others:
            raise HTTPException(400, "You are the last member; delete the channel instead")
        heir = sorted(others, key=lambda p: (p.role != "admin", p.joined_at or ""))[0]
        heir.role = "owner"
    session.delete(me)
    _system_message(session, group_id, current_user.id, f"{current_user.name or 'Someone'} left")
    session.commit()
    return {"left": True}


@router.post("/threads/{thread_id}/mute", response_model=dict)
def mute_thread(thread_id: str, muted: bool = Query(True), session: Session = Depends(get_session),
                current_user: User = Depends(get_current_user)):
    """Mute your own notifications for a channel."""
    p = _participant(session, thread_id, current_user.id)
    if p is None:
        raise HTTPException(404, "Channel not found")
    p.is_muted = muted
    session.commit()
    return {"muted": p.is_muted}


# ---------------------------------------------------------------- inbox

@router.get("/threads", response_model=dict)
def list_threads(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    """Every conversation with title, preview, ticks, unread and mention counts, newest first.
    Fetching the inbox also marks everything as delivered to this user (✓✓)."""
    me = current_user.id
    _mark_delivered_everywhere(session, me)
    mine_blocked, blocked_me = _blocked_ids(session, me)

    memberships = {m.group_id: m for m in session.query(GroupParticipantORM).filter_by(user_id=me).all()}
    groups = session.query(ChatGroupORM).filter(ChatGroupORM.id.in_(list(memberships) or [""]), ChatGroupORM.is_active.is_(True)).all()
    directs = session.query(DirectChatORM).filter(or_(DirectChatORM.user1_id == me, DirectChatORM.user2_id == me)).all()

    member_counts = dict(
        session.query(GroupParticipantORM.group_id, func.count(GroupParticipantORM.id))
        .filter(GroupParticipantORM.group_id.in_([g.id for g in groups] or [""]))
        .group_by(GroupParticipantORM.group_id).all()
    )
    threads = []
    lasts: list[ChatMessageORM] = []

    for g in groups:
        part = memberships[g.id]
        conv = Conv("group", g, me)
        last = session.query(ChatMessageORM).filter(conv.message_filter()).order_by(ChatMessageORM.created_at.desc()).first()
        base = session.query(ChatMessageORM).filter(conv.message_filter(), ChatMessageORM.sender_id != me,
                                                    ChatMessageORM.deleted_at.is_(None), ChatMessageORM.type != "system")
        if part.last_read_at:
            base = base.filter(ChatMessageORM.created_at > part.last_read_at)
        unread_rows = base.with_entities(ChatMessageORM.mentions).limit(500).all()
        threads.append({
            "id": g.id, "kind": "group", "title": g.name,
            "type": g.type.value if isinstance(g.type, GroupType) else g.type,
            "description": g.description or "", "initials": _initials(g.name),
            "subtitle": f"{member_counts.get(g.id, 0)} members", "member_count": member_counts.get(g.id, 0),
            "my_role": part.role, "muted": bool(part.is_muted),
            "unread_count": len(unread_rows), "mention_count": sum(1 for (m,) in unread_rows if me in (m or [])),
            "_last": last, "last_activity": last.created_at if last else (g.updated_at or g.created_at),
        })
        if last:
            lasts.append(last)

    for dc in directs:
        other = dc.user2_id if dc.user1_id == me else dc.user1_id
        if dc.status == "declined" and dc.requested_by != me:
            continue  # declined requests disappear for the person who declined
        conv = Conv("direct", dc, me, other)
        last = session.query(ChatMessageORM).filter(conv.message_filter()).order_by(ChatMessageORM.created_at.desc()).first()
        if last is None and dc.requested_by and dc.requested_by != me:
            continue
        my_read = getattr(dc, f"{_side(dc, me)}_last_read_at") or ""
        unread = session.query(func.count(ChatMessageORM.id)).filter(
            conv.message_filter(), ChatMessageORM.sender_id == other, ChatMessageORM.deleted_at.is_(None),
            ChatMessageORM.created_at > my_read,
        ).scalar() or 0
        request = None
        if dc.status == "request":
            request = {"from_me": dc.requested_by == me}
        threads.append({
            "id": dc.id, "kind": "direct", "_other": other, "unread_count": unread, "mention_count": 0,
            "request": request, "blocked": other in mine_blocked, "blocked_me": other in blocked_me,
            "muted": False, "my_role": "member", "member_count": 2,
            "_last": last, "last_activity": last.created_at if last else (dc.last_message_at or dc.created_at),
        })
        if last:
            lasts.append(last)

    others = {t["_other"] for t in threads if t["kind"] == "direct"}
    users = {u.id: u for u in session.query(UserORM).filter(UserORM.id.in_(list(others) or [""])).all()}
    names = _names(session, others | {m.sender_id for m in lasts})
    my_settings = _settings(session, me)
    out = []
    for t in threads:
        last = t.pop("_last")
        if t["kind"] == "direct":
            other = t.pop("_other")
            u = users.get(other)
            name = (u.name or u.email) if u else "Deleted user"
            s = _settings(session, other)
            hidden = other in mine_blocked or other in blocked_me or not (s.show_last_seen and my_settings.show_last_seen)
            t.update({
                "title": name, "type": u.role if u else "", "description": "", "initials": _initials(name),
                "subtitle": (u.role or "").capitalize() if u else "",
                "other_user": {"id": other, "name": name, "role": u.role if u else "",
                               "online": (not hidden) and hub.online(other),
                               "last_seen": None if hidden else s.last_seen_at},
            })
        preview = None
        if last is not None:
            status = None
            if last.sender_id == me:
                conv = _conv(session, current_user, t["id"])
                status = _Receipts(session, conv).status(last.created_at)
            preview = {"id": last.id, "content": _preview(last), "type": "deleted" if last.deleted_at else last.type,
                       "sender_id": last.sender_id, "sender_name": names.get(last.sender_id, "Member"),
                       "created_at": last.created_at, "is_mine": last.sender_id == me, "status": status}
        t["last_message"] = preview
        out.append(t)
    session.commit()
    out.sort(key=lambda x: x.get("last_activity") or "", reverse=True)
    return {"threads": out}


@router.post("/threads/{thread_id}/read", response_model=dict)
def mark_thread_read(thread_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    conv = _conv(session, current_user, thread_id)
    now = _now()
    if conv.kind == "group":
        p = _participant(session, thread_id, current_user.id)
        if p is not None:
            p.last_read_at = now
            p.last_delivered_at = now
    else:
        side = _side(conv.row, current_user.id)
        # Opening a request doesn't tell the sender you read it (like WhatsApp/Instagram).
        if conv.row.status == "active" or conv.row.requested_by == current_user.id:
            setattr(conv.row, f"{side}_last_read_at", now)
        setattr(conv.row, f"{side}_delivered_at", now)
    session.commit()
    _publish_receipt(session, conv, current_user.id, "read")
    return {"thread_id": thread_id, "read_at": now}


# ---------------------------------------------------------------- reading messages

def _translations(service: ChatService, session: Session, me: User, msgs: list[ChatMessageORM]) -> dict[str, str]:
    s = _settings(session, me.id)
    if not s.auto_translate:
        return {}
    out = {}
    for m in msgs:
        if m.deleted_at or m.type != "text" or m.sender_id == me.id or not m.content or m.original_language == s.preferred_language:
            continue
        cached = (m.translations or {}).get(s.preferred_language)
        if cached:
            out[m.id] = cached
            continue
        try:
            dom = service._messages.get(m.id)
            out[m.id] = asyncio.run(service.translate_message(dom, s.preferred_language)) if dom else m.content
        except Exception:
            pass
    return out


def _messages_payload(session: Session, service: ChatService, me: User, conv: Conv, *, limit: int,
                      before: Optional[str], around: Optional[str]) -> dict:
    q = session.query(ChatMessageORM).filter(conv.message_filter())
    if around:
        pivot = session.get(ChatMessageORM, around)
        if pivot is None or not session.query(ChatMessageORM.id).filter(conv.message_filter(), ChatMessageORM.id == around).first():
            raise HTTPException(404, "Message not found")
        older = q.filter(ChatMessageORM.created_at < pivot.created_at).order_by(ChatMessageORM.created_at.desc()).limit(20).all()
        newer = q.filter(ChatMessageORM.created_at > pivot.created_at).order_by(ChatMessageORM.created_at).limit(20).all()
        rows = list(reversed(older)) + [pivot] + newer
        has_more = len(older) == 20
    else:
        if before:
            q = q.filter(ChatMessageORM.created_at < before)
        rows = q.order_by(ChatMessageORM.created_at.desc()).limit(limit + 1).all()
        has_more = len(rows) > limit
        rows = list(reversed(rows[:limit]))
    ids = [m.id for m in rows]
    reactions: dict[str, list] = defaultdict(list)
    for r in session.query(ChatReactionORM).filter(ChatReactionORM.message_id.in_(ids or [""])).all():
        reactions[r.message_id].append(r)
    reply_ids = {m.reply_to_id for m in rows if m.reply_to_id}
    replies = {r.id: r for r in session.query(ChatMessageORM).filter(ChatMessageORM.id.in_(list(reply_ids) or [""])).all()}
    att_ids = {m.attachment_id for m in rows if m.attachment_id}
    atts = {a.id: a for a in session.query(ChatAttachmentORM).filter(ChatAttachmentORM.id.in_(list(att_ids) or [""])).all()}
    names = _names(session, {m.sender_id for m in rows} | {r.sender_id for r in replies.values()}
                   | {r.user_id for rs in reactions.values() for r in rs})
    receipts = _Receipts(session, conv)
    tr = _translations(service, session, me, rows)
    return {
        "messages": [_out(session, m, me, names=names, receipts=receipts, reactions=reactions, replies=replies,
                          attachments=atts, translated=tr.get(m.id), thread_id=conv.id) for m in rows],
        "has_more": has_more,
    }


@router.get("/threads/{thread_id}/messages", response_model=dict)
def thread_messages(
    thread_id: str,
    limit: int = Query(50, ge=1, le=100),
    before: Optional[str] = None,
    around: Optional[str] = None,
    session: Session = Depends(get_session),
    service: ChatService = Depends(get_chat_service),
    current_user: User = Depends(get_current_user),
):
    conv = _conv(session, current_user, thread_id)
    return _messages_payload(session, service, current_user, conv, limit=limit, before=before, around=around)


@router.get("/groups/{group_id}/messages", response_model=dict)
def get_messages(group_id: str, limit: int = Query(50, ge=1, le=100), before: Optional[str] = None,
                 session: Session = Depends(get_session), service: ChatService = Depends(get_chat_service),
                 current_user: User = Depends(get_current_user)):
    conv = _conv(session, current_user, group_id)
    return _messages_payload(session, service, current_user, conv, limit=limit, before=before, around=None)


@router.get("/direct/{other_user_id}", response_model=dict)
def get_direct_messages(other_user_id: str, limit: int = Query(50, ge=1, le=100), before: Optional[str] = None,
                        session: Session = Depends(get_session), service: ChatService = Depends(get_chat_service),
                        current_user: User = Depends(get_current_user)):
    dc = _direct_between(session, current_user.id, other_user_id)
    if dc is None:
        return {"messages": [], "has_more": False}
    conv = Conv("direct", dc, current_user.id, other_user_id)
    return _messages_payload(session, service, current_user, conv, limit=limit, before=before, around=None)


# ---------------------------------------------------------------- sending

def _notify_new_message(session: Session, conv: Conv, msg: ChatMessageORM, sender: User) -> None:
    """In-app notifications for people who aren't online (and @mentions always)."""
    try:
        svc = NotificationService(session)
        preview = _preview(msg)[:120]
        if conv.kind == "direct":
            other = conv.other_id
            if other and not hub.online(other):
                req = conv.row.status == "request"
                svc.notify(
                    user_id=other, kind="message",
                    title=(f"Message request from {sender.name or 'someone'}" if req else f"New message from {sender.name or 'someone'}"),
                    body=preview, link="#dashboard-messages", email=False,
                    dedupe_key=f"chat:{conv.id}:{getattr(conv.row, _other_side(conv.row, sender.id) + '_last_read_at') or 'never'}",
                )
        else:
            for uid in msg.mentions or []:
                if uid != sender.id:
                    svc.notify(user_id=uid, kind="message", title=f"{sender.name or 'Someone'} mentioned you in {conv.row.name}",
                               body=preview, link="#dashboard-messages", dedupe_key=f"mention:{msg.id}:{uid}", email=False)
    except Exception:
        pass


def _create_message(session: Session, me: User, conv: Conv, payload: MessageIn) -> ChatMessageORM:
    rate_limiter.check(me.id)
    text = (payload.content or "").strip()
    if payload.type == "text" and not text:
        raise HTTPException(422, "Write a message first")
    att = None
    if payload.type in ("voice", "image", "file"):
        if not payload.attachment_id:
            raise HTTPException(422, "Attach a file first")
        att = session.get(ChatAttachmentORM, payload.attachment_id)
        if att is None or att.owner_id != me.id or att.deleted_at:
            raise HTTPException(404, "Attachment not found")
        if att.conversation and att.conversation != conv.key:
            raise HTTPException(409, "This file was already sent in another chat — upload it again")
        if att.kind != payload.type:
            raise HTTPException(422, f"This file is a {att.kind}, not a {payload.type}")
        if len(text) > MAX_CAPTION:
            raise HTTPException(422, f"Captions can be up to {MAX_CAPTION} characters")
        att.conversation = conv.key
    if payload.reply_to_id:
        ok = session.query(ChatMessageORM.id).filter(conv.message_filter(), ChatMessageORM.id == payload.reply_to_id,
                                                     ChatMessageORM.deleted_at.is_(None)).first()
        if not ok:
            raise HTTPException(422, "You can only reply to a message in this chat")
    mentions: list[str] = []
    if conv.kind == "group" and text:
        members = set(conv.member_ids(session))
        mentions = list(dict.fromkeys(uid for _, uid in MENTION.findall(text) if uid in members))[:20]
    s = _settings(session, me.id)
    now = _now()
    msg = ChatMessageORM(
        id=f"msg_{uuid.uuid4().hex[:12]}",
        group_id=conv.id if conv.kind == "group" else None,
        sender_id=me.id,
        recipient_id=conv.other_id if conv.kind == "direct" else None,
        type=payload.type, content=text, original_language=s.preferred_language or "en",
        duration_seconds=payload.duration_seconds if payload.type == "voice" else None,
        waveform_data=payload.waveform_data if payload.type == "voice" else None,
        file_name=att.file_name if att else None, file_size=att.size_bytes if att else None,
        mime_type=att.content_type if att else None, attachment_id=att.id if att else None,
        created_at=now, reply_to_id=payload.reply_to_id, translations={}, mentions=mentions, deleted_by="",
    )
    session.add(msg)
    if conv.kind == "group":
        conv.row.updated_at = now
        p = _participant(session, conv.id, me.id)
        if p is not None:
            p.last_read_at = now  # you've read your own message
    else:
        conv.row.last_message_at = now
        setattr(conv.row, f"{_side(conv.row, me.id)}_last_read_at", now)
    # Online recipients get it right now: ✓✓ straight away.
    for uid in conv.member_ids(session):
        if uid != me.id and hub.online(uid):
            if conv.kind == "group":
                p = _participant(session, conv.id, uid)
                if p is not None:
                    p.last_delivered_at = now
            else:
                setattr(conv.row, f"{_side(conv.row, uid)}_delivered_at", now)
    session.commit()
    _publish_message(session, conv, msg)
    _notify_new_message(session, conv, msg, me)
    return msg


def _open_direct(session: Session, me: User, recipient_id: str) -> Conv:
    if recipient_id == me.id:
        raise HTTPException(422, "You can't message yourself")
    other = _active_user(session, recipient_id)
    if other is None:
        raise HTTPException(404, "User not found")
    block = _blocked_pair(session, me.id, other.id)
    if block is not None:
        if block.blocker_id == me.id:
            raise HTTPException(403, f"You blocked {other.name or 'this person'}. Unblock them to send a message.")
        raise HTTPException(403, "You can't message this person.")
    dc = _direct_between(session, me.id, other.id)
    if dc is None:
        linked = bool(_context(session, me, other))
        a, b = sorted([me.id, other.id])
        dc = DirectChatORM(id=f"dc_{uuid.uuid4().hex[:12]}", user1_id=a, user2_id=b, created_at=_now(),
                           status="active" if linked else "request", requested_by=me.id)
        session.add(dc)
        session.flush()
    return Conv("direct", dc, me.id, other.id)


def _check_request_rules(session: Session, me: User, conv: Conv) -> None:
    """Requests: the requester can send a few messages; a reply from the other side accepts."""
    if conv.kind != "direct":
        return
    dc = conv.row
    if dc.status == "declined":
        if dc.requested_by == me.id:
            raise HTTPException(403, "You can't message this person.")
        dc.status = "active"  # the person who declined is writing back
    elif dc.status == "request":
        if dc.requested_by == me.id:
            sent = session.query(func.count(ChatMessageORM.id)).filter(conv.message_filter(), ChatMessageORM.sender_id == me.id).scalar() or 0
            if sent >= REQUEST_MESSAGE_LIMIT:
                raise HTTPException(429, "Wait until they accept your message request.")
        else:
            dc.status = "active"  # replying accepts the request


@router.post("/direct", response_model=dict)
def send_direct_message(payload: DirectMessageIn, session: Session = Depends(get_session),
                        current_user: User = Depends(get_current_user)):
    conv = _open_direct(session, current_user, payload.recipient_id)
    _check_request_rules(session, current_user, conv)
    msg = _create_message(session, current_user, conv, payload)
    names = _names(session, {current_user.id})
    return {"message": _out(session, msg, current_user, names=names, receipts=_Receipts(session, conv), thread_id=conv.id),
            "thread_id": conv.id, "request": conv.row.status == "request"}


@router.post("/threads/{thread_id}/messages", response_model=dict)
def send_to_thread(thread_id: str, payload: MessageIn, session: Session = Depends(get_session),
                   current_user: User = Depends(get_current_user)):
    conv = _conv(session, current_user, thread_id)
    if conv.kind == "direct":
        conv = _open_direct(session, current_user, conv.other_id or "")
        _check_request_rules(session, current_user, conv)
    msg = _create_message(session, current_user, conv, payload)
    names = _names(session, {current_user.id})
    return {"message": _out(session, msg, current_user, names=names, receipts=_Receipts(session, conv), thread_id=conv.id)}


@router.post("/groups/{group_id}/messages", response_model=dict)
def send_message(group_id: str, payload: MessageIn, session: Session = Depends(get_session),
                 current_user: User = Depends(get_current_user)):
    return send_to_thread(group_id, payload, session, current_user)


# ---------------------------------------------------------------- requests

@router.post("/requests/{thread_id}/accept", response_model=dict)
def accept_request(thread_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    conv = _conv(session, current_user, thread_id)
    if conv.kind != "direct" or conv.row.status != "request" or conv.row.requested_by == current_user.id:
        raise HTTPException(409, "There's no request to accept")
    conv.row.status = "active"
    session.commit()
    hub.publish([conv.other_id or ""], {"type": "request", "thread_id": conv.id, "state": "accepted"})
    return {"status": "active"}


@router.post("/requests/{thread_id}/decline", response_model=dict)
def decline_request(thread_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    conv = _conv(session, current_user, thread_id)
    if conv.kind != "direct" or conv.row.status != "request" or conv.row.requested_by == current_user.id:
        raise HTTPException(409, "There's no request to decline")
    conv.row.status = "declined"
    session.commit()
    return {"status": "declined"}


# ---------------------------------------------------------------- editing, deleting, reactions

def _message(session: Session, message_id: str) -> ChatMessageORM:
    m = session.get(ChatMessageORM, message_id)
    if m is None:
        raise HTTPException(404, "Message not found")
    return m


@router.patch("/messages/{message_id}", response_model=dict)
def edit_message(message_id: str, payload: MessageEdit, session: Session = Depends(get_session),
                 current_user: User = Depends(get_current_user)):
    msg = _message(session, message_id)
    conv = _conv_of_message(session, current_user, msg)
    if msg.sender_id != current_user.id:
        raise HTTPException(403, "You can only edit your own messages")  # admins included: they remove, never rewrite
    if msg.deleted_at:
        raise HTTPException(409, "This message was deleted")
    if msg.type != "text":
        raise HTTPException(409, "Only text messages can be edited")
    created = _parse(msg.created_at) or datetime.utcnow()
    if datetime.utcnow() - created > EDIT_WINDOW:
        raise HTTPException(409, "Messages can be edited for 15 minutes after sending")
    text = payload.content.strip()
    if not text:
        raise HTTPException(422, "Write a message first")
    msg.content = text
    msg.is_edited = True
    msg.updated_at = _now()
    msg.translations = {}
    if conv.kind == "group":
        members = set(conv.member_ids(session))
        msg.mentions = list(dict.fromkeys(uid for _, uid in MENTION.findall(text) if uid in members))[:20]
    session.commit()
    _publish_message(session, conv, msg, "message.updated")
    names = _names(session, {msg.sender_id})
    return {"message": _out(session, msg, current_user, names=names, receipts=_Receipts(session, conv), thread_id=conv.id)}


def _remove(session: Session, msg: ChatMessageORM, by: str) -> None:
    msg.deleted_at = _now()
    msg.deleted_by = by
    msg.content = ""
    msg.translations = {}
    msg.mentions = []
    if msg.attachment_id:
        att = session.get(ChatAttachmentORM, msg.attachment_id)
        if att is not None and not att.deleted_at:
            att.deleted_at = _now()
            try:
                chat_files.get_storage().delete(att.storage_key)
            except Exception:
                pass
    session.query(ChatReactionORM).filter_by(message_id=msg.id).delete()


@router.delete("/messages/{message_id}", response_model=dict)
def delete_message(message_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    """Delete for everyone. Senders: within 48 hours. Channel owners/admins and
    platform admins can remove any message (moderation)."""
    msg = _message(session, message_id)
    conv = _conv_of_message(session, current_user, msg)
    if msg.deleted_at:
        return {"deleted": True}
    mine = msg.sender_id == current_user.id
    moderator = current_user.role == "admin" or (
        conv.kind == "group" and _can_manage(_participant(session, conv.id, current_user.id), current_user)
    )
    if mine:
        created = _parse(msg.created_at) or datetime.utcnow()
        if datetime.utcnow() - created > DELETE_WINDOW and not moderator:
            raise HTTPException(409, "Messages can be deleted for everyone within 48 hours")
    elif not moderator:
        raise HTTPException(403, "You can only delete your own messages")
    _remove(session, msg, "sender" if mine else "admin")
    session.commit()
    _publish_message(session, conv, msg, "message.updated")
    return {"deleted": True}


@router.put("/messages/{message_id}/reaction", response_model=dict)
def react(message_id: str, payload: ReactionIn, session: Session = Depends(get_session),
          current_user: User = Depends(get_current_user)):
    if payload.emoji not in REACTIONS:
        raise HTTPException(422, "Pick one of the available reactions")
    msg = _message(session, message_id)
    conv = _conv_of_message(session, current_user, msg)
    if msg.deleted_at or msg.type == "system":
        raise HTTPException(409, "You can't react to this message")
    row = session.query(ChatReactionORM).filter_by(message_id=msg.id, user_id=current_user.id).first()
    if row is None:
        session.add(ChatReactionORM(id=f"rx_{uuid.uuid4().hex[:12]}", message_id=msg.id, user_id=current_user.id,
                                    emoji=payload.emoji, created_at=_now()))
    else:
        row.emoji = payload.emoji
        row.created_at = _now()
    session.commit()
    _publish_message(session, conv, msg, "message.updated")
    return {"ok": True}


@router.delete("/messages/{message_id}/reaction", response_model=dict)
def unreact(message_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    msg = _message(session, message_id)
    conv = _conv_of_message(session, current_user, msg)
    session.query(ChatReactionORM).filter_by(message_id=msg.id, user_id=current_user.id).delete()
    session.commit()
    _publish_message(session, conv, msg, "message.updated")
    return {"ok": True}


# ---------------------------------------------------------------- block & report

@router.get("/blocks", response_model=dict)
def list_blocks(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    rows = session.query(ChatBlockORM).filter_by(blocker_id=current_user.id).all()
    names = _names(session, {r.blocked_id for r in rows})
    return {"blocked": [{"user_id": r.blocked_id, "name": names.get(r.blocked_id, "Member"), "since": r.created_at} for r in rows]}


@router.post("/blocks", response_model=dict)
def block_user(payload: BlockIn, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    if payload.user_id == current_user.id:
        raise HTTPException(422, "You can't block yourself")
    target = session.get(UserORM, payload.user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    if target.role == "admin":
        raise HTTPException(409, "The placement office can't be blocked")
    if not session.query(ChatBlockORM).filter_by(blocker_id=current_user.id, blocked_id=target.id).first():
        session.add(ChatBlockORM(id=f"blk_{uuid.uuid4().hex[:12]}", blocker_id=current_user.id, blocked_id=target.id, created_at=_now()))
    dc = _direct_between(session, current_user.id, target.id)
    if dc is not None and dc.status == "request" and dc.requested_by == target.id:
        dc.status = "declined"
    session.commit()
    return {"blocked": True}


@router.delete("/blocks/{user_id}", response_model=dict)
def unblock_user(user_id: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    session.query(ChatBlockORM).filter_by(blocker_id=current_user.id, blocked_id=user_id).delete()
    session.commit()
    return {"blocked": False}


@router.post("/messages/{message_id}/report", response_model=dict)
def report_message(message_id: str, payload: ReportIn, session: Session = Depends(get_session),
                   current_user: User = Depends(get_current_user)):
    msg = _message(session, message_id)
    _conv_of_message(session, current_user, msg)
    if msg.sender_id == current_user.id:
        raise HTTPException(422, "You can't report your own message")
    if msg.type == "system":
        raise HTTPException(422, "This message can't be reported")
    row = session.query(ChatReportORM).filter_by(message_id=msg.id, reporter_id=current_user.id).first()
    if row is None:
        row = ChatReportORM(
            id=f"rep_{uuid.uuid4().hex[:12]}", message_id=msg.id, reporter_id=current_user.id,
            reported_user_id=msg.sender_id, reason=payload.reason, note=payload.note.strip(),
            snapshot=(msg.content or _preview(msg))[:4000], status="open", created_at=_now(),
        )
        session.add(row)
        session.commit()
        try:
            svc = NotificationService(session)
            for admin in session.query(UserORM).filter(UserORM.role == "admin", UserORM.is_active.is_(True)).all():
                svc.notify(user_id=admin.id, kind="moderation", title="A message was reported",
                           body=f"Reason: {payload.reason}. Open Messages → Reports to review.",
                           link="#dashboard-admin-chat-reports", dedupe_key=f"report:{row.id}", email=False)
        except Exception:
            pass
    if payload.block and session.get(UserORM, msg.sender_id) is not None and session.get(UserORM, msg.sender_id).role != "admin":
        block_user(BlockIn(user_id=msg.sender_id), session, current_user)
    return {"reported": True, "report_id": row.id}


@router.get("/reports", response_model=dict)
def list_reports(status: Literal["open", "removed", "dismissed", "all"] = "open", session: Session = Depends(get_session),
                 current_user: User = Depends(require_roles("admin"))):
    q = session.query(ChatReportORM)
    if status != "all":
        q = q.filter(ChatReportORM.status == status)
    rows = q.order_by(ChatReportORM.created_at.desc()).limit(200).all()
    names = _names(session, {r.reporter_id for r in rows} | {r.reported_user_id for r in rows})
    counts = dict(session.query(ChatReportORM.reported_user_id, func.count(ChatReportORM.id)).group_by(ChatReportORM.reported_user_id).all())
    out = []
    for r in rows:
        msg = session.get(ChatMessageORM, r.message_id)
        where = "Direct message"
        context = []
        if msg is not None:
            if msg.group_id:
                g = session.get(ChatGroupORM, msg.group_id)
                where = f"#{g.name}" if g else "Channel"
                filt = ChatMessageORM.group_id == msg.group_id
            else:
                filt = and_(ChatMessageORM.group_id.is_(None), or_(
                    and_(ChatMessageORM.sender_id == msg.sender_id, ChatMessageORM.recipient_id == msg.recipient_id),
                    and_(ChatMessageORM.sender_id == msg.recipient_id, ChatMessageORM.recipient_id == msg.sender_id)))
            before = session.query(ChatMessageORM).filter(filt, ChatMessageORM.created_at < msg.created_at).order_by(ChatMessageORM.created_at.desc()).limit(3).all()
            after = session.query(ChatMessageORM).filter(filt, ChatMessageORM.created_at > msg.created_at).order_by(ChatMessageORM.created_at).limit(2).all()
            ctx_names = _names(session, {m.sender_id for m in before + after})
            context = [{"id": m.id, "sender_name": ctx_names.get(m.sender_id, "Member"), "preview": _preview(m), "created_at": m.created_at,
                        "reported": False} for m in list(reversed(before))] + [
                {"id": msg.id, "sender_name": names.get(msg.sender_id, "Member"), "preview": r.snapshot, "created_at": msg.created_at, "reported": True}
            ] + [{"id": m.id, "sender_name": ctx_names.get(m.sender_id, "Member"), "preview": _preview(m), "created_at": m.created_at,
                  "reported": False} for m in after]
        out.append({
            "id": r.id, "message_id": r.message_id, "reason": r.reason, "note": r.note, "snapshot": r.snapshot,
            "status": r.status, "created_at": r.created_at, "where": where,
            "reporter": {"id": r.reporter_id, "name": names.get(r.reporter_id, "Member")},
            "reported_user": {"id": r.reported_user_id, "name": names.get(r.reported_user_id, "Member"),
                              "reports": counts.get(r.reported_user_id, 0)},
            "message_removed": bool(msg and msg.deleted_at), "context": context,
            "resolution_note": r.resolution_note, "reviewed_at": r.reviewed_at,
        })
    return {"reports": out, "open": session.query(func.count(ChatReportORM.id)).filter(ChatReportORM.status == "open").scalar() or 0}


@router.post("/reports/{report_id}/resolve", response_model=dict)
def resolve_report(report_id: str, payload: ResolveIn, session: Session = Depends(get_session),
                   current_user: User = Depends(require_roles("admin"))):
    r = session.get(ChatReportORM, report_id)
    if r is None:
        raise HTTPException(404, "Report not found")
    msg = session.get(ChatMessageORM, r.message_id)
    if payload.action == "remove" and msg is not None and not msg.deleted_at:
        _remove(session, msg, "admin")
    now = _now()
    # One decision closes every open report about the same message.
    for other in session.query(ChatReportORM).filter_by(message_id=r.message_id, status="open").all():
        other.status = "removed" if payload.action == "remove" else "dismissed"
        other.reviewed_by = current_user.id
        other.reviewed_at = now
        other.resolution_note = payload.note.strip()
        try:
            NotificationService(session).notify(
                user_id=other.reporter_id, kind="moderation", title="We reviewed your report",
                body="The message was removed." if payload.action == "remove" else "We didn't find a problem with that message.",
                link="#dashboard-messages", dedupe_key=f"report-done:{other.id}", email=False)
        except Exception:
            pass
    session.commit()
    if msg is not None and payload.action == "remove":
        try:
            conv = _conv_of_message(session, current_user, msg) if msg.group_id else Conv(
                "direct", _direct_between(session, msg.sender_id, msg.recipient_id or ""), current_user.id)
            if conv.row is not None:
                _publish_message(session, conv, msg, "message.updated")
        except HTTPException:
            pass
    return {"status": r.status}


# ---------------------------------------------------------------- contacts & search

@router.get("/contacts", response_model=dict)
def list_contacts(q: str = Query("", max_length=80), session: Session = Depends(get_session),
                  current_user: User = Depends(get_current_user)):
    """People you can message: the placement office, people you already chat
    with and people linked to you (applicants, employers you applied to, your
    team). Anyone else only through a search of at least 3 characters — and a
    first message to them becomes a request."""
    me = session.get(UserORM, current_user.id)
    mine_blocked, blocked_me = _blocked_ids(session, current_user.id)
    term = q.strip().lower()
    found: dict[str, tuple[UserORM, str]] = {}

    def add(u: UserORM | None, why: str):
        if u is None or u.id == current_user.id or not u.is_active or getattr(u, "deleted", False) or u.id in blocked_me:
            return
        if term and term not in (u.name or "").lower() and term not in (u.email or "").lower():
            return
        found.setdefault(u.id, (u, why))

    base = session.query(UserORM).filter(UserORM.is_active.is_(True), UserORM.deleted.is_(False))
    if current_user.role == "admin":
        rows = base.filter(or_(func.lower(UserORM.name).contains(term), func.lower(UserORM.email).contains(term))) if term else base
        for u in rows.order_by(UserORM.name).limit(100).all():
            add(u, (u.role or "").capitalize())
    else:
        for u in base.filter(UserORM.role == "admin").all():
            add(u, "Placement office")
        for dc in session.query(DirectChatORM).filter(or_(DirectChatORM.user1_id == me.id, DirectChatORM.user2_id == me.id)).all():
            add(session.get(UserORM, dc.user2_id if dc.user1_id == me.id else dc.user1_id), "Recent chat")
        if me.role == "employer" and me.org_id:
            for u in base.filter(UserORM.org_id == me.org_id, UserORM.role == "employer").all():
                add(u, "Your team")
            cands = (
                session.query(UserORM, PlacementORM.title)
                .join(ApplicationORM, ApplicationORM.user_id == UserORM.id)
                .join(PlacementORM, PlacementORM.id == ApplicationORM.placement_id)
                .filter(PlacementORM.org_id == me.org_id).limit(300).all()
            ) + (
                session.query(UserORM, JobORM.title)
                .join(JobApplicationORM, JobApplicationORM.user_id == UserORM.id)
                .join(JobORM, JobORM.id == JobApplicationORM.job_id)
                .filter(JobORM.org_id == me.org_id).limit(300).all()
            )
            for u, title in cands:
                add(u, f"Applied to {title}")
        else:
            orgs = {p.org_id: p.title for p in session.query(PlacementORM).join(ApplicationORM, ApplicationORM.placement_id == PlacementORM.id)
                    .filter(ApplicationORM.user_id == me.id).all()}
            orgs.update({j.org_id: j.title for j in session.query(JobORM).join(JobApplicationORM, JobApplicationORM.job_id == JobORM.id)
                         .filter(JobApplicationORM.user_id == me.id).all()})
            if orgs:
                for u in base.filter(UserORM.role == "employer", UserORM.org_id.in_(list(orgs))).all():
                    add(u, f"Hiring for {orgs.get(u.org_id, '')}")
        if len(term) >= 3:
            for u in base.filter(or_(func.lower(UserORM.name).contains(term), func.lower(UserORM.email) == term)).limit(15).all():
                add(u, "")
    out = []
    for u, why in found.values():
        out.append({"id": u.id, "name": u.name or u.email, "role": u.role, "initials": _initials(u.name or u.email),
                    "context": why, "blocked": u.id in mine_blocked,
                    "needs_request": current_user.role != "admin" and not why and not _direct_between(session, current_user.id, u.id)})
    out.sort(key=lambda c: (c["context"] == "", c["name"].lower()))
    return {"contacts": out[:150]}


@router.get("/search", response_model=dict)
def search_messages(q: str = Query(..., min_length=2, max_length=80), session: Session = Depends(get_session),
                    current_user: User = Depends(get_current_user)):
    me = current_user.id
    group_ids = [m.group_id for m in session.query(GroupParticipantORM).filter_by(user_id=me).all()]
    groups = {g.id: g for g in session.query(ChatGroupORM).filter(ChatGroupORM.id.in_(group_ids or [""]), ChatGroupORM.is_active.is_(True)).all()}
    term = f"%{q.strip().lower()}%"
    rows = (
        session.query(ChatMessageORM)
        .filter(ChatMessageORM.deleted_at.is_(None), ChatMessageORM.type == "text", func.lower(ChatMessageORM.content).like(term))
        .filter(or_(ChatMessageORM.group_id.in_(list(groups) or [""]),
                    and_(ChatMessageORM.group_id.is_(None), or_(ChatMessageORM.sender_id == me, ChatMessageORM.recipient_id == me))))
        .order_by(ChatMessageORM.created_at.desc()).limit(40).all()
    )
    names = _names(session, {m.sender_id for m in rows} | {m.recipient_id for m in rows if m.recipient_id})
    out = []
    for m in rows:
        if m.group_id:
            g = groups[m.group_id]
            thread_id, title, kind = g.id, g.name, "group"
        else:
            other = m.recipient_id if m.sender_id == me else m.sender_id
            dc = _direct_between(session, me, other or "")
            if dc is None or (dc.status == "declined" and dc.requested_by != me):
                continue
            thread_id, title, kind = dc.id, names.get(other or "", "Member"), "direct"
        out.append({"thread_id": thread_id, "thread_title": title, "kind": kind, "message_id": m.id,
                    "sender_name": names.get(m.sender_id, "Member"), "is_mine": m.sender_id == me,
                    "preview": _preview(m), "created_at": m.created_at})
    return {"results": out}


# ---------------------------------------------------------------- attachments

_IMAGE = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "image/gif": (b"GIF87a", b"GIF89a"), "image/webp": (b"RIFF",)}
_AUDIO = {"audio/webm": (b"\x1aE\xdf\xa3",), "audio/ogg": (b"OggS",), "audio/mp4": None, "audio/mpeg": (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"),
          "audio/wav": (b"RIFF",), "audio/x-wav": (b"RIFF",)}
_DOCS = {
    "application/pdf": (b"%PDF-",),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (b"PK\x03\x04",),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (b"PK\x03\x04",),
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": (b"PK\x03\x04",),
    "application/msword": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    "application/vnd.ms-excel": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    "application/zip": (b"PK\x03\x04",),
    "text/plain": None, "text/csv": None,
}


def _sniff(kind: str, declared: str, data: bytes) -> str:
    """Accept only known-safe types whose bytes match; returns the type to store."""
    declared = (declared or "").split(";")[0].strip().lower()
    table = {"image": _IMAGE, "voice": _AUDIO, "file": {**_DOCS, **_IMAGE}}[kind]
    if declared == "video/webm" and kind == "voice":
        declared = "audio/webm"
    if declared not in table:
        raise HTTPException(415, "This file type isn't supported here")
    sigs = table[declared]
    if declared.startswith("text/"):
        if b"\x00" in data[:4096]:
            raise HTTPException(415, "This doesn't look like a text file")
        return declared
    if declared == "audio/mp4":
        if data[4:8] != b"ftyp":
            raise HTTPException(415, "This doesn't look like an audio file")
        return declared
    if declared == "image/webp" and data[8:12] != b"WEBP":
        raise HTTPException(415, "This doesn't look like an image")
    if declared in ("audio/wav", "audio/x-wav") and data[8:12] != b"WAVE":
        raise HTTPException(415, "This doesn't look like an audio file")
    if not any(data.startswith(s) for s in sigs or ()):
        raise HTTPException(415, "The file's contents don't match its type")
    return declared


@router.post("/upload", response_model=dict)
async def upload_chat_file(
    file: UploadFile = File(...),
    kind: Literal["image", "voice", "file"] = Form("file"),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Encrypt and store an attachment; send it with the returned ``attachment_id``."""
    data = await file.read(MAX_FILE_BYTES + 1)
    if not data:
        raise HTTPException(400, "File is empty")
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "Files can be up to 10 MB")
    content_type = _sniff(kind, file.content_type or "", data)
    blob, wrapped = chat_files.encrypt(data)
    att_id = f"att_{uuid.uuid4().hex}"
    key = f"chat/{datetime.utcnow():%Y/%m}/{att_id}"
    try:
        await asyncio.to_thread(chat_files.get_storage().put, key, blob)
    except Exception:
        raise HTTPException(503, "File storage is unavailable. Try again shortly.")
    row = ChatAttachmentORM(id=att_id, owner_id=current_user.id, storage_key=key, kind=kind,
                            file_name=safe_filename(file.filename, "voice-message" if kind == "voice" else "file"),
                            content_type=content_type, size_bytes=len(data), sha256=chat_files.sha256(data),
                            wrapped_key=wrapped, created_at=_now())
    session.add(row)
    session.commit()
    return {"attachment_id": att_id, **_attachment_out(row), "file_size": len(data), "mime_type": content_type}


@router.get("/attachments/{attachment_id}")
def open_attachment(attachment_id: str, download: bool = Query(False), session: Session = Depends(get_session),
                    current_user: User = Depends(get_current_user)):
    att = session.get(ChatAttachmentORM, attachment_id)
    if att is None or att.deleted_at:
        raise HTTPException(404, "File not found")
    allowed = att.owner_id == current_user.id and not att.conversation
    if not allowed and att.conversation:
        try:
            if att.conversation.startswith("dm:"):
                _conv(session, current_user, att.conversation[3:])
            else:
                _conv(session, current_user, att.conversation)
            allowed = True
        except HTTPException:
            allowed = False
        if not allowed and current_user.role == "admin":
            # Admins see DM files only when a message carrying it was reported.
            allowed = bool(session.query(ChatReportORM.id).join(ChatMessageORM, ChatMessageORM.id == ChatReportORM.message_id)
                           .filter(ChatMessageORM.attachment_id == att.id).first())
    if not allowed:
        raise HTTPException(404, "File not found")
    try:
        data = chat_files.decrypt(chat_files.get_storage().get(att.storage_key), att.wrapped_key)
    except FileNotFoundError:
        raise HTTPException(410, "This file is no longer available")
    inline = not download and (att.content_type.startswith(("image/", "audio/")) or att.content_type == "application/pdf")
    from urllib.parse import quote

    return Response(content=data, media_type=att.content_type, headers={
        "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(att.file_name)}",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; media-src 'self'; style-src 'unsafe-inline'; sandbox",
    })


@router.get("/files/{filename}")
def legacy_chat_file(filename: str, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    """Files from before encryption: only for people in the conversation that holds them."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(400, "Invalid filename")
    msg = session.query(ChatMessageORM).filter(ChatMessageORM.content == f"/chat/files/{filename}", ChatMessageORM.deleted_at.is_(None)).first()
    if msg is None:
        raise HTTPException(404, "File not found")
    _conv_of_message(session, current_user, msg)
    import os
    from pathlib import Path

    path = Path(os.getenv("CHAT_UPLOAD_DIR", "uploads/chat")) / filename
    if not path.is_file():
        raise HTTPException(410, "This file is no longer available")
    return Response(content=path.read_bytes(), media_type="application/octet-stream", headers={
        "Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff"})


# ---------------------------------------------------------------- translation & settings

@router.post("/translate", response_model=dict)
async def translate_text(text: str = Form(..., max_length=MAX_TEXT), target_lang: str = Form(..., max_length=5),
                         source_lang: str = Form("auto", max_length=5),
                         translator: TranslationClient = Depends(get_translation_client),
                         current_user: User = Depends(get_current_user)):
    return {"translated": await translator.translate(text, target_lang, source_lang), "target_lang": target_lang}


@router.get("/settings", response_model=dict)
def get_settings_route(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    s = _settings(session, current_user.id)
    session.commit()
    return {"settings": _settings_out(s)}


def _settings_out(s: UserChatSettingsORM) -> dict:
    return {"preferred_language": s.preferred_language, "auto_translate": s.auto_translate, "show_original": s.show_original,
            "notification_sound": s.notification_sound, "desktop_notifications": s.desktop_notifications, "theme": s.theme,
            "font_size": s.font_size, "show_last_seen": s.show_last_seen, "read_receipts": s.read_receipts}


@router.patch("/settings", response_model=dict)
def update_settings(payload: SettingsUpdate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    s = _settings(session, current_user.id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(s, k, v)
    s.updated_at = _now()
    session.commit()
    return {"settings": _settings_out(s)}
