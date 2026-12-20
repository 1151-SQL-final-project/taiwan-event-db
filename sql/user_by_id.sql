-- 取得登入中的使用者資料（不回傳密碼雜湊）；UserRole（角色代碼：1 使用者、2 商家、3 管理員）決定能用哪些功能
SELECT UserID, UserName, UserEmail, UserRole
FROM UserTable
WHERE UserID = [@user_id];
