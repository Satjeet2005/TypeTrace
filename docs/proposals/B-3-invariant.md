# B-3 invariant wording (for Agent A to apply to CLAUDE.md)

Approved by the owner for B-3 P4. Agent B does not edit CLAUDE.md.

**Invariant 3 (current):** "... No other module does file I/O, and nothing in `typetrace/` uses the network. ..."

**Proposed replacement of that sentence:**

> No other module does file I/O. Nothing in `typetrace/` uses the network, with one exception:
> `typetrace/context/fetch.py` may fetch a user-supplied page URL, and only when the caller opts in
> (API flag / CLI option, off by default). That module must: allow http(s) only; resolve the host and
> refuse private, loopback, link-local, multicast and reserved addresses, again after every redirect
> (and pin the connection to the vetted address); time out within 15 s; cap the response size; send no
> cookies or credentials; honour robots.txt; send an explicit user-agent. Every other module under
> `typetrace/context/` is pure (parsing and verification take strings and arrays). Tests cover each guard.

**Layout reminder for the repository section:** `context/` — optional page/CSS context: pure parsing of computed-style JSON and DOM font data (`parse.py`, `verify.py`) plus the opt-in network fetcher (`fetch.py`), the only module in the engine package with network access.
