-- 註冊：新增使用者（密碼已由後端雜湊）。角色只能是「使用者」或「商家」，由後端檢查；管理員不開放註冊
-- role 是角色代碼（UserRoleTable）：1 = 使用者、2 = 商家（3 = 管理員）
INSERT INTO UserTable (UserName, UserEmail, UserPasswordHash, UserRole_FK)
VALUES ([@name], [@email], [@password_hash], [@role]);
