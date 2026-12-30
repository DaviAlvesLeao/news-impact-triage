# News Impact Triage

Every morning, a communications analyst at an energy distributor has to find the news that needs a
response today. This project sorts headlines by their impact on the company, and measures how many
harmful ones it finds and how much reading it saves.

> **No affiliation.** The example company is Enel in Brazil, using public headlines. This project
> has no connection with Enel, and its labels are one person's reading, not facts about the company.

## Status

| Stage | Result | |
|---|---|---|
| 1 | News collection, story grouping and hand labelling | In progress |
| 2 | Baselines: the old sentiment model, a local LLM and a trained classifier | |
| 3 | Cascade, review page and final comparison | |
| 4 | Audit, retraining and drift signals | |

There are no accuracy results yet.

> **Do not run `news-triage collect` yet.** It still points to a feed whose terms do not allow this
> use, and is being replaced. See [the decision record](docs/adr/0001-news-source.md).
