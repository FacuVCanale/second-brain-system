<%* /* Person (type: person). Global entity: a single note even if it crosses contexts. */ -%>
---
type: person
aliases: []
company: "[[ ]]"
roles: []
projects: []
context: []
org: ""
email: ""
last-contact: <% tp.date.now("YYYY-MM-DD") %>
summary: ""
tags: [person]
---
# <% tp.file.title %>

## Notes
- 

## Interactions
```dataview
TABLE date, kind, summary FROM "Meetings" WHERE contains(people, this.file.link) SORT date DESC
```
