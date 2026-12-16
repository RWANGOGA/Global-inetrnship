// Chat / messaging client.
//
// Talks to /chat on the API and keeps one live connection (WebSocket) for
// new messages, edits, reactions, ticks, typing and presence. Polling stays
// as a slow safety net, so a dropped connection never loses messages.
import { API_BASE, ApiError, getToken } from "./api";

export type ChatMessageType = "text" | "voice" | "image" | "file" | "system" | "deleted";
export type Tick = "sent" | "delivered" | "read";

export interface ChatPerson {
  id: string;
  name: string;
  role: string;
  initials: string;
  context?: string;
  blocked?: boolean;
  needs_request?: boolean;
}

export interface ChatPreview {
  id: string;
  content: string;
  type: ChatMessageType;
  sender_id: string;
  sender_name: string;
  created_at: string;
  is_mine: boolean;
  status?: Tick | null;
}

export interface ChatThread {
  id: string;
  kind: "group" | "direct";
  title: string;
  type: string;
  description: string;
  initials: string;
  subtitle: string;
  member_count: number;
  my_role: string;
  unread_count: number;
  mention_count?: number;
  muted?: boolean;
  request?: { from_me: boolean } | null;
  blocked?: boolean;
  blocked_me?: boolean;
  other_user?: { id: string; name: string; role: string; online?: boolean; last_seen?: string | null };
  last_message: ChatPreview | null;
  last_activity: string;
}

export interface ChatAttachment {
  id: string;
  kind: "image" | "voice" | "file";
  file_name: string;
  content_type: string;
  size_bytes: number;
  url: string;
}

export interface ChatReaction {
  emoji: string;
  count: number;
  mine: boolean;
  names: string[];
}

export interface ChatMessage {
  id: string;
  thread_id?: string | null;
  group_id: string | null;
  sender_id: string;
  recipient_id: string | null;
  type: ChatMessageType;
  content: string;
  original_language: string;
  duration_seconds: number | null;
  file_name: string | null;
  file_size: number | null;
  mime_type: string | null;
  created_at: string;
  updated_at: string | null;
  deleted_at: string | null;
  deleted_by?: string;
  is_edited: boolean;
  read?: boolean;
  reply_to_id: string | null;
  reply_to?: { id: string; sender_id: string; sender_name: string; type: string; preview: string } | null;
  translations?: Record<string, string>;
  translated_content: string | null;
  sender_name: string;
  attachment?: ChatAttachment | null;
  legacy_file_url?: string | null;
  mentions?: string[];
  mentions_me?: boolean;
  reactions?: ChatReaction[];
  is_mine?: boolean;
  status?: Tick | null;
  can_edit?: boolean;
  can_delete?: boolean;
  /** Client-only: still uploading / sending, or failed. */
  pending?: "sending" | "failed";
}

export interface GroupMember {
  id: string;
  group_id: string;
  user_id: string;
  role: string;
  joined_at: string;
  is_muted: boolean;
  name: string;
  initials: string;
  account_role?: string;
  online?: boolean;
}

export const GROUP_TYPES = [
  { value: "placement", label: "Placement cohort" },
  { value: "student", label: "Students" },
  { value: "employer", label: "Employers" },
  { value: "organization", label: "Organisation" },
  { value: "mixed", label: "Mixed" },
  { value: "admin", label: "Placement office" },
] as const;

