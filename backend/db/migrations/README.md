# Migrations

Apply in order with `psql "$DATABASE_URL" -f db/migrations/001_auth_tenancy.sql`.
They are idempotent.

## 001_auth_tenancy

Adds `users`, `sessions`, `oauth_states`, `audit_events` and
`code_chunks.user_id`. Chunks are stored per user: the same repository indexed
by two users is stored twice.

### Legacy rows

Chunks indexed before this migration have `user_id IS NULL`. No query matches
them, so they are invisible to every user. Nothing is deleted automatically.

To give them to one user (after that user has logged in once, so a `users` row
exists), run explicitly and only if you know whose data it is:

```sql
UPDATE code_chunks
SET user_id = (SELECT id FROM users WHERE login = 'THE-GITHUB-LOGIN')
WHERE user_id IS NULL;
```

Or remove them: `DELETE FROM code_chunks WHERE user_id IS NULL;` (users can
re-analyze their repositories).
