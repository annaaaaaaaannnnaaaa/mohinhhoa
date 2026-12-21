-- Encore: persist uploaded concert posters.
-- Run once against the ConcertTicket database.
ALTER TABLE CONCERT
    ADD COLUMN Poster LONGTEXT NULL;
