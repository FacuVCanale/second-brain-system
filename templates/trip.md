<%* /* Trip (type: project + `trip` tag). The trips MOC indexes it by tag, not by context. */ -%>
---
type: project
status: active
context: life
module: <% tp.file.title %>
start: 
end: 
firm-dates: true   # false if they aren't settled yet: the MOC marks them as tentative
destinations: []
base: 
people: []
estimated-cost: 
actual-cost: 
summary: ""
tags: [project, trip]
---
<!-- `start` / `end` decide whether the trip is upcoming or past (the MOC compares them with today).
     `status` says whether there is work left: a trip can be `closed` (everything booked)
     and not have left yet. -->
# <% tp.file.title %>

## Current state
<!-- live snapshot, no dates: what is booked, what is left to decide, hard constraints. -->

## Closing
<!-- bookings and decisions. The MOC gathers the unticked items of ALL the trips, so each one
     has to make sense outside this note: "train Lisbon→Porto, May 12", not "the train". -->
- [ ] 

## Itinerary
<!-- day by day, with times only where they are a real constraint (flights, timed tickets). -->

## Learnings
<!-- append, high signal. What is useful for any trip goes in a cross-cutting note. -->
- 

## Knowledge (Brain)
- 

## Active tasks
<!-- view derived from the planner milestones whose `note:` points to this note. Do not edit by hand. -->
