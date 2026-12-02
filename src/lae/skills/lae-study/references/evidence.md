# Evidence

## Kinds (one per item under `## Evidence`)
| Kind | Means | Needs |
|---|---|---|
| `docs` | A page you opened and read in full in this research | `source:` a deep link (not a site's home page in any language: `/en-de` or `/de` alone is one; a short page such as `pkg.go.dev/os` is fine) or the path of a file inside the project, and `checked_on:` the date |
| `measured` | You ran something and recorded it | `log:` the experiment log entry (`--type experiment`), and `receipt:` only for the test run that measures exactly this claim, with `tests:` the requirement (`ORD-1`) or test (`tests/test_pay.py::test_pay_ahead`) the claim rests on. The page says **Measured** only when that receipt is a passing run of a recognised test runner that covered what `tests:` names: the requirement it was run for (`lae verify --covers`), or a test its command ran (named by its ID, or one that exists inside a file or folder it named). A run that picks tests (`-k`, `-m`, `-t`, `--grep`…) covers only the tests its output lists, so run the test by its ID instead. Otherwise it says **Measured · reported**, and `lae study ready` says why |
| `reasoning` | Your inference or assumption | Say what it rests on |
| `unknown` | Not known yet | How it could be found out, and what's safe meanwhile |

A search-result snippet, a fetch tool's summary of a page, and what you remember are `reasoning`, not `docs`. Say which reach you had in the study's `reach:` field: `web` (you opened pages live), `index` (only a search index or cached results; Codex's default) or `none`.

## Sources
- **Primary first:** official documentation for the installed version, the pricing and limits pages, changelogs, the source code, papers, well-known practitioner writing.
- **A vendor is the right source for its own facts** (its price, its limits), never for comparisons with others.
- **Fit the claim:** the source must match the version, the date and the owner's region. A good site doesn't make a mismatched page right.
- **Check a source by reading what others say about it,** not only what it says about itself.
- **Cite only what supports the whole claim;** link to the exact section. Common knowledge needs no citation.
- **Keep quotes short:** studies are published with the project.

## Dates and change
- Every `docs` item carries `checked_on`.
- Prices, free tiers, quotas, API and model versions, and legal facts change: mark them volatile (`volatile: yes`). At adoption the decision says the oldest date the chosen option's facts were researched; for a deep study, re-check them: it can't be adopted while one is more than 30 days old.
- Your knowledge may be older than it seems. For anything recent (a library's current API, a service's current plans), prefer what you open today over what you remember.

## Uncertainty
- **Never make the answer sound surer than its weakest load-bearing claim.**
- Give the recommendation one confidence, with its reason: **high**, **moderate** or **low** ("moderate: the fee is from the pricing page; the order volume is Lena's estimate").
- Put a number or range beside any word of likelihood ("likely (about 70 %)"); words alone are read very differently by different people.
- For an unknown, say what's known, what isn't, how you'd find out, what's safe meanwhile, and that the answer may change.
- Always fill *What wasn't researched*.
