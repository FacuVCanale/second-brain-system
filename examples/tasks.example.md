# Projects

Format and rules in [docs/PROJECTS.md](../docs/PROJECTS.md). The projects correspond to folders in the vault; each milestone has a finite result, a confirmed priority and a next action. Fictional example, with 2 `must` milestones (cap: 6).

## Career

### Fix the duplicate receipts (id: ms-receipts)
priority: must · status: active · due: 2026-11-06 · note: [[store-sales]]
closes when: a week of sales without duplicate receipts
next: reproduce and fix the double printing when a sale is closed
- [ ] Fix the system that duplicates receipts (id: store-sales-pos) — due 2026-11-06 — est 3h

### Complete the store's inventory (id: ms-inventory)
priority: should · status: active · due: 2026-11-20 · note: [[store-inventory]]
closes when: the stock in the system matches the count in the store
next: recount screws and bolts
- [ ] Recount the stock of screws and bolts (id: store-inventory-recount) — est 4h
- [ ] Load new products into the system (id: store-inventory-new-items) — depends: store-inventory-recount
- [ ] Load the new price list — waiting on the supplier (November price list) since 2026-10-28 (id: store-inventory-prices)

### Deliver the catering quote (id: ms-catering)
priority: could · status: active · due: 2026-11-25 · note: [[kitchen-events]]
closes when: the quote has been sent to the client
next: quote the catering with the prices available
- [ ] Quote the catering for a wedding (id: kitchen-events-catering) — est 3h
  - ask whether there is a vegetarian menu

## Personal

### Renew the permit (id: ms-permit)
priority: must · status: waiting on the permit agency (proof of filing) since 2026-10-15 · due: 2026-11-03 · note: —
closes when: the renewed permit is in hand
next: once the proof arrives, file the renewal
- [ ] File the renewal of the city permit (id: permit) — est 2h

## Unsorted
- Ask about the marketing course; the result and the milestone still have to be decided.
