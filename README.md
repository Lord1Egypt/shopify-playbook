# shopify-playbook

An operating base, not yet used on a real store, for a model that plans, starts and runs online stores: Shopify and 57 other platforms, 57 countries (57 with a legal checklist), capital from 0 to 100M USD, with or without ad money.

- Model: start at [AGENTS.md](AGENTS.md).
- المالك: [OWNER.ar.md](OWNER.ar.md).

| What | Where |
|---|---|
| Decisions on one page | [docs/00-essence.md](docs/00-essence.md) |
| What is covered, and how well | [docs/coverage.md](docs/coverage.md) (generated) |
| Weeks, hours, money and gates for four usual owners | [docs/plans.md](docs/plans.md) |
| Money plans, stock on hand, buying a store | [docs/capital.md](docs/capital.md) |
| Product and supplier search | [docs/product.md](docs/product.md) |
| Who sells to you, terms and price level (48 cards) | `python3 -m playbook suppliers`, `data/suppliers.toml` |
| Channel tables | [docs/marketing.md](docs/marketing.md) |
| Courier terms by country | [docs/couriers.md](docs/couriers.md) |
| Step by step operation | [docs/runbooks.md](docs/runbooks.md) |
| Simulation tables | [docs/results.md](docs/results.md) (generated) |
| Failure chains and daily checks | [docs/failures.md](docs/failures.md) |
| Facts with source, date and quote; cards; ideas; calendar | `data/` |
| Unit economics, simulation, guarded automation | `playbook/`, `python3 -m playbook --help` |
| Simulation output | `results/` |
| Approvals signed on the owner's phone | `tools/approve.html`, `rb.approvals` in the runbooks |
| Texts in Arabic, English, German, French, Turkish, Dutch | `templates/` |

## Read this before you rely on it
- **Never run for real.** No store, ad account, courier or bank has been connected to this code. It was tried on a made-up store and on sample answers from the platforms' documentation.
- **Every result is simulated.** The tables in `results/` and `docs/results.md` come from published averages plus guesses that are marked as guesses. They are no track record, no forecast and no promise. Most simulated new stores lose money.
- **Written and collected by an AI model** in December 2026. Facts carry source, date and a short quote, but the quotes came through a page reader and only a part was checked a second time. Prices and rules change: open the source before you act.
- **Not legal, tax or investment advice.** The legal lists were not reviewed by a lawyer.
- No secrets and no customer data are in here, and none belong here: keys live in a file outside the repo.

## Other people's material
Quotes are short, link to their page and belong to their authors. The samples in `tests/contracts/` come from the public developer documentation of Shopify, Meta, Google and TikTok, each with its address. Country figures in `data/markets/worldbank.csv`: World Bank, World Development Indicators, CC BY 4.0. Names of shops and platforms are used to describe them; this project is not connected with any of them.
