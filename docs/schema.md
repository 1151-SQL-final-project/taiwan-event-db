# 資料表設計（定稿：12 張表）

> 依 `HW1_TableSchemaSketch_41411016E_修改版.xlsx`（10/16 版，含 10/15 助教回饋）與專題規劃。
> 建表程式：`db/schema.py`（DAO，含驗證規則、預設值、查閱欄位、關聯）。

## 和 10/12 的 v2 提案有什麼不同

10/12 的 v2 提案（`schema-v2.md`）為了開放資料的「一場活動多個場館、多個場次」新增了場次表，變成 9 張表。
組內討論後**維持 8 張表**，v2 提案不採用：

| v2 提案 | 定稿 | 開放資料怎麼處理 |
|---|---|---|
| 新增 `SessionTable`，刪除 `EventVenue_FK` | **不加場次表**，`EventTable` 保留 `EventVenue_FK` | 一場活動在多個場館舉辦時，每個場館各建一筆活動（ETL 依場館拆分，起訖日取該場館的場次日期；優惠複製到每一筆） |
| 新增 `EventPriceNote`（票價原始說明） | **不加**；`EventOriginalPrice` 只記全票 | 學生票、敬老票等記在 `DiscountTable`；原始票價文字放在活動說明開頭（`【票價】…`） |
| `EventIsActive`（是／否） | 改成 `EventStatus`（待審核、上架中、已退回、已下架） | 開放資料匯入的活動直接是「上架中」 |
| `EventURL` 超連結型態 | 短文字 255 | 超連結欄位透過 ODBC 讀出會變成「顯示文字#網址#」 |

v2 提案中其他確認過的規則都保留：`EventOriginalPrice` 可空值（0 = 免費、空值 = 未公布）、
`DiscountEndDate` 空值 = 沒有截止日、收藏的複合唯一索引、宜蘭縣歸東部。

## 12/11 依老師回饋修改：狀態改用代碼、新增通知（8 張 → 12 張表）

1. **審核狀態、使用者角色不再存文字，改存代碼**。原本 `EventStatus` 存「上架中」這類文字，.sql 裡寫
   `WHERE EventStatus = '上架中'`；現在新增兩張代碼對照表，活動、使用者改存代碼（外鍵），SQL 一律比對代碼：

   | 代碼表 | 代碼 |
   |---|---|
   | `EventStatusTable`（`EventStatusID`、`EventStatusName`） | 1 待審核、2 上架中、3 已退回、4 已下架 |
   | `UserRoleTable`（`UserRoleID`、`UserRoleName`） | 1 使用者、2 商家、3 管理員 |

   - `EventTable.EventStatus` → `EventStatus_FK`、`UserTable.UserRole` → `UserRole_FK`（查閱欄位：Access 裡看到的是名稱）。
   - 代碼固定（不用自動編號），後端（`api/codes.py`）、網頁（`web/js/core.js`）和資料庫用同一組代碼；
     .sql 開頭用註解寫出用到的代碼，例如 `-- 審核狀態代碼（EventStatusTable）：2 = 上架中`。
   - 需要顯示名稱時 JOIN 代碼表，例如 `sql/admin/stats_events_by_status.sql`。
   - 優惠類型本來就有代碼表；原本少數 SQL 用 `DiscountTypeName = '早鳥優惠'` 比對文字，也改成 `DiscountType_FK = 2`。
   - 類別分組（學習類／休閒類）、所屬地區不是「狀態」，維持文字加驗證規則。

2. **收藏通知**（網頁右上角的鈴鐺）：收藏的活動「即將開賣、即將開始、即將結束」在前一天通知。
   - Access 沒有排程，所以**通知本身不存**，打開網站時由 `sql/notifications.sql`（三段 SELECT 用 UNION ALL 合併）
     從收藏和活動日期即時算出；只記錄「已讀」。
   - `NotifyTypeTable`（`NotifyTypeID`、`NotifyTypeName`）：1 即將開賣、2 即將開始、3 即將結束。
   - `NotificationReadTable`：`ReadUser_FK`、`ReadEvent_FK`、`ReadNotifyType_FK`、`ReadDate`；
     三個外鍵是複合唯一索引（同一則通知只記一次）。
   - 規則：活動上架中；通知日（前一天）在 6 天前到今天之間；收藏時間早於開賣／開始／結束；單日活動只通知「即將開始」。

