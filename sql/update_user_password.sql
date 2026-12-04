-- 修改密碼：只存雜湊值；目前的密碼由後端先比對
UPDATE UserTable
SET UserPasswordHash = [@password_hash]
WHERE UserID = [@user_id];
