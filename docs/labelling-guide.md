# Labelling guide

One question decides every label:

> **Would this headline, as written, hurt the company in Brazil?**

Read only the headline, and do not look the story up. The models see nothing else, so the label must
rest on the same words. The company is Enel's business in Brazil, in São Paulo, Rio de Janeiro and
Ceará.

## Labels

| Key | Label | Use it when |
|---|---|---|
| 1 | `not_relevant` | It is not about the company in Brazil, or only mentions it in passing |
| 2 | `negative` | It can hurt the company's image, concession or finances |
| 3 | `neutral` | It is about the company, with no clear gain or harm |
| 4 | `positive` | It improves the company's image |

**When torn between `negative` and anything else, choose `negative`.** Missing a harmful headline is
the worst mistake this system can make. A false alarm costs one minute of reading.

## Hard cases

| Case | Label |
|---|---|
| Power cut, even when a storm caused it | `negative` |
| Scheduled maintenance outage | `neutral` |
| Tariff increase linked to the company | `negative` |
| Lawsuit, fine, debt or risk to the concession | `negative` |
| Concession renewed, or a ruling in the company's favour | `positive` |
| Energy theft and arrests | `neutral` |
| Criticism from politicians or residents | `negative` |
| Enel in another country, with no effect on Brazil mentioned | `not_relevant` |

## Tone is not impact

- *"Justiça derruba liminar e mantém processo que pode tirar concessão da Enel"* (court lets the case
  that may end Enel's concession go on): calm wording, serious harm. `negative`.
- *"Furtos de energia crescem 7% na área da Enel Rio e mais de 100 são presos"* (energy theft grows
  in Enel's area, over 100 arrested): alarming wording, but the company is the victim. `neutral`.

## Rounds

1. **Calibration:** 50 headlines. Note every doubt and settle it here, in this guide.
2. **Main:** all 500, including those 50 again. The guide no longer changes.
3. **Agreement:** 50 of them once more, a week later, without seeing the first answer.