舊的 `events.accdb` 不用重建：`db/upgrade_db.py`（啟動時自動執行）會先備份，再把文字換成代碼、補上新的表和關聯，資料都保留。

## 12 張表

| 資料表 | 用途 | 重點欄位 |
|---|---|---|
| `EventStatusTable` | 審核狀態代碼 | 1 待審核、2 上架中、3 已退回、4 已下架 |
| `UserRoleTable` | 使用者角色代碼 | 1 使用者、2 商家、3 管理員 |
| `NotifyTypeTable` | 通知類型代碼 | 1 即將開賣、2 即將開始、3 即將結束 |
| `CategoryTable` | 活動類型 | `CategoryGroup`：學習類（展覽、講座、工作坊、科普展覽、研習營隊）／休閒類 |
| `CityTable` | 22 個縣市 | `CityRegion`：北部、中部、南部、東部、離島 |
| `VenueTable` | 場館 | 地址只記在這裡；`VenueCity_FK` |
| `EventTable` | 活動（系統核心） | `EventVenue_FK`、`EventOrganizer_FK`（上架商家）、`EventStatus_FK`（審核狀態代碼）、`EventSaleStartDate`（開賣時間）、`EventRejectReason`（退回理由） |
| `DiscountTypeTable` | 優惠類型 | 學生優惠、早鳥優惠、敬老優惠、團體優惠 |
| `DiscountTable` | 活動優惠 | `DiscountPrice`、`DiscountStartDate`、`DiscountEndDate` |
| `UserTable` | 帳號 | `UserName`（暱稱；商家是商家名稱）、`UserRole_FK`（角色代碼）；`UserPasswordHash`。10/30 刪除 `UserDefaultCity_FK`（預設查詢縣市） |
| `SaveTable` | 收藏紀錄 | `SaveUser_FK`＋`SaveEvent_FK` 複合唯一索引 |
| `NotificationReadTable` | 通知已讀紀錄 | `ReadUser_FK`＋`ReadEvent_FK`＋`ReadNotifyType_FK` 複合唯一索引、`ReadDate` |

關係：縣市 1─N 場館 1─N 活動（縣市和使用者之間已經沒有關聯）；類型 1─N 活動；活動 1─N 優惠 N─1 優惠類型；
使用者 N─M 活動（透過收藏紀錄）；商家（使用者）1─N 活動（上架）；審核狀態 1─N 活動；角色 1─N 使用者；
使用者、活動、通知類型 1─N 通知已讀紀錄。

## 10/30 新增的兩個欄位（仍是 8 張表）

| 欄位 | 型態 | 為什麼需要 |
|---|---|---|
| `EventSaleStartDate` 開賣時間 | 日期／時間（到時、分），可空值 | 熱門演唱會一開賣就賣完，只記活動日期不夠。OPENTIX 的活動從活動頁的結構化資料（`availabilityStarts`）取得；商家上架時自己填。空值 = 未提供或不用買票 |
| `EventRejectReason` 退回理由 | 短文字 255，可空值 | 管理員退回或違規下架時勾選的理由＋補充說明，商家在後台看得到。商家修改送審、重新上架時清成空值。已下架而且有理由 = 違規下架；沒有理由 = 活動結束自動下架或商家自己下架 |

退回理由的選項很少變動，所以放在後端（`api/common.py` 的 `REJECT_REASONS`、`TAKEDOWN_REASONS`），不另外建「退回理由類型表」，資料表維持 8 張。

## 11/02 新增的兩個欄位（仍是 8 張表）

| 欄位 | 型態 | 為什麼需要 |
|---|---|---|
| `EventImageURL` 活動圖片網址 | 短文字 255，可空值 | 活動卡片要有主視覺。OPENTIX 活動取自活動頁的 `og:image`（排除 `/default/` 預設圖），其次是文化部的 `imageUrl`；空值時網頁顯示類別插圖。只存網址、不存圖檔 |
| `EventShowTimes` 場次時間 | 長文字，可空值 | 演唱會要看得到幾點開演。格式 `開始\|結束;開始\|結束`（`yyyy-mm-ddThh:nn`），取自文化部 `showInfo`。**只用來顯示**，查詢仍然用 `EventStartDate`、`EventEndDate`；組內決定不加場次表，所以不拆成資料表 |

