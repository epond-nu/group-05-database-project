/* =====================================================================
   Group 5 - Bookstore Database (BookstoreDB)
   encryption_script.sql  -  column-level encryption of sensitive data

   What is protected
     Customer.PhoneNumber  - customer PII (P1 objective: "abiding by PII data
                             protection standards")
     Employee.Wage         - payroll data

   How (SQL Server key hierarchy)
     Service Master Key
       -> Database Master Key      (created here, password-protected)
         -> Certificate            BookstorePIICert
           -> Symmetric key        BookstorePIIKey  (AES-256)
             -> ENCRYPTBYKEY() on each value

   Each value is encrypted with an authenticator (the row's primary key), so
   an encrypted phone number copied onto another customer's row will not
   decrypt.

   After every value is verified to decrypt back to the original, the
   plaintext columns are DROPPED. From then on the data is only readable
   through:
     vw_CustomerContact / vw_EmployeePayroll   (decrypt for authorised users)
     usp_AddCustomer, usp_UpdateCustomerPhone, usp_SetEmployeeWage  (write)

   Authorised users = sysadmin/dbo, or anyone granted CONTROL on the
   certificate and VIEW DEFINITION on the key; everyone else gets NULL.
   An optional role-and-users demo is in extras/encryption_access_demo.sql.

   Run after create_tables.sql and insert_script.sql (psm_script.sql first,
   so usp_LogError exists). Safe to re-run.

   NOTE: the master key password below is for this course project only. In
   production keep it out of source control and back up the key and
   certificate (see the BACKUP statements at the end).
   ===================================================================== */

USE [BookstoreDB];
GO

/* ---------------------------------------------------------------------
   Step 1-3: key hierarchy
   --------------------------------------------------------------------- */
IF NOT EXISTS (SELECT 1 FROM sys.symmetric_keys WHERE name = '##MS_DatabaseMasterKey##')
    CREATE MASTER KEY ENCRYPTION BY PASSWORD = 'Gr0up5_Bookstore!DMK#2026';
GO

IF NOT EXISTS (SELECT 1 FROM sys.certificates WHERE name = 'BookstorePIICert')
    CREATE CERTIFICATE BookstorePIICert
        WITH SUBJECT = 'BookstoreDB - protects customer contact and payroll data',
             EXPIRY_DATE = '2030-12-31';
GO

IF NOT EXISTS (SELECT 1 FROM sys.symmetric_keys WHERE name = 'BookstorePIIKey')
    CREATE SYMMETRIC KEY BookstorePIIKey
        WITH ALGORITHM = AES_256
        ENCRYPTION BY CERTIFICATE BookstorePIICert;
GO

/* ---------------------------------------------------------------------
   Step 4: encrypted columns (varbinary holds the ciphertext)
   --------------------------------------------------------------------- */
IF COL_LENGTH('dbo.Customer', 'PhoneNumberEncrypted') IS NULL
    ALTER TABLE dbo.Customer ADD PhoneNumberEncrypted varbinary(256) NULL;

IF COL_LENGTH('dbo.Employee', 'WageEncrypted') IS NULL
    ALTER TABLE dbo.Employee ADD WageEncrypted varbinary(256) NULL;
GO

/* ---------------------------------------------------------------------
   Step 5: encrypt existing values, verify, then drop the plaintext
   (dynamic SQL because the plaintext columns no longer exist on a re-run)
   --------------------------------------------------------------------- */
OPEN SYMMETRIC KEY BookstorePIIKey DECRYPTION BY CERTIFICATE BookstorePIICert;

DECLARE @Mismatches int;

IF COL_LENGTH('dbo.Customer', 'PhoneNumber') IS NOT NULL
BEGIN
    EXEC sp_executesql N'
        UPDATE dbo.Customer
        SET    PhoneNumberEncrypted = ENCRYPTBYKEY(KEY_GUID(''BookstorePIIKey''), PhoneNumber,
                                                  1, CONVERT(varbinary(4), CustomerID))
        WHERE  PhoneNumberEncrypted IS NULL;';

    EXEC sp_executesql N'
        SELECT @n = COUNT(*)
        FROM dbo.Customer
        WHERE PhoneNumberEncrypted IS NULL
           OR CONVERT(varchar(20), DECRYPTBYKEY(PhoneNumberEncrypted, 1, CONVERT(varbinary(4), CustomerID)))
              <> PhoneNumber;',
        N'@n int OUTPUT', @n = @Mismatches OUTPUT;

    IF @Mismatches > 0
        THROW 50201, 'Customer phone numbers did not decrypt correctly; plaintext column was kept.', 1;

    ALTER TABLE dbo.Customer ALTER COLUMN PhoneNumberEncrypted varbinary(256) NOT NULL;
    ALTER TABLE dbo.Customer DROP COLUMN PhoneNumber;
    PRINT 'Customer.PhoneNumber encrypted and plaintext column dropped.';
