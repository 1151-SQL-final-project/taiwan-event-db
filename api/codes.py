"""代碼表：審核狀態、使用者角色、通知類型的代碼與名稱。

資料庫存代碼（數字），名稱放在對照表（EventStatusTable、UserRoleTable、NotifyTypeTable），
SQL 和後端程式一律比對代碼，不比對中文名稱。這個檔案只放常數、不匯入其他套件，
db/schema.py 建表時也從這裡讀，資料庫和後端用的代碼保證一樣。
網頁的代碼在 web/js/core.js 的 STATUS、ROLE、NOTIFY，要和這裡一致。
"""

# 審核狀態（EventTable.EventStatus_FK → EventStatusTable）
PENDING, LISTED, REJECTED, OFFLINE = 1, 2, 3, 4
STATUS_NAMES = {PENDING: "待審核", LISTED: "上架中", REJECTED: "已退回", OFFLINE: "已下架"}

# 使用者角色（UserTable.UserRole_FK → UserRoleTable）
USER, MERCHANT, ADMIN = 1, 2, 3
ROLE_NAMES = {USER: "使用者", MERCHANT: "商家", ADMIN: "管理員"}

# 通知類型（NotificationReadTable.ReadNotifyType_FK → NotifyTypeTable）：收藏的活動在這些時間點的前一天通知
SALE_SOON, START_SOON, END_SOON = 1, 2, 3
NOTIFY_NAMES = {SALE_SOON: "即將開賣", START_SOON: "即將開始", END_SOON: "即將結束"}
