-- 審核與下架：通過（上架中）、退回（已退回）、違規下架（已下架）、重新上架（上架中）
-- status 是審核狀態代碼（EventStatusTable）：1 = 待審核、2 = 上架中、3 = 已退回、4 = 已下架
-- 哪些狀態可以改成哪些狀態，由後端檢查（例如已結束的活動不能重新上架）
-- 退回、違規下架時一起記下理由；改成其他狀態、商家自己下架時理由填空值（資料表驗證規則：只有已退回、已下架的活動才有理由）
UPDATE EventTable
SET EventStatus_FK = [@status], EventRejectReason = [@reason]
WHERE EventID = [@event_id];
