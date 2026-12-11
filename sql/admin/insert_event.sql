-- 管理員手動新增活動（例如補建開放資料沒有的活動）：上架者填管理員自己，直接上架
-- 審核狀態代碼（EventStatusTable）：2 = 上架中
INSERT INTO EventTable (EventCategory_FK, EventVenue_FK, EventTitle, EventStartDate, EventEndDate,
                        EventOriginalPrice, EventURL, EventDataSource, EventOrganizer_FK, EventStatus_FK, EventDescription)
VALUES ([@category_id], [@venue_id], [@title], [@start_date], [@end_date],
        [@price], [@url], [@data_source], [@organizer_id], 2, [@description]);
