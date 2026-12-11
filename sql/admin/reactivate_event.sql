-- 重新上架某一場活動並修改結束日（例如活動延期）
-- 審核狀態代碼（EventStatusTable）：2 = 上架中
UPDATE EventTable
SET EventStatus_FK = 2, EventEndDate = [@new_end_date]
WHERE EventID = [@event_id];
