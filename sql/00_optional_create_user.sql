-- OPTIONAL. Run in MySQL Workbench if you prefer a separate MySQL user instead of "root".
-- Change the password first. Then put the same user and password in your .env file.
CREATE DATABASE IF NOT EXISTS supplychain_sentinel CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'sentinel'@'localhost' IDENTIFIED BY 'ChangeThisPassword';
GRANT ALL PRIVILEGES ON supplychain_sentinel.* TO 'sentinel'@'localhost';
FLUSH PRIVILEGES;
