# Progress

State on 2026-12-30. First usable version.

## Verified
- 200+ automated tests: economics by hand-worked examples, simulation invariants, ad decision rule, guard (forged, expired and reused approvals, caps, loss limit, broken log), loop incidents, API clients against scripted answers, product scoring, templates against their facts.
- Every fact has source, date and exact quote, and the linter checks that the number is in the quote.
- Simulation numbers repeated in prose are tied to `results/*.csv` by `data/quotes.toml`; `check` fails when they differ.
- The clients for Shopify, Meta, TikTok and Google Ads answer 61 request and answer pairs taken from the platforms' documentation (`tests/contracts`), and a made-up store runs behind them for weeks (`ops practice`). An independent model tried 30 attacks on the spending guard: 17 got through or misled it, 15 are closed, two are known limits (below).
- The same model found errors in the simulator, now fixed with a test each: runs that share a draw were counted as independent, changing one input redrew all others, stock lots could go past the loss limit, orders without ads came from day one, Egypt paid the ad tax twice, the owner knew the true cost from day one. Odds moved by up to 11 points, mostly for the worse. `results/robust.csv` now says which guess turns each verdict.
- Eleven models that saw only this repo ran eleven owner scenarios, and one tried to break the spending guard. High findings are fixed; the largest: comparing several stores had drawn the model's unknowns anew for each store, which made mixes look safer than they are, and TikTok orders were credited to Meta.

- Domestic suppliers were assumed to sell at 0.62 of the shop price. Published terms say 0.80 to 0.95 for open catalogues and about 0.50 to 0.65 for approved dealers, so the model now has two separate routes and all studies were run again: open catalogues cannot pay for ads.
- 48 supplier cards from published terms; 15 carry a price level read on a page, the rest say what to ask.

## Known limits
- Orders are shared between ads by spend: an order that came without an ad is credited to an ad.
- With `OWNER_KEY` instead of the phone key, whoever runs the executor could sign. Use `rb.approvals`.
- The simulated owner learns nothing from failed tests: with 5 to 10% cheaper orders after each test, the Dutch dealer case would lose in 62 to 70% of years instead of about 88%.

## Not verified
- Nothing here has run on a real store, ad account, courier or bank.
- Simulated results depend on guesses for conversion spread, scaling and fatigue: `data/model/channels.toml`, labels H and K. They rank options; they do not forecast.
- Etsy and organic video use the general store conversion or a guess, because no public figure was found.
- Law and tax rows are quotes of rules, not advice on a case.
- Prices change: anything older than 90 days needs a re-read.

## Where things stand
Next open item: `BACKLOG.md`. Open research gaps: `python3 -m playbook gaps`. Known blind spots of the live loop: table at the top of `docs/runbooks.md`.
