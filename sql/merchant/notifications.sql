-- 商家的通知：自己上架的活動最近 7 天內「通過上架、被退回、違規下架」（看審核狀態更新時間 EventStatusDate）
-- 通知不事先產生，打開網站時即時算出；已讀看商家的「通知已讀時間」（UserNotifyReadDate），不另外建表
--   NotifyType 通知類型代碼：4 = 通過上架（上架中）、5 = 被退回（已退回）、6 = 違規下架（已下架而且有理由）
--   商家自己下架、活動結束自動下架（已下架但沒有理由）不通知；NotifyReason 是管理員填的理由
-- 審核狀態代碼：2 = 上架中、3 = 已退回、4 = 已下架
SELECT e.EventID, e.EventTitle, IIf(e.EventStatus = 2, 4, IIf(e.EventStatus = 3, 5, 6)) AS NotifyType,
       e.EventStatusDate AS NotifyAt, e.EventRejectReason AS NotifyReason,
       IIf(u.UserNotifyReadDate >= e.EventStatusDate, 1, 0) AS IsRead
FROM EventTable AS e
INNER JOIN UserTable AS u ON e.EventOrganizer_FK = u.UserID
WHERE u.UserID = [@user_id]
  AND (e.EventStatus IN (2, 3) OR (e.EventStatus = 4 AND e.EventRejectReason IS NOT NULL))
  AND e.EventStatusDate >= DateAdd('d', -6, Date())
ORDER BY e.EventStatusDate DESC, e.EventID;
