# Backlog

Ordered by value to a real decision. Take the first open item. Done means its acceptance line holds and `python3 -m playbook check` and the tests pass. Update `PROGRESS.md` in the same commit.

## Open
- [ ] **B20 First live week, read-only.** Needs the owner's store and ad account. Accept: `ops live read` equals the dashboards for 7 days (`rb.go-live`).
- [ ] **B21 Ad prices that carry a verdict but are guesses:** Meta CPM in Jordan, Bahrain, Oman, Morocco, Pakistan, Indonesia, Nigeria (`grep 'cpm = .*"K"' data/model/markets.toml`), dealer margin of `local_dropship`, refusals per Gulf country. Superads has no page for them. Accept: sourced fact, or 30 USD of ads measured and logged in `state/log.md`.
- [ ] **B22 Seller access still unknown:** cells marked `unknown` in `docs/coverage.md`. Accept: official page or a written answer from the platform.
- [ ] **B23 Google Ads in the live loop** (TikTok spend is read and paused; Google comes from `state/other_ads.csv`). Accept: same tests as TikTok; then budgets on TikTok under the guard.
- [ ] **B24 Payouts and disputes read by API** where the gateway has one, so the three manual trips run by themselves.
- [ ] **B25 Order hand-off by code** to one supplier network and one courier, behind the same guard. Accept: duplicate order impossible in the test.
- [ ] **B26 More countries:** VN, TH, MY, CO, CL, KE, MA in depth. Card, route and parameters as for the ten added on 2026-12-30.
- [ ] **B27 Quote re-check of the 200 facts that carry a price or a ban**, before each quarter. `python3 -m playbook sources <file>`; unreadable pages by hand.
- [ ] **B28 People and tax in the simulation** above 100,000 USD.

- [ ] **B29 One view over several stores:** each store has its own copy, policy and state; nothing adds up their losses. Accept: a command that reads several `state/` folders and stops all at a total loss.
- [ ] **B30 Google Shopping test bench:** the best cases in the simulation are priced on it, and only Meta has a full runbook. Accept: a run by a fresh model from feed to first decision without questions.
- [ ] **B31 Legal lists for SA, AE, EG, TR, CA, AU**, same form as `data/legal.toml`.

## Done
B01 facts and linter · B03 platforms · B04 research · B05 unit economics · B06 simulation · B07 feasibility · B08 capital plans · B09 marketing tables · B10 guarded automation (fakes only) · B11 countries · B12 other models · B13 ideas · B14 product research · B15 templates · B16 sensitivity · B17 source re-check tool · B18 calibration from exports · B19 command line and entry page.