END;

IF COL_LENGTH('dbo.Employee', 'Wage') IS NOT NULL
BEGIN
    EXEC sp_executesql N'
        UPDATE dbo.Employee
        SET    WageEncrypted = ENCRYPTBYKEY(KEY_GUID(''BookstorePIIKey''), CONVERT(varchar(20), Wage),
                                            1, CONVERT(varbinary(4), EmployeeID))
        WHERE  WageEncrypted IS NULL;';

    EXEC sp_executesql N'
        SELECT @n = COUNT(*)
        FROM dbo.Employee
        WHERE WageEncrypted IS NULL
           OR CAST(CONVERT(varchar(20), DECRYPTBYKEY(WageEncrypted, 1, CONVERT(varbinary(4), EmployeeID)))
                   AS decimal(10,2)) <> Wage;',
        N'@n int OUTPUT', @n = @Mismatches OUTPUT;

    IF @Mismatches > 0
        THROW 50202, 'Employee wages did not decrypt correctly; plaintext column was kept.', 1;

    -- the CHECK (Wage > 0) cannot inspect ciphertext; usp_SetEmployeeWage enforces it instead
    IF OBJECT_ID('dbo.Wage_CHK', 'C') IS NOT NULL
        ALTER TABLE dbo.Employee DROP CONSTRAINT Wage_CHK;

    ALTER TABLE dbo.Employee ALTER COLUMN WageEncrypted varbinary(256) NOT NULL;
    ALTER TABLE dbo.Employee DROP COLUMN Wage;
    PRINT 'Employee.Wage encrypted and plaintext column dropped.';
END;

CLOSE SYMMETRIC KEY BookstorePIIKey;
GO

/* ---------------------------------------------------------------------
   Step 6: read access - decrypting views
   DECRYPTBYKEYAUTOCERT opens the key automatically, but only for users who
   hold CONTROL on the certificate and VIEW DEFINITION on the key. Anyone
   else can query the view and gets NULL in the protected columns.
   --------------------------------------------------------------------- */
CREATE OR ALTER VIEW dbo.vw_CustomerContact
AS
SELECT
    c.CustomerID,
    c.FirstName,
    c.MiddleName,
    c.LastName,
    c.Email,
    c.Street,
    c.City,
    c.State,
    c.ZipCode,
    CONVERT(varchar(20),
            DECRYPTBYKEYAUTOCERT(CERT_ID('BookstorePIICert'), NULL, c.PhoneNumberEncrypted,
                                 1, CONVERT(varbinary(4), c.CustomerID))) AS PhoneNumber
FROM dbo.Customer c;
GO

CREATE OR ALTER VIEW dbo.vw_EmployeePayroll
AS
SELECT
    e.EmployeeID,
    e.FirstName,
    e.LastName,
    e.Title,
    e.EmploymentStatus,
    e.StartDate,
    CAST(CONVERT(varchar(20),
                 DECRYPTBYKEYAUTOCERT(CERT_ID('BookstorePIICert'), NULL, e.WageEncrypted,
                                      1, CONVERT(varbinary(4), e.EmployeeID))) AS decimal(10,2)) AS HourlyWage
FROM dbo.Employee e;
GO

/* ---------------------------------------------------------------------
   Step 7: write access - procedures that encrypt on the way in
   --------------------------------------------------------------------- */

