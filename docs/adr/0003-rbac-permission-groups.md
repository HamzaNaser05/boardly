# ADR 0003: Role-based access control with permission groups

- Status: Accepted
- Date: 2026-12-14

## Context

The first design stored a role on a `board_members` row. The mentor wanted roles that also work outside boards (Super Admin, read-only admins) and asked how to know if someone is an admin outside a board.

## Decision

Use RBAC with four tables: `permissions`, `permission_groups` (scope `system` or `board`), `permission_group_permissions` and `user_group_assignments` (`board_id` null = system-wide). Endpoints check permission keys, never role names. `board_members` is removed.

## Consequences

One model covers board roles and system roles. A Super Admin can build new groups without code changes. Rules that depend on the target user (the Owner cannot be removed, Admins cannot remove Admins) stay in the service layer. Permission checks need a join, so the result is cached in Redis.
