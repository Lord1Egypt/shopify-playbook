# Progress

State on 2026-12-30, evening. Usable: a model that saw only this repo can take an owner from the intake to a launched product in the practice store.

## Verified
- 526 automated tests in 26 modules: economics by hand-worked examples, simulation invariants, ad decision rule, guard (forged, expired, reused approvals, caps, loss limit, broken log), loop incidents, hand-off, replies, API clients against scripted answers, templates against their facts.
- 5,402 facts with source, date and quote; the linter checks that the number is in the quote. Two Egyptian shop prices carry a reader's note instead of page text and say so. 277 of the 373 newest facts that move money were opened a second time: 2 wrong, both corrected.
- Numbers repeated in prose are tied to `results/*.csv` by `data/quotes.toml`; `check` fails when they differ.
- The clients for Shopify, Meta, TikTok and Google Ads answer 82 request and answer samples from the platforms' documentation (`tests/contracts`); a made-up store runs behind them for weeks (`ops practice`).
- Eight rounds with fresh models that saw only this repo: 29 owner or operator runs, 5 attacks on code, money, approvals and customer data. High findings are closed with a test each. The largest: an order could reach the supplier twice, a changed budget ran under an old signature, the test order counted as a sale and kept a losing ad alive, `--dry` was ignored by commands that write, EU owners were sent to a US company.
- `choose` and `win` agree on one owner: same stop, same VAT, and the number of tests is counted again for the dearer product that `win` asks for.
- A shelf of 93 products looked at on one day (`data/candidates.toml`): 16 pass the price check, 9 of them also pay the ads of a typical new listing. None sampled.
- Errors of the simulator found on the way, all fixed: runs that share a draw counted as independent, stock lots past the loss limit, ad tax paid twice, suppliers assumed at 0.62 of the shop price where open catalogues ask 0.80 to 0.95, goods for repeat orders eaten out of the test lot.

- The way from no account to the first `ops live read` was walked on a fresh clone against the made-up platforms (`tests/test_connect.py`): secrets file, `ops connect check`, first read, every documented refusal with its next click. Repaired on the way: replies asked for a Shopify right nobody was told to grant, granted dispute rights closed the whole read, nothing started on native Windows, a store without ads could not be read, the week's spend comparison was off by the ad tax.
- A shop outside Shopify: `shop <file.csv>` turns a settlement or order export into money per item, losers first, against the last file. Column names stand on a public page for Trendyol (API), noon (two reports), Amazon (V2) and EasyOrders (API). For the panel files of Trendyol, Hepsiburada, Jumia, Taager and EasyOrders they are guesses, checked with invented files only.
- Daily budgets of tagged TikTok ad groups and Google campaigns go down by code (`tests/test_budgets.py`): Google is read back at once, TikTok by the next run, which pauses the ad if the budget did not fall.

- Stops, played for 40 stores of 60 days: a tagged ad that somebody starts during a stop over money, price, loss or unreadable numbers is paused by the next live run. A damaged log of approvals has a way back, `ops log repair`: every readable payment, refund and hand-over stays known, what is lost counts as used up.

## Known limits
- Plain stops (`ops stop "reason"`, a write that did not read back, an ad that could not be paused, a repaired log) leave running ads on: `ops pause-all` is the switch for these.
- After a log repair whose lost lines may be from this month no command starts or raises an ad before the 1st, although the ad platform still shows the month's spend: strict on purpose.
- Two samplings of the same case differ by 1 to 2 points of loss: do not choose between options that lie closer.
- Orders are shared between ads by spend: an order that came without an ad is credited to an ad.
- `ops by-hand` switches off only Google campaigns that carry the product tag. Every other ad started by hand ends by a warning, not by code.
- TikTok: that `budget` in the ad group list shows the lowered value after midnight follows from the page and was never seen. If it shows it late, the ad is paused, not left running.
- With `OWNER_KEY` instead of the phone key, whoever runs the executor could sign. Use `rb.approvals`.
- The simulated owner learns nothing from failed tests: with 5 to 10% cheaper orders after each test, the Dutch dealer case would lose in 62 to 70% of years instead of about 88%.
- Customer texts and approval pages in German, Turkish, French, Dutch, Romanian, Italian and Spanish were not read by a native speaker.
- Parcel prices from China come from price lists of agents, the widest one says that duty is in its price: read as if it were not, so cost is too high at worst. Cash fees and refusals in the Gulf, Morocco, Nigeria and Vietnam rest on vendor claims.
- Hours in `docs/plans.md` are guesses; nobody measured one.
- VAT inside carrier prices is known for some countries only: list and exceptions at `CARRIER_BEFORE_VAT` in `playbook/scenario.py`.

## Not verified
- Nothing here has run on a real store, ad account, courier or bank.
- Only a real account shows: whether Shopify gives a custom app the fulfilment scopes without a request, whether `me/permissions` answers a system user's token, whether Meta refuses writes while the business is unverified, the exact text of each refusal. Native Windows (file lock, console) was written for and never run. Pages of TikTok's portal could not be read on 2026-12-30 by this round: its steps rest on the samples of the round before.
- Simulated results depend on guesses for conversion spread, scaling and fatigue: `data/model/channels.toml`, labels H and K. They rank options; they do not forecast.
- Etsy and organic video use the general store conversion or a guess, because no public figure was found.
- Law and tax rows are quotes of rules, not advice on a case. Quotes came through a page reader: before one costs money, open the page.
- Prices change: anything older than 90 days needs a re-read.

## Where things stand
Next open item: `BACKLOG.md`. Open research gaps: `python3 -m playbook gaps`. Known blind spots of the live loop: table at the top of `docs/runbooks.md`.
