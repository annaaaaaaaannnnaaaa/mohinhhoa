-- Run once on the Encore database before enabling email verification/reset.
CREATE TABLE IF NOT EXISTS AUTH_OTP (
    Email           VARCHAR(100) NOT NULL,
    Purpose         VARCHAR(20) NOT NULL,
    OTPHash         CHAR(64) NOT NULL,
    FullName        VARCHAR(50) NULL,
    PhoneNumber     VARCHAR(20) NULL,
    PasswordHash    VARCHAR(255) NULL,
    ExpiresAt       DATETIME NOT NULL,
    Attempts        INT NOT NULL DEFAULT 0,
    SendCount       INT NOT NULL DEFAULT 1,
    WindowStartedAt DATETIME NOT NULL,
    LastSentAt      DATETIME NOT NULL,
    PRIMARY KEY (Email, Purpose),
    INDEX IX_AUTH_OTP_ExpiresAt (ExpiresAt)
);