export const REACTIONS = ["👍", "❤️", "😂", "😮", "😢", "🙏", "🎉", "✅"] as const;
export const REPORT_REASONS = [
  { value: "spam", label: "Spam" },
  { value: "scam", label: "Scam or asking for money" },
  { value: "harassment", label: "Harassment or bullying" },
  { value: "inappropriate", label: "Inappropriate content" },
  { value: "other", label: "Something else" },
] as const;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    const detail = payload?.detail;
    throw new ApiError(res.status, typeof detail === "string" ? detail : Array.isArray(detail) ? detail[0]?.msg || `HTTP ${res.status}` : `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export function chatAvailable(): boolean {
  return API_BASE.length > 0 && Boolean(getToken());
}

// ---- inbox & messages ----

export async function listThreads(): Promise<ChatThread[]> {
  const data = await request<{ threads: ChatThread[] }>("/chat/threads");
  return data.threads || [];
}

export async function listMessages(
  thread: ChatThread,
  opts: { before?: string; around?: string; limit?: number } = {}
): Promise<{ messages: ChatMessage[]; has_more: boolean }> {
  if (thread.id.startsWith("draft:")) return { messages: [], has_more: false };
  const q = new URLSearchParams({ limit: String(opts.limit || 50) });
  if (opts.before) q.set("before", opts.before);
  if (opts.around) q.set("around", opts.around);
  const data = await request<{ messages: ChatMessage[]; has_more: boolean }>(`/chat/threads/${thread.id}/messages?${q}`);
  return { messages: data.messages || [], has_more: Boolean(data.has_more) };
}

export interface OutgoingMessage {
  content: string;
  type?: "text" | "voice" | "image" | "file";
  attachment_id?: string | null;
  reply_to_id?: string | null;
  duration_seconds?: number | null;
}

export async function sendToThread(
  thread: ChatThread,
  msg: OutgoingMessage
): Promise<{ message: ChatMessage; thread_id?: string; request?: boolean }> {
  const payload = { type: "text", ...msg };
  if (thread.id.startsWith("draft:") || (thread.kind === "direct" && !thread.id)) {
    const otherId = thread.other_user?.id;
    if (!otherId) throw new Error("This conversation has no recipient");
    return request("/chat/direct", { method: "POST", body: JSON.stringify({ recipient_id: otherId, ...payload }) });
  }
  return request(`/chat/threads/${thread.id}/messages`, { method: "POST", body: JSON.stringify(payload) });
}

export async function sendDirectMessage(recipientId: string, content: string): Promise<void> {
  await request("/chat/direct", { method: "POST", body: JSON.stringify({ recipient_id: recipientId, content, type: "text" }) });
}

export async function markThreadRead(threadId: string): Promise<void> {
  if (threadId.startsWith("draft:")) return;
  await request(`/chat/threads/${threadId}/read`, { method: "POST" });
}

export const editMessage = (id: string, content: string) =>
  request<{ message: ChatMessage }>(`/chat/messages/${id}`, { method: "PATCH", body: JSON.stringify({ content }) });
export const deleteMessage = (id: string) => request(`/chat/messages/${id}`, { method: "DELETE" });
export const reactToMessage = (id: string, emoji: string) =>
  request(`/chat/messages/${id}/reaction`, { method: "PUT", body: JSON.stringify({ emoji }) });
export const removeReaction = (id: string) => request(`/chat/messages/${id}/reaction`, { method: "DELETE" });
export const reportMessage = (id: string, reason: string, note: string, block: boolean) =>
  request<{ reported: boolean }>(`/chat/messages/${id}/report`, { method: "POST", body: JSON.stringify({ reason, note, block }) });

export const acceptRequest = (threadId: string) => request(`/chat/requests/${threadId}/accept`, { method: "POST" });
export const declineRequest = (threadId: string) => request(`/chat/requests/${threadId}/decline`, { method: "POST" });
export const blockUser = (userId: string) => request("/chat/blocks", { method: "POST", body: JSON.stringify({ user_id: userId }) });
export const unblockUser = (userId: string) => request(`/chat/blocks/${encodeURIComponent(userId)}`, { method: "DELETE" });
export const muteThread = (threadId: string, muted: boolean) =>
  request<{ muted: boolean }>(`/chat/threads/${threadId}/mute?muted=${muted}`, { method: "POST" });

export interface SearchHit {
  thread_id: string;
  thread_title: string;
  kind: "group" | "direct";
  message_id: string;
  sender_name: string;
  is_mine: boolean;
  preview: string;
  created_at: string;
}
export async function searchMessages(q: string): Promise<SearchHit[]> {
  const data = await request<{ results: SearchHit[] }>(`/chat/search?q=${encodeURIComponent(q)}`);
  return data.results || [];
}

export async function listContacts(q = ""): Promise<ChatPerson[]> {
  const data = await request<{ contacts: ChatPerson[] }>(`/chat/contacts${q ? `?q=${encodeURIComponent(q)}` : ""}`);
  return data.contacts || [];
}

// ---- channels ----

export async function listMembers(groupId: string): Promise<GroupMember[]> {
  const data = await request<{ participants: GroupMember[] }>(`/chat/groups/${groupId}/members`);
  return data.participants || [];
}

export async function createGroup(input: { name: string; type: string; description: string; member_ids: string[] }): Promise<ChatThread> {
  const data = await request<{ group: ChatThread }>("/chat/groups", { method: "POST", body: JSON.stringify(input) });
  return data.group;
}

export async function addMember(groupId: string, userId: string, role: "member" | "admin" = "member"): Promise<void> {
  await request(`/chat/groups/${groupId}/members`, { method: "POST", body: JSON.stringify({ user_id: userId, role }) });
}

export async function setMemberRole(groupId: string, userId: string, role: "member" | "admin"): Promise<void> {
  await request(`/chat/groups/${groupId}/members/${encodeURIComponent(userId)}`, { method: "PATCH", body: JSON.stringify({ role }) });
}

export async function transferOwner(groupId: string, userId: string): Promise<void> {
  await request(`/chat/groups/${groupId}/owner`, { method: "POST", body: JSON.stringify({ user_id: userId }) });
}

export async function removeMember(groupId: string, userId: string): Promise<void> {
  await request(`/chat/groups/${groupId}/members/${encodeURIComponent(userId)}`, { method: "DELETE" });
}

export async function deleteGroup(groupId: string): Promise<void> {
  await request(`/chat/groups/${groupId}`, { method: "DELETE" });
}

export async function leaveGroup(groupId: string): Promise<void> {
  await request(`/chat/groups/${groupId}/leave`, { method: "POST" });
}

// ---- files (encrypted on the server; opened with your sign-in) ----

export interface ChatUploadResult extends ChatAttachment {
  attachment_id: string;
  file_size: number;
  mime_type: string;
}

export const MAX_CHAT_FILE = 10 * 1024 * 1024;

export async function uploadChatFile(file: Blob, kind: "image" | "voice" | "file", fileName?: string): Promise<ChatUploadResult> {
  const token = getToken();
  const form = new FormData();
  form.append("file", file, fileName || (file instanceof File ? file.name : "upload"));
  form.append("kind", kind);
  const res = await fetch(`${API_BASE}/chat/upload`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: form,
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    throw new ApiError(res.status, payload?.detail ?? `HTTP ${res.status}`);
  }
  return (await res.json()) as ChatUploadResult;
}

const blobCache = new Map<string, Promise<string>>();

/** An object URL for a chat file (fetched with the sign-in token, cached per page). */
export function attachmentUrl(path: string): Promise<string> {
  let p = blobCache.get(path);
  if (!p) {
    p = (async () => {
      const res = await fetch(`${API_BASE}${path}`, { headers: { Authorization: `Bearer ${getToken() || ""}` } });
      if (!res.ok) throw new ApiError(res.status, res.status === 410 ? "This file is no longer available" : "Could not open the file");
      return URL.createObjectURL(await res.blob());
    })();
    blobCache.set(path, p);
    p.catch(() => blobCache.delete(path));
  }
  return p;
}

export async function downloadAttachment(att: ChatAttachment): Promise<void> {
  const url = await attachmentUrl(att.url);
  const a = document.createElement("a");
  a.href = url;
  a.download = att.file_name || "file";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// ---- settings, presence ----

export interface ChatSettings {
  preferred_language: string;
  auto_translate: boolean;
  show_original: boolean;
  notification_sound: boolean;
  desktop_notifications: boolean;
  theme: string;
  font_size: number;
  show_last_seen?: boolean;
  read_receipts?: boolean;
}

export async function getChatSettings(): Promise<ChatSettings> {
  return (await request<{ settings: ChatSettings }>("/chat/settings")).settings;
}

export async function updateChatSettings(patch: Partial<ChatSettings>): Promise<ChatSettings> {
  return (await request<{ settings: ChatSettings }>("/chat/settings", { method: "PATCH", body: JSON.stringify(patch) })).settings;
}

// ---- moderation (admin) ----

export interface ChatReport {
  id: string;
  message_id: string;
  reason: string;
  note: string;
  snapshot: string;
  status: "open" | "removed" | "dismissed";
  created_at: string;
  where: string;
  reporter: { id: string; name: string };
  reported_user: { id: string; name: string; reports: number };
  message_removed: boolean;
  context: { id: string; sender_name: string; preview: string; created_at: string; reported: boolean }[];
  resolution_note: string;
  reviewed_at: string | null;
}
export async function listChatReports(status: "open" | "removed" | "dismissed" | "all" = "open") {
  return request<{ reports: ChatReport[]; open: number }>(`/chat/reports?status=${status}`);
}
export const resolveChatReport = (id: string, action: "remove" | "dismiss", note: string) =>
  request(`/chat/reports/${id}/resolve`, { method: "POST", body: JSON.stringify({ action, note }) });

// ---- live connection ----

export type ChatEvent =
  | { type: "ready"; user_id: string }
  | { type: "message.new" | "message.updated"; thread_id: string; message: ChatMessage }
  | { type: "receipt"; thread_id: string; user_id: string; kind: "delivered" | "read" }
  | { type: "typing"; thread_id: string; user_id: string; state: "typing" | "recording" }
  | { type: "presence"; user_id: string; online: boolean; last_seen: string | null }
  | { type: "request"; thread_id: string; state: "accepted" }
  | { type: "pong" };

/** One reconnecting socket. The token goes in the first message, never the URL. */
export class ChatSocket {
  private ws: WebSocket | null = null;
  private retry = 0;
  private timer: number | null = null;
  private ping: number | null = null;
  private closed = false;
  connected = false;

  constructor(private onEvent: (e: ChatEvent) => void, private onState: (connected: boolean) => void) {}

  start() {
    this.closed = false;
    this.open();
  }

  private open() {
    const token = getToken();
    if (!token || !API_BASE) return;
    const base = API_BASE.startsWith("http") ? API_BASE : `${window.location.origin}${API_BASE}`;
    const url = `${base.replace(/^http/, "ws")}/chat/ws`;
    let ws: WebSocket;
    try {
      ws = new WebSocket(url);
    } catch {
      this.schedule();
      return;
    }
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ type: "auth", token }));
    ws.onmessage = (m) => {
      let data: ChatEvent;
      try {
        data = JSON.parse(m.data);
      } catch {
        return;
      }
      if (data.type === "ready") {
        this.retry = 0;
        this.connected = true;
        this.onState(true);
        if (this.ping) window.clearInterval(this.ping);
        this.ping = window.setInterval(() => this.send({ type: "ping" }), 25000);
      }
      this.onEvent(data);
    };
    ws.onclose = (ev) => {
      this.connected = false;
      this.onState(false);
      if (this.ping) window.clearInterval(this.ping);
      if (!this.closed && ev.code !== 4001) this.schedule();
    };
    ws.onerror = () => ws.close();
  }

  private schedule() {
    if (this.closed) return;
    const delay = Math.min(30000, 1000 * 2 ** this.retry++) + Math.random() * 500;
    this.timer = window.setTimeout(() => this.open(), delay);
  }

  send(data: Record<string, unknown>) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(data));
  }

  typing(threadId: string, recording = false) {
    this.send({ type: "typing", thread_id: threadId, recording });
  }

  stop() {
    this.closed = true;
    if (this.timer) window.clearTimeout(this.timer);
    if (this.ping) window.clearInterval(this.ping);
    this.ws?.close();
    this.ws = null;
  }
}

// ---- presentation helpers ----

export function timeOf(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/** Inbox timestamps: today shows the clock, yesterday the word, older a date. */
export function threadStamp(iso: string): string {
  if (!iso) return "";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const t = d.getTime();
  if (t >= startOfToday) return timeOf(d.toISOString());
  if (t >= startOfToday - 86400000) return "Yesterday";
  return d.toLocaleDateString([], { day: "2-digit", month: "short" });
}

export function dayLabel(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const start = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diffDays = Math.round((start(now) - start(d)) / 86400000);
  if (diffDays === 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  if (diffDays < 7) return d.toLocaleDateString([], { weekday: "long" });
  return d.toLocaleDateString([], { day: "2-digit", month: "long", year: "numeric" });
}

/** Server timestamps are UTC without a zone; treat them as UTC. */
export function utc(iso: string | null | undefined): string {
  if (!iso) return "";
  return iso.endsWith("Z") || /[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`;
}

