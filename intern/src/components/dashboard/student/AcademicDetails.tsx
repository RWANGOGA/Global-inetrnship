"use client";

// Course, year of study, university and CGPA — the details placements check
// when a student applies. Before this card students had no way to set them
// (only resume import could), so anything with a minimum grade refused them.
import React, { useEffect, useMemo, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { cleanCourseName } from "../../../lib/requirements";

export function AcademicDetails() {
  const { student, updateAcademics, placements, toast } = useApp();
  const [course, setCourse] = useState(student.course || "");
  const [year, setYear] = useState(student.year || "");
  const [uni, setUni] = useState(student.uni || "");
  const [cgpa, setCgpa] = useState(student.cgpa ? String(student.cgpa) : "");
  const [error, setError] = useState("");

  // Keep the form in step when the profile loads from the server.
  useEffect(() => {
    setCourse(student.course || "");
    setYear(student.year || "");
    setUni(student.uni || "");
    setCgpa(student.cgpa ? String(student.cgpa) : "");
  }, [student.course, student.year, student.uni, student.cgpa]);

  const courseOptions = useMemo(
    () => Array.from(new Set(placements.flatMap((p) => p.courses))).sort((a, b) => a.localeCompare(b)),
    [placements]
  );
  const missing = !student.course || !student.cgpa;
  const messy = !!student.course && cleanCourseName(student.course) !== student.course;

  function save(e: React.FormEvent) {
    e.preventDefault();
    const value = cgpa.trim() === "" ? 0 : Number(cgpa);
    if (Number.isNaN(value) || value < 0 || value > 5) {
      setError("CGPA must be a number from 0 to 5, for example 3.45.");
      return;
    }
    const clean = cleanCourseName(course);
    if (!clean) {
      setError("Enter your course, for example Computer Science.");
      return;
    }
    setError("");
    updateAcademics({ course: clean, year: year.trim(), uni: uni.trim(), cgpa: Math.round(value * 100) / 100 });
    setCourse(clean);
    toast("Academic details saved");
  }

  return (
    <div className="panel" style={{ marginBottom: "20px", borderColor: missing || messy ? "var(--gold, #d9a400)" : undefined }}>
      <div className="ph">
        <span className="lbl">Academic details</span>
        <span className={`tg ${missing || messy ? "gold" : "green"}`}>{missing ? "Needed to apply" : messy ? "Check your course" : "Complete"}</span>
      </div>
      <form className="pb form" onSubmit={save}>
        <p className="tsub" style={{ margin: "0 0 12px", fontSize: "var(--fs-sm)" }}>
          Placements check your course and CGPA when you apply. Use your course name only, e.g. “Computer Science”.
        </p>
        <div className="row2" style={{ gridTemplateColumns: "2fr 1fr 2fr 1fr", gap: "12px", alignItems: "end" }}>
          <div className="field">
            <label htmlFor="acCourse">Course</label>
            <input id="acCourse" list="acCourses" value={course} maxLength={80} placeholder="Computer Science"
              onChange={(e) => setCourse(e.target.value)} />
            <datalist id="acCourses">
              {courseOptions.map((c) => <option key={c} value={c} />)}
            </datalist>
          </div>
          <div className="field">
            <label htmlFor="acYear">Year of study</label>
            <select id="acYear" value={year} onChange={(e) => setYear(e.target.value)}>
              <option value="">Choose…</option>
              {["1", "2", "3", "4", "5", "Graduated"].map((y) => <option key={y} value={y}>{y === "Graduated" ? y : `Year ${y}`}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="acUni">University</label>
            <input id="acUni" value={uni} maxLength={120} placeholder="Makerere University" onChange={(e) => setUni(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="acCgpa">CGPA (out of 5)</label>
            <input id="acCgpa" type="number" inputMode="decimal" min={0} max={5} step={0.01} value={cgpa} placeholder="3.45"
              onChange={(e) => setCgpa(e.target.value)} />
          </div>
        </div>
        {messy && (
          <div className="tnote warn" style={{ marginTop: "10px" }}>
            Your saved course is “{student.course}”. It will be saved as “{cleanCourseName(student.course)}” so placements can match it.
          </div>
        )}
        {error && <div className="tnote err" style={{ marginTop: "10px" }}>{error}</div>}
        <div className="trow" style={{ justifyContent: "flex-end", marginTop: "12px" }}>
          <button type="submit" className="btn btn-sm btn-blue"><Icon name="check" size={12} /> Save details</button>
        </div>
      </form>
    </div>
  );
}

export default AcademicDetails;
