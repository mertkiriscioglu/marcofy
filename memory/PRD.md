# Blacklion Operations – PRD / Build Notes

## Original problem statement
1) "Use the attached Blacklion Operations PRD as the primary business requirements reference. If there is a conflict, prioritize security and tenant isolation." (Blacklion_Operations_PRD_v1.docx)
2) Follow-up brief (verbatim summary of the user's instructions): Build a production-oriented, multi-tenant SaaS "Blacklion Operations" – AI-powered marketing operations & agency management (projects, marketing planning, social content workflows, client collaboration, urgent requests, approvals, automation, reporting). First tenant Blacklion IT Marketing Agency; architecture must support many agencies. Real full-stack, DB-persisted, secure auth + server-side authz; never trust tenant/agency/role from client payloads; tenant isolation on every query/mutation/file/notification/report; clients never see internal notes/costs/other clients. Turkish first + English via i18n. Design: premium B2B, dark sidebar, light workspace, black/white/charcoal + electric blue. Roles: Platform Super Admin, Agency Admin, Account Manager, Designer/Specialist, Client Admin, Client User, Freelancer. Navigation: Dashboard, Clients, Projects, My Tasks, Marketing Planner, Social Media Calendar, Content Approval, Urgent Request Center, Reports, Team & Workload, Notifications, Settings. Demo data: one agency, three labeled demo clients. Do not send real notifications automatically. Implement Phase 1 only (auth, tenant-aware org structure, roles, clients, projects, tasks, dashboard, navigation), test incl. tenant isolation, then stop for approval before Phase 2.

User choices (intake): sign-in = Google + email/password; real emails + in-app (later overridden: no automatic sending); first admin mert@blacklionarts.com; language later changed to Turkish-first + EN.

## Architecture
- Backend FastAPI (/app/backend): core.py (Clerk principal, PERMS, scope predicates wrapped in $and, field projection, audit, notify/outbox, email, storage), routes_org.py (me/context, platform, members/invites, clients, projects, settings, audit, notifications, search, team workload), routes_work.py (tasks, comments, files), routes_requests.py (requests + SLA), routes_content.py (content, versions, approvals, campaigns), routes_reports.py (overview, reports, CSV), workers.py (outbox delivery – disabled by EMAIL_DELIVERY_ENABLED=false, SLA/approval/due reminders, weekly digest), sla.py (business-hours calc).
- Auth: Emergent-managed Clerk; app roles live in `memberships` (user × agency × optional client); active workspace via X-Membership-Id, re-validated every request. Platform super admin via PLATFORM_ADMIN_EMAIL (tenant metadata only).
- Mongo collections: agencies, users, memberships, clients, projects, tasks, comments, files, requests, content_items, artifact_versions, approval_cycles, approval_decisions, campaigns, plan_versions, notifications, notification_deliveries, audit_events, counters.
- Frontend React (/app/frontend/src): lib/workspace.jsx (API client + workspace context), lib/i18n.jsx (tr/en), lib/labels.js, components/Shell.jsx, pages/*.
- Scripts: /app/scripts/seed_demo.py (idempotent [DEMO] data), /app/scripts/clerk_test_tokens.py (test users/tokens).

## Implemented (2026-10-27)
- Phase 1 (tested): auth, invite-only memberships, 8 roles with RBAC + tenant/client/project/assignee scope, platform tenant creation, clients (SLA profile, team, soft delete cascade), projects (members, visibility, soft delete), tasks (kanban/list/calendar, subtasks, state machine, optimistic locking, limited fields per role, soft delete, My Tasks), comments internal/client, private files, dashboard, team & workload, notifications page, audit log, TR/EN toggle (nav/shell/dashboard), demo seed (3 [DEMO] clients).
- Built early (Phase 2 modules, smoke-tested only): requests + SLA timers/pausing/auto-assign, versioned content approvals, campaigns w/ plan versions, social calendar, reports + CSV, weekly digest.
- Tests: iteration_2 – backend 90/90, frontend 100%.

## Phase 2 (2026-10-27, user-approved)
- Marketing Planner: yearly / quarterly / monthly / weekly timeline (campaign bars + content dots), list tab.
- Full content approval workflow: draft → in production → internal review (agency admin/AM decide) → internal approved → client review → approved / changes requested / rejected → completed. Client approval blocked without internal approval of latest version; internal review history hidden from clients.
- Response-time tracking (SLA) tested end-to-end on real clocks (24/7 fast policy + business-hours case): response/resolution clocks, P1 auto-assign, pause/resume/clarify, breach + at-risk notifications (deduped), met/missed, reports. Fixed: accept-while-paused and pre-response pause now shift the right due dates; SLA profile validation (work_end up to 24, timezone).
- AI (Claude Sonnet 5.5 via Emergent key): brief helper (/api/ai/brief-assist, suggestions applied only by user), plan spreadsheet import (.xlsx/.csv → reviewable draft cards → confirm creates internal draft content items). 40 AI calls/user/day.
- Tests: iteration_3 – backend 110/110 (incl. regressions), frontend 100%.

## Client permanent delete (2026-11-03, user-approved)
- Agency Admin only: GET /api/clients/{cid}/delete-summary, DELETE /api/clients/{cid} {confirm_name}. Hard-deletes all client-linked data (projects, tasks, comments, files+storage best-effort, campaigns, plan versions/imports, content, versions, approvals+decisions, requests, related notifications/deliveries, entity audit events, client memberships). Single audit event `permanently_deleted` kept with counts. In-app notification only.
- UI: card '...' menu + detail sheet button, dialog with counts and type-name confirm. Revoked client users redirected to /workspaces?revoked=1.
- Fixed: client overview urgent_queue now uses client-side projection (assignee_id hidden).
- Tested: iteration_4 (17/17 delete tests, 126/127 suite; failing one fixed and re-run).
- Later: 'pasife alma' (soft archive) option.

## Client export before delete (2026-11-03, user-approved)
- GET /api/clients/{cid}/export (Agency Admin only): ZIP with veriler.xlsx (14 Turkish-named sheets, one per data type; storage paths excluded; formula-safe text) + dosyalar/<entity_type>/<id8>_<filename>. Audit `exported` kept even after the client is deleted.
- Delete dialog: optional "Önce verileri indir" button (not mandatory).
- Tested: iteration_5 (export 16/16 + delete 17/17); minor fixes re-run 33/33.

## Platform agency management (2026-11-06, user-approved)
- routes_platform.py (platform super admin only): PATCH agency name/timezone (validated); DELETE agency permanently with all agency_id data + storage (type-name confirm, audit `tenant_permanently_deleted` under agency_id `__platform__`); agency admins list/invite/remove (cannot remove the last admin or the only active one); client workspaces list/create (+optional client_admin invite)/hard delete via shared purge_client.
- UI: Platform page row -> sheet (AgencyManage.jsx) with edit, admins, clients, delete; NameConfirmDialog.jsx reusable.
- Tested: iteration_6 (platform 13/13, regression 33/33). Positive platform flows were tested in-process because no test user is a platform admin; validation fixes re-run 48/48.

## Rebrand to Marcofy (2026-11-18)
- Product renamed "Marcofy" (tenant name "Blacklion IT Marketing Agency" unchanged). Logo at frontend/public/brand/ (marcofy-logo.webp white text for dark bg; marcofy-mark*.png icon); favicon.png; title; sidebar + sign-in panel use logo; Clerk sign-in/up titles overridden via localization; invite email texts renamed.
- Sign-in headline: "Yapay Zekâ Destekli Yeni Nesil Pazarlama Operasyon ve Yönetim Platformu".

## Customer 360 module (user brief 2026-11-24, 7 phases, approval after each phase)
User choices: customer code = agency prefix + sequence (BLA-0001); finance/profitability visible to Agency Admin only; quick registration requires name, status, industry.
### Phase 1 – Customer Foundation (DONE 2026-11-24)
- Backend routes_customers.py: /api/customers list (search incl. contacts, segments, filters, sort, pagination, segment counts), export csv/xlsx, create (quick/advanced with contacts+billing), get (stats, activity), patch; contacts CRUD + profile; billing entities CRUD (read: admin+account manager); logo/contact photo in GridFS (blobstore.py, magic-byte checked, 2MB); drafts (/api/customer-drafts); per-user saved views (/api/customer-views); /api/customer-settings (prefix, industries, categories, tags, sources, currencies, custom statuses).
- Data: clients extended (code, lifecycle_status, priority, industry, ... created_by/updated_by), new collections customer_contacts, customer_billing_entities, customer_drafts, customer_views, customer_settings, schema_migrations, blobs.files/chunks. Non-destructive migration customer360_v1 backfilled code/lifecycle for existing clients. Client hard delete + agency delete + client export include new data.
- Frontend: Customers.jsx (list), CustomerNew.jsx (wizard), CustomerProfile.jsx (grouped subnav; old SLA/portal panel kept under "Çalışma Alanı ve Portal"), ContactProfile.jsx, Settings customer panel; i18n_customers.js TR/EN.
- Tested: iteration_7 (32/33 → fixed; 66/66 rerun).
### Remaining phases
- P2 Contracts (versions, representatives, GridFS attachments, calendar, renewal reminders via cron), P3 Services & Finance, P4 Marketing & Ops, P5 Portal/onboarding/timeline/automation/reports/custom fields, P6 Health score + AI, P7 production readiness.
- Notes: app has no dark mode today (light only); full EN translation of older screens still partial.

## Backlog
- P0: notification preferences; SLA 2h escalation verified on real time; full EN translation of all pages.
- P1: full EN translation of all pages; AI services (brief completion, plan import XLSX/CSV, task suggestions, weekly report text); report snapshots; PDF export.
- P2: integrations (Drive/Slack), SaaS onboarding/plans/billing, MFA for admins.
