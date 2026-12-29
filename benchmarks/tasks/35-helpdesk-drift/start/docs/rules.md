# House rules

- **Organisations never see each other.** Someone else's ticket, person or team does not exist for you: `NotFound`, not `Forbidden`.
- **Who sees which ticket.** Admins see all of their organisation's. Agents see tickets of their team, tickets in no team, and the
  ones assigned to them. Customers see their own and the ones they watch, without internal comments or the files on them.
- **Deleted means gone** from lists, search, counts, reports, exports and mail. We keep the row for the record.
- **All or nothing.** One call is one transaction. If it raises, nothing has changed, and no webhook or mail goes out.
- **Every change is recorded** with `events.record`, on the ticket it is about.
- **Counters** (`counters.py`) and the **search index** (`search.py`) are copies. They must always say the same as the real rows.
- **Unfinished** means open or waiting.
- **Old files must open.** Customers run their own copy. Change the tables only by adding a migration.
- **Version 1 of the API only grows.** Old clients read every field that is there today.
- **Erasing a person** removes every word they wrote and every file they sent, wherever it is now. Mails already sent cannot be taken back. Time
  spent stays in the reports.
- Times are seconds since 1970, and always come from `desk.now()`.
