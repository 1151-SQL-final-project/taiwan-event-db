-- 統計：各審核狀態的活動數（代碼：1 = 待審核、2 = 上架中、3 = 已退回、4 = 已下架；名稱由後端依代碼補上）
SELECT EventStatus, COUNT(EventID) AS EventCount
FROM EventTable
GROUP BY EventStatus
ORDER BY COUNT(EventID) DESC;
