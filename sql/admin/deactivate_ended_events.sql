-- 自動下架：已經結束（結束日早於今天）但還是「上架中」的活動，改成「已下架」。資料不刪除，收藏紀錄也保留
-- Access 沒有排程，所以由後端在伺服器啟動、打開商家或管理員後台時執行
-- 審核狀態代碼（EventStatusTable）：2 = 上架中、4 = 已下架
UPDATE EventTable
SET EventStatus_FK = 4
WHERE EventStatus_FK = 2 AND EventEndDate < Date();
