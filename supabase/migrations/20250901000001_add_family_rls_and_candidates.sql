-- Family System RLS & Leader Candidate Submissions
-- Date: 2025-09-01

-- Ensure is_admin helper exists (idempotent)
CREATE OR REPLACE FUNCTION public.is_admin(uid uuid)
RETURNS boolean AS $$
  SELECT EXISTS (
    SELECT 1 FROM students s WHERE s.user_id = uid AND s.role = 'admin'
  );
$$ LANGUAGE sql STABLE;

CREATE TABLE IF NOT EXISTS public.leader_candidate_submissions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id uuid NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  type text NOT NULL CHECK (type IN ('father','mother','apostle')),
  submitted_by uuid NOT NULL, -- students.user_id (auth uid)
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS leader_candidate_type_idx ON public.leader_candidate_submissions (type, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS leader_candidate_unique_student_type ON public.leader_candidate_submissions (student_id, type);

-- Enable RLS
ALTER TABLE public.families ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.family_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.apostles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.family_shuffle_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.leader_candidate_submissions ENABLE ROW LEVEL SECURITY;

-- Families: readable by all, modifications admin only
drop policy if exists families_select_all on public.families;
CREATE POLICY families_select_all ON public.families FOR SELECT USING (true);
drop policy if exists families_admin_all on public.families;
CREATE POLICY families_admin_all ON public.families FOR ALL USING (is_admin(auth.uid())) WITH CHECK (is_admin(auth.uid()));

-- Family members: readable by all (simplify), admin manage
drop policy if exists family_members_select_all on public.family_members;
CREATE POLICY family_members_select_all ON public.family_members FOR SELECT USING (true);
drop policy if exists family_members_admin_all on public.family_members;
CREATE POLICY family_members_admin_all ON public.family_members FOR ALL USING (is_admin(auth.uid())) WITH CHECK (is_admin(auth.uid()));

-- Apostles
drop policy if exists apostles_select_all on public.apostles;
CREATE POLICY apostles_select_all ON public.apostles FOR SELECT USING (true);
drop policy if exists apostles_admin_all on public.apostles;
CREATE POLICY apostles_admin_all ON public.apostles FOR ALL USING (is_admin(auth.uid())) WITH CHECK (is_admin(auth.uid()));

-- Shuffle runs (metadata): readable by all; admin manage
drop policy if exists family_shuffle_runs_select_all on public.family_shuffle_runs;
CREATE POLICY family_shuffle_runs_select_all ON public.family_shuffle_runs FOR SELECT USING (true);
drop policy if exists family_shuffle_runs_admin_all on public.family_shuffle_runs;
CREATE POLICY family_shuffle_runs_admin_all ON public.family_shuffle_runs FOR ALL USING (is_admin(auth.uid())) WITH CHECK (is_admin(auth.uid()));

-- Leader candidate submissions: admin only read/write (could relax later)
drop policy if exists leader_cand_admin_all on public.leader_candidate_submissions;
CREATE POLICY leader_cand_admin_all ON public.leader_candidate_submissions FOR ALL USING (is_admin(auth.uid())) WITH CHECK (is_admin(auth.uid()));

-- Down: (manual) drop policies & table.