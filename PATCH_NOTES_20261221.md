# Encore patch – 21 Dec 2026

## Changes
1. My Tickets now carries concert metadata returned by `/api/customer/tickets` as a fallback, so a purchased ticket can still render its concert details even when that concert is absent from the current public concert list.
2. Admin > Create concert > Ticket categories now has a remove (×) control with confirmation. At least one category must remain.
3. Concert poster data is included in the create-concert request, stored in `CONCERT.Poster`, and returned by public concert and customer-ticket APIs. Customer concert cards and ticket views can then display the saved poster.

## Required TiDB migration (run once)
Open TiDB Cloud SQL Editor, select the `ConcertTicket` database, and run:

```sql
ALTER TABLE CONCERT
    ADD COLUMN Poster LONGTEXT NULL;
```

The same migration is included at `database/migrations/20261221_add_concert_poster.sql`.

Do not run this ALTER again after the column has been added.

## Apply
Extract this ZIP over the existing project folder, keeping your existing `backend/.env` file. This ZIP intentionally excludes `.env` and Python cache files. Then run:

```powershell
python -m py_compile .\backend\app.py
python .\backend\app.py
```

Hard-refresh the browser (Ctrl+F5) before testing.
