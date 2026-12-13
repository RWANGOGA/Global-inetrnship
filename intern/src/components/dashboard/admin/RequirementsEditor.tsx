"use client";

import React, { useCallback, useState } from "react";
import type { Placement } from "../../../types";
import type { PlacementRequirementsInput } from "../../../lib/api";

interface Props {
  placement: Placement;
  availableCourses: string[];
  gradeOptions: string[];
  docOptions?: string[];
  onSave: (input: PlacementRequirementsInput) => void;
}

// Used only until GET /placements/meta answers; the server list is the rule.
const FALLBACK_DOCS = [
  "Transcript",
  "Student ID",
  "National ID",
  "Recommendation letter",
  "Portfolio",
  "Testimonial",
  "CV",
  "Writing sample",
];

export function RequirementsEditor({ placement, availableCourses, gradeOptions, docOptions, onSave }: Props) {
  const DOC_OPTIONS = docOptions && docOptions.length ? docOptions : FALLBACK_DOCS;
  const [courses, setCourses] = useState<Set<string>>(new Set(placement.courses));
  const [extraCourses, setExtraCourses] = useState<string[]>([]);
  const [newCourse, setNewCourse] = useState("");
  const courseOptions = Array.from(
    new Set([...availableCourses, ...placement.courses, ...extraCourses])
  ).sort((a, b) => a.localeCompare(b));
  const addCourse = () => {
    const value = newCourse.replace(/\s+/g, " ").trim();
    if (!value) return;
    const existing = courseOptions.find((c) => c.toLowerCase() === value.toLowerCase());
    const name = existing ?? value;
    if (!existing) setExtraCourses((prev) => [...prev, name]);
    setCourses((prev) => new Set(prev).add(name));
    setNewCourse("");
  };
  const [grade, setGrade] = useState(placement.grade);
  const [testimonial, setTestimonial] = useState(placement.testimonial);
  const [docs, setDocs] = useState<Set<string>>(new Set(placement.docs));
  const [saving, setSaving] = useState(false);

  const toggle = useCallback(
    (s: Set<string>, value: string) => {
      const next = new Set(s);
      if (next.has(value)) next.delete(value);
      else next.add(value);
      return next;
    },
    []
  );

  const handleSave = useCallback(async () => {
    const input: PlacementRequirementsInput = {
      courses: Array.from(courses),
      grade,
      docs: Array.from(docs),
      testimonial,
    };
    setSaving(true);
    try {
      await onSave(input);
    } finally {
      setSaving(false);
    }
  }, [courses, grade, docs, testimonial, onSave]);

  return (
    <div className="form">
      <div className="field">
        <label>Eligible courses</label>
        <div className="checks">
          {courseOptions.map((c) => (
            <label key={c}>
              <input
                type="checkbox"
                checked={courses.has(c)}
                onChange={() => setCourses(toggle(courses, c))}
              />
              {c}
            </label>
          ))}
        </div>
        <div style={{ display: "flex", gap: "8px", marginTop: "8px" }}>
          <input
            id="reqNewCourse"
            value={newCourse}
            maxLength={80}
            placeholder="Add a course, e.g. Software Engineering"
            onChange={(e) => setNewCourse(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                addCourse();
              }
            }}
          />
          <button type="button" className="btn btn-sm" onClick={addCourse}>
            Add
          </button>
        </div>
        <p style={{ fontSize: "11px", color: "var(--muted)", marginTop: "6px" }}>
          Leave all unticked to accept every course. &quot;BSc&quot;, capitals and &quot;&amp;&quot; are ignored when matching.
        </p>
      </div>

      <div className="row2">
        <div className="field">
          <label>Minimum grade</label>
          <select
            className="sel"
            value={grade}
            onChange={(e) => setGrade(e.target.value)}
          >
            <option value="">No minimum</option>
            {gradeOptions.map((g) => (
              <option key={g} value={g}>
                {g}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label>Testimonial required</label>
          <select
            className="sel"
            value={testimonial ? "Required" : "Not required"}
            onChange={(e) => setTestimonial(e.target.value === "Required")}
          >
            <option value="Required">Required</option>
            <option value="Not required">Not required</option>
          </select>
        </div>
      </div>

      <div className="field">
        <label>Required documents</label>
        <div className="checks">
          {DOC_OPTIONS.map((d) => (
            <label key={d}>
              <input
                type="checkbox"
                checked={docs.has(d)}
                onChange={() => setDocs(toggle(docs, d))}
              />
              {d}
            </label>
          ))}
        </div>
      </div>

      <div style={{ display: "flex", justifyContent: "flex-end" }}>
        <button
          type="button"
          className="btn btn-sm btn-solid"
          disabled={saving}
          onClick={handleSave}
        >
          {saving ? "Saving…" : "Save requirements"}
        </button>
      </div>
    </div>
  );
}
