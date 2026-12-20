"""代碼：審核狀態、使用者角色、通知類型的代碼與名稱。

資料庫存代碼（數字），SQL 和後端程式一律比對代碼，不比對中文名稱。代碼只有固定幾個，所以不另外建對照表：
db/schema.py 建表時從這裡產生欄位的驗證規則（只能填這幾個代碼）和查閱欄位的值清單（在 Access 裡顯示名稱），
資料庫和後端用的代碼保證一樣。這個檔案只放常數、不匯入其他套件。
網頁的代碼在 web/js/core.js 的 STATUS、ROLE、NOTIFY，要和這裡一致。
"""

# 審核狀態（EventTable.EventStatus）
PENDING, LISTED, REJECTED, OFFLINE = 1, 2, 3, 4
STATUS_NAMES = {PENDING: "待審核", LISTED: "上架中", REJECTED: "已退回", OFFLINE: "已下架"}

# 使用者角色（UserTable.UserRole）
USER, MERCHANT, ADMIN = 1, 2, 3
ROLE_NAMES = {USER: "使用者", MERCHANT: "商家", ADMIN: "管理員"}

# 通知類型（SQL 算出來的 NotifyType，不存在資料表裡）
# 使用者（sql/notifications.sql）：收藏的活動在這些時間點的前一天通知
SALE_SOON, START_SOON, END_SOON = 1, 2, 3
# 商家（sql/merchant/notifications.sql）：自己的活動審核結果；管理員（sql/admin/notifications.sql）：有活動等審核
APPROVED, RETURNED, TAKEN_DOWN, NEW_PENDING = 4, 5, 6, 7
NOTIFY_NAMES = {SALE_SOON: "即將開賣", START_SOON: "即將開始", END_SOON: "即將結束",
                APPROVED: "通過上架", RETURNED: "被退回", TAKEN_DOWN: "違規下架", NEW_PENDING: "待審核"}
