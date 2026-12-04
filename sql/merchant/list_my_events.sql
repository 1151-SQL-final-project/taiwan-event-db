-- 商家後台：我上架的所有活動（各種審核狀態都列出來），最新的在前面
-- 圖片、網址與目前的學生價、早鳥價（StudentPrice、EarlyBirdPrice，規則同 search_events.sql）讓卡片和找活動的一樣
-- EarlyBirdEnd：還沒截止的早鳥優惠中最早的截止日（沒有就是空值），清單上標「早鳥 11/7 截止」
SELECT e.EventID, e.EventTitle, c.CategoryName, e.EventStartDate, e.EventEndDate, e.EventOriginalPrice,
       e.EventStatus, e.EventRejectReason, e.EventSaleStartDate, e.EventImageURL, e.EventURL, v.VenueName, ci.CityName,
       (SELECT MIN(ds.DiscountPrice)
          FROM DiscountTable AS ds INNER JOIN DiscountTypeTable AS dst ON ds.DiscountType_FK = dst.DiscountTypeID
         WHERE ds.DiscountEvent_FK = e.EventID AND dst.DiscountTypeName = '學生優惠'
           AND (ds.DiscountStartDate IS NULL OR ds.DiscountStartDate <= Date())
           AND (ds.DiscountEndDate IS NULL OR ds.DiscountEndDate >= IIf(Int(ds.DiscountEndDate) = ds.DiscountEndDate, Date(), Now()))) AS StudentPrice,
       (SELECT MIN(de.DiscountPrice)
          FROM DiscountTable AS de INNER JOIN DiscountTypeTable AS det ON de.DiscountType_FK = det.DiscountTypeID
         WHERE de.DiscountEvent_FK = e.EventID AND det.DiscountTypeName = '早鳥優惠'
           AND (de.DiscountStartDate IS NULL OR de.DiscountStartDate <= Date())
           AND (de.DiscountEndDate IS NULL OR de.DiscountEndDate >= IIf(Int(de.DiscountEndDate) = de.DiscountEndDate, Date(), Now()))) AS EarlyBirdPrice,
       (SELECT COUNT(*) FROM DiscountTable AS dc WHERE dc.DiscountEvent_FK = e.EventID) AS DiscountCount,
       (SELECT COUNT(*) FROM SaveTable AS sv WHERE sv.SaveEvent_FK = e.EventID) AS SaveCount,
       (SELECT MIN(eb.DiscountEndDate) FROM DiscountTable AS eb INNER JOIN DiscountTypeTable AS t ON eb.DiscountType_FK = t.DiscountTypeID
        WHERE eb.DiscountEvent_FK = e.EventID AND t.DiscountTypeName = '早鳥優惠' AND eb.DiscountEndDate >= IIf(Int(eb.DiscountEndDate) = eb.DiscountEndDate, Date(), Now())) AS EarlyBirdEnd
FROM ((EventTable AS e
INNER JOIN CategoryTable AS c ON e.EventCategory_FK = c.CategoryID)
INNER JOIN VenueTable AS v ON e.EventVenue_FK = v.VenueID)
INNER JOIN CityTable AS ci ON v.VenueCity_FK = ci.CityID
WHERE e.EventOrganizer_FK = [@organizer_id]
ORDER BY e.EventID DESC;
