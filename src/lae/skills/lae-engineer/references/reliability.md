# Reliability and safety

Assume every outside call can be slow, fail, or succeed twice, and every input can be wrong.

## Calls to anything outside the program (APIs, email, payments, databases, files on a network)
- **A timeout on every call**, chosen from how long it normally takes; never wait forever.
- **Retry only what is safe to repeat**, at most a few times, with growing waits and random jitter (AWS Builders' Library, "Timeouts, retries and backoff with jitter"). Use the library's built-in retries when it has them.
- **Make repeatable what must not happen twice:** an order, a payment or an email gets an idempotency key, claimed before the side effect and atomically across every process that can serve the request (a unique database constraint or a file lock; a lock in memory protects one process only). The same key with different content is not a duplicate: treat it as new or refuse it. Answer a duplicate from the saved record. Test an identical repeat, an edited repeat, two processes at once, a crash between sending and saving, and a damaged store.
- **Fail visibly:** when something fails, the user sees a plain message and what to do; the cause goes to the log. No silent fallbacks that hide a failure behind a default. For every error a request can raise, including the ones you don't catch, check what the user sees.

## Data
- Validate input at the boundary where it enters (forms, API requests, files, environment); inside, rely on the checks already made.
- Write files atomically (write a temporary file, then rename) and use transactions for changes that must happen together.
- Once code reads a store back, one damaged entry must not take the whole feature down: skip and log it, or use a store that can't half-write (SQLite).
- Database changes go in migrations that can be undone or that are backed up first; never edit production data by hand without a backup and the owner's yes.
- **Redundancy where loss would hurt:** the owner's data has a copy off this computer (a backup the owner can restore), and the restore has been tried once. One copy is no copy.

## Security basics (OWASP Top 10)
- Parameterized queries, never string-built SQL or shell commands from user input.
- Escape output that ends up in HTML; check permissions on the server for every action, not only by hiding buttons.
- Encrypted connections check the server's certificate (in Python, `ssl.create_default_context()`).
- Secrets only from the environment or a secret store; `.env` in `.gitignore`; keys rotated if they were ever committed.
- Dependencies audited (`lae quality` runs `pip-audit` or similar when the project has it; `npm audit` for JavaScript).
- Logs carry no passwords, keys, card numbers or more personal data than needed.

## Running it

For a reported failure, follow the error through the caller, dependency and last confirmed saved state. Record what the owner saw, what the evidence establishes, who was affected, and what can be repeated safely. If the save is uncertain, check the stored state before repeating an operation that could apply it twice. Check other paths that share the same cause and use a regression check that covers both the saved data and the visible outcome. For slow paths, say where timing was measured and what was outside that measurement.
- A deployed service has a health check, and its logs say what failed in a way someone can act on.
- Every change that reaches users can be rolled back (`lae undo`, or the host's rollback); know how before releasing.
