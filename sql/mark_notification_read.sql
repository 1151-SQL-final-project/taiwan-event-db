-- 通知標為已讀：點開某場收藏活動的通知時，把這筆收藏的「通知已讀時間」設成現在，
-- 通知日（前一天）不晚於這個時間的通知都算已讀（同一場活動的開賣、開始、結束通知發生在不同天）
UPDATE SaveTable SET SaveNotifyReadDate = Now()
WHERE SaveUser_FK = [@user_id] AND SaveEvent_FK = [@event_id];