-- Adds a customer; the phone number is stored encrypted.
CREATE OR ALTER PROCEDURE dbo.usp_AddCustomer
    @FirstName   varchar(50),
    @MiddleName  varchar(50) = NULL,
    @LastName    varchar(50),
    @Street      varchar(100),
    @City        varchar(50),
    @State       varchar(2),
    @ZipCode     varchar(10),
    @PhoneNumber varchar(20),
    @Email       varchar(100),
    @CustomerID  int OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SET @CustomerID = NULL;
    DECLARE @NewID int;

    BEGIN TRY
        IF NULLIF(LTRIM(RTRIM(@FirstName)), '') IS NULL OR NULLIF(LTRIM(RTRIM(@LastName)), '') IS NULL
           OR NULLIF(LTRIM(RTRIM(@Street)), '') IS NULL OR NULLIF(LTRIM(RTRIM(@City)), '') IS NULL
           OR NULLIF(LTRIM(RTRIM(@State)), '') IS NULL OR NULLIF(LTRIM(RTRIM(@ZipCode)), '') IS NULL
           OR NULLIF(LTRIM(RTRIM(@PhoneNumber)), '') IS NULL
            THROW 50211, 'Name, full address and phone number are required.', 1;

        IF @Email IS NULL OR @Email NOT LIKE '%_@_%._%'
            THROW 50212, 'A valid email address is required.', 1;

        IF EXISTS (SELECT 1 FROM dbo.Customer WHERE Email = @Email)
            THROW 50213, 'A customer with this email address already exists.', 1;

        OPEN SYMMETRIC KEY BookstorePIIKey DECRYPTION BY CERTIFICATE BookstorePIICert;

        BEGIN TRANSACTION;

            -- the authenticator is the new CustomerID, so insert first, then encrypt
            INSERT INTO dbo.Customer (FirstName, MiddleName, LastName, Street, City, State, ZipCode,
                                      Email, CreatedAt, PhoneNumberEncrypted)
            VALUES (@FirstName, @MiddleName, @LastName, @Street, @City, @State, @ZipCode,
                    @Email, SYSDATETIME(), 0x00);

            SET @NewID = SCOPE_IDENTITY();

            UPDATE dbo.Customer
            SET    PhoneNumberEncrypted = ENCRYPTBYKEY(KEY_GUID('BookstorePIIKey'), @PhoneNumber,
                                                       1, CONVERT(varbinary(4), @NewID))
            WHERE  CustomerID = @NewID;

        COMMIT TRANSACTION;

        CLOSE SYMMETRIC KEY BookstorePIIKey;
        SET @CustomerID = @NewID;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        IF EXISTS (SELECT 1 FROM sys.openkeys WHERE key_name = 'BookstorePIIKey')
            CLOSE SYMMETRIC KEY BookstorePIIKey;

        EXEC dbo.usp_LogError @ProcedureName = N'dbo.usp_AddCustomer';
        THROW;
    END CATCH;
END;
GO

-- Replaces a customer's phone number (stored encrypted).
CREATE OR ALTER PROCEDURE dbo.usp_UpdateCustomerPhone
    @CustomerID  int,
    @PhoneNumber varchar(20),
    @RowsUpdated int OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SET @RowsUpdated = 0;

    BEGIN TRY
        IF NULLIF(LTRIM(RTRIM(@PhoneNumber)), '') IS NULL
            THROW 50221, 'Phone number is required.', 1;

        IF NOT EXISTS (SELECT 1 FROM dbo.Customer WHERE CustomerID = @CustomerID)
            THROW 50222, 'Customer does not exist.', 1;

        OPEN SYMMETRIC KEY BookstorePIIKey DECRYPTION BY CERTIFICATE BookstorePIICert;

        BEGIN TRANSACTION;
            UPDATE dbo.Customer
            SET    PhoneNumberEncrypted = ENCRYPTBYKEY(KEY_GUID('BookstorePIIKey'), @PhoneNumber,
                                                       1, CONVERT(varbinary(4), @CustomerID))
            WHERE  CustomerID = @CustomerID;

            SET @RowsUpdated = @@ROWCOUNT;
        COMMIT TRANSACTION;

        CLOSE SYMMETRIC KEY BookstorePIIKey;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        IF EXISTS (SELECT 1 FROM sys.openkeys WHERE key_name = 'BookstorePIIKey')
            CLOSE SYMMETRIC KEY BookstorePIIKey;

        EXEC dbo.usp_LogError @ProcedureName = N'dbo.usp_UpdateCustomerPhone';
        THROW;
    END CATCH;
END;
GO

-- Sets an employee's hourly wage (stored encrypted) and returns the old one.
-- Enforces the Wage > 0 rule that the dropped CHECK constraint used to.
CREATE OR ALTER PROCEDURE dbo.usp_SetEmployeeWage
    @EmployeeID   int,
    @NewWage      decimal(10,2),
    @PreviousWage decimal(10,2) OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SET @PreviousWage = NULL;
    DECLARE @Old decimal(10,2);

    BEGIN TRY
        IF @NewWage IS NULL OR @NewWage <= 0
            THROW 50231, 'Wage must be greater than zero.', 1;

        IF NOT EXISTS (SELECT 1 FROM dbo.Employee WHERE EmployeeID = @EmployeeID)
            THROW 50232, 'Employee does not exist.', 1;

        OPEN SYMMETRIC KEY BookstorePIIKey DECRYPTION BY CERTIFICATE BookstorePIICert;

        BEGIN TRANSACTION;
            SELECT @Old = CAST(CONVERT(varchar(20), DECRYPTBYKEY(WageEncrypted, 1, CONVERT(varbinary(4), EmployeeID)))
                               AS decimal(10,2))
            FROM dbo.Employee WITH (UPDLOCK)
            WHERE EmployeeID = @EmployeeID;

            UPDATE dbo.Employee
            SET    WageEncrypted = ENCRYPTBYKEY(KEY_GUID('BookstorePIIKey'), CONVERT(varchar(20), @NewWage),
                                                1, CONVERT(varbinary(4), @EmployeeID))
            WHERE  EmployeeID = @EmployeeID;
        COMMIT TRANSACTION;

        CLOSE SYMMETRIC KEY BookstorePIIKey;
        SET @PreviousWage = @Old;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        IF EXISTS (SELECT 1 FROM sys.openkeys WHERE key_name = 'BookstorePIIKey')
            CLOSE SYMMETRIC KEY BookstorePIIKey;

        EXEC dbo.usp_LogError @ProcedureName = N'dbo.usp_SetEmployeeWage';
        THROW;
    END CATCH;
