"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import {
  ApiError,
  searchStudentProfiles,
  fetchTalentSearchCourses,
  fetchTalentSearchLocations,
  fetchTalentSearchUniversities,
  isApiEnabled,
} from "../../../lib/api";
import { Icon, IconName } from "../../icons/Icons";
import { sendDirectMessage } from "../../../lib/chat";

function Field({ label, children, fullWidth, hint }: { label: string; children: React.ReactNode; fullWidth?: boolean; hint?: string }) {
  return (
    <div className="field" style={fullWidth ? { gridColumn: "1 / -1" } : {}}>
      <label className="lbl" style={{ fontWeight: 600, fontSize: "12.5px", marginBottom: "6px", display: "block", color: "var(--ink-2)", letterSpacing: "0.01em" }}>
        {label}
      </label>
      {children}
      {hint && <span className="hint" style={{ fontSize: "11px", color: "var(--muted)", marginTop: "6px", display: "block" }}>{hint}</span>}
    </div>
  );
}

function Input({ className = "field-input", style, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={className}
      style={{
        border: "1px solid var(--rule-2)",
        borderRadius: "var(--r-md)",
        background: "var(--white)",
        height: "48px",
        padding: "0 16px",
        fontSize: "14px",
        outline: 0,
        width: "100%",
        transition: "border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease",
        ...style,
      }}
      onFocus={(e) => { e.currentTarget.style.borderColor = "var(--blue)"; e.currentTarget.style.boxShadow = "0 0 0 3px var(--blue-tint)"; e.currentTarget.style.background = "var(--white)"; }}
      onBlur={(e) => { e.currentTarget.style.borderColor = "var(--rule-2)"; e.currentTarget.style.boxShadow = "none"; e.currentTarget.style.background = "var(--white)"; }}
      {...props}
    />
  );
}

function Select({ className = "field-input", style, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={className}
      style={{
        border: "1px solid var(--rule-2)",
        borderRadius: "var(--r-md)",
        background: "var(--white)",
        height: "48px",
        padding: "0 16px",
        fontSize: "14px",
        outline: 0,
        width: "100%",
        transition: "border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease",
        appearance: "none",
        backgroundImage: "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%236b7280' stroke-width='1.5'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E\")",
        backgroundRepeat: "no-repeat",
        backgroundPosition: "right 14px center",
        paddingRight: "44px",
        ...style,
      }}
      onFocus={(e) => { e.currentTarget.style.borderColor = "var(--blue)"; e.currentTarget.style.boxShadow = "0 0 0 3px var(--blue-tint)"; e.currentTarget.style.background = "var(--white)"; }}
      onBlur={(e) => { e.currentTarget.style.borderColor = "var(--rule-2)"; e.currentTarget.style.boxShadow = "none"; e.currentTarget.style.background = "var(--white)"; }}
      {...props}
    />
  );
}

function SectionCard({ title, children, icon, subtitle, action }: { title: string; children: React.ReactNode; icon?: IconName; subtitle?: string; action?: React.ReactNode }) {
  return (
    <div className="section-card">
      <div className="section-header">
        <div className="section-title-group">
          {icon && <span className="section-icon"><Icon name={icon} size={20} /></span>}
          <div>
            <h3 className="section-title">{title}</h3>
            {subtitle && <p className="section-description">{subtitle}</p>}
          </div>
        </div>
        {action && <div className="section-action">{action}</div>}
      </div>
      <div className="section-content">{children}</div>
    </div>
  );
}

function SkillChip({ skill, onRemove }: { skill: string; onRemove: () => void }) {
  return (
    <span className="skill-chip">
      <span>{skill}</span>
      <button type="button" onClick={onRemove} className="chip-remove" aria-label={`Remove ${skill}`}>
        <Icon name="x" size={12} />
      </button>
    </span>
  );
}

