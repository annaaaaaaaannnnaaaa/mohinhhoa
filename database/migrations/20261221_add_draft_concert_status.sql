-- Run once on an existing Encore database to support Admin's Save draft action.
ALTER TABLE CONCERT DROP CHECK CK_CONCERT_Status;
ALTER TABLE CONCERT ADD CONSTRAINT CK_CONCERT_Status
  CHECK (Status IN ('Draft','Upcoming','OnSale','SoldOut','Cancelled','Finished'));
