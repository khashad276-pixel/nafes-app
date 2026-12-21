# مخطط قاعدة البيانات (SQLite)

مُولَّد تلقائيًا من `nafes/db.py`. كل الجداول القابلة للمزامنة تحمل: `id` (UUID)، `school_id`، `version`، `updated_at`، `deleted`، `origin_node`. العزل بين المدارس يُفرض في طبقة `Repo` على كل قراءة وكتابة.


## activities
- `id` TEXT — مفتاح
- `actor_id` TEXT
- `kind` TEXT
- `text` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## answers
- `id` TEXT — مفتاح
- `attempt_id` TEXT
- `question_id` TEXT
- `subject` TEXT
- `skill_id` TEXT
- `given` TEXT
- `correct` INTEGER
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## attempts
- `id` TEXT — مفتاح
- `exam_id` TEXT
- `student_id` TEXT
- `started_at` TEXT
- `submitted_at` TEXT
- `status` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## audit_log
- `id` TEXT — مفتاح
- `actor_id` TEXT
- `action` TEXT
- `entity` TEXT
- `entity_id` TEXT
- `detail` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## classes
- `id` TEXT — مفتاح
- `grade` TEXT
- `name` TEXT
- `term` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## curriculum_matrix
- `id` TEXT — مفتاح
- `grade` TEXT
- `subject` TEXT
- `stage` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## exam_questions
- `id` TEXT — مفتاح
- `exam_id` TEXT
- `question_id` TEXT
- `subject` TEXT
- `ord` INTEGER
- `source_id` TEXT
- `source_version` INTEGER
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## exams
- `id` TEXT — مفتاح
- `title` TEXT
- `kind` TEXT
- `grade` TEXT
- `term` TEXT
- `subject` TEXT
- `owner_id` TEXT
- `status` TEXT
- `share_token` TEXT
- `published_at` TEXT
- `phase` TEXT
- `plan_id` TEXT
- `duration_min` INTEGER
- `class_id` TEXT
- `source_version_note` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## lessons
- `id` TEXT — مفتاح
- `unit_id` TEXT
- `name` TEXT
- `ord` INTEGER
- `page_from` INTEGER
- `page_to` INTEGER
- `source_id` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## login_attempts
- `username` TEXT
- `ts` REAL
- `ok` INTEGER

## node_meta
- `k` TEXT — مفتاح
- `v` TEXT

## nodes_seen
- `node_id` TEXT — مفتاح
- `school_id` TEXT
- `last_seen` TEXT

## notifications
- `id` TEXT — مفتاح
- `user_id` TEXT
- `text` TEXT
- `read` INTEGER
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## parent_students
- `id` TEXT — مفتاح
- `parent_id` TEXT
- `student_id` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## questions
- `id` TEXT — مفتاح
- `source_id` TEXT
- `grade` TEXT
- `subject` TEXT
- `term` TEXT
- `unit_id` TEXT
- `lesson_id` TEXT
- `skill_id` TEXT
- `qtype` TEXT
- `stem` TEXT
- `options` TEXT
- `answer` TEXT
- `page_no` INTEGER
- `excerpt` TEXT
- `difficulty` TEXT
- `origin` TEXT
- `status` TEXT
- `created_by` TEXT
- `reviewed_by` TEXT
- `purpose` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## remediation_plans
- `id` TEXT — مفتاح
- `student_id` TEXT
- `skill_id` TEXT
- `pre_exam_id` TEXT
- `pre_pct` REAL
- `content` TEXT
- `status` TEXT
- `post_exam_id` TEXT
- `followup_exam_id` TEXT
- `post_pct` REAL
- `followup_pct` REAL
- `recommendation` TEXT
- `created_by` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## reset_tokens
- `token_hash` TEXT — مفتاح
- `user_id` TEXT
- `expires` REAL
- `used` INTEGER

## result_batches
- `id` TEXT — مفتاح
- `exam_id` TEXT
- `subject` TEXT
- `class_id` TEXT
- `teacher_id` TEXT
- `status` TEXT
- `stage` TEXT
- `teacher_approved_by` TEXT
- `teacher_approved_at` TEXT
- `counselor_confirmed_by` TEXT
- `counselor_confirmed_at` TEXT
- `returned_note` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## schools
- `id` TEXT — مفتاح
- `name` TEXT
- `edu_admin` TEXT
- `logo_path` TEXT
- `contact` TEXT
- `officials` TEXT
- `plan` TEXT
- `status` TEXT
- `max_users` INTEGER
- `license_expires` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## sessions
- `id` TEXT — مفتاح
- `user_id` TEXT
- `created` TEXT
- `last_seen` TEXT
- `revoked` INTEGER

## skills
- `id` TEXT — مفتاح
- `lesson_id` TEXT
- `name` TEXT
- `ord` INTEGER
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## source_pages
- `id` TEXT — مفتاح
- `source_id` TEXT
- `page_no` INTEGER
- `text` TEXT
- `status` TEXT
- `error` TEXT
- `char_count` INTEGER
- `method` TEXT
- `confidence` REAL
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## sources
- `id` TEXT — مفتاح
- `title` TEXT
- `kind` TEXT
- `grade` TEXT
- `subject` TEXT
- `term` TEXT
- `source_version` INTEGER
- `supersedes` TEXT
- `file_path` TEXT
- `file_sha256` TEXT
- `pages_total` INTEGER
- `pages_extracted` INTEGER
- `status` TEXT
- `added_by` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## students
- `id` TEXT — مفتاح
- `class_id` TEXT
- `full_name` TEXT
- `access_code` TEXT
- `student_no_enc` TEXT
- `active` INTEGER
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## sync_conflicts
- `id` TEXT — مفتاح
- `tbl` TEXT
- `row_id` TEXT
- `losing_row` TEXT
- `winning_version` INTEGER
- `ts` TEXT

## sync_log
- `seq` INTEGER — مفتاح
- `tbl` TEXT
- `row_id` TEXT
- `version` INTEGER
- `ts` TEXT

## sync_state
- `k` TEXT — مفتاح
- `v` TEXT

## sync_tokens
- `token_hash` TEXT — مفتاح
- `school_id` TEXT
- `label` TEXT
- `created` TEXT
- `revoked` INTEGER
- `last_node` TEXT

## teacher_assignments
- `id` TEXT — مفتاح
- `teacher_id` TEXT
- `class_id` TEXT
- `grade` TEXT
- `subject` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## team_members
- `id` TEXT — مفتاح
- `title_key` TEXT
- `title` TEXT
- `member_name` TEXT
- `user_id` TEXT
- `ord` INTEGER
- `stage` TEXT
- `grades` TEXT
- `subjects` TEXT
- `responsibilities` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## team_tasks
- `id` TEXT — مفتاح
- `member_id` TEXT
- `title` TEXT
- `assigned_on` TEXT
- `status` TEXT
- `note` TEXT
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## units
- `id` TEXT — مفتاح
- `grade` TEXT
- `subject` TEXT
- `term` TEXT
- `name` TEXT
- `ord` INTEGER
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT

## users
- `id` TEXT — مفتاح
- `username` TEXT
- `password_hash` TEXT
- `full_name` TEXT
- `role` TEXT
- `stage` TEXT
- `active` INTEGER
- `phone_enc` TEXT
- `must_change_password` INTEGER
- `school_id` TEXT
- `version` INTEGER
- `updated_at` TEXT
- `deleted` INTEGER
- `origin_node` TEXT