function StatBadge({ label, value, color = "blue" }: { label: string; value: string | number; color?: "blue" | "green" | "amber" | "ink" }) {
  const colorMap = {
    blue: "var(--blue)",
    green: "var(--green)",
    amber: "var(--gold)",
    ink: "var(--ink)",
  };
  const tintMap = {
    blue: "var(--blue-tint)",
    green: "var(--green-tint)",
    amber: "var(--gold-tint)",
    ink: "var(--ink-1)",
  };
  return (
    <div className="stat-badge" style={{ borderColor: colorMap[color] }}>
      <div className="stat-value" style={{ color: colorMap[color] }}>{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

function StudentCard({ student, selectedSkills, onInvite }: { student: any; selectedSkills: string[]; onInvite: () => void }) {
  const skills = student.skills || [];
  const displaySkills = skills.slice(0, 5);
  const matchedSkills = selectedSkills.filter((s) =>
    skills.some((sk: string) => sk.toLowerCase() === s.toLowerCase())
  );
  const matchPct = selectedSkills.length
    ? Math.round((matchedSkills.length / selectedSkills.length) * 100)
    : null;
  const remainingSkills = skills.length > 5 ? skills.length - 5 : 0;

  return (
    <div className="student-card">
      <div className="card-header">
        <div className="student-identity">
          <div className="student-avatar">
            <Icon name="user" size={20} />
          </div>
          <div>
            <div className="student-name">Student {student.user_id.slice(0, 8)}…</div>
            <div className="student-meta">
              <span>{student.university}</span>
              <span className="meta-divider" />
              <span>{student.course}</span>
              <span className="meta-divider" />
              <span>Year {student.year}</span>
            </div>
          </div>
        </div>
        <span className="status-badge available">
          <Icon name="check" size={10} /> Available
        </span>
      </div>

      <div className="card-stats">
        <StatBadge label="CGPA" value={student.cgpa.toFixed(2)} color="green" />
      </div>

      {selectedSkills.length > 0 && (
        <div style={{ padding: "8px 0", fontSize: "12px", color: "var(--ink-2)" }}>
          <b>Skill match:</b> {matchedSkills.length}/{selectedSkills.length} required skills
          {matchPct !== null && ` (${matchPct}%)`}
          {matchedSkills.length > 0 && (
            <div style={{ marginTop: "4px", display: "flex", flexWrap: "wrap", gap: "4px" }}>
              {matchedSkills.map((s) => (
                <span key={s} className="tg green" style={{ fontSize: "9px" }}>✓ {s}</span>
              ))}
            </div>
          )}
        </div>
      )}
      <div className="skills-section">
        <div className="skills-label">Skills</div>
        <div className="skills-list">
          {displaySkills.map((s: string) => (
            <span key={s} className="skill-pill verified">
              <Icon name="check" size={10} /> {s}
            </span>
          ))}
          {remainingSkills > 0 && (
            <span className="skill-pill more">
              +{remainingSkills} more
            </span>
          )}
        </div>
      </div>

      <div className="card-actions">
        <button type="button" className="btn btn-sm btn-ghost">
          <Icon name="eye" size={13} /> View Profile
        </button>
        <button type="button" className="btn btn-sm btn-blue" onClick={onInvite}>
          <Icon name="send" size={13} /> Invite to Apply
        </button>
      </div>
    </div>
  );
}

function LoadingSpinner({ size = 32, text }: { size?: number; text?: string }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", padding: "60px", color: "var(--muted)" }}>
      <div className="spinner" style={{ width: size, height: size, border: "3px solid var(--rule-2)", borderTopColor: "var(--blue)", borderRadius: "50%", animation: "spin 1s linear infinite" }} />
      {text && <span style={{ marginTop: "12px", fontSize: "14px", color: "var(--ink-2)" }}>{text}</span>}
    </div>
  );
}

function EmptyState({ icon, title, description, action }: { icon: IconName; title: string; description: string; action?: React.ReactNode }) {
  return (
    <div className="empty-state">
      <div className="empty-icon"><Icon name={icon} size={56} /></div>
      <h3 className="empty-title">{title}</h3>
      <p className="empty-description">{description}</p>
      {action && <div className="empty-action">{action}</div>}
    </div>
  );
}

function FilterGroup({ columns = 3, children }: { columns?: number; children: React.ReactNode }) {
  return (
    <div className="filter-group" style={{ gridTemplateColumns: `repeat(${columns}, 1fr)` }}>
      {children}
    </div>
  );
}

export function EmployerTalentSearch() {
  const { session, toast } = useApp();
  const [courses, setCourses] = useState<string[]>([]);
  const [locations, setLocations] = useState<string[]>([]);
  const [universities, setUniversities] = useState<string[]>([]);
  const [results, setResults] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [filtersLoading, setFiltersLoading] = useState(true);
  const [selectedSkills, setSelectedSkills] = useState<string[]>([]);
  const [skillInput, setSkillInput] = useState("");
  const [filters, setFilters] = useState({
    course: "",
    location: "",
    university: "",
  });
  const [hasSearched, setHasSearched] = useState(false);

  useEffect(() => {
    if (!isApiEnabled || session?.role !== "employer") {
      setFiltersLoading(false);
      return;
    }
    loadFilters();
  }, [session]);

  async function loadFilters() {
    setFiltersLoading(true);
    try {
      const [c, l, u] = await Promise.all([
        fetchTalentSearchCourses(),
        fetchTalentSearchLocations(),
        fetchTalentSearchUniversities(),
      ]);
      setCourses(c);
      setLocations(l);
      setUniversities(u);
    } catch (error) {
      console.error("Failed to load talent search filters:", error);
    } finally {
      setFiltersLoading(false);
    }
  }

  function addSkill() {
    const skill = skillInput.trim();
    if (skill && !selectedSkills.includes(skill)) {
      setSelectedSkills((prev) => [...prev, skill]);
      setSkillInput("");
    }
  }

  function removeSkill(skill: string) {
    setSelectedSkills((prev) => prev.filter((s) => s !== skill));
  }

  async function handleSearch() {
    setLoading(true);
    setHasSearched(true);
    try {
      const data = await searchStudentProfiles({
        ...filters,
        skills: selectedSkills,
        limit: 20,
      });
      setResults(data);
      toast(`Found ${data.length} candidate${data.length === 1 ? "" : "s"}`);
    } catch (error) {
      toast(error instanceof ApiError ? error.message : "Search failed");
      setResults([]);
    } finally {
      setLoading(false);
    }
  }

  async function inviteStudent(student: any) {
    if (!isApiEnabled) {
      toast("Invitation sent (demo mode)");
      return;
    }
    try {
      await sendDirectMessage(
        student.user_id,
        "Hi! We reviewed your profile and would love you to apply to our open roles. Please check the available placements and submit an application."
      );
      toast("Invitation sent to candidate");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not send invitation");
    }
  }

  function clearFilters() {
    setSelectedSkills([]);
    setSkillInput("");
    setFilters({ course: "", location: "", university: "" });
    setResults([]);
    setHasSearched(false);
  }

  if (filtersLoading) {
    return <LoadingSpinner text="Loading talent search..." />;
  }

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Talent Search</h2>
          <p>Search verified student profiles who opted in to be discovered by employers.</p>
        </div>
      </div>

      <div className="search-layout">
        {/* Filters Panel */}
        <SectionCard 
          title="Search Filters" 
          icon="search"
          subtitle="Combine multiple filters to narrow down candidates"
          action={
            <button type="button" className="btn btn-sm btn-ghost" onClick={clearFilters} disabled={loading}>
              <Icon name="x" size={14} /> Clear All
            </button>
          }
        >
          <Field label="Skills" fullWidth hint="Add multiple skills - candidates must have ALL selected skills">
            <div className="skill-chips" role="list" aria-label="Selected skills">
              {selectedSkills.map((s) => (
                <SkillChip key={s} skill={s} onRemove={() => removeSkill(s)} />
              ))}
            </div>
            <div className="skill-input-wrapper">
              <Input
                value={skillInput}
                onChange={(e) => setSkillInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addSkill())}
                placeholder="Type a skill and press Enter..."
                aria-label="Add skill"
              />
              <button 
                type="button" 
                className="btn btn-sm btn-blue" 
                onClick={addSkill} 
                disabled={!skillInput.trim() || loading}
              >
                <Icon name="plus" size={14} /> Add
              </button>
            </div>
          </Field>

          <FilterGroup columns={1}>
            <Field label="Course">
              <Select
                value={filters.course}
                onChange={(e) => setFilters({ ...filters, course: e.target.value })}
              >
                <option value="">All courses</option>
                {courses.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </Select>
            </Field>
            <Field label="Location">
              <Select
                value={filters.location}
                onChange={(e) => setFilters({ ...filters, location: e.target.value })}
              >
                <option value="">All locations</option>
                {locations.map((l) => (
                  <option key={l} value={l}>{l}</option>
                ))}
              </Select>
            </Field>
            <Field label="University">
              <Select
                value={filters.university}
                onChange={(e) => setFilters({ ...filters, university: e.target.value })}
              >
                <option value="">All universities</option>
                {universities.map((u) => (
                  <option key={u} value={u}>{u}</option>
                ))}
              </Select>
            </Field>
          </FilterGroup>

          <div className="filter-actions">
            <button type="button" className="btn btn-lg btn-blue" onClick={handleSearch} disabled={loading}>
              {loading ? (
                <>
                  <span className="btn-spinner" style={{ width: "18px", height: "18px", border: "2px solid currentColor", borderRightColor: "transparent", borderRadius: "50%", animation: "spin 0.8s linear infinite", marginRight: "10px", display: "inline-block" }} />
                  Searching...
                </>
              ) : (
                <>
                  <Icon name="search" size={14} /> Search Candidates
                </>
              )}
            </button>
          </div>
        </SectionCard>

        {/* Results */}
        <SectionCard 
          title={hasSearched ? `Results (${results.length})` : "Results"} 
          icon="user"
          subtitle={hasSearched ? undefined : "Enter search criteria and click Search Candidates to find talent"}
        >
          {loading ? (
            <LoadingSpinner text="Searching candidates..." />
          ) : hasSearched && results.length === 0 ? (
            <EmptyState
              icon="user"
              title="No matching candidates"
              description="Try adjusting your filters or search terms to broaden the results."
            />
          ) : !hasSearched ? (
            <EmptyState
              icon="search"
              title="Ready to search"
              description="Select skills, course, location, or university to find candidates who have opted in to talent search."
            />
          ) : (
            <div className="results-grid">
              {results.map((student) => (
                <StudentCard
                  key={student.user_id}
                  student={student}
                  selectedSkills={selectedSkills}
                  onInvite={() => void inviteStudent(student)}
                />
              ))}
            </div>
          )}
        </SectionCard>
      </div>

      <style jsx>{`
        @keyframes spin {
          to { transform: rotate(360deg); }
        }
        .page-header {
          padding: 8px 0 24px;
          border-bottom: 2px solid var(--rule);
          margin-bottom: 8px;
        }
        .header-content {
          display: flex;
          align-items: center;
          justify-content: space-between;
          flex-wrap: wrap;
          gap: 16px;
        }
        .page-title {
          font-weight: 800;
          font-size: var(--fs-3xl);
          margin-bottom: 6px;
          color: var(--ink);
          letter-spacing: -0.5px;
          line-height: 1.15;
        }
        .page-subtitle {
          color: var(--ink-2);
          font-size: var(--fs-base);
          font-weight: 500;
          margin: 0;
        }
        .search-layout {
          display: grid;
          gap: 24px;
          grid-template-columns: 1fr;
        }
        @media (min-width: 1024px) {
          .search-layout {
            grid-template-columns: 380px 1fr;
            align-items: start;
          }
        }
        .section-card {
          background: var(--white);
          border: 1px solid var(--rule);
          border-radius: var(--r-xl);
          padding: 28px;
          box-shadow: 0 1px 3px var(--shadow-1), 0 0 0 1px var(--rule-2);
        }
        .section-header {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          flex-wrap: wrap;
          gap: 16px;
          margin-bottom: 24px;
          padding-bottom: 18px;
          border-bottom: 1px solid var(--rule);
        }
        .section-title-group {
          display: flex;
          align-items: flex-start;
          gap: 12px;
        }
        .section-icon {
          color: var(--blue);
          flex-shrink: 0;
          margin-top: 2px;
        }
        .section-title {
          font-weight: 700;
          font-size: var(--fs-lg);
          margin: 0 0 4px;
          color: var(--ink);
          letter-spacing: -0.01em;
        }
        .section-description {
          font-size: var(--fs-base);
          color: var(--muted);
          margin: 0;
          font-weight: 400;
        }
        .section-action {
          flex-shrink: 0;
        }
        .section-content {
          min-width: 0;
        }
        .field {
          min-width: 0;
        }
        .lbl {
          display: block;
          font-family: var(--mono);
          font-weight: 500;
          font-size: 9.5px;
          letter-spacing: .16em;
          text-transform: uppercase;
          margin-bottom: 6px;
          color: var(--muted);
        }
        .field-input {
          border: 1px solid var(--rule-2);
          border-radius: var(--r-md);
          background: var(--white);
          height: 48px;
          padding: 0 16px;
          font-size: var(--fs-md);
          outline: 0;
          width: 100%;
          transition: border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease;
        }
        .field-input:focus {
          border-color: var(--blue);
          box-shadow: 0 0 0 3px var(--blue-tint);
          background: var(--white);
        }
        .field-input::placeholder {
          color: var(--muted);
        }
        .hint {
          font-size: var(--fs-xs);
          color: var(--muted);
          margin-top: 6px;
          display: block;
        }
        .skill-chips {
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
          margin-bottom: 12px;
          min-height: 36px;
        }
        .skill-chip {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          padding: 6px 12px;
          background: var(--blue-tint);
          color: var(--blue);
          border-radius: var(--r-pill);
          font-size: 12.5px;
          font-weight: 500;
        }
        .chip-remove {
          background: none;
          border: none;
          cursor: pointer;
          padding: 0;
          display: flex;
          color: var(--blue);
          border-radius: 50%;
          width: 20px;
          height: 20px;
          align-items: center;
          justify-content: center;
          transition: background-color 0.15s;
        }
        .chip-remove:hover {
          background: var(--blue-tint-2);
        }
        .skill-input-wrapper {
          display: flex;
          gap: 10px;
        }
        .skill-input-wrapper .field-input {
          flex: 1;
        }
        .filter-group {
          display: grid;
          gap: 16px;
        }
        .filter-actions {
          margin-top: 8px;
        }
        .btn-lg { width: 100%; }
        .btn-spinner { animation: spin 0.8s linear infinite; }
        
        /* Results */
        .results-grid {
          display: grid;
          gap: 16px;
          grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
        }
        .student-card {
          background: var(--white);
          border: 1px solid var(--rule);
          border-radius: var(--r-xl);
          padding: 24px;
          transition: box-shadow 0.15s ease, border-color 0.15s ease;
        }
        .student-card:hover {
          box-shadow: 0 4px 12px var(--shadow-2);
          border-color: var(--blue);
        }
        .card-header {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          margin-bottom: 16px;
        }
        .student-identity {
          display: flex;
          align-items: center;
          gap: 12px;
        }
        .student-avatar {
          width: 44px;
          height: 44px;
          border-radius: var(--r-lg);
          background: var(--blue-tint);
          color: var(--blue);
          display: flex;
          align-items: center;
          justify-content: center;
        }
        .student-name {
          font-weight: 700;
          font-size: var(--fs-base);
          color: var(--ink);
          margin-bottom: 4px;
        }
        .student-meta {
          display: flex;
          align-items: center;
          gap: 6px;
          font-size: 12.5px;
          color: var(--muted);
        }
        .meta-divider {
          color: var(--rule);
        }
        .status-badge {
          display: inline-flex;
          align-items: center;
          gap: 5px;
          padding: 5px 11px;
          border-radius: var(--r-pill);
          font-size: var(--fs-xs);
          font-weight: 600;
        }
        .status-badge.available {
          background: var(--green-tint);
          color: var(--green);
        }
        .card-stats {
          display: flex;
          gap: 12px;
          margin-bottom: 16px;
        }
        .stat-badge {
          flex: 1;
          padding: 12px 16px;
          background: var(--paper-2);
          border: 1px solid;
          border-radius: var(--r-md);
          text-align: center;
        }
        .stat-value {
          font-weight: 700;
          font-size: 18px;
          line-height: 1.2;
        }
        .stat-label {
          font-size: var(--fs-xs);
          color: var(--muted);
          font-weight: 500;
          text-transform: uppercase;
          letter-spacing: 0.05em;
          margin-top: 2px;
        }
        .skills-section {
          margin-bottom: 20px;
        }
        .skills-label {
          font-size: var(--fs-2xs);
          font-weight: 600;
          color: var(--muted);
          text-transform: uppercase;
          letter-spacing: 0.05em;
          margin-bottom: 10px;
        }
        .skills-list {
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
        }
        .skill-pill {
          display: inline-flex;
          align-items: center;
          gap: 5px;
          padding: 6px 11px;
          border-radius: var(--r-pill);
          font-size: var(--fs-sm);
          border: 1px solid var(--rule-2);
        }
        .skill-pill.verified {
          background: var(--green-tint);
          border-color: transparent;
          color: var(--green);
        }
        .skill-pill.more {
          background: var(--paper-2);
          border-style: dashed;
          color: var(--muted-strong);
        }
        .card-actions {
          display: flex;
          gap: 10px;
          border-top: 1px solid var(--rule);
          padding-top: 16px;
        }
        .card-actions .btn {
          flex: 1;
        }
        .empty-state {
          text-align: center;
          padding: 60px 40px;
          color: var(--muted);
        }
        .empty-icon {
          opacity: 0.25;
          margin-bottom: 20px;
        }
        .empty-title {
          font-weight: 700;
          font-size: var(--fs-lg);
          margin-bottom: 8px;
          color: var(--ink);
        }
        .empty-description {
          font-size: var(--fs-base);
          line-height: 1.6;
          max-width: 320px;
          margin: 0 auto;
        }
        
        @media (max-width: 768px) {
          .page-title { font-size: 26px; }
          .results-grid { grid-template-columns: 1fr; }
          .filter-group { grid-template-columns: 1fr; }
          .card-stats { flex-direction: column; }
        }
      `}</style>
    </>
  );
}