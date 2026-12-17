# Web app design

The web app is how someone who doesn't code sees and steers their project. It's a **companion** to the chat with their agent:
- **in the web app**, the owner reads what was agreed, what works, what's live, what's next, what needs them and why things are the way they are, and they answer, approve, confirm or report problems;
- **in the chat**, the agent does the work.

**Prototype:** [`design/web-app-prototype.html`](design/web-app-prototype.html). Open it in a browser. It's a single file with sample data (a booking site for a yoga studio, built by a non-coder for a client called Dana), and the actions work in memory. Address options: `?theme=light|dark` forces a theme; `?state=first-run|errors` shows those states; `?state=large` loads a project two years in (§12). **Specified but not in the prototype:** search by ⌘K and the glossary on hover, the refresh bar driven by real file changes (the errors state shows how it looks), Change answer, the branch warning, the newer-LAE read-only state, editable People and Places, Backup's Copy now, and Pause or Drop on a feature.

**Rules and style.**
- `UI-CLARITY-REQUIREMENTS.md` governs every screen. Where the two documents differ, the standard wins.
- The visual direction comes from the earlier LAE demo the user pointed to: a sidebar app with list and detail, warm off-white surfaces, calm neutrals with ink for actions and colour reserved for meaning (`DESIGN.md`).
- The structure, wording and data model are redesigned for people who don't code.
- Every page is built from one set of components (`DESIGN.md`, Components): one selected look (sidebar, tab pills, segmented controls, filters, selected rows), rows that open something as whole-row targets (cards in a short list, one surface with dividers in a long one), buttons labelled by a verb of at most two words, the quiet button for an action standing on its own and an icon button for navigation on a heading row (underlined links only inside sentences), outlined status pills, actors as icons, and count badges without unit words.

## 1. Principles

1. **Lead with what needs the owner.** The first screen answers "is there anything for me to do, and what changed since I last looked?"
2. **Plain words first; technical detail on request.** Files, commands and commit hashes sit behind named disclosures ("Files", "Evidence", "Exact command"). A disclosure always opens onto real content from the records, never a description of what could be there.
3. **Honest status.** Three strengths of proof stay separate: *Reported* (the agent says so), *Evidence attached* (captured output), *Confirmed* (a person tried it). "Original reason unknown" and "Agent assumption" are shown as plainly as good news.
4. **Act where you read.** Answering, approving and confirming happen inline, next to the thing they change. No modals for routine actions.
5. **Graphs are first-class.** The system map and flows are interactive primary views, not illustrations (§6 of the standard).
6. **Never lose context.** Selection, filters, map camera, theme and unsaved text survive navigation and updates.
7. **Every action can be taken back while it's still only a record.** Approvals and agreements can be withdrawn until the agent acts on them; finished work can be undone through the agent.

## 2. Navigation

| Item | Answers |
|---|---|
| **Home** | Is there anything for me? What changed since I last looked? What's live? How is each feature doing? |
| **Project guide** | What is this project, how do I run it, what does it cost, how does it fit together, how did it get here, is it healthy? (Also shows what LAE learned when it adopted an existing project.) |
| **Needs you** (count) | Every card that needs the owner (§3, Needs you) |
| **Features** | What will my software do, and how far along is each part? ("By feature", or the "All requirements" table.) What did the client say, and what did each quote become? |
| **Plans** | How things will be built; what's waiting for my go-ahead. Feature plans and system plans. |
| **Studies** | What did the agent find out, and what does it recommend? Walkthroughs to read, options to compare, demonstrations to try (`studies.md`). |
| **History** | What happened and why: what the agent did, how it was checked, what went live, undoing a change; and why it's built this way: who decided, the reason or "Original reason unknown", what it means for me. Preferences and house rules on their own page. |
| **How it works** | Interactive map of the system's parts; step-by-step flows of how the software works |
| **Workflows** | Which jobs does my agent do the project's way, and what will each make it do? What's waiting for my yes? (`workflows.md` §8) |
| **Settings** | Recording, checkpoints, plans, backup, appearance |

**Search** sits at the top of the sidebar (press `/` to jump to it). It finds features, requirements, questions, plans, decisions, pieces of work, client notes, parts, commands, files, requirements' check steps, studies, flows, workflows, map and guide sections, and performance measurements. A result opens the corresponding record (§12). A file result opens its exact path in Files, where you can copy the path or show its part on the map. With the sidebar visible, results update as you type without moving focus. On phones the menu stays open while you type; press Enter to search and close it. Search ignores a leading slash so commands such as "/orders today" are searchable.

**The sidebar footer** shows the bridge to the agent:
- **"Waiting for agent · n"** shows the latest of the owner's unprocessed actions in plain words ("Agreed: Customer accounts", "Problem: Orders can't be placed for a day the shop is closed"), never a record key or a title cut mid-word, then "and n more", with one line explaining when the agent sees them: "Sent with your next message." Where the host doesn't run hooks, the owner's actions reach the agent only when the owner asks it to check LAE, and the line says so: "Updates reach your agent when you ask it to check LAE" (`harness.md` §3). The whole sidebar fits a 900 px tall window without scrolling.
- **"Copy a message for your agent"** copies a ready message to paste into the chat.

