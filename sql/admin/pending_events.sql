-- 待審核的活動（商家新增或修改後送出的），最早送出的排前面
-- 審核狀態代碼（EventStatusTable）：1 = 待審核
SELECT e.EventID, e.EventTitle, e.EventStartDate, e.EventEndDate, u.UserName AS OrganizerName
FROM EventTable AS e
INNER JOIN UserTable AS u ON e.EventOrganizer_FK = u.UserID
WHERE e.EventStatus_FK = 1
ORDER BY e.EventID;
