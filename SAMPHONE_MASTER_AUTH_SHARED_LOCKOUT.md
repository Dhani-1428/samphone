# Shared login lockout

**DEPLOYED and VERIFIED IN PRODUCTION** (stamp `20261215164012`). See `SAMPHONE_MASTER_SECURITY_LAUNCH_STATUS.md`.

## What was wrong

Both APIs kept failed-login counts in a process dictionary. The website API runs two workers, so each worker had its own count. A guest allowlist match also deleted that count before the password was checked.

Redis was already on the VPS at `127.0.0.1:6379`, loopback only, and both APIs can use it. Catalog cache keys use `samphone:webapi:` and `samphone:myapi:`. JWT revocation uses `samphone:authrevoke:`. Login lockout now uses a third prefix, `samphone:authlock:`, so the workers and both APIs share one counter and do not collide with the cache.

## Behaviour

- Identity is normalised (case, spaces, compatibility characters) and stored as a SHA-256 digest. The email is not written into the Redis key or the log line.
- Failures use an atomic `INCR` plus `EXPIRE` (900 seconds, 5 failures).
- A successful password check clears the counter only after that check. A locked account is rejected even when the later password is correct.
- One source address can start lockouts for 20 identities in the window. Further new identities from that address are rejected and are not given a failure counter. The same identity can still be locked by five failures. That single-inbox lock is the rule the tests require; it is also a way to lock a known inbox for 15 minutes.
- When `REDIS_ENABLED` is on and Redis cannot be reached, lockout calls return 503. They do not add to the in-process dictionary, and the backend is reported as `unavailable`, not as shared Redis.
- When `REDIS_ENABLED` is off, the in-process counter is used and the backend is reported as `process`. That mode is not shared protection.

A locked HTTP response runs one password hash before it returns, so the lock is not a fast empty reply. The status is still 429, and a wrong password is still 400 with `Incorrect email or password`. The status code is the remaining difference.

## Files

- `backend/security_hardening.py` and `myapi/security_hardening.py`
- `backend/server.py` and `myapi/server.py`
- Backups: `.security-backups/master-auth-shared-20261215/` in each tree
- Tests: `backend/tests/test_shared_lockout_redis.py`, `myapi/tests/test_shared_lockout_http.py`

## Isolation

Local Redis 8.12.0 on Darwin, `tcp_port` 6379, bound to `127.0.0.1 ::1`, protected mode on. Tests used database 14 only. Database 14 and database 0 were empty after the run. Keys under the test prefixes were deleted. No production host was contacted.

## Production note

Deployed to both live APIs with Redis prefix `samphone:authlock:`. Rollback copies live under `.security-backups/shared-lockout-20261215164012/` on each host tree. The short per-request rate limit (`auth_attempt_limit`) remains per-worker.
