/* =====================================================================
   Group 5 - Bookstore Database (BookstoreDB)
   extras/encryption_access_demo.sql  -  OPTIONAL, not part of the P5 submission

   Shows who can and cannot read the columns encrypted by encryption_script.sql.
   Run it after encryption_script.sql. Safe to re-run.

   It creates database principals (no server logins):
     PIIReader            role: CONTROL on the certificate + VIEW DEFINITION on
                          the key + SELECT on vw_CustomerContact
     CustomerServiceRep   user, member of PIIReader     -> sees phone numbers
     ReportingAnalyst     user, SELECT on the view only -> sees NULL

   The cleanup block at the end (commented out) removes them again.
   ===================================================================== */

USE [BookstoreDB];
GO

DROP USER IF EXISTS CustomerServiceRep;
DROP USER IF EXISTS ReportingAnalyst;
IF DATABASE_PRINCIPAL_ID('PIIReader') IS NOT NULL
    DROP ROLE PIIReader;
GO

CREATE ROLE PIIReader;
GRANT CONTROL ON CERTIFICATE::BookstorePIICert TO PIIReader;
GRANT VIEW DEFINITION ON SYMMETRIC KEY::BookstorePIIKey TO PIIReader;
GRANT SELECT ON dbo.vw_CustomerContact TO PIIReader;

CREATE USER CustomerServiceRep WITHOUT LOGIN;
ALTER ROLE PIIReader ADD MEMBER CustomerServiceRep;

CREATE USER ReportingAnalyst WITHOUT LOGIN;
GRANT SELECT ON dbo.vw_CustomerContact TO ReportingAnalyst;
GO

-- Same view, two different users
EXECUTE AS USER = 'CustomerServiceRep';
    SELECT TOP (3) 'CustomerServiceRep' AS QueriedBy, CustomerID, FirstName, PhoneNumber
    FROM dbo.vw_CustomerContact ORDER BY CustomerID;          -- phone numbers visible
REVERT;

EXECUTE AS USER = 'ReportingAnalyst';
    SELECT TOP (3) 'ReportingAnalyst' AS QueriedBy, CustomerID, FirstName, PhoneNumber
    FROM dbo.vw_CustomerContact ORDER BY CustomerID;          -- PhoneNumber is NULL
REVERT;
GO

/* Cleanup (optional):
DROP USER IF EXISTS CustomerServiceRep;
DROP USER IF EXISTS ReportingAnalyst;
DROP ROLE IF EXISTS PIIReader;
*/
