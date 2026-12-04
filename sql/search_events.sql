-- 搜尋活動的「基本查詢」：只列「上架中」而且還沒結束的活動，並算出目前有效優惠中的最低價。
-- 還沒結束（EventEndDate >= Date()）也寫在這裡：就算自動下架還沒執行，已結束的活動也查不到。
-- 地區、縣市、日期、類別、優惠類型等篩選條件，由後端（api/routes/public.py 的 search_events）
-- 依使用者勾選的項目接在 WHERE 後面，排序也由後端加上，所以這裡不寫 ORDER BY。
-- 「目前有效的優惠」：開始日期空值或已開始，且截止日期空值（沒有截止日）或還沒過。
--   截止時間只有日期（00:00）時當天都有效；有寫時間（例如 12:00）時，過了那個時間就失效。
-- 卡片上只標學生價和早鳥價（StudentPrice、EarlyBirdPrice）：敬老、團體價只有特定的人能用，放在活動頁的優惠清單。
SELECT e.EventID, e.EventTitle, c.CategoryName, c.CategoryGroup,
       e.EventStartDate, e.EventEndDate, e.EventOriginalPrice,
       e.EventSaleStartDate, e.EventImageURL, e.EventURL, v.VenueName, ci.CityName, ci.CityRegion,
       (SELECT MIN(ds.DiscountPrice)
          FROM DiscountTable AS ds INNER JOIN DiscountTypeTable AS dst ON ds.DiscountType_FK = dst.DiscountTypeID
         WHERE ds.DiscountEvent_FK = e.EventID AND dst.DiscountTypeName = '學生優惠'
           AND (ds.DiscountStartDate IS NULL OR ds.DiscountStartDate <= Date())
           AND (ds.DiscountEndDate IS NULL OR ds.DiscountEndDate >= IIf(Int(ds.DiscountEndDate) = ds.DiscountEndDate, Date(), Now()))) AS StudentPrice,
       (SELECT MIN(de.DiscountPrice)
          FROM DiscountTable AS de INNER JOIN DiscountTypeTable AS det ON de.DiscountType_FK = det.DiscountTypeID
         WHERE de.DiscountEvent_FK = e.EventID AND det.DiscountTypeName = '早鳥優惠'
           AND (de.DiscountStartDate IS NULL OR de.DiscountStartDate <= Date())
           AND (de.DiscountEndDate IS NULL OR de.DiscountEndDate >= IIf(Int(de.DiscountEndDate) = de.DiscountEndDate, Date(), Now()))) AS EarlyBirdPrice
FROM ((EventTable AS e
INNER JOIN CategoryTable AS c ON e.EventCategory_FK = c.CategoryID)
INNER JOIN VenueTable AS v ON e.EventVenue_FK = v.VenueID)
INNER JOIN CityTable AS ci ON v.VenueCity_FK = ci.CityID
WHERE e.EventStatus = '上架中' AND e.EventEndDate >= Date()