export function lastSeenText(online?: boolean, lastSeen?: string | null): string {
  if (online) return "online";
  if (!lastSeen) return "";
  const d = new Date(utc(lastSeen));
  const mins = Math.round((Date.now() - d.getTime()) / 60000);
  if (mins < 1) return "last seen just now";
  if (mins < 60) return `last seen ${mins} min ago`;
  const label = dayLabel(d.toISOString());
  return `last seen ${label === "Today" ? "today" : label.toLowerCase().startsWith("yesterday") ? "yesterday" : label} at ${timeOf(d.toISOString())}`;
}

/** A stable colour per sender so group members stay recognisable. */
export function senderTint(id: string): string {
  const palette = ["#BC2132", "#0F766E", "#7C3AED", "#B45309", "#1D4ED8", "#BE185D", "#065F46"];
  let hash = 0;
  for (let i = 0; i < id.length; i += 1) hash = (hash * 31 + id.charCodeAt(i)) % 997;
  return palette[hash % palette.length];
}

export function messageBody(message: ChatMessage): string {
  if (message.type === "deleted") return message.deleted_by === "admin" ? "This message was removed by the placement office" : "This message was deleted";
  if (message.type === "voice") return "Voice message";
  return message.content;
}

export function previewText(thread: ChatThread): string {
  const last = thread.last_message;
  if (thread.request && !thread.request.from_me) return "Message request";
  if (!last) return thread.kind === "group" ? "No messages yet" : "Say hello";
  const prefix = last.is_mine ? "You: " : thread.kind === "group" ? `${last.sender_name}: ` : "";
  return prefix + (last.content || "").replace(/\s+/g, " ").slice(0, 90);
}

/** "@[Name](id)" tokens → segments for rendering mentions. */
export function splitMentions(text: string): { text: string; mention?: string }[] {
  const out: { text: string; mention?: string }[] = [];
  const re = /@\[([^\]\n]{1,80})\]\(([A-Za-z0-9_-]{1,64})\)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push({ text: text.slice(last, m.index) });
    out.push({ text: `@${m[1]}`, mention: m[2] });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last) });
  return out;
}
