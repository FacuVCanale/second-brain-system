<%* /* Company / institution (type: company). Global entity. */ -%>
---
type: company
aliases: []
website: ""
industry: ""
relationship: []
people: []
projects: []
context: []
status: active
summary: ""
tags: [company]
---
# <% tp.file.title %>

## Context
- 

## People
```dataview
LIST FROM "People" WHERE contains(company, this.file.link)
```

## Projects
```dataview
LIST FROM "Projects" WHERE contains(companies, this.file.link)
```
