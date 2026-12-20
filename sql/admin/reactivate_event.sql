-- 重新上架某一場活動並修改結束日（例如活動延期）
-- 審核狀態代碼：2 = 上架中
UPDATE EventTable
SET EventStatus = 2, EventEndDate = [@new_end_date], EventStatusDate = Now()
WHERE EventID = [@event_id];
