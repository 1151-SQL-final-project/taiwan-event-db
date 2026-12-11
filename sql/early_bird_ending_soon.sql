-- 早鳥即將截止：截止日在今天到 N 天後之間的早鳥優惠（只看上架中的活動），最快截止的排前面
-- 審核狀態代碼（EventStatusTable）：2 = 上架中；優惠類型代碼（DiscountTypeTable）：2 = 早鳥優惠
SELECT e.EventID, e.EventTitle, e.EventOriginalPrice, d.DiscountPrice, d.DiscountDescription,
       d.DiscountEndDate, DateDiff('d', Date(), d.DiscountEndDate) AS DaysLeft
FROM DiscountTable AS d
INNER JOIN EventTable AS e ON d.DiscountEvent_FK = e.EventID
WHERE d.DiscountType_FK = 2
  AND e.EventStatus_FK = 2
  AND d.DiscountEndDate >= IIf(Int(d.DiscountEndDate) = d.DiscountEndDate, Date(), Now())
  AND d.DiscountEndDate < DateAdd('d', [@days] + 1, Date())
ORDER BY d.DiscountEndDate, e.EventID;
