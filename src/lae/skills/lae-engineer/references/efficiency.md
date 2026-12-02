# Efficiency

Fast enough and cheap enough, measured, not guessed.

- **Measure before optimizing.** Time the real thing (the page, the job, the query) and find where the time goes before changing code. Write the number down in the log entry, before and after.
- **Budgets, in the owner's terms:** "the order page opens in under a second on a phone", "the nightly job finishes in under ten minutes", "hosting stays under €10 a month". Agree them as requirements when they matter, and check them like any other.
- **The usual causes, in order:** a database query inside a loop (load what you need in one query); loading everything when a page shows twenty (paginate); repeating expensive work (cache it, and say when the cache is cleared); large files or images sent as they are (resize, compress); work done on every request that could be done once.
- **Don't trade clarity for speed** you haven't measured you need. A clear, slightly slower version beats a clever one nobody can change.
- **Costs are part of efficiency:** paid APIs, cloud machines, GPU time. Before anything that spends the owner's money, say what it costs and get their yes (shared rules).
