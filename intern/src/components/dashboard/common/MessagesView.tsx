"use client";

// Messaging workspace, WhatsApp/Mattermost style.
//
// Threads on the left, the conversation on the right, details sliding in from
// the side. Messages arrive live over one connection (lib/chat ChatSocket);
// polling only runs while that connection is down. Every message shows ✓ sent,
// ✓✓ delivered or blue ✓✓ read; people see who is typing, who is online, can
// reply with a quote, react, edit for 15 minutes, delete for everyone, report
// and block. Strangers land in "Requests" until accepted.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import {
  ChatAttachment,
  ChatEvent,
  ChatMessage,
  type ChatSettings,
  ChatPerson,
  ChatSocket,
  ChatThread,
  GROUP_TYPES,
  GroupMember,
  MAX_CHAT_FILE,
  REACTIONS,
  REPORT_REASONS,
  SearchHit,
  Tick,
  acceptRequest,
  addMember,
  attachmentUrl,
  blockUser,
  chatAvailable,
  createGroup,
  dayLabel,
  declineRequest,
  deleteGroup,
  deleteMessage,
  downloadAttachment,
  editMessage,
  getChatSettings,
  lastSeenText,
  leaveGroup,
  listContacts,
  listMembers,
  listMessages,
  listThreads,
  markThreadRead,
  messageBody,
  muteThread,
  previewText,
  reactToMessage,
  removeMember,
  removeReaction,
  reportMessage,
  searchMessages,
  sendToThread,
  senderTint,
  setMemberRole,
  splitMentions,
  threadStamp,
  timeOf,
  transferOwner,
  unblockUser,
  updateChatSettings,
  uploadChatFile,
  utc,
} from "../../../lib/chat";
import { userIsActive } from "../../../lib/activity";

type Filter = "all" | "unread" | "groups" | "direct" | "requests";

const LANGS = [
  ["en", "English"], ["sw", "Swahili"], ["fr", "French"], ["es", "Spanish"],
  ["ar", "Arabic"], ["pt", "Portuguese"], ["de", "German"], ["zh", "Chinese"], ["ja", "Japanese"],
] as const;

function GroupIcon({ type }: { type: string }) {
  if (type === "placement") return <Icon name="file-text" size={17} />;
  if (type === "student") return <Icon name="uni" size={17} />;
  if (type === "employer") return <Icon name="brief" size={17} />;
  if (type === "organization") return <Icon name="bldg" size={17} />;
  if (type === "admin") return <Icon name="shield-check" size={17} />;
  return <Icon name="user-check" size={17} />;
}

function Avatar({ thread, size = 44 }: { thread: ChatThread; size?: number }) {
  const online = thread.kind === "direct" && thread.other_user?.online;
  return (
    <span className="wa-av-wrap" style={{ width: size, height: size }}>
      <span className={`wa-av ${thread.kind === "direct" ? "is-round" : ""}`}
        style={{ width: size, height: size, fontSize: Math.round(size / 2.9) }} aria-hidden="true">
        {thread.kind === "group" ? <GroupIcon type={thread.type} /> : thread.initials}
      </span>
      {online && <i className="wa-online-dot" aria-label="online" />}
    </span>
  );
}

function Ticks({ status }: { status?: Tick | null }) {
  if (!status) return null;
  const label = status === "read" ? "Read" : status === "delivered" ? "Delivered" : "Sent";
  return (
    <span className={`wa-ticks ${status}`} aria-label={label} title={label}>
      <Icon name="check" size={11} />
      {status !== "sent" && <Icon name="check" size={11} />}
    </span>
  );
}

