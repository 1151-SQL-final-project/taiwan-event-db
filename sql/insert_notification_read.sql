-- 通知標為已讀：記下「誰、哪場活動、哪一種通知」（notify_type 是通知類型代碼，見 NotifyTypeTable）
-- 同一則通知只能記一次（複合唯一索引），重複標記由後端忽略
INSERT INTO NotificationReadTable (ReadUser_FK, ReadEvent_FK, ReadNotifyType_FK)
VALUES ([@user_id], [@event_id], [@notify_type]);
