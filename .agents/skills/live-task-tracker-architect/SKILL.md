---
name: live-task-tracker-architect
description: >-
  Use this skill when designing, building, or improving the live Kanban Task Hub (/tasks),
  List Triage view, Week Calendar scheduler, Server-Sent Events (SSE) real-time sync, smart
  inline shortcut parsing (#category !priority @due ~repeat unit:ref), or AI task breakdowns.
---

# Live Task Tracker & Real-Time Kanban Architecture Skill

Use this skill when evolving KEYRA's Task Hub (`app/static/tasks.html`, `tasks.js`, `js/tasks_views.js`, `js/tasks_drawer.js`, `app/routes/tasks.py`, `app/services/task_service.py`, `app/services/tasks/`).

## 1. Real-Time Multi-Tab Architecture (SSE + Optimistic UI)
- **Instant Cross-Tab Synchronization (`app/services/task_events.py`)**:
  - Every task mutation (`task_created`, `task_updated`, `task_deleted`, `tasks_reordered`, `comment_added`) must call `task_events.publish(...)` so all connected `/tasks` tabs receive a live Server-Sent Event (`GET /api/tasks/stream`) and refresh state without manual page reloads.
- **Optimistic Drag-and-Drop (`tasks_views.js`)**:
  - Kanban column drops (`Backlog -> To do -> In progress -> Review -> Done`), vertical card reordering (`POST /api/tasks/reorder`), and Week Calendar date drops must update local UI state immediately and persist asynchronously, rolling back cleanly with a toast if the server rejects the move.

## 2. Smart Shortcut NLP & Recurring Task State Machine
- **Inline Shortcut Parser (`app/services/tasks/parser.py`)**:
  - Keep inline tokens consistent across Quick Add, Chat Task Commands (`chat_tasks.py`), and MCP (`keyra_create_task`):
    - `#<category>` (`#maintenance`, `#tenancy`, `#onboarding`, `#finance`, `#compliance`)
    - `!<priority>` (`!high`, `!normal`, `!low`)
    - `@<due>` (`@today`, `@tomorrow`, `@nextweek`, `@YYYY-MM-DD`)
    - `~<repeat>` (`~daily`, `~weekly`, `~monthly`)
    - `unit:<ref>` (e.g., `unit:GenSet-G02`, `unit:TowerA-12`)
- **Calendar-Day Due Math (`app/services/tasks/stats.py`)**:
  - Always compute `days_remaining` using **calendar dates** (`(due_dt.date() - now_dt.date()).days`), never raw timestamp division (`// 86400`), so tasks due today always display `Due today` regardless of time of day.
- **Idempotent Recurring Spawns (`task_service._maybe_spawn_recurring`)**:
  - When a recurring task moves into `done` for the first time (`recurrence_spawned == 0`), automatically spawn the next cycle's task in `todo` with reset subtasks and record `recurrence_spawned = next_id` so toggling a completed task never duplicates future cycles.

## 3. Verification
```powershell
node --check app/static/tasks.js; node --check app/static/js/tasks_views.js; node --check app/static/js/tasks_drawer.js
python -m pytest app/tests/test_tasks.py app/tests/test_chat_actions_and_rag_v2.py -q
```