**Routes** (hash-based; Back restores the previous view, including map scope):
- `#/home`, `#/guide`, `#/needs`, `#/needs/<id>`
- `#/features`, `#/features/all`, `#/features/new`
- `#/features/<slug>/<reqs|questions|plan|activity|decisions|versions>`, `#/features/<slug>/req/<ID>`, `#/features/<slug>/versions/<n>`
- `#/plans`, `#/plans/<KEY>`
- `#/studies`, `#/studies/<slug>`, `#/studies/<slug>/<options|criteria|walkthrough|evidence|try|changes>` (the study page, opened at that section)
- `#/features/<slug>/client` (the feature's client notes), `#/notes/<SRC>` (a note's own page, under Features; `#/notes` opens Features)
- `#/history`, `#/history/work`, `#/history/decisions`; `#/activity` and `#/decisions` open History at Work and at Decisions
- `#/activity/<LOG>`, `#/decisions/<ID>`, `#/decisions/review`, `#/decisions/preferences`
- `#/map/root/<part>` and `#/map/part/<scope>/<part>` (a part's level has its own namespace, so a part called "files" or "flows" never meets those tabs; an old `#/map/<scope>/<part>` still opens it unless it names a tab), `#/map/flows/<flow>`, `#/map/flows/<flow>/<step>`, `#/map/flows/<flow>/v<n>` (a link to a documented procedure here opens it under Workflows)
- `#/workflows`, `#/workflows/<id>`, `#/workflows/<id>/flow/<step>`, `#/workflows/<id>/<activity|versions>`, `#/workflows/<id>/versions/<n>`; a documented procedure at `#/workflows/<flow>`, `#/workflows/<flow>/<step>` and `#/workflows/<flow>/v<n>`
- `#/features/<slug>/reqs/<attention|try|working|progress|notstarted>` (a filtered requirement list)
- `#/search/<words>`, `#/search/<words>/<kind>`
- `#/report`, `#/settings`

## 3. Screens

### Home
- **Title:** project name, one-sentence summary and who it's built for. **Add an idea** and **Report a problem** sit beside it. Report a problem takes plain words, an optional screenshot (pasted or dropped into the description box, or chosen with a quiet **Add a picture**; shown as a thumbnail with **Remove picture** before it's sent, then kept with the record and shown on it) and where it happened (a segmented control: Not sure, On the live version or On my computer; Not sure until the owner says); an empty description is answered under the box ("Say what happened."), never by the browser; it starts an incident or a problem report the agent sorts out, so the owner never has to find the right requirement first.
- **Live line**, when anything has been released: "Live: version 0.3.0 at lotus-bookings.onrender.com · since 1 Dec · 3 newer changes not live yet", linked to the release entry, with **checked** or **reported** saying whether the agent checked the live site after releasing. One line per place when there are several. Otherwise nothing.
- **Next for you,** first under the title: the first card of the Needs you page, its title and one quiet line, with its main button saying what to do (**Review**, **Answer**, **Try it**, **Check**). When nothing needs the owner it says so.
- **System map:** when parts exist, show a short path of real, current connections. A part opens its inspector on the original diagram; **Open map** opens the whole system. Flows, files and project risks stay one step away.
- **Performance:** when local readings exist, show the latest median and its comparison status for the first series. Link to History for the full sequence and its evidence.
- **Also needs you:** the next three cards from the Needs you page, in the same order, with "See all n". The reviews that only keep records right (step-by-step diagrams, what the agent recorded, what LAE learned, reasons) are one row, "n things to review".
- **What changed since you last looked** (only when something changed; it takes Latest work's place, so what changed is said once), with **Mark seen**: up to five lines, each the thing first and what happened after it ("Cancelling up to 12 hours before class · built and checked · 3 Dec", "BK-6 Cancel a booking · problem reported", "Online booking plan · new plan, waiting for you" from when a plan became ready to approve). A visit lasts from opening the app until it's opened again, or until the owner comes back to it after half an hour with the page hidden. The visit's first look at Home shows what changed since the owner last looked at Home before, and the panel stays for the whole visit: following one of its links and coming back finds it unchanged. Leaving Home records when the owner last looked. **Mark as seen** hides it now; changes after that still show. The last look is kept per person in local state.
- **Where things stand:** per feature, a status chip and a segmented progress bar (§5); the line in the requirements' own status words ("1 confirmed · 2 checked, evidence attached · 1 being built · 1 built, not checked") is on the feature's own page, not repeated here. The chip says **Done** only when every agreed requirement is confirmed or checked with evidence. Otherwise it says **Built, not checked**, **Built, reported working** or **Built, not fully checked**, or the most serious status. **Update for Dana**, beside Add an idea at the top of Home, opens the progress report.
- **Latest work:** the last three pieces of work, with a link to History, when nothing changed since the last look.
- **Housekeeping line:** what's waiting for the agent (unrecorded sessions, map pages to refresh, decisions without a reason).

### Project guide
The page to read first, and the one to hand to anyone new (`adoption.md` §5). It is built from the records, never written separately. Each section is a card. Running it (the summary, What it needs to run, How to run it, Going live, If something breaks, Accounts) sits beside the status cards (What LAE learned, What LAE has covered, Code health, Risks and safeguards); the reference cards (How it fits together, Features, How it got here, How your agent works, Things to know, Words we use) follow, two to a row, so every card keeps one measure (in one column all stack). A labelled row leads with one plain sentence (its first, without what's in brackets, or the names a list holds) and keeps the rest behind **Details**, which starts where the sentence stops (with what the brackets said), never with the sentence again. Sections:
- **In one sentence** and **who it's for**; the live line.
- **What it needs to run** (the state's `guide.needs`), first after the summary and in its row of jump pills: the brief's section as written, rendered (bold labels, lists, a nested list under its item); written as labelled paragraphs or items ("**Runtime.** …", "- **Settings:** …"), it is a row per label, the label in a narrow column beside what follows it (stacked on a phone), and so are How to run it, Going live and If something breaks: what must exist for it to run (runtime, libraries, settings by name, services, model or data files). A setting's name shows as code even where the agent wrote it bare (`MAIL_API_KEY`); a value never appears, because the brief never holds one.
- **How to run it:** plain steps ("Ask your agent: 'Start the site on my computer'"), with commands written inline shown as code; each block of commands sits behind an **Exact command** disclosure under the step it belongs to: one "$" per command, drawn by the page so a copy (or **Copy**) gives commands that run, a line that continues one indented without it, words never split (on a phone the block scrolls sideways).
- **Accounts and costs:** each outside service, what it's for, whose account, monthly cost, and when it renews or expires (shown amber 30 days before). Never a key.
- **Going live** and **If something breaks:** where it runs, how a release is made and undone, where the data is and how it's restored; what to tell the agent when something breaks.
- **How your agent works here:** the project playbook in plain words (*Where things go*, *Always*, *Never*, *Checks before saving*), each with why; proposals open the review page `#/guide/playbook` (`playbook.md` §5).
- **How it fits together:** said short ("11 areas: …; 4 outside services: …") with **See how it works**.
- **Features:** one line, how many and where they stand ("21 features · all built, not checked"), with **See the features**.
- **Features at a glance**, with their status.
- **How it got here:** a timeline of milestones from git episodes, past sessions, log entries and releases, including when LAE joined: the project's own history first (adoption writes it up after joining, but it happened before), then LAE joining, then LAE's work.
- **Things to know:** key decisions, adopted preferences and house rules, except those the playbook already lists under *Always* or *Never*.
- **Risks and safeguards** (named apart from Code health, the project's own checks): each finding in plain words with the same amber mark, a row that opens to its technical detail when it has some (never a "Technical detail" disclosure per row), its next step in view under it, its proposed plan as a link to that plan; a finding LAE and the agent both report (no backup) is listed once.
- **What LAE has covered** (`harness.md` §8): conversations, changes, unsaved work, code and work, each one plain line ("3 files aren't on the map yet"), with the files or pieces of work behind **Which**. Unsaved work counts the project's code ("none in the code"), and LAE's own unsaved records quietly beneath it ("37 LAE records not saved yet"); Code says, as quietly, how many more files are about the whole project and belong to no part by design, so its total and git's agree.
- **What LAE learned** (when the project was adopted), a short card: how many are left to check and how many you confirmed ("17 to check · 0 confirmed") with **Check them**; while adoption is still running, "Still learning: 3 of 10 steps done"; what it read and what's left sit behind **How LAE learned this project**. **Check them** opens `#/guide/learned`, a focused review: one item at a time, with how far along, its answers on keys and the arrow keys to move, and what's already checked listed under it:
  - each item with its origin label ("Read in the code", "From git history", "Said in a past session", "Agent assumption") and its kind when it has one; each leads with its meaning in plain words (`plain`) when the agent wrote one, the original wording behind **Technical detail**; house rules and preferences likewise;
  - what the project held when LAE joined ("the project then had 832 files, 213 commits"), said as of that day; What LAE has covered counts the files on the map by the Files tab's rule, so the two pages agree;
  - **Right** or **Not quite** (with a note); house rules get **Adopt** or **Not a rule**.
- **Words we use:** the project glossary.

**Export guide** (a download icon) writes the guide as a file (`lae guide --export`).

**Layout:** one reading column (720 px) beside a section list that stays in view, in the order the owner needs it: how to run it, if something breaks, going live, what it needs, risks, accounts, then what LAE learned and covered, code health and the reference sections. The list marks the section being read as the page scrolls (the last one whose top has reached the top of the window, the last section at the end of the page, a section picked in the list at once). The guide's own disclosures (Details, Earlier milestones, All words) are small toggles beside the words they open. A long list of this branch's changes shows 8, the rest under "The other n changes". Narrower than 1080 px the list is a row of pills above the column; on a phone (760 px or less) it shows one section at a time, the pill choosing which.

### Needs you
Every group is a card with its heading inside: the questions for you, the questions for your client (with **Copy all as one message** and "Ask them, then record their answers here"), the answered ones, and the rest. On a client's question, **Answered by** sits on the Save row and is optional: "You, for Dana" unless you say they told you by email, on a call, by message or in person.

The count in the sidebar, the top-bar badge on phones, and the number of cards on this page are always the same number.

**Grouped by kind, most urgent first within each kind.** The kinds come in the order below. Within a kind, cards are ordered by what blocks your agent or the next release, then by how long they've waited; a plan waits from when it became ready to approve, not from when its empty template was made. A card shows its wait only from three days ("waiting 2 weeks"). Home shows this page's first four cards in the same order. Cards that don't block anything can be put off with **Not now** until the next release; they leave the count until then. Cards, in this order:
1. **Questions for the owner.** Each is a card with:
   - who it's for (left out on this page, under "Questions for you" or "Questions for Dana") and what it affects;
   - options as large choices, each with its plain consequence, the recommendation labelled and pre-selected;
   - **Something else**, which reveals a text field;
   - **Keep open** (deliberately unresolved).
2. **Questions for the client,** one card per client, right after the owner's own, because an answer from someone else takes longest: **Copy as a message to Dana** (and, with more than one question, **Copy all as one message** above them), then record her reply by saying how she answered (email, call, message, in person), or **Answer for Dana myself**, which the card then labels "You answered for Dana". A client question starts with nothing selected.
3. **Approvals:** plan versions, requirement versions, studies and workflows waiting for the owner, and decisions the agent recommends ("Your agent recommends: Keep the orders in SQLite"), each one card, linking to the version row or the decision where the action is; a workflow's card also has **Not now**. A recommended decision the owner said **Not this** to leaves the page until the agent answers. A plan still missing what it does, its steps or its cost isn't an approval yet: it shows as **Being written** and can't be approved (`model.md` §7). What an adoption learned is not an approval (`adoption.md` §3, history and present); it is one "Check what LAE learned" card.
4. **Try again:** fixes for problems the owner reported.
5. **Try these:** requirements that are built and checked or reported, waiting for a person, each named by the requirement alone (Home, which mixes kinds, says "Try it: …"). With many, the card offers **Try these 5 first**: the ones that go live next, or that only a person can judge.
6. **Only you can check:** checks the agent couldn't run, with the reason and plain steps (for example "Run the evaluation on the cluster and tell your agent the score").
7. **Reviews when you have time** (folded, at the end, open while one is in hand), none of which holds up work: step-by-step diagrams of the system waiting for approval (one card, "Check 3 step-by-step diagrams", when there are several), leading to How it works; documented procedures waiting for approval get their own card ("Approve the steps: …", or "Check 2 documented procedures"), leading to Workflows; **What LAE learned:** one card, "12 things to check", linking to the guide.
7a. **Check what your agent recorded for you:** one card listing statements the agent recorded from chat or messages (your "it works", Dana's agreement by email), each in plain words with the quoted words ("You approved version 1 of the Gift cards plan, in your words: …"), **Right** or **That's not right** (`model.md` §16). Workflow approvals and reported installs come first. One reply often settles several things: its words show once, "In your words (chat, 3 Dec): …", with the statements it settled under them, each with its own **Right** and **That's not right**. The first three show, then **Show n more**; **All correct** (or **All 3 correct** while some are hidden) confirms every statement shown. On an agreement or approval, **That's not right** first asks "Withdraw the agreement to Order a cake, version 1?" (**Withdraw**), because it withdraws that version; on a workflow's approval it asks "Take back your approval of Put a new version live, version 1?" (**Take back**), and the page then says what that did (§3, Workflows).
7b. **Playbook changes:** one card, "Your agent suggests 3 changes to how it works on this project" (`playbook.md` §5).
8. **Decisions without a reason:** one card with **Add reasons**.

Answered cards stay visible as "Your answer", "Dana's answer (email)" or "You answered for Dana", with "Waiting for agent" and **Change answer**, until the page is left. The save button says **Save**; the chosen option is the selected one in the list, and the button's accessible name names it ("Save: Yes, add the pass later"). **Unsaved input survives updates:** text typed or an option picked in one card stays when another card is saved.

### Features
- **New from the client,** at the top when there are any: client notes nothing has come from yet (no requirement cites them, and none of their quotes became one), each with its kind, date and summary, and "Your agent turns these into features." Each opens the note's own page.
- **By feature:** rows with name, key, status, summary, progress bar and the status line.
- **Add an idea:** a compact inline form, one textarea and **Save idea**. The idea appears as a feature with status *Idea*; the agent drafts it (`UI-CLARITY-REQUIREMENTS.md` §8.3).
- **All requirements:** a table of ID, requirement, feature, status and source, with **search, sort (ID, status, feature), direction, and filters** for status, feature and agreement.
  - It shows a count when filtered.
  - Zero results shows "Clear filters".
  - Below 1080 px, rows become stacked cards.

### Feature page
- **Header:** name, summary, and one meta line: status, agreed version (date, by whom), plan status.
- **Tabs:** at most four: **Requirements** · **Plan** · **History** · **Research**. No tab carries a count. A tab with nothing in it is left out (Plan without a plan, History with nothing in it, Research without a study); Requirements is always there, and a feature left with only that has no tab bar. The old tabs' addresses land on the tab that holds what they showed (From the client and Questions on Requirements; Activity, Decisions and Versions on History; Studies on Research).
- **Requirements:** the questions waiting for an answer first (without naming the feature again); then the progress bar, as wide as the page, with its line, the feature's own ("1 confirmed · 2 checked, evidence attached · 1 being built"); a draft version waiting to be agreed, with **Agree version n**; the requirements; **Not included**, every item; then what was said behind them, headed in the notes' own words ("From the client", "Your requests", "From Lena", or "Notes"): each note (kind, date, who was there, linked to its page) with its exact quotes, each followed by the requirement it became and that requirement's status; the answered questions; and **Why and how people will use it**.
- **History:** its work, decisions, agreed versions and your approvals in one dated list, newest first, as on the History page; none of them names the feature. A version opens as it was agreed (`#/features/<slug>/versions/<n>`), with **Export for Dana**.
- **Requirement row** (collapsed): ID, plain requirement, and its delivery status where it differs from the feature's own (the header already says that). A second line appears only when something is unusual: not agreed (beside agreed ones; a feature with nothing agreed yet says "Not agreed yet" once, in its header), changed and agreed again, or an agent assumption.
- **Requirement row** (expanded):
  - **Agreed?** (version; link to Versions if it changed);
  - **How to check** (numbered steps);
  - **Came from** (quote, who, link to the client note or chat);
  - **Proof:** always with its age and where it was seen ("Confirmed by Dana · 3 weeks ago · on the live version"); confirmed by whom, when and how, marked **Recorded by your agent** when the agent recorded it from chat; or checked with evidence, with the check steps the tests cover and those they don't; with an **Evidence** disclosure showing the command, output, exit code and checkpoint; or reported by the agent, quoted with "No output was captured"; or "tested before the last edits"; or why it isn't checked; or the reported problem with its screenshot;
  - **Live:** "Live since v0.3" or "Not live yet";
  - **Linked:** plan step, pieces of work, parts of the system (the parts whose files implement it, most specific first; without them, the areas its feature belongs to);
  - actions when ready: **It works** (asks who tried it and where: you, or Dana by email, call, message or in person; on your computer, or the live version, which is the default once something has been released) · **Something's wrong** (inline text, an optional screenshot, where, **Report problem**) · **Take back** on a confirmation that was wrong, always beside it (an "it works" your agent recorded from a chat and you haven't checked yet is shown in the proof, whatever the status, and the status line says "you said it works · see Needs you" instead of "nobody has tried it yet").
- **Plan tab** of a feature built before LAE: "Built before LAE, so it has no plan."
- **Feature menu:** **Set aside** opens *Pause it* or *Drop it*, an idea's **Delete idea** deletes it, and a paused or dropped feature's **Bring back** returns it, each with a short reason for its history (`lae stage`, `lae drop`); your agent is told, and a deleted idea's request to draft it is closed. Paused and dropped features fold away under the list.
- **Versions tab:**
  - every agreed version with date, who agreed and how, **View** (the version exactly as agreed) and **Export for Dana** (`lae export`);
  - the changes from the previous version, with the old wording struck through, the new wording inserted, and a link to the source of the change;
  - when the working spec has changed since the last agreed version, the top row reads "Draft version n+1 · not agreed yet", with **Agree version n+1** on that row. It asks who agreed and how (Dana by email or call, or the owner).
  - a just-agreed version shows **Withdraw** until the agent has acted on it (`model.md` §7.1).

  This is how a requirements version is agreed from the app (`UI-CLARITY-REQUIREMENTS.md` §8.3, "finalize").

### Plans
- **List,** grouped into Waiting for you · Being written · In progress · Done. Each row says **Feature plan** or **System plan**, the part it touches, and "n of m steps done". A plan approved earlier and changed since counts the steps of its approved version, which is what's being built. While the change is still being written, the plan stays where that version belongs (In progress or Done), marked "being changed"; once the change is ready to approve, it waits for you, marked "changed since version n".
- **Plan page:**
  - **The version row sits at the top:** "Version 1 · written 1 Dec by your agent · not approved yet · Cost: about €5 a month", with **Ask for changes** and **Approve version 1** on the same row. The cost is its whole first line, and the number is the one the approval will get: a withdrawn version still counts, so after withdrawing version 1 the row offers **Approve version 2**. **Ask for changes** opens a field; once saved, the field closes and the row shows "You asked for changes: …" until the agent takes it up. A plan without what it does, its steps or its cost shows "Being written · your agent still has to add …" and no approval button; a plan approved earlier and changed since keeps "Version n · approved <date> by <person>" and says what the agent still has to add before the change can be approved. Approval is attached to the version it approves (§5.6 of the standard). Approved plans show "Version n · approved <date> by <person>", plus **Withdraw approval** until the agent has started. A change doesn't remove it: while the change is being written the button stays on the approved version's row, and once the change is ready to approve, its row offers **Withdraw approval of version n** beside **Approve version n+1**. The row says each fact once: no separate "Approved" chip, and on the feature's own page the header leaves the plan's state to this row.
  - The plan in plain words; What will change for people using the site; **Cost**; **Steps** with derived status and covered requirements; Goals (system plans); Decisions in this plan (plain "what it means for you"; one the agent recommends is marked "Your agent recommends this"); Risks.
  - With Archify installed, it links "What this plan changes", a before/after diagram.

### Studies
- **List:** the question, its state (Ready for you · Adopted · Read · Being written; set-aside studies fold into one group) and the short answer, newest first.
- **Study page:** one page, no tabs. The question is the title; the line under it gives the feature, when it was written and what became of it ("Adopted as <decision>", "Set aside 2 Dec: <why>", "Read 2 Dec"). A study the agent is still writing shows only **Being written**. Then, in this order:
  - **The recommendation,** always at the top: the recommendation in one sentence, *Depends on what matters more to you: …* when it does, and one quiet line, "Moderate confidence · Easy to change later". **Why, and what would change it** opens to **How sure** (and why), **You give up**, **Undo** (what undoing takes) and **Would change if** (every sign). Beside it, **What decided it** (the criterion) and **Strongest point against**. An explain study shows only its short answer here.
  - **The action** while the study is ready: **Adopt <option>**, the one primary action, with "You accept: <what you give up>" beside it and, when it rests on prices or versions, "Researched on <date>; prices and versions may have changed"; **Set aside** is quiet. An explain study has **Mark as read** instead. A study that can't be adopted yet says why in plain words, with **Go to the question** when it waits on one. A study whose agent is still waiting for evidence says so ("Waiting for: the price list from the supplier") and offers no option to adopt until it arrives; one that waits on the owner's priority (*Depends on what matters more to you*) keeps every option's **Adopt**, since choosing is what it waits for.
  - **Options** side by side in fixed rows (What you get, Money, Time until it works, Your effort, What could go wrong, Changing your mind later), led by **Choose this if** when the answer depends on the owner's priority (each option's `choose_if:`, `studies.md` §4), and an **Evidence** row whose labels jump to the evidence below. Every option looks alike: the recommendation is stated once, at the top. Options ruled out early get one line each. Each other option the owner may adopt has **Adopt this instead**, which opens a strip below the table ("Adopt <option>? You accept: <what could go wrong with it>", **Adopt <option>**, **Cancel**); Cancel returns to the button that opened it; adopting moves the focus to the confirmation at the top ("Adopted as …") and scrolls it into view. On a phone each row lists every option by name ("Email each order: …"), so a row still compares them all.
  - **What matters here:** the criteria, musts marked, each with where it came from: a requirement, the project brief, a house rule or a decision (linked), or *Agent assumption*.
  - **How it would work** (**How it works** for an explain study, or once it's adopted or read; **How the recommendation would have worked** once the owner adopted another option): the flow picture with the step highlighted, or the step's own picture from the study's `figures/` folder inside the step (described by the step's title), every step title listed, one step at a time or **Show all steps**, **Technical detail** only when a step has some, and **Ask** on each step; answers appear under the step.
  - **Evidence** in full: each claim with its kind as a word and an icon (*From the docs · opened <date>*, *From the project's files · opened <date>* for a file in the project, *From the docs · date not recorded* for an older study, *Measured*, *Measured · reported*, *Agent's reasoning*, *Not known yet*) and where it's from (a link only for an http or https address), then how it was researched (live web, search index only, or no web) and **What wasn't researched**.
  - **Try it,** the demonstration in a sandboxed frame (`studies.md` §7) 240 px tall, scrolling inside when the demonstration is taller, and **What changes**, only when the study has them.
- **After adoption:** the line under the title links to the decision, and the decision links back ("Study: …"). When the owner adopted an option other than the recommended one, the top panel is about their choice: what they get, **What could go wrong**, **Undo** and **Would change if** from that option's own rows, with "Your agent recommended …" beside it. When a later decision replaces the one adopted, the top panel says "Replaced by a later decision: <decision>", linked, instead of the recommendation.
- **Set aside** asks why. For an adopted study it also asks **Keep it** or **Withdraw it** about its decision, and that button sits by the title. A study set aside keeps its link to the decision ("Adopted as …", or "Decision withdrawn: …").
- **Needs you:** a choice that's ready is one card ("Review: …", with "Recommends: <option>"); an explain study is "Read: …" under To review.

### History

**Incidents** lists reports with an Open or Closed filter, date or title sorting, and search by symptom, cause, impact or affected flow. A report opens at its own History link after the save is acknowledged. The report, diagnosis, evidence and response stay distinct. If a saved report is temporarily unavailable, refresh that link to read it.
What happened and why, in one place: the work the agent did and the decisions made along the way (`UI-CLARITY-REQUIREMENTS.md` §5.2, §5.3). In addition to Incidents, the tabs are:
- **All** (the default): a timeline of work with decisions at their time, and what you (or your client) did: agreements, plan and step approvals, answers, and each change to a risk (`historyEvents`), each with who did it; grouped by day, newest first. A decision's row says who decided, its title, and its reason line (a missing reason is its chip, said once, never followed by a sentence saying the same): the reason label ("Reason given at the time", "Original reason unknown", …) with where the reason came from ("Reason given at the time, from your docs (`docs/architecture.md`)"), and the reason. A decision only proposed isn't history yet; it waits in Needs you and under Decisions. Search, sort (date, title) and direction; 30 at a time.
- **Work:** the pieces of work alone, as below.
- **Decisions:** day groups, newest first; search or filter by status, month, source, reason or feature when the project has those choices. Group a timestamp by the reader’s time zone. Leave a date-only value as written and put undated records last. Opening a decision keeps the list query, filters, and position for Back.
- **Performance** (optional): select a measurement and revision. The chart shows at most ten revisions at once, equally spaced by revision, not elapsed time. The table gives the dates, medians and changes. **Measurement details** separates code date from measurement time and shows the original samples and conditions. A gap means the conditions changed, not a gain. A test result on a work row opens its evidence directly.

A piece of work keeps its page at `#/activity/<LOG>`, and a decision its place at `#/decisions/<ID>`; their crumb says **History** and goes back to the view they were opened from. `#/activity` and `#/decisions` open History at Work and at Decisions.

**Work**
- **Collection controls:** search, sort (date, type, title), direction, filter by type (each filter offers only the values the records have, and a filter left with one value isn't shown; a sort or filter of two to four choices is a segmented control, as the Detail standard asks, a longer one a dropdown), count, Clear filters; filtered, "3 of 19" and Clear filters stay at the row's end. On a phone the sort and filters sit behind one **Filter** button (with the number of filters on) that opens them below the search.
- **Sorted by date,** entries are grouped by day, every heading in one shape ("Today, 3 December", "Wednesday, 2 December"). Entries from before LAE joined are labelled **From project history**.
- **Entries.** Each shows:
  - time; type as words (New feature, Bug fix, Setup & operations, Release, … per `model.md` §10, "· before LAE" for work from before it joined; no kind has an icon, since only some could have one that means something); feature link;
  - title and plain summary;
  - **proof lines in plain words:** "Evidence attached: 5 automated tests passed" (command, output and code state behind **Evidence**); work checked in several runs counts every run ("3 test runs passed: 22, 4 and 18 automated tests", the state's `evidencePlain`), and separately "Reported: tried a class 11 hours ahead by hand". A by-hand report is never folded into an evidence line;
  - "Not checked" lines: on the entry's page the agent's whole note; in a list row one line, "Not checked: " and the note's first clause, cut after a whole word with "…" when it's longer than a row (a decision's reason in a row likewise);
  - for releases, where and since when, by the place's address: "Live at orders.cornerbakery.example since 2 Dec" (an earlier release: "Released to … on …"); the summary `lae release` writes, which repeats the title, isn't shown;
  - the workflow it followed, linked to that version ("Followed the workflow Add a cake to the order page, version 1");
  - **Checkpoint** with **Undo this change** (only on entries with a checkpoint; never on history entries). It shows what the undo would change, including anything it can't undo (data already changed, a live site, emails sent), then **Ask your agent to undo this**, which queues the request ("Waiting for agent"). The agent runs `lae undo`, which reverts the code and keeps the records (`harness.md` §4).
- **Outcome and proof are shown separately:** an entry can be "In progress" with evidence, or "Done" with only a report.
- **A note above the list** shows sessions that weren't written up ("Waiting for agent").

**Decisions**
- **Collection controls:** search, sort (date, title), direction, filters for reason and decider.
- **The list:** each decision's title, who decided and when, and its reason as a chip when the reason is missing or a draft. A decision opens as its own page, as every record does (a piece of work, a client note, a plan), with **History** to go back to the list where it was left.
- **A decision's page:**
  - ID, who decided and when ("You decided", "Agent decided", "Found in the code"; a proposed decision is nobody's yet, so it says "Your agent recommends this", here and on its plan), the reason label ("Reason given at the time", "Your reason · added later", "Agent draft · added later", "Original reason unknown", "From the study, adopted by you"), **Withdrawn** with "Withdrawn <date> by <who>: <why>", and **Learned from the code** for adopted decisions;
  - summary, then, on a proposed decision, **Waiting for your decision** beside **Accept** and **Not this**. Accept records the owner's yes (as `lae decision accept` does) and tells the agent; it's refused if the recommendation changed since the page loaded. Not this asks why and sends that to the agent; the decision stays proposed, showing "You said not this: …" with "Waiting for agent", until the agent answers;
  - **What this means for you**, Why (with where the reason came from once, quietly beneath it, never inside the reason), Other options considered (for a decision adopted from a study, the options it didn't choose; no heading when there were none), Revisit if (every sign, as a list), and the libraries, versions and files behind **Technical detail**;
  - Related (labelled **Feature:** / **Study:** / **Part of the system:**).
- **Add reasons (n)** is a quiet action beside the History title while Decisions is open (an optional chore, not the page's main action). It opens a **focused review**, one decision at a time:
  - its title, summary, attribution label and a reason field with an example that fits that decision;
  - **Save reason** and **Skip**, with how far along; the next one takes its place;
  - **Ask agent to draft the empty ones** queues a request ("Waiting for agent"). Nothing is simulated.
  - Saving never overwrites a given or person-written reason.

### Preferences and house rules
`#/decisions/preferences`, linked under the decisions list and from the Project guide; its crumb says History (`UI-CLARITY-REQUIREMENTS.md` §3.1, §5.4).
- What's proposed is decided first, one at a time (the focused review): its plain meaning, its technical wording on demand, **Adopt** or **Don't adopt**.
- The rest in aligned columns: the preference or rule, where it came from, status.
- Adopted ones use quiet text. **Proposed** and **Proposed · conflicting** stay conspicuous.
- Preferences have **Adopt** or **Retire**, and a retired one **Adopt again**; house rules **Adopt** or **Not a rule**.
- One line explains why they're here: "Your agent follows these in every session, whichever agent you use."

### How it works (map)
The map follows `UI-CLARITY-REQUIREMENTS.md` §6. Three tabs: **Parts · Flows · Files**.

- **Levels (Parts):**
  - the whole system shows the top-level parts; a part with parts inside opens to them, one level per view; a part without parts inside opens to its own page: its name and summary at the top of the main column, then, on a map sorted into layers, **What it reaches**: one column per lane from its own down (What it does, Storage and connections, Outside services), the parts it connects to and what those reach in the lanes under them, each a chip to its place on the map (eight to a column, then a **+3 more** button that shows the rest in place), and **Step by step**: the flows it starts or passes through, up to four, so how one group of commands travels through the system shows in a line; a long run of one command's subcommands is grouped by its second word under small headings; then its **files**, grouped by folder as in Files, each with what it's responsible for (from its page's Key files), the others in muted "Not described yet", a folder of more than 15 files folding away all but its described files. A part with no files doesn't open;
  - the breadcrumb is the title of the view (*Whole system / Ordering online / Order server*); **Up** and its links return. The toolbar is one row on every size: **Up**, the breadcrumb, a warning chip when parts may be out of date, **Find a part**, **Show list** and **Key**; a deep level's long breadcrumb wraps onto a second line, never cut. On a phone the buttons are their icons (each named for screen readers), the breadcrumb is the level's own name, and **Find a part** is an icon that opens the box in a popover, in the list view (the diagram's toolbar has no room for it). On a wider screen whose fonts would make the breadcrumb wrap (measured in the page: Linux's fonts set the same words wider than macOS's), **Find a part** becomes that icon first, then the buttons their icons alone; a breadcrumb still too long then wraps;
  - there is no legend under the map. **Key** opens a small popover (the components' `popover()`: Esc, a click outside or the button closes it) with what a line means (thicker for more links), *Planned* when a line is planned, what → ← ⇄ mean where tags show, and how to move the map ("Drag to move · Ctrl/⌘ + scroll to zoom · Double-click opens a part", on touch "Drag to move · + and − to zoom · Open is in the details"). How many parts of the level may be out of date is a warning chip on the toolbar ("2 parts may be out of date"), never a line on every part; it opens the list of them, each a link that selects it, with why and "Your agent reviews them when it next updates the map.";
  - **Find a part:** as the owner types, the app's own list under the box (never the browser's suggestion list) suggests up to 8 parts, each with where it sits: the part with that name, then those whose names start with, then contain, what was typed. The arrow keys move through them, Enter or a click goes, Esc closes the list; Enter with none chosen goes to the first; with no match it says "No part called …" under the box;
  - parts outside the level that connect to it aren't boxes: a band of chips just above the canvas (never over it, so no box is ever under a chip; the canvas is shorter by its height) names them, **Uses outside** and **Used from outside by**, each with how many connections (a row that doesn't fit folds into a quiet **+3 more** button, always after at least one chip); a chip goes to the part's place on the map.
- **What a level shows** (`mapscope.js`), so it stays readable however many connections the records hold:
  - **the graph:** the level's parts and every connection between them;
  - **Used across:** a part that most of the others use (at least half of those that aren't services or support, and at least three) while using few of them, and a service most of them use, sit in a row under the graph with "Used by 5" beside the name; a part only those use joins them. Their many incoming lines aren't drawn;
  - **Support: tests, checks and guides:** parts with `role: support`, or holding only test and doc files, sit in a quiet row at the bottom (not inside a support part itself);
  - **Lanes (the whole system of a map sorted into layers, model.md §11):** the top-level parts in one row per layer, top to bottom, each lane marked by an icon in a narrow gutter at its left, level with its row, and a quiet dashed rule between two lanes: **Ways in**, **What it does**, **Storage and connections**, **Outside services**; startup, settings and support sit in the quiet row under them, **Behind the scenes**. An icon is a button named by its lane: hovering it (after a moment) or focusing it with the keyboard shows a card with the lane's title and one plain sentence on what it holds, and a click or tap keeps it open; Escape, a click elsewhere or moving the map closes it, and the pointer can rest on the card. The card opens in the canvas's empty margin left of the icon when it fits, so it doesn't cover the parts it describes. The titles stay in words in the list view, which heads each group with them, and the Key lists every icon with its lane's name. There is no **Used across** row: the lanes say what sits underneath. Only lines to the next lane down are drawn, without labels (between rows each label took a slot of its own, and at this level they said only "35 links"), plus each outside service's busiest line when nothing in the lane above reaches it, so no service looks unused; choosing a part outlines every part it connects with and draws its other connections (within a lane, or past one) as quiet dashed lines, out of its box into the gap beside its lane, down a corridor left of every box and into the other part, never across a box. Each box shows its kind and name only, so the whole system reads at full size; an outside service shows its name alone (its lane is titled **Outside services**; its kind line is its tooltip), so the services fit one row more often. The boxes of the project's own lanes share one width, an outside service's and the quiet row's are as wide as their names. Lanes keep the 85 % floor (a lane's boxes share one width, at most 168 px, a long name wrapping); on a narrower canvas each lane is a titled row of its own that wraps, shown as wide as the canvas from its top (never the grid of focus mode, which lost the titles), each line to the next lane drawn in the one gap between the two lanes, a part's lines sharing one track there and fanning out where they turn down; a lane that wraps keeps a gap between its rows, and a line to or from a box past its lane's first row runs along that gap and down the corridor right of every box, so every line to the next lane shows and none crosses a box; and a window resized by more than 40 px lays the level out again; lanes that don't all fit (the quiet row, or lanes in rows) get a canvas as tall as all of them at the zoom shown, so none sits under the map's controls and the page scrolls; the biggest groups of a way in come first, and a way in of more than 12 groups (whose groups have no lines between them to follow) opens as the list, its choice of list or map kept for that level; How it works' parts page widens to 1,560 px on a wide screen, the map taking the room;
  - connections into those rows show when a part is selected by the box at the other end standing out (a stronger border), its kind line kept as it is; what links them is in its tooltip and accessible name ("Classes uses it · 7 links", "It reaches Orders via Shared services"), and in the details (a judge found "⇄ 20" and "→ via …" in place of the kind line said too much). In focus mode the selected part's lines across the divide (a graph part's to the rows, a row part's to the graph or another row) are drawn too, dashed and quiet: out of its box into the gap just outside its line of boxes, along a gap between columns (outside the grid at its edge) as one trunk, and into each part just outside its line.
- **Boxes:** a kind line ("Part · 3 parts inside", "Part · 12 files", for a group of ways in what it holds for people, "12 commands · 2 jobs", "Support · 8 parts inside", "Outside service · Resend", just "Outside service" when the service is named after its maker, "Planned"), the name in up to two lines and the summary in up to three; in the rows below the graph, name and kind only (the summary in the details and on hover). Boxes are measured as drawn, wide enough for that; a longer summary makes its box taller, so no text is ever cut. A box that opens shows a chevron. Planned parts are dashed. No text on the canvas is smaller than 13 px, 11 px at the lowest zoom Fit uses.
- **Connections:**
  - a line between two boxes stands for every connection between the parts inside them (or the boxes themselves). Its label reads from one part to the other: the connection's words in full when they're short and have one preposition at most ("saves orders in"; a verb alone said less than it seemed to); for several with the same words, the words and how many ("checks · 3"); words that wouldn't read along the line ("builds record shapes on rules from") give way to "uses", and several different ones to how many links ("35 links"); a connection the records don't label counts as "uses". A line is thicker the more connections it stands for; two parts that use each other are one line with an arrowhead at each end;
  - right-angled lines with arrowheads, each in its own lane, never through a box or along another line; a label is a pill on its line (a hairline border and a fill), the line running into it and out of it, never a gap in the line; never on a box or another label; planned connections are dashed;
  - on a level with more than 14 lines, labels show on the selected part's lines only;
  - the details list one row per part it connects with, in one format: **→** (it uses that part), **←** (that part uses it) or **⇄** (both), the part, and how many links, kept on one line 12 px or more from the name, the row's chevron on its first line ("⇄ Saved orders · 35 links ▸"); the row opens to each link in words, with its own arrow and without the selected part's own name ("→ saves orders in Saved orders", "← Order pages sends orders to it").
- **Layout:** in the page, by `maplayout.js`: dagre places the graph's boxes in columns or rows (whichever the canvas shows larger, left to right when they're close) and our router draws the lines; a few restarts are scored by crossings, readable zoom and bends. The rows go under the graph, their own connected parts laid out together. Whether the graph is drawn depends on the graph alone: when it shows at 85 % or more but the rows under it don't fit too, Fit shows the graph whole and the rows are reached by panning the map. The same level, box sizes and canvas size always give the same picture.
- **Focus mode,** only for a graph that can't be shown at 85 % (its parts and lines alone, not the rows): its parts and the rows' parts on one grid of columns, each line starting at the left, as many to a line as shows them largest while all the columns fit across at 85 %, with their summaries unless the grid can't be shown at 85 % with them; without their summaries the boxes are as narrow as keeps each title to two lines (the rows' boxes too), so more columns fit (the whole system of a large project shows its parts three across in the page, as full screen does). On a canvas too narrow for two columns at 85 % (a phone) the grid is one column of whole boxes, summaries kept, that the owner moves down. Until the owner chooses a part every line of the graph is drawn faintly (a judge: at rest the map was boxes with blank gaps); **Key** says what → ← ⇄ mean. The selected part's lines to the graph's other parts are drawn and the others aren't: 1.5–2 px in the muted colour of a drawn level's lines, with larger arrowheads, a part beside it in its line by a short straight arrow across the gap between them (40 px wide when such parts connect; ⇄, one line with two heads, both ways); the others right-angled through the gaps between the lines of boxes (at least 56 px tall where lines run, each line on its own track, at least 16 px from the boxes it passes and 10 px from the next), a part further along its own line through the quieter of the gaps above and under it, nested so they don't cross. The ends that leave one box spread along its edge in the order of where they go, at least 12 px apart. Every part it connects to, here or in the rows, is tagged; its lines into the rows are drawn quietly (above).
- **Full screen:** every level's map (on its corner) and every flow has a **Full screen** button (or **F**); **Esc** or the same button leaves. The diagram fills the window and is laid out again for it (a level drawn whole if it now fits at 85 %), the selection kept; the details are a sheet beside it (below it in one column, hidden there at first) that **Details** hides and shows, scrolling on its own and fading at its foot while there's more below; a flow shows its title above its steps. Leaving puts the page back as it was: its scroll and each level's camera from before. The browser's own full screen when it allows it, the page's overlay always.
- **Interaction:**
  - **Click** or **Space** selects and updates the detail panel without moving the camera. The arrow keys move between visible parts. On a phone, a tap brings the inspector title and primary action into view, and **Back to map** returns to the selected part. A mouse click waits briefly so a second click can still open the part.
  - **Double-click**, **Enter** or **Open parts** / **Open overview** opens one level. The new level grows from the opened box unless reduced motion is requested.
  - a part reached with **Tab** off the visible canvas is brought into view;
  - **drag empty space** to pan; **Ctrl/⌘ + wheel** (or pinch on a trackpad) zooms at the pointer; a plain wheel pans the canvas only after the canvas has been clicked or focused, so page scrolling isn't trapped while passing over it;
  - the map's own controls on its lower right corner, over the canvas as on any map: zoom out, the zoom as a percentage that is the **Fit** button, and zoom in, one control; **Full screen** beside it;
  - on touch screens, the hint reads "Drag to move · + and − to zoom · Open is in the details";
  - Back restores the level, selection, zoom and pan; theme changes and selection never recentre the map, and a resize keeps what was in the middle of the canvas there.
- **Readable first view:**
  - the canvas takes the full content width, with the detail panel narrower beside it; at 1440 × 900 the panel ends inside the window, whatever the fonts make of the page above it (the canvas gives up what the panel would run past the window's foot, down to 380 px). A level whose drawing shows whole at 85 % or more in less than the canvas's height (two parts, say) gets a canvas as tall as the drawing and the controls under it, not a window's height;
  - Fit shows everything at 85 % or more, or the whole graph with the rows below it (focus mode makes sure of one of them at 1440 × 900); a level that still can't fit shows its top at 85 % with whole boxes at the canvas's sides and top (on a phone too): when the selected part isn't whole there, its top goes just under the canvas's top edge, in the gap above it. The first view of a level opened at a part (`#/map/part/<level>/<part>`) moves the map as little as brings that part whole into view.
  - nothing is chosen for the owner: a level opens with no part selected (unless the address names one, or Back returns to a level where one was chosen), every line as it is and nothing faded, the details saying what the level is (for the whole system the project's own summary and "15 parts, 50 connections between them", for an area its summary). An address naming no part (`#/map/part/<id>` or `#/map/<level>/<id>`) says "No part called … is on the map", with **Show map**, rather than showing the whole system and "Choose a part to see what it does and what it connects to.";
  - below 600 px the level shows as a list of cards in the same groups (name, kind and summary; "Uses …" and "Used by …" behind a tap on **Connections**, a name, its count and its comma kept together) with **Show map**; the toggle is "Show list" and "Show map" everywhere. On a phone the map's own controls sit in a bar under the canvas, so they cover no part; the diagram scrolls inside its frame;
  - a level keeps its camera (Back, theme, a small resize) only while its picture is the same; another canvas size that gives another layout starts from Fit.
- **Reached through another area:** a part can reach an outside service only through a part in another area (an order part uses Card payment link, in Shared services, which uses the card payment service). Its box and the list view say who uses it the same way: the parts that use it directly, then how many more through them ("Used by 1 · 5 more through it"); its details count the first under Connections and the rest under **Reached through other parts**, one row per part: through one part, the row names it ("Ordering online", "via Card payment link in Shared services"); through more, it says how many ("through 3 parts") and opens, like a connection row, to what it goes through; the details of a part reaching one that way have the same rows under **Reaches through other parts**; when either is selected, the other is tagged "via Shared services" and not faded.
- **Detail panel:** the name, summary, freshness, and an action to open its parts or overview. The files and entry points are directly visible. Connections open to their actual links. Technical notes, features, decisions, plans and flows each have their own named disclosure when present; no extra More panel. These disclosures stay open for that part when you return within the tab.
- **A part's own words on its level:** a part without parts inside opens to its files, led in the main column by its name and summary, **What it does** (the page's section, a few sentences) and **What people can do here** in three runs (the state's `canDoLines`, each line's group from `lae map entrypoints`): **People use** (commands and pages, and any line whose words don't say who starts it), **Runs by itself** (scheduled and event jobs) and **Maintainers run by hand** (scripts, folded away behind a small toggle saying how many); the small headings show only when there is more than one run. A sentence among the lines ("Every address below starts with `/api`") is said above the tables. Each run is a table, its first column as wide as its longest command (between 32 % and 55 % of a part page's table, so a route keeps its method and path, and a script its whole command, on one line): what (a command as code, or a page or job in words), what it does, and, for what people use, who can (a quiet tag from the "(…)" that ends the line, however long: "(senior staff)", "(staff and the customer who ordered)"; empty for a line that names no one, so every row has the same columns and wraps at one width); a job or a script names no one, since nobody starts a job; stacked on a phone. Then its files, said once ("6 files · 4 described by your agent": the files are right there, so no **Show in Files**), then its other sections (no separate list of where its files are: it repeated the files above it). The details beside it don't repeat them. A part with parts inside shows the same right under its diagram, in the diagram's column, saying whose words they are ("What Ordering online does", "What people can do in Ordering online"), since the details beside them are the selected part's. In the side panel, an authored list of more than five items keeps its first five and links to the part's level.
- **Files (`#/map/files`):** which files are responsible for what, by top-level part and then each part inside it (not a folder tree, `UI-CLARITY-REQUIREMENTS.md` §6.1), each file with what it's responsible for; each area's and part's heading row carries a map button (an icon with a tooltip) to it on the map, never a "Show … on the map" line of its own (a long name breaks after "_" or "-" or before its extension, never inside it). It reads as a table of contents: the areas start closed (one with no files, such as an outside service, isn't listed), each a heading with its name, how many parts and files ("5 parts · 44 files") or how many files ("13 files"), said one way on every area and part, a sentence with its units, and its summary in a line, and one opens at a time (a click or Enter on its heading; the last one opened is remembered); an open area's heading stays at the top while its parts scroll by; its parts, as many as its heading says: a part with parts inside is a heading with how many parts and files ("3 parts · 12 files"), its own files ("In … itself") and its parts under it one indent (16 px, a rule line) further in, the same at every level; each part a heading with its name, "12 files · 5 described" ("12 files · all described": every file that needs a line has one; a package file that only re-exports, or a file that isn't code, needs none) and its summary, which opens its files, one part at a time (an area's whole list ran to thousands of pixels); an area with no parts inside shows its files as they are; under each part a compact tree (an owner's review: folder headings each holding one file, the same folder start on every heading), its headings all at one level, each file under its heading: the folders' common start said once, as a quiet line above the headings ("in shop/", never a heading, so no heading sits beside a folder inside it), then **Top level** for the files right in it, each other folder by the rest of its path ("static/", "static/cakes/"; a long path shortened from the left, the whole of it on hover), and **Other files** for the folders with one file, each a single row with the rest of its path ("templates/orders.html"; with files right in the common start, these rows go under Top level); a part whose files make one group has one heading, the whole path ("shop/"), and no quiet line. Under each heading its files, described ones first, under another rule (which files still need a line follows `lae map files` exactly: a folder line that counts covers the files under it, its words once on the folder's heading and its files carrying none; a package file that only re-exports, or a file that isn't code, says so quietly; "Not described yet" is only for the code files `lae map files` calls undescribed, and "5 described" counts files described by their own line or their folder's); rows 12 px apart at least, what each file does starting on one line down the page at 1440 and under the name on a phone. While it filters, the matching files are rows of their own in place of the tree (a judge: the tree opened at every match): each its path, where it belongs ("Ordering online › Order pages") and what it does, what matched marked; ranked, a file whose name has the words first, then one whose description has them, then one whose folders have them; 20, then **Show more** for 20 more. The search is in the address (`#/map/files/find/<words>`), so Back and a link keep it. The count beside the box says how many match ("9 of 841 files"). A box filters by file name or by words in what files do; leaving How it works clears it. Click a file row or press Enter to copy its full path. The row shows a Copy icon, and mapped files have a separate **Show map** control in Files. **Not in any part** lists the files no part claims (`lae map coverage`) with one line: they belong to no part yet, so the map doesn't show them, and the agent adds them when it next updates the map. `#/map/files/<part>` opens that part's area at it, the part open. A file several parts match is listed once, under the part that owns it (`mapping.owners`, model.md §11).
- **Flows:**
  - the **flow catalog** lists each system flow once under its group. Search matches titles, summaries, part names, steps and branches. The filter narrows the list to a group and changes the title order, and **Show more** loads the next set of rows. A row says "Waiting for approval" when some flows aren't waiting. It opens the flow's own address. **All flows** and browser Back restore the catalog's search, filters and position. Work procedures are under Workflows, as *Documented procedures*;
  - each flow is a **numbered list of its steps**, top to bottom, so a step reads in full on any screen. The card's header is one row: the version shown ("Read from the code by your agent when LAE started, 4 Dec" for a flow the agent read from the code and nobody approved yet, said there once rather than as a row on every flow), **Approve** and **Full screen**; the flow's one-line summary comes next, then any older versions. Above the steps, **Passes through**: the parts the flow passes, in order, each once, joined by arrows. A step has its number, its part in a column of its own (named as on the map, linked to it, where its run of steps starts, with a quiet rail down the rest of the run, so every step's words start in one column; an owner's review found a name that came and went moved the text from line to line; on a phone the part sits above the words), its whole text with `inline code` shown as code, and **Technical detail** when the step names a file (a path in brackets moves there). A branch is a quiet box under its step (a hairline border, never a coloured side stripe), "If …" in amber and what happens then, in its part; a branch back to an earlier step is a stretch that repeats: an amber bracket down the left of those steps, opened where they start by one line with a return arrow, "Steps 5–10 repeat while more matches remain", rather than a box at its end. No line between steps repeats the next part. The list is the diagram, so there is no separate Map or Steps view. Full screen makes it bigger: larger text in a wide column across the screen, where the up and down arrows move the selected step at once, wherever the focus is;
  - **selecting a step** (click, tap, or Enter; the up and down arrows move to the step before or after) marks it and puts it in the address (`#/map/flows/<flow>/<step>`), so Back and a refresh keep it, and offers **Show on map** (the quiet button with the map icon) at the right of the step's first line (on a phone, a 44 px button on its part's line), 12 px inside the highlighted row (clear of its focus ring), in room every step keeps there, the words below using the row's whole width, so nothing below moves; a selected step stays marked under the mouse;
  - the flow's **Notes**, under its steps, are an aside on the steps' own grid: a small muted label in the part names' column and the note, in quieter type and always in full, where the steps' words start and to their right edge (on a phone, both under the step text's edge);
  - the **version** (in the header) works like a plan's: "Version 2 · approved 28 Nov by Maya", or "Draft version 3 · written 2 Dec by your agent" with **Approve version 3** (withdrawn versions count, as for plans), and **Withdraw approval** on a just-approved version until the agent has used it; older versions open read-only, as they were approved; steps new or reworded since the version before are marked **New or reworded in this version**; pieces of work that used a version link to it.
- **Archify:** a shareable or export view when the agent's Archify skill is installed. The workspace map above is always LAE's own.

### Workflows
The project's own workflows (`workflows.md` §8).
- **List,** each workflow once: *Waiting for you* (new workflows waiting for approval), *In use* (one with a new version waiting says so in amber text, "Version 1 · version 2 waiting for you"), *Not in use yet* (being written, set aside with **Not now**, or an approval taken back with nothing installed), *Documented procedures* (with one line: steps written before workflows, not installed for the agent) and *Retired and declined* (folded). A row is the title and one line: its state as a chip ("Version 1 to approve", "Version 2 waiting for you", "Version 1 · version 2 set aside", "Being written", "Retired") and "When you …" or *Only when you ask*; who's involved and how often it was used are on its page. A documented procedure's row is its state as a chip and who does its steps.
- **A workflow's page:**
  - at the top, **Workflows** (back to the list); the page names the workflow once, in its title (a selector beside it named it a third time);
  - the title, "Your agent uses this when you …" (or "only when you ask for it by name") while a version is installed, "Your agent would use this when you …" for a proposal, and otherwise only what it's for ("For when you …"), or, once retired, "Your agent no longer uses this when you …" ("…, even when you ask for it by name"); "Antigravity may still use it on its own" where that applies (only while it's installed or waiting for you), and "3 recorded uses, the last on 2 Dec" or "No recorded uses yet", with "Requested by you · not tried here yet" when there's no verified run;
  - show the current diagram first. **Review vN** jumps to the consequences and version rows below the flow. Activity, Versions and read-only snapshots do not offer the pending approval. Usage across versions is identified separately from the draft;
  - the version rows: **Approve version n** · **Ask for changes** · **Decline** on a waiting version, with "Approval saves this version. It doesn’t install or run it." An approved, not-installed version offers **Install as project skill** and **Export skill**; *In use · version n · approved 2 Dec by you* · **Retire** (which asks why) on the version in use; both when a change waits. A proposal set aside with **Not now** keeps its row, "Version 2 · set aside 2 Dec", with **Bring back**, which puts it in front of you again. After you take back an approval your agent recorded, the page says what that did: "You took back your approval of version 2 on 3 Dec, so version 1 is in use again", or "Version 1 · approval taken back 3 Dec · not installed". When a copy someone edited by hand stays where the coding apps read it, the row says "a copy edited by hand is still installed" instead, with "Your agent may still use that copy. Ask your agent to remove it, or to keep the edit as a new version.", and *What your agent reads* lists the copy as *Changed outside LAE*. A retired or declined workflow says so ("Retired · 2 Dec · <why>"; "Declined 3 Dec. Ask your agent if you want it after all.", since only the agent proposes a workflow again) and shows the steps of the version it retired; a version set aside before then isn't offered back;
  - a refusal shows once, beside the button pressed, in plain words with what to do: "This workflow changed since you opened it, so approval wasn’t saved. The page now shows the latest version: look at it again, then approve."; when only other work was saved meanwhile, "Other work was saved in the project while this page was open, so approval wasn’t saved. Review it again, then approve."; for a copy edited by hand, "Its instructions were changed outside LAE …, so LAE left everything as it was. Ask your agent to keep the change as a new version or to undo it, then try again."; and "Save not confirmed" when the response was interrupted;
  - *What your agent will do that leaves this computer* (each `does:` line of the version in use, or of the one waiting when none is installed, with its stop point, or "Nothing"); while a change waits it reads *What version 1 does that leaves this computer*, followed by *What version 2 would change*: one line per step, the steps whose consequential lines change first, only the changed words marked. *Learned from* gives the check against real runs;
  - **Flow**, **Activity** and **Versions** tabs (a tab with nothing in it is left out), with **Map** and **Steps** beside them (on a phone, above them when they don't fit). On a phone the flow opens as Steps (the map's lanes were mostly empty there) unless the owner chose the map on a phone; a choice made at one width isn't taken to the other. The map has a row per person or tool; each box holds its step's words whole, wrapped (never cut with "…"), every box as tall as the tallest; a branch's outcome is a dashed box in its step's column, a loop runs above the rows labelled "If it looks wrong · back to 3", and a step that leaves this computer carries its icon. Selecting a step (click, tap, or Enter, in the map or the Steps list) marks it in both views and, on the map, shows who does it and what, what leaves this computer, its stop point and its branches below it, without moving the map. The step is in the address; the Map or Steps choice, the map's sideways position, how far down the page was scrolled and a note not sent yet are kept in the browser tab, so they survive Back and a refresh, on a phone too. A link to a step brings the marked step into view: down the page and, on the map, sideways;
  - **Activity:** each recorded use with its date, the version it used (linked) and its outcome, the workflow's notes, and "Uses on another computer, or in sessions LAE didn't record, don't show here.";
  - **Versions:** each approved version and what changed from the one before; **View** opens one read-only;
  - **What your agent reads** (a disclosure): the instructions as installed, rendered (headings, lists and paragraphs), without the `---` header block at their top, with *Changed outside LAE* and the file when a copy differs.
- A documented procedure opens as a flow (its numbered steps, who does each an icon under its number, named in its tooltip, never words, and its versions), with "A documented procedure: steps only, not installed for your agent." Selecting a step puts it in the address, `#/workflows/<flow>/<step>`.

### A client note's page
`#/notes/<SRC>`, under Features (crumb: Features): its kind, date and who was there, its summary, then each quote followed by the requirement it became ("BK-1 · Book a spot…") and that requirement's current status, or "Not a requirement yet". Notes are reached from Features (New from the client), a feature's From the client tab, a requirement's "Came from", and search.

### Progress report (`#/report`)
"Update for Dana" from Home. A plain report built from the records (`lae report --for-client --since-last`), starting "Hi Dana,": what's live and where ("Live now: version 0.3.0 at lotus-bookings.onrender.com, since 1 Dec"); what works **on the live site** and what is **ready for the next release**, each with how strongly it was checked (an "it works" the owner hasn't checked yet reads "tried by Sam, waiting for them to confirm", and each item carries its "not checked" line); what's **built but not checked yet**; what's being built; known problems; and Dana's own questions (the five oldest, then "and n more"). A requirement is listed when its status, or whether it works on the live site, changed since the last report sent (`model.md` §10). Over 15 items, each feature gets one line per section, counting the proof of exactly that line's items ("Gift cards: 3 of 6 working (1 tried by a person, 1 checked by automated tests, 1 reported by the agent)"). Internal detail and dropped requirements are left out. Known problems are always listed, however old: an update never hides one. The page, **Copy as a message**, **Save as a file** and the record **Mark as sent** keeps are one text, built once on the server. **Mark as sent** keeps exactly the text last copied or saved, even if the records changed since (the page then says so, with "copy or save it again to send the new one"); if nothing was copied or saved, it keeps the text on the page (`model.md` §10). Earlier reports are listed below, so "what did I tell Dana?" always has an answer. Nothing is sent by the app.

### Settings
One row per setting: its name and one line on what the current choice means on the left, a segmented control on the right, every one the same width (on a phone below the name, its choices stacked one per row; the arrow keys move the choice). Each saves immediately with a short "Saved":
- **Recording:** Assisted ("Your agent writes things up at natural pauses"), On request, or Paused ("Nothing new is recorded") (`harness.md` §3).
- **Checkpoints:** Automatic (after each finished piece of work; recommended), Ask me first, or Off ("Changes can't be undone from here").
- **Ask for a plan:** Medium and up (recommended), Large only, or Every change.
- **Backup:** Copy to GitHub, or Off. Copy to GitHub can't be chosen while there's no remote, and the line says "To copy it to GitHub, ask your agent: 'Back up my project to a private GitHub repository'"; a public remote shows a warning that records would be published. **Copy now** is specified, not built.
- **You and the people on this project:** who "you" are on this computer, and the people records name (owner, clients, teammates).
- **Places:** where the software runs, and its addresses. With none recorded but a Going live section in the guide, it says where to read it, with a link, rather than "None yet".
- **Client originals:** kept on this computer only (default), or in the project. A health item warns while originals exist only here, with **Copy them somewhere safe** (`lae private export`).
- **Appearance:** Light, Match system, Dark.

The two read-only rows (people, places) come last.

### Glossary on hover
The first use of a glossary word on a page gets a dotted underline; hover, focus or tap shows its plain meaning.

## 4. How actions reach the agent

The web app never talks to a running agent (`UI-CLARITY-REQUIREMENTS.md` §8.3: requests stay pending; nothing is simulated). Every action:
1. writes the owner's files through the CLI's core functions, exactly as the matching command would;
2. makes a small `LAE-Record` commit of the changed `.lae/` files (several within a minute are combined; never any code; none when checkpoints are off) (`model.md` §10);
3. for requests the agent must act on, adds a tracked item to `.lae/inbox/`, and appends an event to the local `events.jsonl` cache so the next prompt and the digest see it quickly (`model.md` §18).

The agent sees events at its next session start (digest) or, during a session, with the owner's next message (`harness.md` §3).

| Action | Same as | File change |
|---|---|---|
| Answer a question | `lae answer <Q> "<answer>" --by <person> --via <channel> [--for <person>]` | Question block: `status: answered`, `answer`, `answered` |
| Keep open | `lae answer <Q> --keep-open` | `status: kept-open` |
| Agree version n | `lae freeze <KEY> spec --by <person> --via <channel>` | New `versions/spec-vN.md` |
| Approve plan or flow version n | `lae freeze <KEY> plan --by owner --via app` · `lae freeze <flow> flow …` | New version file |
| Withdraw | `lae unfreeze …` | Version marked withdrawn, history line |
| Ask for changes | `lae plan-changes <KEY> "<text>" --by owner` | Change-log line with the request, and an inbox item |
| It works | `lae confirm <REQ> works --by <person> --via <channel> --on <place>` | A `confirmations` line with the text hash and the place |
| Something's wrong | `lae confirm <REQ> problem "<text>" --by owner --via app [--image …]` | A `confirmations` line; screenshot in `attachments/` |
| Save reasons | `lae reason <DEC> "<text>" --by owner` | Decision `reason: {origin: added-later, by, at}`, text |
| Ask agent to draft reasons | n/a | Inbox item |
| Adopt a study · Set aside · Mark as read · Ask about a step | `lae study adopt [--option]` · `set-aside --why [--decision keep\|withdraw]` · `read` · `ask` | Decision (`learned_from: study`), bound to the option and the study's fingerprint the page showed · study state, and the decision withdrawn when asked · study state · question on the step; each but Mark as read also adds an inbox item |
| Must never break | `lae rule must <ID> --by owner` | `must: true` on the requirement or decision |
| Save idea | `lae new feature` | New feature folder, `stage: idea`, the owner's words as its source |
| Right / Not quite | `lae learned right\|corrected` | `LEARN-n` `state` and `reviewed` |
| Adopt / Retire preference; Adopt / Not a rule | `lae pref …` · `lae rule …` | Block `status` |
| Ask your agent to undo this | n/a | Inbox item; the agent runs `lae undo` |
| Report a problem | `lae incident new …` | Incident entry (in progress) and inbox item. Within the same open draft, Retry save uses its original reference and returns the same saved incident rather than creating another. |
| Change answer | `lae answer` again | New answer; the earlier one stays in the history |
| Take back a confirmation | `lae confirm --retract` | The confirmation is marked retracted |
| Right / That's not right (agent-recorded statement) | the owner's `ack` · `lae confirm --retract` | `seen` or `retracted` on the statement |
| Pause, drop, delete an idea | `lae stage` · `lae drop` | Feature `stage`, history line |
| Approve / Not now (playbook change) | `lae playbook apply` (run by the agent) · `reject` | Inbox item; the agent applies it |
| Approve version n (workflow) | `lae workflows approve <id> --by owner --via app`, bound to what the page showed | `versions/v<n>/` and approval record, with its own `LAE-Workflow` commit; inbox item |
| Install as project skill | `lae workflows install <id> <version> --by owner --via app`, bound to the approved version shown | Project skill copies, updated workflow section, installation receipt |
| Export skill | Download the verified, approved version | No project writes |
| Ask for changes · Decline · Not now · Bring back · Retire (workflow) | inbox item · `lae workflows decline` · `not-now` · `propose` · `retire --why` | Inbox item · `declined` · `aside` · `proposed` again · `retired` and the copies removed, in its own commit; Decline and Retire also leave an inbox item |
| Not now (a Needs-you card) | n/a | Deferred until the next release, in local state per person |
| Mark report as sent | `lae report --sent` | `reports/REP-….md` |
| Settings | n/a | `lae.yaml` and `mode.json` (no event, except a recording-mode change, which the digest mentions) |

**Feedback.**
- The toast says **"Saved"**, or **"Saved · waiting for agent"** when the agent has something to do. It appears only after the write succeeds.
- **Errors** say what failed, keep the owner's input, and offer the fix ("This changed since you opened it. Here's the latest; your text is kept below.").

## 5. Status vocabulary

Each status shows a **word**, a **shape** and a **tone**, so it reads without colour. The rules are in `model.md` §6.2.

| Delivery status | Shape | Tone | Progress segment |
|---|---|---|---|
| Confirmed · Confirmed · still passing | filled circle with tick | green | solid dark green |
| Check now fails | outlined triangle with ! | red | red |
| Checked · evidence attached | outlined circle with tick | green | solid mid green |
| Reported working | dashed circle with tick | green | **hatched** light green |
| Worked before later changes | circle with tick and clock | amber | hatched amber |
| Checked · not saved yet | outlined circle with tick | amber | amber |
| Built, not checked | half-filled circle | amber | amber |
| Needs re-check | circular arrow | amber | amber |
| Problem reported | filled triangle with ! | red | red |
| Being built | circle with centre dot | blue | blue |
| Undone | circle with a return arrow | grey | track |
| Planned · Not started | dashed or thin circle | grey | track |

**Other labels:**
- **Feature status:** Idea · Agreeing what to build · Agreed (a version is agreed) · Approved · not started (its plan is approved too, before the agent starts; agreeing and approving show here without the agent moving the stage) · Being built · Built and auto-checked · nobody has tried it · Done (calculated: needs at least one person's confirmation) · Paused · Dropped.
- **Dates:** "3 Dec" in the current year, "3 Dec 2025" otherwise; proof shows its age ("3 weeks ago"); times show their time zone when the people on the project are in different ones. One formatter does all of this.
- **Agreement**, shown only when not plainly agreed: Not agreed yet · Changed, not agreed again · Agent assumption.
- **Decision reasons:** as in `model.md` §9.

## 6. Words

| Engineering term | The app says |
|---|---|
| Requirement | "What it should do" (tab); requirement |
| Acceptance criteria | How to check |
| Verified with captured output | Checked · evidence attached |
| Claimed by the agent | Reported working / Reported |
| User acceptance | Confirmed / It works |
| Bug report | Something's wrong / Problem reported |
| Log entry | Piece of work |
| Commit | Checkpoint (the hash only behind Technical details) |
| Revert | Undo this change |
| Deployment / release | Live |
| Incident | Something broke on the live site |
| Agent instructions, conventions | How your agent works here (the playbook) |
| Rationale | Why / Reason |
| Missing rationale | Original reason unknown |
| Generated rationale | Agent draft · added later |
| Assumed product choice | Agent assumption |
| Deliberately unresolved | Keep open / Kept open on purpose |
| Pending agent processing | Waiting for agent |
| Learned during adoption | Read in the code · From git history · Said in a past session · From your docs · Agent assumption · You confirmed |
| Component / architecture | Part / How it works |
| Stale | May be out of date |
| Spec baseline | Agreed version |

All interface text lives in one `strings.en.json`.

## 7. Visual system

`DESIGN.md` holds the tokens and the **clean UI conventions** every screen follows. In short:
- **Colour means state.** Green: works, and it's proven. Amber: needs a look. Red: broken. Blue: in progress. Grey: not started or inactive. Buttons, links and selection are ink, so green never means anything but "works". Colour is never the only signal: every state also has its word and shape.
- **Calm by default.** A page is mostly neutral; solid colour appears only where the owner should act; many amber or red rows are grouped under one heading instead.
- **Words earn their place.** No page introductions by default, no sentence that repeats a heading, a button or a count, values instead of "label: value", one line per row unless something is unusual.
- **Lists identify; detail pages explain.** Rare or risky actions (undo, withdraw, take back) live on the record's page, not on every row.
- **Type:** one system sans family; mono only for IDs and commands; body 15 px / 1.5; page titles 28 px; section titles 17 px; tabular numbers.
- **Shape:** 12 px panels, 9 px controls; pills only for states; hairline borders, with input and option borders at 3:1 contrast; no card shadows.
- **Motion:** 150–220 ms ease-out on disclosures and the toast; none when reduced motion is preferred.
- **Forced colours and print:** states stay readable by word and shape; the guide and reports print cleanly.
- **Details:** `DESIGN.md`'s **Detail standard** (record text rendered, inline code as a chip that doesn't break inside a word, one control height per row, centred icons, breathing room, no silent truncation, contrast in both themes) is checked on every route by `tests/browser/app_lint.mjs`, at 1440 × 900 and 390 × 844, light and dark, on the sample project and a large map. Its routes come from the app's own links and router, not a list.

## 8. States

| State | Behaviour |
|---|---|
| First run | Home shows the project brief and "Tell your agent what you want to build", with two example sentences; Needs you is empty; the map says "The map appears once there's code" |
| Nothing needs you | "Nothing needs you right now." |
| Feature is an idea | "Waiting for agent: requirements and questions will appear here." |
| Filters match nothing | "No … match these filters." The toolbar's single **Clear filters** stays available; no stale detail stays visible |
| Evidence output missing | "Evidence recorded · output not on this computer" (another clone, or expired) |
| Tested before the last edits | "Tested before the last edits · ask your agent to re-run" |
| Unreadable record file | An inline error on that item naming the file and line, with "Ask your agent to run `lae check`"; everything else keeps working |
| Files changed while open | The page updates itself, keeping the view, typed text and focus. While the owner types, or a form holds input not saved yet, it doesn't redraw: a slim "Your agent updated the project. Refresh" bar shows instead. The owner's own saves never show the bar |
| Saving | The button says "Saving…" at once and takes no second click until the save is done |
| Save conflict | The latest version is shown and the owner's text is kept below |
| Server not running | The launcher starts it; a bookmark to a stopped server shows the browser's error, so the guide tells the owner to use the launcher |
| Map page out of date | One line under the map counts them; the part's details say why, and "Waiting for agent to review it" |
| Recording paused | Sidebar bridge says "Recording: paused" |
| Another branch | A line under the title: "Showing branch `try-payments`". Saving an answer, confirmation or approval here first warns that it reaches the main project only when the branch is merged (`model.md` §18). |
| Records from a newer LAE | "This project was updated by a newer LAE. Update LAE on this computer to make changes." Everything stays readable; saving is off. |
| Changes made outside LAE | History shows "7 changes by Alex weren't written up · Waiting for agent" |

## 9. Responsive and accessible

- **≥ 1080 px:** sidebar and two columns.
- **760–1080 px:** one content column; requirement rows and tables become stacked cards.
- **< 760 px:**
  - Bottom navigation: **Home**, **Needs you**, **Map**, **History**, and **Menu** (which includes search and all sections). The menu opens above the dock, with its close button in the same position. Escape or tapping outside closes it. Leave room for device safe areas; hide the dock during text entry only while the software keyboard is detected. The dock also applies in short touch landscape.
  - buttons are at least 44 px tall, and every link and disclosure at least 24 px, a link inside a line of text included (WCAG 2.2 target size);
  - the map canvas keeps its own pan/zoom inside a shorter frame;
  - a flow's steps drop the parts' columns and put each step's part above its words; a workflow's map scrolls sideways inside its frame.

  The prototype is checked at 390 px with no page-level horizontal scroll.
- **Accessibility:**
  - landmarks, skip link, real links and buttons;
  - focus rings for the keyboard only, in the palette's green (`DESIGN.md`) (`:focus-visible`; after a mouse or finger press nothing shows a ring, even where a browser counts a re-focus after a redraw as keyboard focus); `aria-expanded`, `aria-current` and `aria-pressed`;
  - the app's own controls instead of the browser's: segmented controls (real radios, so arrow keys work) for two to four choices, a styled select for longer lists, screenshots pasted or dropped, and every form `novalidate` with its message in words under the field;
  - map boxes are buttons: Space selects, Enter opens, and Open is also a button in the details;
  - progress bars with text equivalents; an `aria-live` toast;
  - the map has a **List** view (parts, what each does, and their connections as text), like the Steps view of a flow;
  - Windows high-contrast (forced colours) keeps every status readable by its shape and word; print styles for the guide and reports;
  - target: WCAG 2.2 AA, which is a target, not a certified result.

## 10. Data and server

`lae open` serves the app on a **stable local address per project** (`127.0.0.1:<port derived from the project>`, or the next free port in a small range, remembered), loopback only. The server runs in the background, stops after 2 hours idle, and `lae open` reuses it once the running server says it serves this project folder (`GET /api/served`): a copied folder carries the original's local state, address and token included, and gets its own server and token instead. `lae open --launcher` creates a per-project **launcher** in the project folder (`Open LAE.command` on macOS, `Open LAE.bat` on Windows, `open-lae.sh` on Linux), kept out of git because it holds this computer's paths, so the owner can reopen the app without a terminal or a chat.

| Endpoint | Purpose |
|---|---|
| `GET /login?t=<token>&r=<route>` | Signs the browser in: sets the project's cookie (`HttpOnly`, `SameSite=Strict`) and redirects to the route. `lae open` opens this link. |
| `GET /api/state` | The one state document (D33): every record shaped for the page, with statuses computed by the same engine as `lae status`, each approvable record's revision, and recent evidence output |
| `GET /api/served` | The project folder this server serves, so `lae open` reuses a running server only for its own folder. |
| `GET /api/version` | A fingerprint of `.lae/` and `HEAD`. The page asks every 4 seconds and reloads the state when it changes, unless the owner is typing or holds unsaved input; then it shows the refresh bar instead (§8). |
| `POST /api/act` | Every owner action, as `{action, …}`: `answer`, `keep-open`, `confirm`, `problem` (optional screenshot), `takeback`, `ack` and `ack-wrong` (by statement ID, from the register), `agree`, `withdraw-agree`, `approve-plan`, `withdraw-plan`, `plan-changes`, `approve-flow`, `withdraw-flow`, `undo-request`, `reasons`, `draft-reasons`, `pref`, `learn`, `playbook`, `study-adopt`, `study-aside`, `study-read`, `study-ask`, `workflow-approve`, `workflow-changes`, `workflow-decline`, `workflow-not-now`, `workflow-bring-back`, `workflow-retire`, `idea`, `incident`, `report-sent`, `settings`, `seen`. Each calls the same core as the CLI, `via app`, under the write lock, and makes its record commit. |
| `GET /api/demo/<study>` | A study's demonstration, with `Content-Security-Policy: sandbox allow-scripts; default-src 'none'; …` |
| `GET /api/attachment/<name>` · `/api/export/<KEY>?v=N` · `/api/report.html` · `/api/guide.html` | A screenshot (two in the same second never share a file) · downloads for the client and for the owner. The page saves the client update itself, from the text it shows, in the same format as `/api/report.html` |

**Protection:**
- a per-project token, stored in local state (readable only by the owner's user account) and kept in an `HttpOnly` cookie after the sign-in link; required on **every** request, reads included, because the records hold client quotes and test output. `lae open --new-token` replaces it and signs every browser out;
- a `Host` header allowlist (`127.0.0.1:<port>`, `localhost:<port>`), against DNS rebinding;
- an `Origin` check on every POST, so other websites can't act with the owner's cookie;
- actions that agree, approve, answer or adopt send the revision of the record the owner saw; if it changed since, nothing is saved and the page shows the latest version. Approving a workflow sends what the page showed (the checkout, its branch and commit, and both files' fingerprints), and is refused if any of it changed or the page belongs to another checkout;
- writes go through the CLI core; the page never sends file contents;
- the page's own content-security policy allows nothing from outside the app; screenshots are PNG, JPEG, GIF or WebP under 5 MB.

**Map layout:** computed in the page from the parts and their connections (`maplayout.js` with dagre, How it works). The server sends no positions; the same level and canvas size always give the same picture.

### Local performance readings

The optional file is `measurements.json` in LAE's local data directory (normally `<Git common directory>/lae/`, shared by worktrees). The app only reads it. It does not run benchmarks, verify their provenance or send telemetry. Import only trusted, non-sensitive data. Omit `github` unless you want clickable source links; its revision pins the **reference** files and need not match the live working tree.

- Root: `schema: 1`, `series` (up to 64), optional `github: {repo, revision}` (`owner/repo`, full lowercase 40-hex commit).
- Series: unique `id` (lowercase letters, digits and hyphens; starts with a letter or digit; at most 63 characters), `name`, `kind` (`benchmark` or `production`), `points` (1–500). Keep benchmarks and production data in separate series.
- Point: `revision` (full commit), `change` (one line), `at` (code time), `measured` (collection time), `workload`, `environment`, `method`, `unit`, `direction` (`lower` or `higher`), `output` (lowercase SHA-256 for benchmarks, a named result contract for production) and `samples` (1–5,000 finite numbers, 0 to less than 10¹⁵). Use ISO 8601 times with offsets and identify the same conditions with identical text.
- Optional for benchmarks: give each point from the same paired run an identical `pairing` ID (same format as `id`). Supply samples in matching round order. The app counts lower, higher and tied values only for comparable neighbours with the same ID. It never assumes equal sample counts imply pairing. These are descriptive comparisons, not significance tests.
- The display orders by code time, then measurement time, and compares consecutive medians. A change to workload, environment, method, unit, direction or output starts a new baseline. A return to older conditions starts another. An invalid or ambiguous row rejects the whole file rather than connecting the points on either side. Dates are shown in UTC. Files are limited to 2,000,000 bytes; each text field is at most 512 characters.

## 11. Compared with the earlier demo

- **Kept:**
  - visual identity and both themes; sidebar with list and detail;
  - the interactive system map with drill-down and camera controls;
  - flow maps; the journal (now History's Work) with search, sort and filters;
  - decisions with missing reasons and batch review;
  - draft-then-answer requirements; the example-project label.
- **Changed for non-coders:**
  - "Needs you" leads, with "Since you last looked"; plain language with technical disclosures;
  - three proof strengths; agreement and delivery kept separate;
  - features own their requirements, questions, plan and versions;
  - client notes with quotes; progress reports for the client;
  - checkpoints with "Undo this change"; what's live;
  - the bridge to the agent; recording-mode settings.
- **Moved out of the app:**
  - the scroll walkthrough. It's the product's showcase, not part of the local app, and gets rebuilt in Phase 4 under §9 of the standard.
  - Structure and Reference pages. Folder structure lives in the map's Files disclosures; reference material lives in `docs/`.
  - The Diagrams setting: the built-in map is always used, and Archify appears only where the agent's skill is installed.

## 12. Staying readable as the project grows

Projects run for years, and records pile up. Every screen must stay short, scannable and fast however much the project has accumulated (`UI-CLARITY-REQUIREMENTS.md` §8.5: bounded, incremental views with deeper exploration available). The rules below switch on by size, so a small project looks exactly as it does in the sample.

**The profile LAE is designed and tested for** ("two years in"): about 40 features, 430 requirements (one feature with 60), 2,000 pieces of work, 50 releases, 300 decisions (60 without a reason, 30 replaced), 130 client notes, 80 parts of the system, 30 flows, 60 preferences and house rules, 40 things LAE learned, and 40 cards in Needs you. The prototype generates it with `?state=large`.

**Rules for every screen:**
- **Fixed-size surfaces stay fixed.** Home, the sidebar and the digest never grow with the project.
- **Lists show a window, then "Show n more".** Nothing renders hundreds of rows at once. Filters, search and the selected record survive "Show more".
- **Finished and old things fold away, and are counted.** "Done (15)", "Older versions (5)", "Earlier milestones (40)" and "Show replaced decisions (30)" are one line each until opened. Opened groups stay open while you move around.
- **Groups replace repetition.** Many similar items become one line that says how many there are.
- **Links always reach the exact record,** however far back it is. A link to a two-year-old piece of work opens it directly; a link to requirement 51 opens that row.
- **Search finds anything** from the sidebar (or by pressing `/`). Results are one list, grouped by kind with each group's label and count in it, five per group with **Show all**, and each opens the exact record; notes are named by their own labels ("From the client", "Your requests", "Notes").

| Surface | What stays bounded | How the rest is reached |
|---|---|---|
| **Home** | Next for you: the first card. Also needs you: the next 3 cards and one row for the reviews. What changed since you last looked: 5 lines and "See all". Where things stand: up to 6 features that need attention or are in progress, then one summary line ("13 more in progress · 15 done · 4 ideas · 2 paused or dropped"). Latest work: 3. | Needs you, History, Features |
| **Sidebar** | Waiting for agent: the latest action and "and n more" | — |
| **Needs you** | Question cards: the first 3 per section in full; the rest as one-line rows that open in place. More than 2 things to try in one feature become one card ("Try 6 things in Gift cards"). The count still equals the cards shown. | Each card links to the exact place |
| **Features** | Over 8 features: grouped into Needs attention, Being built, Agreeing and planned, then Ideas, Done, and Paused and dropped (folded, with counts). Folded groups use compact one-line rows. | Opening a group |
| **A feature** | Over 12 requirements: filter chips with counts that never overlap (All, Needs attention, Ready to try, Confirmed, Being built or planned, Not started) and 25 rows at a time. Activity and Decisions tabs: 20 and 30, then a link to the full list, already filtered to this feature. Versions: the latest 3, then "Older versions". | Chips, "Show 25 more", deep links |
| **All requirements** | 50 rows at a time | Search, filters, "Show 50 more" |
| **History** | All: 30 at a time, grouped by day. Work: the latest 20 pieces of work, grouped by day; older work summarised by month ("October 2026 · 96 pieces of work · 2 releases · 11 bug fixes"). Filters for type, month and feature. | A month opens as a filter; "Show 20 more" |
| **Decisions** | 30 at a time; replaced decisions hidden behind one line. Add reasons: 10 at a time ("Showing 10 of 60"). | Search, filters (including by feature), "Show 30 more" |
| **Preferences and house rules** | Over 12: conflicting and proposed first; retired hidden behind one line | "Show retired (n)" |
| **Plans** | Each group shows 10, then "Show n more"; Done folds when over 5 | Opening a group |
| **Map** | One level at a time (open a part, never everything at once); a part without parts inside opens to its files. A part's page shows its What people can do here (the state's `comps[id].canDoLines`, one entry point per line, each with who starts it) under What it does, in three runs. Parts most of the level uses, and support, in rows of their own without their many lines; outside parts as chips. Over 14 lines at a level: only the selected part's are labelled. Over 12 parts: "Find a part". Fit never goes below 85 %; a level whose graph can't be drawn at that is shown in focus mode, with the selected part's lines. Files: folders over 15 files fold to their described files; at most 3,000 files are listed across the whole map: first the files each part's Key files describe, then the others shared evenly between the parts (a part with fewer lists all of its own); the rest are counted. | Open, Find a part, selecting a part, the Files filter |
| **Part details** | Used by: 8 features; decisions, plans and flows: 6 each, then "and n more" | Search, Flows |
| **Flows** | Over 6 flows: a list instead of buttons; a flow's steps show in full, never cut | The list |
| **Workflows** | At most three wait for you; retired and declined ones fold into one line; a workflow's map keeps full-size text and scrolls sideways inside its frame | Opening the group |
| **Project guide** | How it got here: over 15 entries, only milestones (releases, history, LAE joining), the latest 10 shown, earlier ones folded. Things to know: 3 decisions and 6 preferences, then a link. Words we use: 8, then "All n words". What LAE learned: 8, open ones first, then "Show all". | Links to the full lists |
| **Progress report** | Only what changed since the last report sent, plus every known problem; over 15 items, one line per feature and section ("Gift cards: 12 of 12 working (12 checked by automated tests)"); at most five of the client's questions, then "and n more" |
| **Studies** | 30 at a time, newest first; set-aside studies folded | Search |
| **Playbook review** | Proposals grouped by section, 10 at a time | "Show more" | The feature pages |

**What the records do to help** (`model.md` §2 and §17): log entries and evidence receipts are filed by month; `lae check` warns when a part has more than 12 parts inside it (split it into another level) and when a feature has more than 25 requirements (consider splitting the feature); the digest lists the most urgent items within its character budget and ends with "and n more (lae status)".

**Measured on the prototype** (headless Chrome, two-year profile, 1440 and 768 px wide):
- every screen renders in 25–50 ms;
- no screen has more than about 850 elements in its content;
- no page scrolls sideways;
- Home stays about 1,700 px tall at 1440 px, however large the project is;
- no map label overlaps a box or another label.

The real app must meet the same bounds with data from the server: the server computes statuses into the index and returns lists in pages, so the first view stays under 1 second (`engineering.md`).
