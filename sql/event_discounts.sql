-- 活動詳情：所有優惠，並標出目前是否有效（截止日期空值 = 沒有截止日；只有日期時當天都有效，有寫時間時過了就失效）
SELECT d.DiscountID, d.DiscountType_FK, t.DiscountTypeName, d.DiscountDescription, d.DiscountPrice,
       d.DiscountStartDate, d.DiscountEndDate,
       IIf((d.DiscountStartDate IS NULL OR d.DiscountStartDate <= Date())
           AND (d.DiscountEndDate IS NULL OR d.DiscountEndDate >= IIf(Int(d.DiscountEndDate) = d.DiscountEndDate, Date(), Now())), True, False) AS IsValidNow
FROM DiscountTable AS d
INNER JOIN DiscountTypeTable AS t ON d.DiscountType_FK = t.DiscountTypeID
WHERE d.DiscountEvent_FK = [@event_id]
ORDER BY d.DiscountPrice;
