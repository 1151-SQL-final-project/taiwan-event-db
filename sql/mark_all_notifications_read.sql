-- 通知全部標為已讀：這個使用者所有收藏的「通知已讀時間」都設成現在（之後才到通知日的通知還是未讀）
UPDATE SaveTable SET SaveNotifyReadDate = Now()
WHERE SaveUser_FK = [@user_id];