**免費判斷**（`etl/clean_moc.py` 的 `free_evidence`）：`EventOriginalPrice` 空值只代表資料沒有票價，網頁顯示「票價請見官網」（沒有官網時「票價未公布」），不當成免費。
要有「免費參觀」「活動費用｜免費」「自由入場」這類明確說法才填 0；同一句是特定對象免票（兒童、長者、設籍…），或全文有寫售價，都不算。判斷依據列在 `data/review/moc_free_events.csv`。

## 避免重複上架

資料表不能直接加「活動名稱＋場館＋日期」的唯一索引：同一場館本來就會有同名的不同場次，而重複上架的名稱常常只差空白、
括號或年份（「城市光影攝影展」和「城市光影 攝影展 2026」）。所以改成**審核時提醒管理員**：

1. `sql/admin/similar_events.sql` 撈出和待審核活動**日期重疊**、已上架或待審核的其他活動；
2. 後端 `api/similar.py` 算名稱相似度（去掉空白、標點後比相鄰兩字，0～100%），再看是不是同場館、同縣市、同網址；
3. 名稱相似度 ≥ 80% 且同場館 → 很可能重複；≥ 60% 且同場館、≥ 70% 且同縣市、≥ 90% → 可能重複。

同一套規則用在兩個地方：**商家按「送出審核」前**先提醒（只列已上架的活動和商家自己的活動，其他商家待審核的內容不公開），
商家可以回去修改或仍要送出；**管理員審核時**再提醒一次（列出全部已上架、待審核的相似活動）。

用 12/07 下載的開放資料試算（1,084 場活動），有 19 場和另一場「很可能重複」（多半是開放資料本身同一場活動登錄了好幾次）。

## 三種角色與審核狀態

| 角色 | 能做的事 | 怎麼建立 |
|---|---|---|
| 使用者 | 查詢、收藏 | 網頁註冊 |
| 商家 | 上架活動與優惠、修改自己的活動、新增場館 | 網頁註冊（選「商家」） |
| 管理員 | 審核（通過／退回並填理由）、違規下架、重新上架、統計 | 不開放註冊，由 `build_db.py` 建立 |

Access 沒有使用者權限分級，角色權限由後端（`api/common.py` 的 `require_role`）檢查。

```
商家新增／修改 ──▶ 待審核 ──通過──▶ 上架中 ──違規下架──▶ 已下架 ──重新上架──▶ 上架中
                     │                  │
                     └──退回──▶ 已退回   └──過了結束日期（自動下架）──▶ 已下架
                     （商家修改後回到待審核）
```

- **查詢只顯示「上架中」而且 `EventEndDate >= Date()` 的活動**，所以活動一結束就查不到。
- **自動下架**：Access 沒有排程，後端在伺服器啟動、打開商家或管理員後台時執行
  `sql/admin/deactivate_ended_events.sql`（UPDATE 上架中 → 已下架）。
- 開放資料、人工建檔的活動沒有商家，`EventOrganizer_FK` 一律填管理員帳號（`admin@example.com`），
  `EventDataSource` 記錄出處。

## 驗證規則（資料表層級）

| 資料表 | 規則 |
|---|---|
| CategoryTable | `CategoryGroup In ("學習類","休閒類")` |
| CityTable | `CityRegion In ("北部","中部","南部","東部","離島")` |
| EventTable | `EventEndDate >= EventStartDate`；開賣時間不能晚於活動結束日（`EventSaleStartDate < EventEndDate + 1`）；理由只有已退回、已下架（`EventStatus_FK In (3,4)`）的活動能填；`EventOriginalPrice >= 0`；`EventStatus_FK` 預設 1（待審核），只能是 `EventStatusTable` 裡的代碼（關聯） |
| DiscountTable | `DiscountPrice >= 0`；截止日不能早於開始日；**早鳥優惠（編號 2）一定要填截止日** |
| UserTable | `UserEmail Like "*@*.*"`、不可重複；`UserRole_FK` 預設 1（使用者），只能是 `UserRoleTable` 裡的代碼（關聯） |
| SaveTable | `SaveDate` 預設 `Now()`；同一人不能重複收藏同一活動 |
| NotificationReadTable | `ReadDate` 預設 `Now()`；同一則通知（使用者＋活動＋類型）只記一次 |

## 關聯與串聯刪除

- 刪除活動：它的優惠、收藏、通知已讀紀錄一起刪（串聯刪除）。只想隱藏請改成「已下架」。
- 刪除使用者：他的收藏、通知已讀紀錄一起刪。
- 縣市、類別、場館、優惠類型、上架商家、各代碼表還有資料在用時，不允許刪除。