END;
GO

/* ---------------------------------------------------------------------
   Step 8: demonstration
   --------------------------------------------------------------------- */

-- What is physically stored: ciphertext only, no plaintext column
SELECT TOP (5) CustomerID, FirstName, LastName, PhoneNumberEncrypted
FROM dbo.Customer ORDER BY CustomerID;

SELECT TOP (5) EmployeeID, FirstName, LastName, WageEncrypted
FROM dbo.Employee ORDER BY EmployeeID;

-- Decrypted for an authorised user (dbo)
SELECT TOP (5) CustomerID, FirstName, LastName, PhoneNumber
FROM dbo.vw_CustomerContact ORDER BY CustomerID;

SELECT EmployeeID, FirstName, LastName, Title, HourlyWage
FROM dbo.vw_EmployeePayroll ORDER BY EmployeeID;
GO

-- Writing through the procedures. The demo runs inside a transaction that is
-- rolled back at the end, so the dataset is left exactly as it was loaded.
DECLARE @NewCustomer int, @Rows int, @OldWage decimal(10,2);

BEGIN TRANSACTION;

    EXEC dbo.usp_AddCustomer
         @FirstName = 'Rosa', @LastName = 'Alvarez', @Street = '18 Pearl St', @City = 'Cambridge',
         @State = 'MA', @ZipCode = '02139', @PhoneNumber = '617-555-0999',
         @Email = 'rosa.alvarez@email.com', @CustomerID = @NewCustomer OUTPUT;

    SELECT 'after usp_AddCustomer' AS Step, c.CustomerID, c.PhoneNumberEncrypted, v.PhoneNumber
    FROM dbo.Customer c JOIN dbo.vw_CustomerContact v ON v.CustomerID = c.CustomerID
    WHERE c.CustomerID = @NewCustomer;

    EXEC dbo.usp_UpdateCustomerPhone @CustomerID = @NewCustomer, @PhoneNumber = '857-555-0123',
                                     @RowsUpdated = @Rows OUTPUT;

    SELECT 'after usp_UpdateCustomerPhone' AS Step, CustomerID, PhoneNumber
    FROM dbo.vw_CustomerContact WHERE CustomerID = @NewCustomer;

    EXEC dbo.usp_SetEmployeeWage @EmployeeID = 7, @NewWage = 17.25, @PreviousWage = @OldWage OUTPUT;

    SELECT 'after usp_SetEmployeeWage' AS Step, EmployeeID, FirstName, HourlyWage, @OldWage AS PreviousWage
    FROM dbo.vw_EmployeePayroll WHERE EmployeeID = 7;

ROLLBACK TRANSACTION;

BEGIN TRY
    EXEC dbo.usp_SetEmployeeWage @EmployeeID = 7, @NewWage = -5, @PreviousWage = @OldWage OUTPUT;
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;
GO

/* ---------------------------------------------------------------------
   Key backup (run once, keep the files and passwords somewhere safe).
   Without these backups the encrypted columns cannot be recovered if the
   database is restored to another server.

   BACKUP MASTER KEY TO FILE = 'C:\Backup\BookstoreDB_DMK.key'
       ENCRYPTION BY PASSWORD = '<strong password>';

   BACKUP CERTIFICATE BookstorePIICert TO FILE = 'C:\Backup\BookstorePIICert.cer'
       WITH PRIVATE KEY (FILE = 'C:\Backup\BookstorePIICert.pvk',
                         ENCRYPTION BY PASSWORD = '<strong password>');
   --------------------------------------------------------------------- */

PRINT 'BookstoreDB column encryption configured successfully.';
GO
