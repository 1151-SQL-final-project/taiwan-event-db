-- 收藏提醒：我收藏的活動中，N 天內就要截止的優惠（早鳥、學生等都算）
-- 審核狀態代碼（EventStatusTable）：2 = 上架中
SELECT e.EventID, e.EventTitle, t.DiscountTypeName, d.DiscountPrice, d.DiscountEndDate,
       DateDiff('d', Date(), d.DiscountEndDate) AS DaysLeft
FROM ((SaveTable AS sv
INNER JOIN EventTable AS e ON sv.SaveEvent_FK = e.EventID)
INNER JOIN DiscountTable AS d ON d.DiscountEvent_FK = e.EventID)
INNER JOIN DiscountTypeTable AS t ON d.DiscountType_FK = t.DiscountTypeID
WHERE sv.SaveUser_FK = [@user_id]
  AND e.EventStatus_FK = 2
  AND d.DiscountEndDate >= IIf(Int(d.DiscountEndDate) = d.DiscountEndDate, Date(), Now())
  AND d.DiscountEndDate < DateAdd('d', [@days] + 1, Date())
ORDER BY d.DiscountEndDate;
