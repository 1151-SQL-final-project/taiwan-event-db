-- 我的通知：收藏的活動在「開賣、開始、結束」的前一天通知（Access 沒有排程，所以不事先產生，打開網站時即時算出）
-- 三種通知各寫一段 SELECT，再用 UNION ALL 合在一起：
--   NotifyType_FK 通知類型代碼（NotifyTypeTable）：1 = 即將開賣、2 = 即將開始、3 = 即將結束
--   NotifyAt 開賣／開始／結束的時間；NotifyDate 通知日（前一天）
--   ReadCount 是否已讀：NotificationReadTable 有這則通知的紀錄就是已讀（> 0）
-- 條件：活動上架中（審核狀態代碼 2）；通知日在 6 天前到今天之間（前一天沒上網，之後幾天仍看得到）；
--       收藏時間早於開賣／開始／結束（收藏時已經發生的不通知）；即將結束只通知多天的活動（單日活動只通知即將開始）
SELECT e.EventID, e.EventTitle, 1 AS NotifyType_FK, e.EventSaleStartDate AS NotifyAt,
       DateAdd('d', -1, Int(e.EventSaleStartDate)) AS NotifyDate,
       (SELECT COUNT(*) FROM NotificationReadTable AS r1
         WHERE r1.ReadUser_FK = sv.SaveUser_FK AND r1.ReadEvent_FK = e.EventID AND r1.ReadNotifyType_FK = 1) AS ReadCount
FROM SaveTable AS sv
INNER JOIN EventTable AS e ON sv.SaveEvent_FK = e.EventID
WHERE sv.SaveUser_FK = [@user_id] AND e.EventStatus_FK = 2
  AND e.EventSaleStartDate IS NOT NULL AND sv.SaveDate < e.EventSaleStartDate
  AND DateAdd('d', -1, Int(e.EventSaleStartDate)) BETWEEN DateAdd('d', -6, Date()) AND Date()
UNION ALL
SELECT e.EventID, e.EventTitle, 2 AS NotifyType_FK, e.EventStartDate AS NotifyAt,
       DateAdd('d', -1, Int(e.EventStartDate)) AS NotifyDate,
       (SELECT COUNT(*) FROM NotificationReadTable AS r2
         WHERE r2.ReadUser_FK = sv.SaveUser_FK AND r2.ReadEvent_FK = e.EventID AND r2.ReadNotifyType_FK = 2) AS ReadCount
FROM SaveTable AS sv
INNER JOIN EventTable AS e ON sv.SaveEvent_FK = e.EventID
WHERE sv.SaveUser_FK = [@user_id] AND e.EventStatus_FK = 2
  AND sv.SaveDate < e.EventStartDate
  AND DateAdd('d', -1, Int(e.EventStartDate)) BETWEEN DateAdd('d', -6, Date()) AND Date()
UNION ALL
SELECT e.EventID, e.EventTitle, 3 AS NotifyType_FK, e.EventEndDate AS NotifyAt,
       DateAdd('d', -1, Int(e.EventEndDate)) AS NotifyDate,
       (SELECT COUNT(*) FROM NotificationReadTable AS r3
         WHERE r3.ReadUser_FK = sv.SaveUser_FK AND r3.ReadEvent_FK = e.EventID AND r3.ReadNotifyType_FK = 3) AS ReadCount
FROM SaveTable AS sv
INNER JOIN EventTable AS e ON sv.SaveEvent_FK = e.EventID
WHERE sv.SaveUser_FK = [@user_id] AND e.EventStatus_FK = 2
  AND Int(e.EventEndDate) > Int(e.EventStartDate) AND sv.SaveDate < e.EventEndDate
  AND DateAdd('d', -1, Int(e.EventEndDate)) BETWEEN DateAdd('d', -6, Date()) AND Date()
ORDER BY NotifyDate DESC, NotifyAt, EventID;
