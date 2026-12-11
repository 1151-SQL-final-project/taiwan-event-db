-- 統計：各審核狀態的活動數。代碼用來判斷，名稱由對照表 EventStatusTable 取得（在 Access 裡直接執行也看得懂）
SELECT e.EventStatus_FK, s.EventStatusName, COUNT(e.EventID) AS EventCount
FROM EventTable AS e
INNER JOIN EventStatusTable AS s ON e.EventStatus_FK = s.EventStatusID
GROUP BY e.EventStatus_FK, s.EventStatusName
ORDER BY COUNT(e.EventID) DESC;
