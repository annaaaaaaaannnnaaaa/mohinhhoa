## Included
- Restore Admin concert-detail editing using `PUT /api/admin/concerts/<ConcertID>`; saves title, artist, venue, date/time, status and optional poster to MySQL.
- Admin concert list reads poster, artist, total seat capacity and paid ticket count from the database; removes the static demo-concert fallback from the concert list.
- New-concert form starts blank: no BIGBANG values, pre-filled categories, prices, seat counts, zones, poster, date or time.
- Ticket categories and ticket zones are separate. Each category can contain one or more zones. Zone row count and seats-per-row are entered manually.
- Seat-map preview updates from entered categories/zones. It is a schematic layout preview, not a clickable seat picker or a precise venue floor plan.
- Seat-map template choices no longer display pre-filled seat/tier counts.
- Backend rejects categories without zones.
- Schema includes Draft status; migration is included for existing databases.

## Apply
1. Back up the current project.
2. Extract these files over the project folder, preserving the existing `.env`.
3. If the live database does not yet have the `Poster` column, run `database/migrations/20261221_add_concert_poster.sql` once.
4. If the live database's `CK_CONCERT_Status` constraint does not yet allow `Draft`, run `database/migrations/20261221_add_draft_concert_status.sql` once.
5. Restart Flask and hard-refresh the browser (Ctrl+F5).

## Important boundaries
- Existing-concert editing in this patch covers concert metadata and poster. Editing ticket categories/zones for an already-created concert is not included; changing seat inventory safely needs separate APIs and checks for sold tickets and active holds.
- The seat-map preview is schematic. The actual seats are generated server-side as row/seat records from the entered Rows and Seats/row.
- Doors-open time, genre and on-sale schedule inputs were removed from this form because the current database schema/API does not persist them; the form must not silently accept data that is discarded.
- Admin revenue, customer, order and report modules still contain demo/static data in places; this patch only makes the concert list and concert-detail editor use the database.
- Code syntax checks passed (Python compile and Node syntax checks for all 25 frontend JS files). No live database integration test was run.
