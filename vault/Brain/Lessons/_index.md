---
type: meta
summary: The lessons, newest to oldest, each with its rule.
tags: [brain, lessons]
---
# Lessons

What happened, why, and the rule. Start from the `lesson` template. When one becomes firm, the rule is promoted to `Brain/Conventions/` and the cases behind it stay here.

```dataview
TABLE rule AS "Rule", date AS "Date" FROM "Brain/Lessons" WHERE type = "lesson" SORT date DESC
```
