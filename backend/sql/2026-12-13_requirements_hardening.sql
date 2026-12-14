-- BrighterWorks — requirements hardening (PR #28), PostgreSQL / Neon.
--
-- Same result as what the server does by itself on its next start
-- (ensure_schema + normalize_placement_requirements). Running it by hand is
-- optional; running it twice, or before/after the server, is safe.
--
-- STEP 0 (optional, read-only): preview which placements will change.
--   Run the block between "PREVIEW START" and "PREVIEW END" on its own first.
-- STEP 1: run everything from BEGIN to COMMIT.

-- ============================ PREVIEW START ===============================
-- (Read-only. Copy just this SELECT if you want to look before changing.)
-- SELECT id, title, grade, docs, courses FROM placements
-- WHERE (COALESCE(btrim(grade), '') <> ''
--        AND grade NOT IN ('First Class','CGPA 3.6+','CGPA 3.4+','Second Class Upper',
--                          'CGPA 3.0+','Second Class Lower','CGPA 2.5+'))
--    OR EXISTS (SELECT 1 FROM json_array_elements_text(COALESCE(docs, '[]'::json)) d(v)
--               WHERE d.v NOT IN ('Transcript','Student ID','National ID','Recommendation letter',
--                                 'Portfolio','Testimonial','CV','Writing sample'));
-- ============================= PREVIEW END ================================

BEGIN;

-- 1) New column: why an applicant no longer meets changed requirements.
ALTER TABLE applications ADD COLUMN IF NOT EXISTS requirements_flag TEXT DEFAULT '';
UPDATE applications SET requirements_flag = '' WHERE requirements_flag IS NULL;

-- 2) Standard grades (label -> minimum CGPA).
CREATE TEMP TABLE req_bands (label TEXT, t NUMERIC) ON COMMIT DROP;
INSERT INTO req_bands VALUES
  ('First Class', 4.4), ('CGPA 3.6+', 3.6), ('CGPA 3.4+', 3.4),
  ('Second Class Upper', 3.3), ('CGPA 3.0+', 3.0), ('Second Class Lower', 2.7),
  ('CGPA 2.5+', 2.5);

-- 3) Standard documents, plus the spellings that map onto them.
CREATE TEMP TABLE req_docs (slug TEXT, label TEXT) ON COMMIT DROP;
INSERT INTO req_docs VALUES
  ('transcript','Transcript'), ('student_id','Student ID'), ('national_id','National ID'),
  ('recommendation','Recommendation letter'), ('portfolio','Portfolio'),
  ('testimonial','Testimonial'), ('cv','CV'), ('writing_sample','Writing sample'),
  ('recommendation_letter','Recommendation letter'), ('reference_letter','Recommendation letter'),
  ('letter_of_recommendation','Recommendation letter'), ('resume','CV'),
  ('curriculum_vitae','CV'), ('cv_resume','CV'), ('academic_transcript','Transcript'),
  ('transcripts','Transcript'), ('student_id_card','Student ID'),
  ('national_id_card','National ID'), ('nin','National ID');

-- 4) Current values.
CREATE TEMP TABLE req_before ON COMMIT DROP AS
SELECT id, title,
       COALESCE(grade, '') AS grade,
       COALESCE(docs::jsonb, '[]'::jsonb) AS docs,
       COALESCE(courses::jsonb, '[]'::jsonb) AS courses
FROM placements;

-- 5) Cleaned values.
CREATE TEMP TABLE req_after ON COMMIT DROP AS
SELECT b.id,
  -- grade: exact label (any capitals) -> that label; a number -> the closest
  -- band at least as strict ("CGPA 3.2+" -> Second Class Upper); else none.
  COALESCE(
    (SELECT r.label FROM req_bands r WHERE lower(r.label) = lower(btrim(b.grade))),
    (SELECT r.label FROM req_bands r
      WHERE r.t >= substring(b.grade FROM '\d(?:\.\d{1,2})?')::numeric
      ORDER BY r.t LIMIT 1),
    ''
  ) AS grade,
  -- docs: map to the standard label, drop unknown ones, no duplicates, keep order.
  COALESCE((
    SELECT jsonb_agg(label ORDER BY first_pos) FROM (
      SELECT m.label, min(e.pos) AS first_pos
      FROM jsonb_array_elements_text(b.docs) WITH ORDINALITY e(val, pos)
      JOIN req_docs m
        ON m.slug = btrim(regexp_replace(lower(e.val), '[^a-z0-9]+', '_', 'g'), '_')
      GROUP BY m.label
    ) x
  ), '[]'::jsonb) AS docs,
  -- documents that could not be mapped (for the action log only)
  COALESCE((
    SELECT jsonb_agg(e.val ORDER BY e.pos)
    FROM jsonb_array_elements_text(b.docs) WITH ORDINALITY e(val, pos)
    WHERE btrim(e.val) <> ''
      AND NOT EXISTS (SELECT 1 FROM req_docs m
        WHERE m.slug = btrim(regexp_replace(lower(e.val), '[^a-z0-9]+', '_', 'g'), '_'))
  ), '[]'::jsonb) AS dropped,
  -- courses: trim, collapse spaces, remove duplicates (any capitals), keep order.
  COALESCE((
    SELECT jsonb_agg(c ORDER BY p) FROM (
      SELECT DISTINCT ON (lower(c)) c, p FROM (
        SELECT btrim(regexp_replace(e.val, '\s+', ' ', 'g')) AS c, e.pos AS p
        FROM jsonb_array_elements_text(b.courses) WITH ORDINALITY e(val, pos)
      ) z WHERE c <> '' ORDER BY lower(c), p
    ) w
  ), '[]'::jsonb) AS courses
FROM req_before b;

CREATE TEMP TABLE req_changed ON COMMIT DROP AS
SELECT b.id, b.title,
       jsonb_build_object('grade', b.grade, 'docs', b.docs, 'courses', b.courses) AS before,
       jsonb_build_object('grade', a.grade, 'docs', a.docs, 'courses', a.courses) AS after,
       a.dropped
FROM req_before b JOIN req_after a USING (id)
WHERE (b.grade, b.docs, b.courses) IS DISTINCT FROM (a.grade, a.docs, a.courses);

-- 6) Apply.
UPDATE placements p
SET grade = a.grade, docs = a.docs::json, courses = a.courses::json
FROM req_after a
WHERE p.id = a.id AND p.id IN (SELECT id FROM req_changed);

-- 7) One action-log entry listing every change (only if something changed).
INSERT INTO admin_action_logs
  (id, admin_id, admin_email, target_user_id, target_user_email, action, reason, details, created_at)
SELECT md5(random()::text || clock_timestamp()::text), 'system', 'system', NULL, NULL,
       'requirements_cleanup',
       'Requirements on ' || count(*) || ' placement(s) were converted to the standard grades and documents',
       jsonb_agg(jsonb_build_object('placement_id', id, 'title', title, 'before', before,
                                    'after', after, 'dropped_documents', dropped))::text,
       to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"')
FROM req_changed
HAVING count(*) > 0;

-- 8) What happened (shown before COMMIT).
SELECT id, title, before, after, dropped FROM req_changed ORDER BY id;

COMMIT;

-- Check afterwards:
--   SELECT column_name FROM information_schema.columns
--    WHERE table_name = 'applications' AND column_name = 'requirements_flag';
--   SELECT created_at, reason FROM admin_action_logs
--    WHERE action = 'requirements_cleanup' ORDER BY created_at DESC LIMIT 1;