function fmtSize(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function AttachmentView({ att, duration }: { att: ChatAttachment; duration?: number | null }) {
  const { toast } = useApp();
  const [url, setUrl] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const needsBlob = att.kind === "image" || att.kind === "voice";
  useEffect(() => {
    if (!needsBlob) return;
    let live = true;
    attachmentUrl(att.url).then((u) => live && setUrl(u)).catch((e) => live && setErr(e.message || "Could not open"));
    return () => { live = false; };
  }, [att.url, needsBlob]);
  if (err) return <span className="wa-att-err"><Icon name="alert-triangle" size={12} /> {err}</span>;
  if (att.kind === "image") {
    return url ? (
      <button type="button" className="wa-att-img" onClick={() => window.open(url, "_blank", "noopener")}>
        <img src={url} alt={att.file_name || "Photo"} />
      </button>
    ) : <span className="wa-att-img loading"><Icon name="spinner" size={16} /></span>;
  }
  if (att.kind === "voice") {
    return (
      <span className="wa-att-voice">
        <Icon name="mic" size={14} />
        {url ? <audio controls preload="metadata" src={url} /> : <Icon name="spinner" size={14} />}
        {duration ? <em>{Math.floor(duration / 60)}:{String(duration % 60).padStart(2, "0")}</em> : null}
      </span>
    );
  }
  return (
    <button type="button" className="wa-att-file" onClick={() => downloadAttachment(att).catch((e) => toast(e.message || "Could not download"))}>
      <span className="wa-att-ico"><Icon name="file-text" size={18} /></span>
      <span className="wa-att-name"><b>{att.file_name}</b><em>{fmtSize(att.size_bytes)} · {att.content_type.split("/").pop()?.toUpperCase().slice(0, 12)}</em></span>
      <Icon name="download" size={14} />
    </button>
  );
}

function MessageText({ text, me }: { text: string; me?: string }) {
  return (
    <>
      {splitMentions(text).map((seg, i) =>
        seg.mention ? <span key={i} className={`wa-mention ${seg.mention === me ? "me" : ""}`}>{seg.text}</span> : <React.Fragment key={i}>{seg.text}</React.Fragment>
      )}
    </>
  );
}

export function MessagesView() {
  const { session, role, toast } = useApp();
  const me = session?.id || "";

  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [draftThread, setDraftThread] = useState<ChatThread | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [olderLoading, setOlderLoading] = useState(false);
  const [highlight, setHighlight] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [mentionMap, setMentionMap] = useState<Record<string, string>>({});
  const [suggest, setSuggest] = useState<{ q: string; start: number } | null>(null);
  const [replyTo, setReplyTo] = useState<ChatMessage | null>(null);
  const [editing, setEditing] = useState<ChatMessage | null>(null);
  const [menuFor, setMenuFor] = useState<string | null>(null);
  const [reportFor, setReportFor] = useState<ChatMessage | null>(null);
  const [infoOpen, setInfoOpen] = useState(false);
  const [members, setMembers] = useState<GroupMember[]>([]);
  const [pickerMode, setPickerMode] = useState<null | "group" | "direct" | "member">(null);
  const [mobilePane, setMobilePane] = useState<"list" | "chat">("list");
  const [connected, setConnected] = useState(false);
  const [typing, setTyping] = useState<Record<string, Record<string, { state: string; until: number }>>>({});
  const [settings, setSettings] = useState<ChatSettings | null>(null);
  const [newBelow, setNewBelow] = useState(0);
  const [recording, setRecording] = useState(false);
  const [recordSecs, setRecordSecs] = useState(0);
  const [uploading, setUploading] = useState(false);

  const scrollRef = useRef<HTMLDivElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const recorderRef = useRef<{ rec: MediaRecorder; stream: MediaStream; start: number; cancel: boolean } | null>(null);
  const socketRef = useRef<ChatSocket | null>(null);
  const activeRef = useRef<ChatThread | null>(null);
  const lastTypingSent = useRef(0);
  const refreshTimer = useRef<number | null>(null);
  const stickToBottom = useRef(true);
  const canChat = typeof window !== "undefined" ? chatAvailable() : false;

  const active: ChatThread | null = useMemo(
    () => draftThread || threads.find((t) => t.id === activeId) || null,
    [draftThread, threads, activeId]
  );
  activeRef.current = active;

  const counts = useMemo(() => ({
    unread: threads.filter((t) => t.unread_count > 0 && !(t.request && !t.request.from_me)).length,
    groups: threads.filter((t) => t.kind === "group").length,
    direct: threads.filter((t) => t.kind === "direct" && !(t.request && !t.request.from_me)).length,
    requests: threads.filter((t) => t.request && !t.request.from_me).length,
  }), [threads]);
  const totalUnread = threads.reduce((s, t) => s + (t.muted || (t.request && !t.request.from_me) ? 0 : t.unread_count || 0), 0);

  // ---------------------------------------------------------------- loading

  const refreshThreads = useCallback(async () => {
    try {
      const list = await listThreads();
      const open = activeRef.current;
      setThreads(open ? list.map((t) => (t.id === open.id ? { ...t, unread_count: 0, mention_count: 0 } : t)) : list);
      setError(null);
      return list;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load conversations");
      return [];
    } finally {
      setLoading(false);
    }
  }, []);

  const softRefresh = useCallback(() => {
    if (refreshTimer.current) window.clearTimeout(refreshTimer.current);
    refreshTimer.current = window.setTimeout(() => void refreshThreads(), 600);
  }, [refreshThreads]);

  const loadMessages = useCallback(async (thread: ChatThread, opts: { quiet?: boolean; around?: string } = {}) => {
    if (!opts.quiet) setMessagesLoading(true);
    try {
      const res = await listMessages(thread, { around: opts.around });
      if (activeRef.current?.id !== thread.id) return;
      setMessages((prev) => {
        const pending = prev.filter((m) => m.pending);
        return [...res.messages, ...pending];
      });
      setHasMore(res.has_more);
      if (opts.around) {
        setHighlight(opts.around);
        window.setTimeout(() => document.getElementById(`msg-${opts.around}`)?.scrollIntoView({ block: "center" }), 60);
        window.setTimeout(() => setHighlight(null), 2500);
      }
    } catch (e) {
      if (!opts.quiet) toast(e instanceof Error ? e.message : "Could not load messages");
    } finally {
      if (!opts.quiet) setMessagesLoading(false);
    }
  }, [toast]);

  const markRead = useCallback((thread: ChatThread) => {
    if (thread.id.startsWith("draft:")) return;
    setThreads((list) => list.map((t) => (t.id === thread.id ? { ...t, unread_count: 0, mention_count: 0 } : t)));
    void markThreadRead(thread.id).catch(() => undefined);
  }, []);

  // first load + settings
  useEffect(() => {
    if (!canChat) {
      setLoading(false);
      setError("Messaging needs the API. Set NEXT_PUBLIC_API_BASE_URL to the backend and reload.");
      return;
    }
    getChatSettings().then(setSettings).catch(() => undefined);
    refreshThreads().then((list) => {
      if (list.length && window.matchMedia("(min-width: 961px)").matches) {
        const first = list.find((t) => !(t.request && !t.request.from_me)) || list[0];
        setActiveId((cur) => cur || first.id);
      }
    });
  }, [canChat, refreshThreads]);

  // open a thread
  useEffect(() => {
    const thread = activeRef.current;
    setReplyTo(null);
    setEditing(null);
    setMenuFor(null);
    setNewBelow(0);
    stickToBottom.current = true;
    if (!thread) { setMessages([]); return; }
    setMessages([]);
    void loadMessages(thread);
    if (!(thread.request && !thread.request.from_me)) markRead(thread);
    if (thread.kind === "group" && !thread.id.startsWith("draft:")) {
      listMembers(thread.id).then(setMembers).catch(() => setMembers([]));
    } else {
      setMembers([]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId, draftThread?.id]);

  // ---------------------------------------------------------------- live events

  const onEvent = useCallback((e: ChatEvent) => {
    const open = activeRef.current;
    if (e.type === "message.new" || e.type === "message.updated") {
      const msg = e.message;
      if (open && open.id === e.thread_id) {
        setMessages((list) => {
          const i = list.findIndex((m) => m.id === msg.id);
          if (i >= 0) {
            const next = list.slice();
            next[i] = { ...msg, translated_content: msg.translated_content ?? list[i].translated_content };
            return next;
          }
          if (e.type === "message.updated") return list;
          // my own echo replaces the optimistic copy
          const pend = msg.is_mine ? list.findIndex((m) => m.pending === "sending" && m.content === msg.content && m.type === msg.type) : -1;
          if (pend >= 0) {
            const next = list.slice();
            next[pend] = msg;
            return next;
          }
          return [...list, msg];
        });
        if (e.type === "message.new" && !msg.is_mine) {
          if (document.visibilityState === "visible" && !(open.request && !open.request.from_me)) markRead(open);
          if (!stickToBottom.current) setNewBelow((n) => n + 1);
          // whoever sent it has stopped typing
          setTyping((t) => {
            const forThread = { ...(t[e.thread_id] || {}) };
            delete forThread[msg.sender_id];
            return { ...t, [e.thread_id]: forThread };
          });
        }
      } else if (e.type === "message.new" && !msg.is_mine) {
        setThreads((list) => list.map((t) => (t.id === e.thread_id ? {
          ...t, unread_count: (t.unread_count || 0) + 1, mention_count: (t.mention_count || 0) + (msg.mentions_me ? 1 : 0),
        } : t)));
        const t = threads.find((x) => x.id === e.thread_id);
        if (settings?.desktop_notifications !== false && document.visibilityState !== "visible" && !t?.muted && "Notification" in window && Notification.permission === "granted") {
          try { new Notification(msg.sender_name || "New message", { body: messageBody(msg).slice(0, 120) || "📎 Attachment", tag: e.thread_id }); } catch { /* ignore */ }
        }
      }
      softRefresh();
    } else if (e.type === "receipt") {
      if (open && open.id === e.thread_id) {
        if (open.kind === "direct") {
          const rank = { sent: 0, delivered: 1, read: 2 } as const;
          setMessages((list) => list.map((m) => (m.is_mine && m.status && rank[m.status] < rank[e.kind] ? { ...m, status: e.kind } : m)));
        } else {
          void loadMessages(open, { quiet: true });
        }
      }
      softRefresh();
    } else if (e.type === "typing") {
      const until = Date.now() + 4500;
      setTyping((t) => ({ ...t, [e.thread_id]: { ...(t[e.thread_id] || {}), [e.user_id]: { state: e.state, until } } }));
    } else if (e.type === "presence") {
      setThreads((list) => list.map((t) => (t.other_user?.id === e.user_id
        ? { ...t, other_user: { ...t.other_user, online: e.online, last_seen: e.last_seen ?? t.other_user.last_seen } } : t)));
    } else if (e.type === "request") {
      softRefresh();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadMessages, markRead, softRefresh, settings, threads]);

  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!canChat) return;
    const socket = new ChatSocket((e) => onEventRef.current(e), (ok) => {
      setConnected(ok);
      if (ok) {
        void refreshThreads();
        const open = activeRef.current;
        if (open) void loadMessages(open, { quiet: true });
      }
    });
    socket.start();
    socketRef.current = socket;
    return () => socket.stop();
  }, [canChat, refreshThreads, loadMessages]);

  // fallback polling only while the live connection is down; a slow safety refresh otherwise
  useEffect(() => {
    if (!canChat) return;
    // The live connection delivers everything; these are safety nets that
    // only run while someone is actually using the page (so the database can sleep).
    const t1 = window.setInterval(() => {
      if (!userIsActive()) return;
      void refreshThreads();
    }, connected ? 300000 : 20000);
    const t2 = window.setInterval(() => {
      const open = activeRef.current;
      if (!connected && open && userIsActive()) void loadMessages(open, { quiet: true });
    }, 6000);
    return () => { window.clearInterval(t1); window.clearInterval(t2); };
  }, [canChat, connected, refreshThreads, loadMessages]);

  // expire typing indicators
  useEffect(() => {
    const t = window.setInterval(() => {
      const now = Date.now();
      setTyping((all) => {
        let changed = false;
        const next: typeof all = {};
        for (const [tid, users] of Object.entries(all)) {
          const kept = Object.fromEntries(Object.entries(users).filter(([, v]) => v.until > now));
          if (Object.keys(kept).length !== Object.keys(users).length) changed = true;
          next[tid] = kept;
        }
        return changed ? next : all;
      });
    }, 1000);
    return () => window.clearInterval(t);
  }, []);

  // when the tab comes back into view, mark the open chat read
  useEffect(() => {
    const onVis = () => {
      const open = activeRef.current;
      if (document.visibilityState === "visible" && open && !(open.request && !open.request.from_me)) markRead(open);
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, [markRead]);

  // ---------------------------------------------------------------- scrolling

  useEffect(() => {
    const node = scrollRef.current;
    if (node && stickToBottom.current && !highlight) node.scrollTop = node.scrollHeight;
  }, [messages, messagesLoading, highlight]);

  const onScroll = async () => {
    const node = scrollRef.current;
    if (!node) return;
    stickToBottom.current = node.scrollHeight - node.scrollTop - node.clientHeight < 80;
    if (stickToBottom.current) setNewBelow(0);
    if (node.scrollTop < 60 && hasMore && !olderLoading && active && messages.length) {
      setOlderLoading(true);
      const before = messages.find((m) => !m.pending)?.created_at;
      const prevHeight = node.scrollHeight;
      try {
        const res = await listMessages(active, { before });
        setMessages((list) => [...res.messages.filter((m) => !list.some((x) => x.id === m.id)), ...list]);
        setHasMore(res.has_more);
        window.requestAnimationFrame(() => { if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight - prevHeight; });
      } catch { /* keep what we have */ } finally {
        setOlderLoading(false);
      }
    }
  };

  const jumpTo = (messageId: string) => {
    const el = document.getElementById(`msg-${messageId}`);
    if (el) {
      el.scrollIntoView({ block: "center", behavior: "smooth" });
      setHighlight(messageId);
      window.setTimeout(() => setHighlight(null), 2000);
    } else if (active) {
      void loadMessages(active, { around: messageId });
    }
  };

  // ---------------------------------------------------------------- search (threads + messages)

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2 || !canChat) { setHits([]); return; }
    const t = window.setTimeout(() => { searchMessages(q).then(setHits).catch(() => setHits([])); }, 300);
    return () => window.clearTimeout(t);
  }, [query, canChat]);

  const visibleThreads = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return threads.filter((t) => {
      const incoming = Boolean(t.request && !t.request.from_me);
      if (filter === "requests") return incoming;
      if (incoming) return false;
      if (filter === "groups" && t.kind !== "group") return false;
      if (filter === "direct" && t.kind !== "direct") return false;
      if (filter === "unread" && !t.unread_count) return false;
      return !needle || t.title.toLowerCase().includes(needle);
    });
  }, [threads, filter, query]);

  // ---------------------------------------------------------------- actions

  const openThread = (thread: ChatThread, aroundMessage?: string) => {
    setDraftThread(null);
    setInfoOpen(false);
    setMobilePane("chat");
    if (thread.id === activeId && aroundMessage) {
      jumpTo(aroundMessage);
      return;
    }
    setActiveId(thread.id);
    if (aroundMessage) window.setTimeout(() => { const t = activeRef.current; if (t) void loadMessages(t, { around: aroundMessage }); }, 50);
  };

  const startDirect = (person: ChatPerson) => {
    setPickerMode(null);
    const existing = threads.find((t) => t.kind === "direct" && t.other_user?.id === person.id);
    if (existing) { openThread(existing); return; }
    const draft: ChatThread = {
      id: `draft:${person.id}`, kind: "direct", title: person.name, type: person.role, description: "",
      initials: person.initials, subtitle: person.context || person.role, member_count: 2, my_role: "member",
      unread_count: 0, other_user: { id: person.id, name: person.name, role: person.role },
      request: person.needs_request ? { from_me: true } : null, last_message: null, last_activity: "",
    };
    setDraftThread(draft);
    setActiveId(draft.id);
    setMessages([]);
    setMobilePane("chat");
    window.setTimeout(() => composerRef.current?.focus(), 60);
  };

  const pushOptimistic = (target: ChatThread, partial: Partial<ChatMessage>): ChatMessage => {
    const optimistic: ChatMessage = {
      id: `local-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, group_id: target.kind === "group" ? target.id : null,
      sender_id: me, recipient_id: target.other_user?.id || null, type: "text", content: "", original_language: "en",
      duration_seconds: null, file_name: null, file_size: null, mime_type: null, created_at: new Date().toISOString(),
      updated_at: null, deleted_at: null, is_edited: false, reply_to_id: replyTo?.id || null,
      reply_to: replyTo ? { id: replyTo.id, sender_id: replyTo.sender_id, sender_name: replyTo.sender_name, type: replyTo.type, preview: messageBody(replyTo).slice(0, 140) } : null,
      translated_content: null, sender_name: session?.name || "You", is_mine: true, status: null, pending: "sending", reactions: [],
      ...partial,
    };
    stickToBottom.current = true;
    setMessages((list) => [...list, optimistic]);
    return optimistic;
  };

  const settle = async (target: ChatThread, localId: string, res: { message: ChatMessage; thread_id?: string }) => {
    setMessages((list) => {
      if (list.some((m) => m.id === res.message.id)) return list.filter((m) => m.id !== localId);
      return list.map((m) => (m.id === localId ? res.message : m));
    });
    if (target.id.startsWith("draft:") && res.thread_id) {
      const fresh = await refreshThreads();
      if (fresh.some((t) => t.id === res.thread_id)) {
        setDraftThread(null);
        setActiveId(res.thread_id);
      }
    } else {
      softRefresh();
    }
  };

  /** "@Name" in the composer → "@[Name](id)" for the server. */
  const encodeMentions = (body: string) => {
    let out = body;
    for (const [name, id] of Object.entries(mentionMap)) {
      out = out.split(`@${name}`).join(`@[${name}](${id})`);
    }
    return out;
  };

  const send = async () => {
    if (!active) return;
    const raw = text.trim();
    if (!raw) return;
    if (editing) {
      const target = editing;
      setEditing(null);
      setText("");
      try {
        const { message } = await editMessage(target.id, encodeMentions(raw));
        setMessages((list) => list.map((m) => (m.id === message.id ? message : m)));
      } catch (e) {
        toast(e instanceof Error ? e.message : "Could not edit");
      }
      return;
    }
    const body = active.kind === "group" ? encodeMentions(raw) : raw;
    const target = active;
    const reply = replyTo;
    setText("");
    setReplyTo(null);
    setMentionMap({});
    const local = pushOptimistic(target, { content: body, type: "text" });
    try {
      const res = await sendToThread(target, { content: body, reply_to_id: reply?.id || null });
      await settle(target, local.id, res);
    } catch (e) {
      setMessages((list) => list.map((m) => (m.id === local.id ? { ...m, pending: "failed" } : m)));
      toast(e instanceof Error ? e.message : "Message did not send");
    }
  };

  const retry = async (m: ChatMessage) => {
    if (!active) return;
    setMessages((list) => list.filter((x) => x.id !== m.id));
    setText(m.content);
    window.setTimeout(() => composerRef.current?.focus(), 30);
  };

  const sendFile = async (file: Blob, kind: "image" | "voice" | "file", name: string, duration?: number) => {
    if (!active) return;
    if (file.size > MAX_CHAT_FILE) { toast("Files can be up to 10 MB"); return; }
    const target = active;
    const reply = replyTo;
    setReplyTo(null);
    const caption = kind === "voice" ? "" : text.trim();
    if (caption) setText("");
    const local = pushOptimistic(target, { type: kind, content: caption, file_name: name, file_size: file.size, duration_seconds: duration ?? null });
    setUploading(true);
    try {
      const up = await uploadChatFile(file, kind, name);
      const res = await sendToThread(target, { content: caption, type: kind, attachment_id: up.attachment_id, reply_to_id: reply?.id || null, duration_seconds: duration ?? null });
      await settle(target, local.id, res);
    } catch (e) {
      setMessages((list) => list.filter((m) => m.id !== local.id));
      toast(e instanceof Error ? e.message : "Could not send the file");
    } finally {
      setUploading(false);
    }
  };

  const startRecording = async () => {
    if (!active || recorderRef.current) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported?.(m)) || "";
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      const chunks: Blob[] = [];
      const state = { rec, stream, start: Date.now(), cancel: false };
      recorderRef.current = state;
      rec.ondataavailable = (ev) => { if (ev.data.size) chunks.push(ev.data); };
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        recorderRef.current = null;
        setRecording(false);
        if (state.cancel) return;
        const secs = Math.max(1, Math.round((Date.now() - state.start) / 1000));
        const type = (rec.mimeType || "audio/webm").split(";")[0];
        const blob = new Blob(chunks, { type });
        if (blob.size) void sendFile(blob, "voice", `voice-${new Date().toISOString().slice(0, 19)}.${type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm"}`, secs);
      };
      rec.start(250);
      setRecording(true);
      setRecordSecs(0);
      socketRef.current?.typing(active.id, true);
    } catch {
      toast("Allow the microphone to record a voice message");
    }
  };

  useEffect(() => {
    if (!recording) return;
    const t = window.setInterval(() => {
      setRecordSecs((s) => s + 1);
      const open = activeRef.current;
      if (open) socketRef.current?.typing(open.id, true);
    }, 1000);
    return () => window.clearInterval(t);
  }, [recording]);

  const stopRecording = (cancel = false) => {
    const r = recorderRef.current;
    if (!r) return;
    r.cancel = cancel;
    if (r.rec.state !== "inactive") r.rec.stop();
  };

  const onCompose = (value: string, caret: number) => {
    setText(value);
    if (active && !editing) {
      const now = Date.now();
      if (now - lastTypingSent.current > 2500 && value.trim()) {
        lastTypingSent.current = now;
        socketRef.current?.typing(active.id);
      }
    }
    if (active?.kind === "group") {
      const before = value.slice(0, caret);
      const m = /(^|\s)@([\w .'-]{0,30})$/.exec(before);
      setSuggest(m ? { q: m[2].toLowerCase(), start: before.length - m[2].length - 1 } : null);
    }
  };

  const pickMention = (member: GroupMember) => {
    if (!suggest) return;
    const first = member.name.split(" ").slice(0, 2).join(" ");
    const caret = composerRef.current?.selectionStart ?? text.length;
    const next = `${text.slice(0, suggest.start)}@${first} ${text.slice(caret)}`;
    setText(next);
    setMentionMap((m) => ({ ...m, [first]: member.user_id }));
    setSuggest(null);
    window.setTimeout(() => composerRef.current?.focus(), 10);
  };

  const toggleReaction = async (m: ChatMessage, emoji: string) => {
    setMenuFor(null);
    const mine = m.reactions?.find((r) => r.mine);
    try {
      if (mine?.emoji === emoji) await removeReaction(m.id);
      else await reactToMessage(m.id, emoji);
      if (!connected && active) void loadMessages(active, { quiet: true });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not react");
    }
  };

  const removeForEveryone = async (m: ChatMessage) => {
    setMenuFor(null);
    if (!window.confirm(m.is_mine ? "Delete this message for everyone?" : "Remove this message for everyone? (moderation)")) return;
    try {
      await deleteMessage(m.id);
      setMessages((list) => list.map((x) => (x.id === m.id ? { ...x, type: "deleted", content: "", attachment: null, reactions: [], deleted_by: m.is_mine ? "sender" : "admin" } : x)));
      softRefresh();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not delete");
    }
  };

  const refreshAfterChange = async () => {
    await refreshThreads();
    if (active) void loadMessages(active, { quiet: true });
  };

  // ---------------------------------------------------------------- derived for the header

  const typingHere = active ? Object.entries(typing[active.id] || {}).filter(([uid]) => uid !== me) : [];
  const nameOf = (uid: string) => members.find((m) => m.user_id === uid)?.name || active?.other_user?.name || "Someone";
  const headerLine = (() => {
    if (!active) return "";
    if (typingHere.length) {
      const [uid, v] = typingHere[0];
      const verb = v.state === "recording" ? "recording audio…" : "typing…";
      return active.kind === "group" ? `${nameOf(uid).split(" ")[0]} is ${verb}` : verb;
    }
    if (active.kind === "group") return `${active.subtitle}${active.my_role !== "member" ? ` · you are ${active.my_role}` : ""}`;
    return lastSeenText(active.other_user?.online, active.other_user?.last_seen) || (active.subtitle || active.other_user?.role || "");
  })();

  const incomingRequest = Boolean(active?.request && !active.request.from_me);
  const outgoingRequest = Boolean(active?.request && active.request.from_me);
  const composerBlocked = active?.blocked ? "blocked" : active?.blocked_me ? "blocked_me" : "";
  const suggestions = suggest ? members.filter((m) => m.user_id !== me && m.name.toLowerCase().includes(suggest.q)).slice(0, 6) : [];

  // ---------------------------------------------------------------- render

  return (
    <div className={`wa ${mobilePane === "chat" ? "wa-show-chat" : ""}`} onClick={() => menuFor && setMenuFor(null)}>
      {/* ---------------- thread list ---------------- */}
      <aside className="wa-list" id="wa-thread-list">
        <header className="wa-list-top">
          <div>
            <h2>Messages {totalUnread > 0 && <span className="wa-count">{totalUnread}</span>}</h2>
            <p className="wa-conn">
              <i className={connected ? "on" : ""} /> {connected ? "Live" : "Connecting…"}
            </p>
          </div>
          <div className="wa-list-actions">
            <button type="button" className="wa-icon-btn" title="New chat" aria-label="New chat" onClick={() => setPickerMode("direct")}>
              <Icon name="chat" size={15} />
            </button>
            {role === "admin" && (
              <button type="button" className="wa-icon-btn" title="New channel" aria-label="New channel" onClick={() => setPickerMode("group")}>
                <Icon name="plus" size={15} />
              </button>
            )}
          </div>
        </header>

        <div className="wa-search">
          <Icon name="search" size={14} />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search chats and messages" aria-label="Search chats and messages" />
          {query && <button type="button" onClick={() => setQuery("")} aria-label="Clear search"><Icon name="x" size={12} /></button>}
        </div>

        <div className="wa-filters" role="tablist" aria-label="Filter conversations">
          {([["all", "All", threads.length - counts.requests], ["unread", "Unread", counts.unread], ["groups", "Channels", counts.groups],
            ["direct", "Direct", counts.direct], ["requests", "Requests", counts.requests]] as [Filter, string, number][])
            .filter(([id, , n]) => id !== "requests" || n > 0)
            .map(([id, label, n]) => (
              <button key={id} type="button" role="tab" aria-selected={filter === id} className={`wa-filter ${filter === id ? "on" : ""} ${id === "requests" ? "req" : ""}`} onClick={() => setFilter(id)}>
                {label}<span>{n}</span>
              </button>
            ))}
        </div>

        <div className="wa-threads">
          {loading && <div className="wa-placeholder"><Icon name="spinner" size={18} /><span>Loading conversations</span></div>}
          {!loading && error && (
            <div className="wa-placeholder wa-error">
              <Icon name="alert-triangle" size={18} /><span>{error}</span>
              <button type="button" className="wa-btn ghost" onClick={() => void refreshThreads()}>Try again</button>
            </div>
          )}
          {!loading && !error && filter === "requests" && (
            <p className="wa-req-note">People you haven't chatted with. They won't see that you read their message until you accept.</p>
          )}
          {!loading && !error && visibleThreads.map((thread) => {
            const t = typing[thread.id] ? Object.entries(typing[thread.id]).filter(([u]) => u !== me) : [];
            return (
              <button key={thread.id} type="button"
                className={`wa-thread ${active?.id === thread.id ? "on" : ""} ${thread.unread_count ? "unread" : ""}`}
                onClick={() => openThread(thread)}>
                <Avatar thread={thread} />
                <span className="wa-thread-main">
                  <span className="wa-thread-line">
                    <b>{thread.title}</b>
                    <em className={thread.unread_count && !thread.muted ? "hot" : ""}>{threadStamp(thread.last_activity)}</em>
                  </span>
                  <span className="wa-thread-line">
                    <span className={`wa-thread-preview ${t.length ? "typing" : ""}`}>
                      {t.length ? (t[0][1].state === "recording" ? "recording audio…" : "typing…") : (
                        <>
                          {thread.last_message?.is_mine && <Ticks status={thread.last_message.status} />}
                          {previewText(thread)}
                        </>
                      )}
                    </span>
                    <span className="wa-thread-flags">
                      {thread.muted && <Icon name="bell" size={11} />}
                      {(thread.mention_count || 0) > 0 && <span className="wa-badge at">@</span>}
                      {thread.unread_count > 0 && <span className={`wa-badge ${thread.muted ? "muted" : ""}`}>{thread.unread_count > 99 ? "99+" : thread.unread_count}</span>}
                    </span>
                  </span>
                </span>
              </button>
            );
          })}
          {!loading && !error && hits.length > 0 && (
            <>
              <div className="wa-section">Messages</div>
              {hits.map((h) => {
                const thread = threads.find((t) => t.id === h.thread_id);
                return (
                  <button key={h.message_id} type="button" className="wa-thread hit" onClick={() => thread && openThread(thread, h.message_id)}>
                    <span className="wa-thread-main">
                      <span className="wa-thread-line"><b>{h.thread_title}</b><em>{threadStamp(h.created_at)}</em></span>
                      <span className="wa-thread-preview">{h.is_mine ? "You: " : h.kind === "group" ? `${h.sender_name}: ` : ""}{h.preview}</span>
                    </span>
                  </button>
                );
              })}
            </>
          )}
          {!loading && !error && visibleThreads.length === 0 && hits.length === 0 && (
            <div className="wa-placeholder">
              <Icon name="inbox" size={20} />
              <span>{threads.length === 0 ? "No conversations yet." : query ? "No chats or messages match." : "Nothing here."}</span>
              {threads.length === 0 && (
                <button type="button" className="wa-btn" onClick={() => setPickerMode("direct")}><Icon name="chat" size={13} /> Start a chat</button>
              )}
            </div>
          )}
        </div>
      </aside>

      {/* ---------------- conversation ---------------- */}
      <section className="wa-conv" aria-label={active ? `Conversation ${active.title}` : "Conversation"}>
        {!active && (
          <div className="wa-blank">
            <span className="wa-blank-mark"><Icon name="chat" size={26} /></span>
            <h3>Your messages</h3>
            <p>Channels and direct chats live here. Messages arrive instantly, and files are encrypted and only open for the people in the chat.</p>
            <div className="wa-blank-actions">
              <button type="button" className="wa-btn" onClick={() => setPickerMode("direct")}><Icon name="chat" size={13} /> New chat</button>
              {role === "admin" && <button type="button" className="wa-btn ghost" onClick={() => setPickerMode("group")}><Icon name="plus" size={13} /> New channel</button>}
            </div>
          </div>
        )}

        {active && (
          <>
            <header className="wa-conv-top">
              <button type="button" className="wa-icon-btn wa-back" aria-label="Back to conversations" onClick={() => setMobilePane("list")}>
                <Icon name="chevron-left" size={16} />
              </button>
              <button type="button" className="wa-conv-who" onClick={() => !active.id.startsWith("draft:") && setInfoOpen((v) => !v)}>
                <Avatar thread={active} size={38} />
                <span className="wa-conv-id">
                  <b>{active.title}</b>
                  <span className={typingHere.length ? "typing" : active.other_user?.online ? "online" : ""}>{headerLine}</span>
                </span>
              </button>
              {!active.id.startsWith("draft:") && (
                <button type="button" className={`wa-icon-btn ${infoOpen ? "on" : ""}`} aria-label="Details" title="Details" onClick={() => setInfoOpen((v) => !v)}>
                  <Icon name="menu" size={16} />
                </button>
              )}
            </header>

            {incomingRequest && (
              <div className="wa-banner">
                <div>
                  <b>{active.title} wants to message you</b>
                  <span>You haven't chatted before. They won't know you've read it until you accept. Replying also accepts.</span>
                </div>
                <div className="wa-banner-actions">
                  <button type="button" className="wa-btn" onClick={() => void acceptRequest(active.id).then(() => { toast("Request accepted"); void refreshAfterChange(); markRead(active); }).catch((e) => toast(e.message))}>Accept</button>
                  <button type="button" className="wa-btn ghost" onClick={() => void declineRequest(active.id).then(() => { toast("Request declined"); setActiveId(null); setMobilePane("list"); void refreshThreads(); }).catch((e) => toast(e.message))}>Decline</button>
                  <button type="button" className="wa-btn danger" onClick={() => active.other_user && void blockUser(active.other_user.id).then(() => { toast(`${active.title} blocked`); setActiveId(null); void refreshThreads(); }).catch((e) => toast(e.message))}>Block</button>
                </div>
              </div>
            )}
            {outgoingRequest && (
              <div className="wa-banner soft">
                <Icon name="clock" size={14} />
                <span>Message request: {active.title} hasn't chatted with you before. You can send up to 3 messages until they accept.</span>
              </div>
            )}

            <div className="wa-msgs" ref={scrollRef} role="log" aria-live="polite" onScroll={() => void onScroll()}>
              {olderLoading && <div className="wa-placeholder small"><Icon name="spinner" size={14} /> Loading earlier messages</div>}
              {!hasMore && !messagesLoading && messages.length > 0 && (
                <div className="wa-e2e"><Icon name="lock" size={11} /> Files in this chat are encrypted and only open for its members. Reported messages are reviewed by the placement office.</div>
              )}
              {messagesLoading && <div className="wa-placeholder"><Icon name="spinner" size={16} /><span>Loading messages</span></div>}
              {!messagesLoading && messages.length === 0 && (
                <div className="wa-day"><span>{active.kind === "group" ? active.description || "No messages yet. Say hello to the channel." : "No messages yet. Say hello 👋"}</span></div>
              )}

              {messages.map((message, index) => {
                const mine = message.is_mine ?? message.sender_id === me;
                const previous = messages[index - 1];
                const newDay = !previous || dayLabel(utc(previous.created_at)) !== dayLabel(utc(message.created_at));
                const continued = !newDay && previous && previous.type !== "system" && previous.sender_id === message.sender_id &&
                  new Date(utc(message.created_at)).getTime() - new Date(utc(previous.created_at)).getTime() < 5 * 60 * 1000;
                if (message.type === "system") {
                  return (
                    <React.Fragment key={message.id}>
                      {newDay && <div className="wa-day"><span>{dayLabel(utc(message.created_at))}</span></div>}
                      <div className="wa-system">{message.content}</div>
                    </React.Fragment>
                  );
                }
                const deleted = message.type === "deleted";
                const menuOpen = menuFor === message.id;
                return (
                  <React.Fragment key={message.id}>
                    {newDay && <div className="wa-day"><span>{dayLabel(utc(message.created_at))}</span></div>}
                    <div id={`msg-${message.id}`} className={`wa-row ${mine ? "mine" : ""} ${continued ? "cont" : ""} ${highlight === message.id ? "flash" : ""} ${message.mentions_me ? "mentioned" : ""}`}>
                      {!mine && active.kind === "group" && (
                        <span className="wa-row-av" style={{ background: senderTint(message.sender_id), visibility: continued ? "hidden" : "visible" }} aria-hidden="true">
                          {(message.sender_name || "M").charAt(0).toUpperCase()}
                        </span>
                      )}
                      <div className="wa-bubble-wrap">
                        {!mine && active.kind === "group" && !continued && (
                          <span className="wa-sender" style={{ color: senderTint(message.sender_id) }}>{message.sender_name || "Member"}</span>
                        )}
                        <div className={`wa-bubble ${mine ? "mine" : ""} ${deleted ? "deleted" : ""} ${message.pending === "failed" ? "failed" : ""}`}
                          onDoubleClick={() => !deleted && !message.pending && setReplyTo(message)}>
                          {message.reply_to && !deleted && (
                            <button type="button" className="wa-quote" onClick={() => jumpTo(message.reply_to!.id)}>
                              <b style={{ color: senderTint(message.reply_to.sender_id) }}>{message.reply_to.sender_id === me ? "You" : message.reply_to.sender_name}</b>
                              <span>{message.reply_to.preview}</span>
                            </button>
                          )}
                          {message.attachment && <AttachmentView att={message.attachment} duration={message.duration_seconds} />}
                          {!message.attachment && message.pending && message.type !== "text" && (
                            <span className="wa-att-file sending"><Icon name="spinner" size={14} /> {message.type === "voice" ? "Sending voice message…" : `Uploading ${message.file_name || "file"}…`}</span>
                          )}
                          {message.legacy_file_url && <span className="wa-att-err"><Icon name="file-text" size={12} /> {message.file_name || "Older attachment"} (no longer available)</span>}
                          {(deleted || message.type === "text" || message.content) && message.type !== "voice" && (
                            <p className={deleted ? "wa-deleted" : ""}>
                              {deleted ? <><Icon name="x" size={11} /> {messageBody(message)}</> : <MessageText text={message.content} me={me} />}
                            </p>
                          )}
                          {!deleted && message.translated_content && message.translated_content !== message.content && (
                            <p className="wa-translated"><Icon name="chat" size={10} /> {message.translated_content}</p>
                          )}
                          <span className="wa-meta">
                            {message.is_edited && <em>edited</em>}
                            {message.pending === "sending" ? <Icon name="clock" size={11} /> : message.pending === "failed" ? (
                              <button type="button" className="wa-retry" onClick={() => void retry(message)}>Not sent · tap to retry</button>
                            ) : (
                              <>
                                <time>{timeOf(utc(message.created_at))}</time>
                                {mine && !deleted && <Ticks status={message.status} />}
                              </>
                            )}
                          </span>
                          {!deleted && !message.pending && (
                            <button type="button" className="wa-more" aria-label="Message actions" onClick={(e) => { e.stopPropagation(); setMenuFor(menuOpen ? null : message.id); }}>
                              <Icon name="chevron-down" size={13} />
                            </button>
                          )}
                          {menuOpen && (
                            <div className={`wa-menu ${mine ? "left" : ""}`} onClick={(e) => e.stopPropagation()} role="menu">
                              <div className="wa-react-row">
                                {REACTIONS.map((emo) => (
                                  <button key={emo} type="button" className={message.reactions?.some((r) => r.mine && r.emoji === emo) ? "on" : ""} onClick={() => void toggleReaction(message, emo)}>{emo}</button>
                                ))}
                              </div>
                              <button type="button" role="menuitem" onClick={() => { setReplyTo(message); setMenuFor(null); composerRef.current?.focus(); }}><Icon name="arrow" size={12} /> Reply</button>
                              {message.type === "text" && <button type="button" role="menuitem" onClick={() => { void navigator.clipboard?.writeText(message.content.replace(/@\[([^\]]+)\]\([^)]+\)/g, "@$1")); setMenuFor(null); toast("Copied"); }}><Icon name="file-text" size={12} /> Copy</button>}
                              {message.can_edit && <button type="button" role="menuitem" onClick={() => { setEditing(message); setReplyTo(null); setText(message.content.replace(/@\[([^\]]+)\]\(([^)]+)\)/g, (_, n, id) => { setMentionMap((m) => ({ ...m, [n]: id })); return `@${n}`; })); setMenuFor(null); window.setTimeout(() => composerRef.current?.focus(), 20); }}><Icon name="file-text" size={12} /> Edit</button>}
                              {message.can_delete && <button type="button" role="menuitem" className="danger" onClick={() => void removeForEveryone(message)}><Icon name="trash" size={12} /> {mine ? "Delete for everyone" : "Remove (moderation)"}</button>}
                              {!mine && <button type="button" role="menuitem" className="danger" onClick={() => { setReportFor(message); setMenuFor(null); }}><Icon name="alert-triangle" size={12} /> Report</button>}
                            </div>
                          )}
                        </div>
                        {(message.reactions?.length || 0) > 0 && (
                          <div className="wa-reactions">
                            {message.reactions!.map((r) => (
                              <button key={r.emoji} type="button" className={r.mine ? "mine" : ""} title={r.names.join(", ")} onClick={() => void toggleReaction(message, r.emoji)}>
                                {r.emoji}{r.count > 1 && <span>{r.count}</span>}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </React.Fragment>
                );
              })}
              {typingHere.length > 0 && (
                <div className="wa-row">
                  <div className="wa-bubble wa-typing-bubble" aria-label="typing">
                    {active.kind === "group" && <em>{nameOf(typingHere[0][0]).split(" ")[0]}</em>}
                    <i /><i /><i />
                  </div>
                </div>
              )}
            </div>

            {newBelow > 0 && (
              <button type="button" className="wa-newpill" onClick={() => { stickToBottom.current = true; setNewBelow(0); scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" }); }}>
                <Icon name="chevron-down" size={12} /> {newBelow} new message{newBelow === 1 ? "" : "s"}
              </button>
            )}

            {composerBlocked ? (
              <div className="wa-composer blocked">
                {composerBlocked === "blocked" ? (
                  <>You blocked {active.title}. <button type="button" className="wa-link" onClick={() => active.other_user && void unblockUser(active.other_user.id).then(() => { toast("Unblocked"); void refreshAfterChange(); })}>Unblock</button></>
                ) : <>You can't reply to this conversation.</>}
              </div>
            ) : (
              <div className="wa-compose-area">
                {(replyTo || editing) && (
                  <div className="wa-compose-ctx">
                    <Icon name={editing ? "file-text" : "arrow"} size={13} />
                    <div>
                      <b>{editing ? "Editing message" : `Replying to ${replyTo!.sender_id === me ? "yourself" : replyTo!.sender_name}`}</b>
                      <span>{messageBody((editing || replyTo)!).replace(/@\[([^\]]+)\]\([^)]+\)/g, "@$1").slice(0, 120) || "Attachment"}</span>
                    </div>
                    <button type="button" className="wa-icon-btn" aria-label="Cancel" onClick={() => { setReplyTo(null); if (editing) { setEditing(null); setText(""); } }}><Icon name="x" size={13} /></button>
                  </div>
                )}
                {suggestions.length > 0 && (
                  <ul className="wa-suggest" role="listbox" aria-label="Mention someone">
                    {suggestions.map((m) => (
                      <li key={m.user_id}><button type="button" onMouseDown={(e) => { e.preventDefault(); pickMention(m); }}>
                        <span className="wa-row-av" style={{ background: senderTint(m.user_id) }}>{m.initials}</span>
                        <b>{m.name}</b><em>{m.account_role}</em>
                      </button></li>
                    ))}
                  </ul>
                )}
                {recording ? (
                  <div className="wa-composer recording">
                    <button type="button" className="wa-icon-btn" aria-label="Cancel recording" onClick={() => stopRecording(true)}><Icon name="trash" size={15} /></button>
                    <span className="wa-rec-dot" />
                    <span className="wa-rec-time">{Math.floor(recordSecs / 60)}:{String(recordSecs % 60).padStart(2, "0")}</span>
                    <span className="wa-rec-hint">Recording… tap send when you're done</span>
                    <button type="button" className="wa-send" aria-label="Send voice message" onClick={() => stopRecording(false)}><Icon name="send" size={16} /></button>
                  </div>
                ) : (
                  <div className="wa-composer">
                    <input ref={fileInputRef} type="file" style={{ display: "none" }}
                      accept="image/jpeg,image/png,image/webp,image/gif,application/pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.csv,.zip,audio/*"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        e.target.value = "";
                        if (!file) return;
                        const kind = file.type.startsWith("image/") ? "image" : file.type.startsWith("audio/") ? "voice" : "file";
                        void sendFile(file, kind, file.name);
                      }} />
                    <button type="button" className="wa-icon-btn" onClick={() => fileInputRef.current?.click()} disabled={uploading || Boolean(editing)} aria-label="Attach a photo or file" title="Photo or document (up to 10 MB)">
                      <Icon name="upload" size={15} />
                    </button>
                    <textarea ref={composerRef} value={text} rows={1} aria-label="Message"
                      placeholder={editing ? "Edit your message" : active.kind === "group" ? `Message #${active.title} — type @ to mention` : "Type a message"}
                      onChange={(e) => onCompose(e.target.value, e.target.selectionStart)}
                      onPaste={(e) => {
                        const f = Array.from(e.clipboardData.files || [])[0];
                        if (f && f.type.startsWith("image/")) { e.preventDefault(); void sendFile(f, "image", f.name || "pasted-image.png"); }
                      }}
                      onKeyDown={(e) => {
                        if (suggestions.length && (e.key === "Enter" || e.key === "Tab")) { e.preventDefault(); pickMention(suggestions[0]); return; }
                        if (e.key === "Escape") { setSuggest(null); setReplyTo(null); if (editing) { setEditing(null); setText(""); } }
                        if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(); }
                        if (e.key === "ArrowUp" && !text) {
                          const last = [...messages].reverse().find((m) => m.is_mine && m.can_edit);
                          if (last) { e.preventDefault(); setEditing(last); setText(last.content); }
                        }
                      }} />
                    {text.trim() || editing ? (
                      <button type="button" className="wa-send" onClick={() => void send()} aria-label={editing ? "Save edit" : "Send message"}>
                        <Icon name={editing ? "check" : "send"} size={16} />
                      </button>
                    ) : (
                      <button type="button" className="wa-send mic" onClick={() => void startRecording()} disabled={uploading} aria-label="Record a voice message" title="Record a voice message">
                        <Icon name="mic" size={16} />
                      </button>
                    )}
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </section>

      {/* ---------------- details panel ---------------- */}
      {infoOpen && active && !active.id.startsWith("draft:") && (
        <DetailsPanel
          thread={active}
          me={me}
          isAdmin={role === "admin"}
          members={members}
          settings={settings}
          onSettings={(patch) => {
            setSettings((s) => (s ? { ...s, ...patch } : s));
            void updateChatSettings(patch).then(setSettings).catch(() => toast("Could not save"));
          }}
          onClose={() => setInfoOpen(false)}
          onAddPeople={() => setPickerMode("member")}
          reloadMembers={() => listMembers(active.id).then(setMembers).catch(() => undefined)}
          onLeft={() => { setInfoOpen(false); setActiveId(null); setMobilePane("list"); void refreshThreads(); }}
          onChanged={() => void refreshAfterChange()}
        />
      )}

      {pickerMode && (
        <PeoplePicker
          mode={pickerMode}
          existingIds={pickerMode === "member" ? members.map((m) => m.user_id) : []}
          onClose={() => setPickerMode(null)}
          onPick={(person) => {
            if (pickerMode === "member" && active) {
              void addMember(active.id, person.id)
                .then(async () => { setMembers(await listMembers(active.id)); toast(`${person.name} added`); setPickerMode(null); })
                .catch((e) => toast(e instanceof Error ? e.message : "Could not add"));
              return;
            }
            startDirect(person);
          }}
          onCreated={async (thread) => {
            setPickerMode(null);
            await refreshThreads();
            setDraftThread(null);
            setActiveId(thread.id);
            setMobilePane("chat");
            toast("Channel created");
          }}
        />
      )}

      {reportFor && (
        <ReportDialog message={reportFor} onClose={() => setReportFor(null)} onDone={(blocked) => {
          setReportFor(null);
          toast(blocked ? "Reported and blocked. Thank you." : "Reported to the placement office. Thank you.");
          if (blocked) void refreshAfterChange();
        }} />
      )}
    </div>
  );
}

// ---------------------------------------------------------------- details panel

function DetailsPanel({
  thread, me, isAdmin, members, settings, onSettings, onClose, onAddPeople, reloadMembers, onLeft, onChanged,
}: {
  thread: ChatThread; me: string; isAdmin: boolean; members: GroupMember[]; settings: ChatSettings | null;
  onSettings: (patch: Partial<ChatSettings>) => void; onClose: () => void; onAddPeople: () => void;
  reloadMembers: () => void; onLeft: () => void; onChanged: () => void;
}) {
  const { toast } = useApp();
  const myRole = members.find((m) => m.user_id === me)?.role || thread.my_role;
  const canManage = isAdmin || myRole === "owner" || myRole === "admin";
  const isOwner = isAdmin || myRole === "owner";
  const [muted, setMuted] = useState(Boolean(thread.muted));

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); toast(ok); reloadMembers(); onChanged(); } catch (e) { toast(e instanceof Error ? e.message : "Could not do that"); }
  };

  return (
    <aside className="wa-info" aria-label="Details">
      <header className="wa-info-top">
        <h3>{thread.kind === "group" ? "Channel info" : "Contact info"}</h3>
        <button type="button" className="wa-icon-btn" aria-label="Close details" onClick={onClose}><Icon name="x" size={15} /></button>
      </header>
      <div className="wa-info-hero">
        <Avatar thread={thread} size={62} />
        <b>{thread.title}</b>
        <span>
          {thread.kind === "group"
            ? `${GROUP_TYPES.find((t) => t.value === thread.type)?.label || thread.type} · ${members.length || thread.member_count} members`
            : `${(thread.other_user?.role || "").replace(/^\w/, (c) => c.toUpperCase())}${thread.other_user ? ` · ${lastSeenText(thread.other_user.online, thread.other_user.last_seen) || "—"}` : ""}`}
        </span>
      </div>
      {thread.description && <p className="wa-info-about">{thread.description}</p>}

      {thread.kind === "group" && (
        <div className="wa-info-block">
          <label className="wa-switch">
            <input type="checkbox" checked={muted} onChange={(e) => {
              const v = e.target.checked;
              setMuted(v);
              void muteThread(thread.id, v).then(onChanged).catch(() => toast("Could not change"));
            }} />
            Mute notifications <em>(you still get @mentions)</em>
          </label>
        </div>
      )}

      <div className="wa-info-block">
        <div className="wa-info-head"><span>Language &amp; privacy</span></div>
        <select value={settings?.preferred_language || "en"} onChange={(e) => onSettings({ preferred_language: e.target.value })} className="wa-select" aria-label="Translate messages into">
          {LANGS.map(([v, l]) => <option key={v} value={v}>Translate into {l}</option>)}
        </select>
        <label className="wa-switch"><input type="checkbox" checked={settings?.auto_translate ?? true} onChange={(e) => onSettings({ auto_translate: e.target.checked })} /> Auto-translate incoming messages</label>
        <label className="wa-switch"><input type="checkbox" checked={settings?.read_receipts ?? true} onChange={(e) => onSettings({ read_receipts: e.target.checked })} /> Read receipts <em>(off: you won't see others' either)</em></label>
        <label className="wa-switch"><input type="checkbox" checked={settings?.show_last_seen ?? true} onChange={(e) => onSettings({ show_last_seen: e.target.checked })} /> Show my online & last seen</label>
        <label className="wa-switch"><input type="checkbox" checked={settings?.desktop_notifications ?? true} onChange={(e) => {
          onSettings({ desktop_notifications: e.target.checked });
          if (e.target.checked && "Notification" in window && Notification.permission === "default") void Notification.requestPermission();
        }} /> Desktop notifications</label>
      </div>

      {thread.kind === "group" ? (
        <div className="wa-info-block">
          <div className="wa-info-head">
            <span>{members.length} members</span>
            {canManage && <button type="button" className="wa-link" onClick={onAddPeople}>Add people</button>}
          </div>
          <ul className="wa-members">
            {members.map((m) => (
              <li key={m.user_id}>
                <span className="wa-av-wrap" style={{ width: 30, height: 30 }}>
                  <span className="wa-row-av" style={{ background: senderTint(m.user_id) }} aria-hidden="true">{m.initials}</span>
                  {m.online && <i className="wa-online-dot" />}
                </span>
                <span>
                  <b>{m.name}{m.user_id === me ? " (you)" : ""}</b>
                  <em>{m.role !== "member" ? `${m.role} · ` : ""}{m.account_role}</em>
                </span>
                {m.user_id !== me && m.role !== "owner" && (canManage || isOwner) && (
                  <span className="wa-member-acts">
                    {isOwner && (m.role === "admin"
                      ? <button type="button" className="wa-link" onClick={() => void act(() => setMemberRole(thread.id, m.user_id, "member"), "Admin removed")}>Remove admin</button>
                      : <button type="button" className="wa-link" onClick={() => void act(() => setMemberRole(thread.id, m.user_id, "admin"), `${m.name} is now an admin`)}>Make admin</button>)}
                    {isOwner && <button type="button" className="wa-link" onClick={() => window.confirm(`Make ${m.name} the owner? You'll become an admin.`) && void act(() => transferOwner(thread.id, m.user_id), "Ownership transferred")}>Make owner</button>}
                    {(isOwner || m.role === "member") && <button type="button" className="wa-link danger" onClick={() => window.confirm(`Remove ${m.name}?`) && void act(() => removeMember(thread.id, m.user_id), `${m.name} removed`)}>Remove</button>}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : thread.other_user && (
        <div className="wa-info-block">
          {thread.blocked ? (
            <button type="button" className="wa-btn ghost" onClick={() => void act(() => unblockUser(thread.other_user!.id), "Unblocked")}><Icon name="check" size={13} /> Unblock {thread.title}</button>
          ) : (
            <button type="button" className="wa-btn danger" onClick={() => window.confirm(`Block ${thread.title}? They won't be able to message you.`) && void act(() => blockUser(thread.other_user!.id), `${thread.title} blocked`)}><Icon name="lock" size={13} /> Block {thread.title}</button>
          )}
          <p className="wa-muted" style={{ marginTop: 8 }}>To report a message, open its menu (˅) and choose Report.</p>
        </div>
      )}

      {thread.kind === "group" && (
        <>
          {isOwner && (
            <button type="button" className="wa-btn danger" onClick={() => window.confirm(`Delete #${thread.title}? Members lose access; history is kept for the placement office.`) && void deleteGroup(thread.id).then(() => { toast("Channel deleted"); onLeft(); }).catch((e) => toast(e.message))}>
              <Icon name="trash" size={13} /> Delete channel
            </button>
          )}
          <button type="button" className="wa-btn danger ghost" onClick={() => window.confirm(`Leave #${thread.title}?`) && void leaveGroup(thread.id).then(() => { toast("You left the channel"); onLeft(); }).catch((e) => toast(e.message))}>
            <Icon name="x" size={13} /> Leave channel
          </button>
        </>
      )}
    </aside>
  );
}

// ---------------------------------------------------------------- report

function ReportDialog({ message, onClose, onDone }: { message: ChatMessage; onClose: () => void; onDone: (blocked: boolean) => void }) {
  const { toast } = useApp();
  const [reason, setReason] = useState<string>("spam");
  const [note, setNote] = useState("");
  const [block, setBlock] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <div className="wa-modal-veil" onClick={onClose} role="presentation">
      <div className="wa-modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Report message">
        <header><h3>Report message</h3><button type="button" className="wa-icon-btn" onClick={onClose} aria-label="Close"><Icon name="x" size={15} /></button></header>
        <blockquote className="wa-report-quote"><b>{message.sender_name}</b>{messageBody(message).replace(/@\[([^\]]+)\]\([^)]+\)/g, "@$1").slice(0, 300) || message.attachment?.file_name || "Attachment"}</blockquote>
        <div className="wa-modal-fields">
          <label><span>What's wrong?</span>
            <select value={reason} onChange={(e) => setReason(e.target.value)}>
              {REPORT_REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
            </select>
          </label>
          <label><span>Anything else? (optional)</span>
            <textarea rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Tell the placement office what happened" />
          </label>
          <label className="wa-switch"><input type="checkbox" checked={block} onChange={(e) => setBlock(e.target.checked)} /> Also block {message.sender_name}</label>
        </div>
        <p className="wa-muted" style={{ padding: "0 18px" }}>The placement office sees this message and a few around it. {message.sender_name} isn't told who reported it.</p>
        <footer>
          <button type="button" className="wa-btn ghost" onClick={onClose}>Cancel</button>
          <button type="button" className="wa-btn danger" disabled={busy} onClick={() => {
            setBusy(true);
            void reportMessage(message.id, reason, note.trim(), block).then(() => onDone(block)).catch((e) => toast(e.message || "Could not report")).finally(() => setBusy(false));
          }}>{busy ? "Sending…" : "Report"}</button>
        </footer>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- people picker

function PeoplePicker({
  mode, existingIds, onClose, onPick, onCreated,
}: {
  mode: "group" | "direct" | "member";
  existingIds: string[];
  onClose: () => void;
  onPick: (person: ChatPerson) => void;
  onCreated: (thread: ChatThread) => void;
}) {
  const [query, setQuery] = useState("");
  const [people, setPeople] = useState<ChatPerson[]>([]);
  const [loading, setLoading] = useState(true);
  const [name, setName] = useState("");
  const [type, setType] = useState<string>("placement");
  const [description, setDescription] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const q = query.trim();
    setLoading(true);
    const t = window.setTimeout(() => {
      listContacts(q.length >= 3 ? q : "").then((list) => {
        const needle = q.toLowerCase();
        setPeople(list.filter((p) => !existingIds.includes(p.id) && (!needle || p.name.toLowerCase().includes(needle) || (p.context || "").toLowerCase().includes(needle))));
      }).catch(() => setPeople([])).finally(() => setLoading(false));
    }, q.length >= 3 ? 300 : 0);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query]);

  const toggle = (id: string) => setSelected((list) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]));

  const create = async () => {
    if (name.trim().length < 2) { setError("Give the channel a name"); return; }
    setBusy(true);
    setError(null);
    try {
      onCreated(await createGroup({ name: name.trim(), type, description: description.trim(), member_ids: selected }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the channel");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="wa-modal-veil" onClick={onClose} role="presentation">
      <div className="wa-modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true"
        aria-label={mode === "group" ? "New channel" : mode === "member" ? "Add people" : "New chat"}>
        <header>
          <h3>{mode === "group" ? "New channel" : mode === "member" ? "Add people" : "New chat"}</h3>
          <button type="button" className="wa-icon-btn" onClick={onClose} aria-label="Close"><Icon name="x" size={15} /></button>
        </header>
        {mode === "group" && (
          <div className="wa-modal-fields">
            <label><span>Channel name</span><input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Summer Placement 2026" autoFocus maxLength={80} /></label>
            <label><span>Type</span>
              <select value={type} onChange={(e) => setType(e.target.value)}>
                {GROUP_TYPES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            </label>
            <label><span>Description</span><input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What is this channel for?" maxLength={500} /></label>
          </div>
        )}
        <div className="wa-search">
          <Icon name="search" size={14} />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={mode === "direct" ? "Search by name (3+ letters) or email" : "Search people"} aria-label="Search people" autoFocus={mode !== "group"} />
        </div>
        <ul className="wa-people">
          {loading && <li className="wa-muted"><Icon name="spinner" size={12} /> Loading…</li>}
          {!loading && people.map((person) => {
            const checked = selected.includes(person.id);
            return (
              <li key={person.id}>
                <button type="button" className={checked ? "on" : ""} disabled={person.blocked && mode === "direct"} onClick={() => (mode === "group" ? toggle(person.id) : onPick(person))}>
                  <span className="wa-row-av" style={{ background: senderTint(person.id) }} aria-hidden="true">{person.initials}</span>
                  <span>
                    <b>{person.name}</b>
                    <em>{person.blocked ? "Blocked" : person.context || (person.needs_request ? "New contact · sends a message request" : person.role)}</em>
                  </span>
                  {mode === "group" && <span className={`wa-tick ${checked ? "on" : ""}`}>{checked && <Icon name="check" size={12} />}</span>}
                </button>
              </li>
            );
          })}
          {!loading && people.length === 0 && (
            <li className="wa-muted">{query.trim().length < 3 && mode === "direct" ? "Type at least 3 letters to find someone new." : "No people match that search."}</li>
          )}
        </ul>
        {error && <p className="wa-modal-error">{error}</p>}
        {mode === "group" && (
          <footer>
            <span className="wa-muted">{selected.length} selected</span>
            <button type="button" className="wa-btn" onClick={() => void create()} disabled={busy}>{busy ? "Creating" : "Create channel"}</button>
          </footer>
        )}
      </div>
    </div>
  );
}

export default MessagesView;
