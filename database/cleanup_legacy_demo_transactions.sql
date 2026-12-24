-- Encore TiDB cleanup: remove only the six known failed/pending demo bills.
-- Review the preview SELECTs first. Run the transaction only after confirming
-- the returned rows match the expected demo records. Do not run on a fresh DB.

-- 1) PREVIEW (run before the transaction)
SELECT b.BillID, p.PaymentStatus, COUNT(DISTINCT bi.BillitemID) AS BillItemCount
FROM BILL b
LEFT JOIN PAYMENT p ON p.BillID = b.BillID
LEFT JOIN BILL_ITEM bi ON bi.BillID = b.BillID
WHERE b.BillID IN ('B04','B10','B12','B13','B14','B15')
GROUP BY b.BillID, p.PaymentStatus
ORDER BY b.BillID;

SELECT HoldID, SeatID, HoldStatus, ExpiresAt
FROM SEAT_HOLD
WHERE HoldID IN (31,32,33,34,35,36)
ORDER BY HoldID;

SELECT SeatID, Status
FROM SEAT
WHERE SeatID IN ('Z25-G03','Z25-G04','Z33-D05','Z33-D06','Z2-H02','Z2-H03')
ORDER BY SeatID;

-- 2) CLEANUP TRANSACTION
START TRANSACTION;

-- Keep hold history, but expire the six abandoned holds.
UPDATE SEAT_HOLD
SET HoldStatus = 'Expired'
WHERE HoldID IN (31,32,33,34,35,36)
  AND HoldStatus = 'Active'
  AND ExpiresAt <= UTC_TIMESTAMP();

-- Release only these six known seats, and only if they are not sold by
-- any successful payment and have no still-valid active hold.
UPDATE SEAT s
SET s.Status = 'Available'
WHERE s.SeatID IN ('Z25-G03','Z25-G04','Z33-D05','Z33-D06','Z2-H02','Z2-H03')
  AND s.Status = 'Hold'
  AND NOT EXISTS (
      SELECT 1
      FROM BILL_ITEM bi
      JOIN BILL b ON b.BillID = bi.BillID
      JOIN PAYMENT p ON p.BillID = b.BillID
      WHERE bi.SeatID = s.SeatID
        AND p.PaymentStatus = 'Success'
  )
  AND NOT EXISTS (
      SELECT 1
      FROM SEAT_HOLD h
      WHERE h.SeatID = s.SeatID
        AND h.HoldStatus = 'Active'
        AND h.ExpiresAt > UTC_TIMESTAMP()
  );

-- Delete dependent records first. These ten Bill Items have no Ticket
-- in the inspected database; the FK will protect any unexpected Ticket.
DELETE FROM PAYMENT
WHERE BillID IN ('B04','B10','B12','B13','B14','B15');

DELETE FROM BILL_ITEM
WHERE BillitemID IN ('BI010','BI011','BI024','BI027','BI028','BI029','BI030','BI031','BI032','BI033');

DELETE FROM BILL
WHERE BillID IN ('B04','B10','B12','B13','B14','B15');

-- 3) VERIFY BEFORE COMMIT. Expected: 0 rows for the first two queries;
-- six expired holds and six Available seats (unless a safety predicate blocked one).
SELECT BillID FROM BILL
WHERE BillID IN ('B04','B10','B12','B13','B14','B15');

SELECT BillitemID FROM BILL_ITEM
WHERE BillitemID IN ('BI010','BI011','BI024','BI027','BI028','BI029','BI030','BI031','BI032','BI033');

SELECT HoldID, SeatID, HoldStatus
FROM SEAT_HOLD
WHERE HoldID IN (31,32,33,34,35,36)
ORDER BY HoldID;

SELECT SeatID, Status
FROM SEAT
WHERE SeatID IN ('Z25-G03','Z25-G04','Z33-D05','Z33-D06','Z2-H02','Z2-H03')
ORDER BY SeatID;

-- If all verification results are correct, execute COMMIT;
-- Otherwise execute ROLLBACK; instead.
-- COMMIT;
-- ROLLBACK;
