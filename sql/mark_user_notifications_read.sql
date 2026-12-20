-- 商家、管理員的通知全部標為已讀：「通知已讀時間」設成現在，審核狀態在這之後才改變的活動才會再通知
UPDATE UserTable SET UserNotifyReadDate = Now()
WHERE UserID = [@user_id];
