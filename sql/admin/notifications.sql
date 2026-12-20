-- 管理員的通知：商家送來、還在等審核的活動（新上架或修改後重送），送審時間就是審核狀態更新時間 EventStatusDate
-- 通知不事先產生，打開網站時即時算出；已讀看這位管理員的「通知已讀時間」（UserNotifyReadDate），不另外建表
--   NotifyType 通知類型代碼：7 = 待審核；審核完（不再是待審核）通知就自動消失
-- 用逗號同時列出兩張表（沒有 ON 條件），再在 WHERE 指定是哪位管理員，每場待審核活動對到這一列管理員資料
-- 審核狀態代碼：1 = 待審核
SELECT e.EventID, e.EventTitle, 7 AS NotifyType, e.EventStatusDate AS NotifyAt, Null AS NotifyReason,
       IIf(u.UserNotifyReadDate >= e.EventStatusDate, 1, 0) AS IsRead
FROM EventTable AS e, UserTable AS u
WHERE u.UserID = [@user_id] AND e.EventStatus = 1
ORDER BY e.EventStatusDate DESC, e.EventID;
