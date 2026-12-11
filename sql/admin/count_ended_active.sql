-- 下架前先預覽：已經結束、但狀態還是「上架中」的活動
-- 審核狀態代碼（EventStatusTable）：2 = 上架中
SELECT EventID, EventTitle, EventEndDate
FROM EventTable
WHERE EventStatus_FK = 2 AND EventEndDate < Date()
ORDER BY EventEndDate;
