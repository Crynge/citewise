# How scoring works

For one entity across a set of answers (a whole run, one engine or one topic):

| Part | Weight | Meaning |
|---|---|---|
| Mention rate | 40 | Share of answers that name the entity (name, alias or domain). |
| Citation rate | 30 | Share of answers that cite a URL on one of its domains. |
| Position score | 20 | Mean of 1/position across all answers. Named first = 1, second = 0.5, absent = 0. |
| Sentiment score | 10 | Mean tone of the sentences that name it, scaled from -1..1 to 0..1, times mention rate. |

**Visibility score** is the weighted sum, from 0 to 100.

Other numbers in the report:

- **Share of voice:** the entity's mentions divided by all tracked mentions (you and your competitors).
- **Average position:** where it first appears among the tracked entities, when it appears.
- **Average list rank:** its item number when the answer is a numbered or bulleted list.

Tone is measured with a small, transparent word list and simple negation handling (for example
"not reliable" counts as negative). It is a signal for spotting problems, not a precise score.

## Recommendations

| Kind | Triggered when |
|---|---|
| Content gap | A prompt names competitors but never you. |
| Citation targets | Third-party domains cited across your prompts (review sites, communities, media). |
| Citation gap | Half or more of the answers that name you don't cite your site. |
| Sentiment | Any answer describes you with clearly negative words. |
| Engine gap | One engine names you at least 30 points less often than another. |
| Competitor | One rival is named first in a quarter or more of answers. |
