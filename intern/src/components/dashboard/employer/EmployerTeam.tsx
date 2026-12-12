"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import {
  describeApiError,
  fetchOrganizationMembers,
  inviteOrganizationMember,
  updateOrganizationMemberRole,
  removeOrganizationMember,
  OrganizationMember,
  InviteMemberRequest,
} from "../../../lib/api";
import { Icon } from "../../icons/Icons";

const ROLES: Array<InviteMemberRequest["role"]> = ["owner", "admin", "recruiter", "member"];
const INVITE_ROLES = ROLES.filter((r) => r !== "owner");

/** Status colours for a membership record; anything unrecognised falls back to red. */
function statusTone(status: string) {
  const value = status.toLowerCase();
  if (value === "active") return "green";
  if (value === "invited" || value === "pending") return "gold";
  return "red";
}

export function EmployerTeam() {
  const { session, toast, openModal } = useApp();
  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showInvite, setShowInvite] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<InviteMemberRequest["role"]>("recruiter");
  const [inviteError, setInviteError] = useState("");
  const [inviting, setInviting] = useState(false);
  const [busyMemberId, setBusyMemberId] = useState<string | null>(null);

  async function loadMembers() {
    setLoading(true);
    try {
      const data = await fetchOrganizationMembers();
      setMembers(data.items);
      setError("");
    } catch (cause) {
      setError(describeApiError(cause, "Failed to load team members").message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (session?.role === "employer") {
      loadMembers();
    }
  }, [session]);

  async function handleInvite(event: React.FormEvent) {
    event.preventDefault();
    const email = inviteEmail.trim();
    if (!email) {
      setInviteError("Enter the email address to invite.");
      return;
    }
    setInviting(true);
    setInviteError("");
    try {
      const result = await inviteOrganizationMember({ email, role: inviteRole });
      toast(result.message || `Invitation sent to ${email}`);
      setShowInvite(false);
      setInviteEmail("");
      setInviteRole("recruiter");
      await loadMembers();
    } catch (cause) {
      // Keep the form open so the address does not have to be retyped.
      setInviteError(describeApiError(cause, "Could not send the invitation.").message);
    } finally {
      setInviting(false);
    }
  }

  async function handleRoleChange(member: OrganizationMember, role: string) {
    if (role === member.role) return;
    setBusyMemberId(member.id);
    try {
      const result = await updateOrganizationMemberRole(member.id, {
        role: role as InviteMemberRequest["role"],
      });
      setMembers((current) => current.map((item) => (item.id === member.id ? result.member : item)));
      toast(result.message || "Role updated");
    } catch (cause) {
      toast(describeApiError(cause, "Could not change the role.").message);
    } finally {
      setBusyMemberId(null);
    }
  }

  function confirmRemove(member: OrganizationMember) {
    const label = member.user_name || member.user_email;
    openModal(
      "Remove team member",
      <p style={{ fontSize: "13px" }}>
        {label} will lose access to this organization's postings and applicants. They can be
        invited again later.
      </p>,
      "Remove",
      () => {
        void handleRemove(member);
      }
    );
  }

  async function handleRemove(member: OrganizationMember) {
    const label = member.user_name || member.user_email;
    setBusyMemberId(member.id);
    try {
      const result = await removeOrganizationMember(member.id);
      setMembers((current) => current.filter((item) => item.id !== member.id));
      toast(result.message || `${label} removed from the organization`);
    } catch (cause) {
      toast(describeApiError(cause, "Could not remove this member.").message);
    } finally {
      setBusyMemberId(null);
    }
  }

  if (!session || session.role !== "employer") {
    return (
      <div style={{ textAlign: "center", padding: "60px 40px", color: "var(--muted)" }}>
        <Icon name="shield-check" size={48} />
        <h3 style={{ fontWeight: 700, fontSize: "18px", marginBottom: "8px", color: "var(--ink)" }}>Employer Access Required</h3>
        <p style={{ fontSize: "14px", maxWidth: "320px", margin: "0 auto" }}>Sign in as an employer to manage your team.</p>
      </div>
    );
  }

  return (
    <div className="employer-team">
      <div className="dpane-h">
        <div>
          <h2>Team members</h2>
          <p>
            {members.length} member{members.length === 1 ? "" : "s"} · roles and invitations
          </p>
        </div>
        <button
          type="button"
          className={`btn btn-sm ${showInvite ? "" : "btn-blue"}`}
          onClick={() => {
            setShowInvite((current) => !current);
            setInviteError("");
          }}
        >
          <Icon name={showInvite ? "x" : "plus"} size={13} />
          {showInvite ? "Cancel" : "Invite member"}
        </button>
      </div>

      {/* Invite used to only raise "Invite modal coming soon". An inline panel
          keeps the typed address on failure, which a modal confirm cannot. */}
      {showInvite && (
        <div className="panel" style={{ marginBottom: "18px" }}>
          <form className="pb" onSubmit={handleInvite} style={{ display: "flex", gap: "12px", flexWrap: "wrap", alignItems: "flex-end", padding: "16px" }}>
            <div className="field" style={{ flex: "1 1 260px" }}>
              <label htmlFor="inviteEmail">Work email</label>
              <input
                id="inviteEmail"
                type="email"
                required
                value={inviteEmail}
                placeholder="name@organisation.com"
                onChange={(event) => setInviteEmail(event.target.value)}
              />
            </div>
            <div className="field" style={{ flex: "0 0 170px" }}>
              <label htmlFor="inviteRole">Role</label>
              <select
                id="inviteRole"
                value={inviteRole}
                onChange={(event) => setInviteRole(event.target.value as InviteMemberRequest["role"])}
              >
                {INVITE_ROLES.map((role) => (
                  <option key={role} value={role}>
                    {role.charAt(0).toUpperCase() + role.slice(1)}
                  </option>
                ))}
              </select>
            </div>
            <button type="submit" className="btn btn-sm btn-blue" disabled={inviting}>
              {inviting ? "Sending…" : "Send invite"}
            </button>
            <p className="tsub" style={{ flexBasis: "100%" }}>
              Invite staff by the email they signed up with (Employee or Employer accounts). They accept from their dashboard and then appear here as Active.
            </p>
            {inviteError && (
              <p style={{ flexBasis: "100%", color: "var(--red)", fontSize: "12px" }} role="alert">
                {inviteError}
              </p>
            )}
          </form>
        </div>
      )}

      <div style={{ background: "var(--white)", border: "1px solid var(--rule)", borderRadius: "var(--r-xl)", overflow: "hidden" }}>
        {loading ? (
          <div style={{ padding: "60px", textAlign: "center", color: "var(--muted)" }}>
            Loading team members...
          </div>
        ) : error ? (
          <div style={{ textAlign: "center", padding: "60px 40px", color: "var(--muted)" }}>
            <Icon name="alert-triangle" size={48} />
            <h3 style={{ fontWeight: 700, fontSize: "18px", marginBottom: "8px", color: "var(--ink)" }}>Unable to load</h3>
            <p style={{ fontSize: "14px", maxWidth: "320px", margin: "0 auto 20px" }}>{error}</p>
            <button type="button" className="btn btn-blue" onClick={loadMembers}><Icon name="arrow" size={14} /> Retry</button>
          </div>
        ) : members.length === 0 ? (
          <div style={{ textAlign: "center", padding: "60px 40px", color: "var(--muted)" }}>
            <Icon name="user" size={48} />
            <h3 style={{ fontWeight: 700, fontSize: "18px", marginBottom: "8px", color: "var(--ink)" }}>No team members yet</h3>
            <p style={{ fontSize: "14px", maxWidth: "320px", margin: "0 auto 20px" }}>You're the only member.</p>
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="dtable" style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th>Member</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Invited</th>
                  <th className="act" />
                </tr>
              </thead>
              <tbody>
                {members.map((member) => {
                  // The owner and your own row can't be changed or removed — the
                  // API refuses both, so the controls are not offered.
                  const locked = member.role === "owner" || member.user_id === session?.id;
                  return (
                    <tr key={member.id}>
                      <td>
                        <div className="trow" style={{ gap: "10px", flexWrap: "nowrap" }}>
                          <div className="candidate-avatar">
                            {member.user_name?.charAt(0).toUpperCase() || member.user_email?.charAt(0).toUpperCase() || "?"}
                          </div>
                          <div className="who">
                            <b>{member.user_name || "Unnamed"}{member.user_id === session?.id ? " (you)" : ""}</b>
                            <span>{member.user_email}</span>
                          </div>
                        </div>
                      </td>
                      <td>
                        {locked ? (
                          <span className="tg dark" style={{ textTransform: "capitalize" }}>{member.role}</span>
                        ) : (
                          <select
                            className="input"
                            value={member.role}
                            disabled={busyMemberId === member.id}
                            aria-label={`Role for ${member.user_name || member.user_email}`}
                            onChange={(event) => handleRoleChange(member, event.target.value)}
                            style={{ height: "32px", fontSize: "var(--fs-sm)" }}
                          >
                            {ROLES.filter((r) => r !== "owner").map((role) => (
                              <option key={role} value={role}>
                                {role.charAt(0).toUpperCase() + role.slice(1)}
                              </option>
                            ))}
                          </select>
                        )}
                      </td>
                      <td>
                        <span className={`tg ${statusTone(member.status)}`}>
                          {member.status === "pending" ? "Invited" : member.status}
                        </span>
                      </td>
                      <td className="num">{member.invited_at ? new Date(member.invited_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—"}</td>
                      <td className="act">
                        {!locked && (
                          <button
                            type="button"
                            className="btn btn-sm btn-ghost"
                            disabled={busyMemberId === member.id}
                            onClick={() => confirmRemove(member)}
                          >
                            {member.status === "pending" ? "Cancel invite" : "Remove"}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
