-- 商家填的場次時間（開始|結束;開始|結束），只用來顯示；空值 = 沒有填
-- 由後端在同一個交易裡先確認是商家自己的活動，再執行這一句
UPDATE EventTable
SET EventShowTimes = [@show_times]
WHERE EventID = [@event_id];
