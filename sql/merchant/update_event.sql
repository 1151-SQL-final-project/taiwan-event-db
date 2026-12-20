-- 商家修改自己的活動：只能改自己上架的（WHERE 同時比對商家編號），改完回到「待審核」重新審核，
-- 之前被退回的理由也一起清掉。待審核的不能改（管理員看到的內容才不會在審核中被換掉），要改請先撤回
-- 審核狀態代碼：1 = 待審核、2 = 上架中、3 = 已退回
UPDATE EventTable
SET EventCategory_FK = [@category_id], EventVenue_FK = [@venue_id], EventTitle = [@title],
    EventStartDate = [@start_date], EventEndDate = [@end_date], EventOriginalPrice = [@price],
    EventURL = [@url], EventDescription = [@description], EventSaleStartDate = [@sale_start], EventImageURL = [@image_url],
    EventStatus = 1, EventRejectReason = Null, EventStatusDate = Now()
WHERE EventID = [@event_id] AND EventOrganizer_FK = [@organizer_id] AND EventStatus IN (2, 3);
