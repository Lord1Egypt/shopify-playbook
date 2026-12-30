# Progress

State on 2026-12-30. First usable version.

## Verified
- 100+ automated tests: economics by hand-worked examples, simulation invariants, ad decision rule, guard (forged, expired and reused approvals, caps, loss limit, broken log), loop incidents, API clients against scripted answers, product scoring, templates against their facts.
- Every fact has source, date and exact quote, and the linter checks that the number is in the quote.

## Not verified
- Nothing here has run on a real store, ad account, courier or bank.
- Simulated results depend on guesses for conversion spread, scaling and fatigue: `data/model/channels.toml`, labels H and K. They rank options; they do not forecast.
- Etsy and organic video use the general store conversion or a guess, because no public figure was found.
- Law and tax rows are quotes of rules, not advice on a case.
- Prices change: anything older than 90 days needs a re-read.

## Where things stand
Next open item: `BACKLOG.md`. Open research gaps: `python3 -m playbook gaps`. Known blind spots of the live loop: table at the top of `docs/runbooks.md`.
