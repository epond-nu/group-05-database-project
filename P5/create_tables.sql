/* =====================================================================
   Group 5 - Bookstore Database (BookstoreDB)
   create_tables.sql  -  DDL script (P4 schema, updated for P5)

   Run order:  1) create_tables.sql   2) insert_script.sql
               3) psm_script.sql      4) indexes_script.sql
               5) encryption_script.sql

   Changes since P4 (marked "P5:" below):
     - Book.ListPrice                 : catalog price, needed to price orders
                                        and value inventory / trade-ins.
     - MembershipProgram.DiscountRate : numeric discount behind each program's
                                        perks text, used by usp_PlaceOrder.
     - CHECK constraints on status / type columns so procedures and
       reports can rely on a fixed set of values.
     - New table dbo.OrderAudit : written by trigger trg_Order_Audit.
     - New table dbo.ErrorLog   : written by the CATCH block of every
                                  stored procedure.
   ===================================================================== */

-- Drop and recreate the database so this script can be re-run cleanly

USE [master];
GO

IF DB_ID(N'BookstoreDB') IS NOT NULL
BEGIN
    ALTER DATABASE [BookstoreDB] SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE [BookstoreDB];
END;
GO

CREATE DATABASE [BookstoreDB];
GO

USE [BookstoreDB];
GO

-- Drop tables if they exist, in dependency order (children first)

DROP TABLE IF EXISTS dbo.ErrorLog;
DROP TABLE IF EXISTS dbo.OrderAudit;
DROP TABLE IF EXISTS dbo.StockChange;
DROP TABLE IF EXISTS dbo.BookTradeInLine;
DROP TABLE IF EXISTS dbo.OrderLine;
DROP TABLE IF EXISTS dbo.Payment;
DROP TABLE IF EXISTS dbo.PurchaseOrderLine;
DROP TABLE IF EXISTS dbo.Inventory;
DROP TABLE IF EXISTS dbo.ShiftAssignment;
DROP TABLE IF EXISTS dbo.BookTradeIn;
DROP TABLE IF EXISTS dbo.[Order];
DROP TABLE IF EXISTS dbo.Book;
DROP TABLE IF EXISTS dbo.PurchaseOrder;
DROP TABLE IF EXISTS dbo.CustomerPreference;
DROP TABLE IF EXISTS dbo.Enrollment;
DROP TABLE IF EXISTS dbo.Employee;
DROP TABLE IF EXISTS dbo.Shift;
DROP TABLE IF EXISTS dbo.PointOfSale;
DROP TABLE IF EXISTS dbo.Customer;
DROP TABLE IF EXISTS dbo.Supplier;
DROP TABLE IF EXISTS dbo.MembershipProgram;
GO

-- Tables with no foreign key dependencies

CREATE TABLE dbo.MembershipProgram
(
    MembershipProgramID int IDENTITY(1,1) NOT NULL,
    ProgramName         varchar(50)        NOT NULL,
    PerksDescription    varchar(500)       NULL,
    DiscountRate        decimal(4,2)       NOT NULL DEFAULT (0),   -- P5: 0.10 = 10% off
    CONSTRAINT MembershipProgram_PK PRIMARY KEY (MembershipProgramID),
    CONSTRAINT DiscountRate_CHK CHECK (DiscountRate BETWEEN 0 AND 0.50)  -- P5
);
GO

CREATE TABLE dbo.Supplier
(
    SupplierID       int IDENTITY(1,1) NOT NULL,
    SupplierName     varchar(100)       NOT NULL,
    ActiveFlag       bit                NOT NULL DEFAULT (1),
    RelationshipType varchar(50)        NULL,
    ContactEmail     varchar(100)       NULL,
    ContactPhone     varchar(20)        NULL,
    CONSTRAINT Supplier_PK PRIMARY KEY (SupplierID)
);
GO

CREATE TABLE dbo.Customer
(
    CustomerID   int IDENTITY(1,1) NOT NULL,
    FirstName    varchar(50)        NOT NULL,
    MiddleName   varchar(50)        NULL,
    LastName     varchar(50)        NOT NULL,
    Street       varchar(100)       NOT NULL,
    City         varchar(50)        NOT NULL,
    State        varchar(2)         NOT NULL,
    ZipCode      varchar(10)        NOT NULL,
    PhoneNumber  varchar(20)        NOT NULL,   -- encrypted by encryption_script.sql
    Email        varchar(100)       NOT NULL,
    CreatedAt    datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    CONSTRAINT Customer_PK PRIMARY KEY (CustomerID),
    CONSTRAINT Email_UQ UNIQUE (Email)
);
GO

CREATE TABLE dbo.PointOfSale
(
    PointOfSaleID   int IDENTITY(1,1) NOT NULL,
    TerminalNumber  varchar(20)        NOT NULL,
    TerminalStatus  varchar(20)        NOT NULL,
    SoftwareVersion varchar(20)        NULL,
    Location        varchar(50)        NULL,
    CONSTRAINT PointOfSale_PK PRIMARY KEY (PointOfSaleID),
    CONSTRAINT TerminalStatus_CHK CHECK (TerminalStatus IN ('Active', 'Inactive', 'Maintenance'))  -- P5
);
GO

CREATE TABLE dbo.Shift
(
    ShiftID     int IDENTITY(1,1) NOT NULL,
    Hours       varchar(20)        NOT NULL,
    DaysOfWeek  varchar(20)        NOT NULL,
    CONSTRAINT Shift_PK PRIMARY KEY (ShiftID)
);
GO

CREATE TABLE dbo.Employee
(
    EmployeeID       int IDENTITY(1,1) NOT NULL,
    FirstName        varchar(50)        NOT NULL,
    MiddleName       varchar(50)        NULL,
    LastName         varchar(50)        NOT NULL,
    Title            varchar(50)        NOT NULL,
    StartDate        date               NOT NULL,
    EndDate          date               NULL,
    Wage             decimal(10,2)      NOT NULL,   -- encrypted by encryption_script.sql
    EmploymentStatus varchar(20)        NOT NULL,
    CONSTRAINT Employee_PK PRIMARY KEY (EmployeeID),
    CONSTRAINT Wage_CHK CHECK (Wage > 0),
    CONSTRAINT EmploymentStatus_CHK CHECK (EmploymentStatus IN ('Active', 'On Leave', 'Terminated'))  -- P5
);
GO

CREATE TABLE dbo.Book
(
    BookID     int IDENTITY(1,1) NOT NULL,
    Title      varchar(200)       NOT NULL,
    Author     varchar(100)       NOT NULL,
    Edition    varchar(20)        NULL,
    Volume     varchar(20)        NULL,
    Genre      varchar(50)        NULL,
    Publisher  varchar(100)       NULL,
    ListPrice  decimal(10,2)      NOT NULL,     -- P5: current retail price
    CONSTRAINT Book_PK PRIMARY KEY (BookID),
    CONSTRAINT ListPrice_CHK CHECK (ListPrice > 0)  -- P5
);
GO

-- Tables with one or more foreign key dependencies

CREATE TABLE dbo.Enrollment
(
    EnrollmentID        int IDENTITY(1,1) NOT NULL,
    CustomerID          int                NOT NULL,
    MembershipProgramID int                NOT NULL,
    StartDate           date               NOT NULL,
    EndDate             date               NULL,
    CONSTRAINT Enrollment_PK PRIMARY KEY (EnrollmentID),
    CONSTRAINT Enrollment_FK1 FOREIGN KEY (CustomerID) REFERENCES dbo.Customer (CustomerID),
    CONSTRAINT Enrollment_FK2 FOREIGN KEY (MembershipProgramID) REFERENCES dbo.MembershipProgram (MembershipProgramID),
    CONSTRAINT EnrollmentDates_CHK CHECK (EndDate IS NULL OR EndDate >= StartDate)  -- P5
);
GO

CREATE TABLE dbo.CustomerPreference
(
    CustomerPreferenceID int IDENTITY(1,1) NOT NULL,
    CustomerID           int                NOT NULL,
    PreferenceType       varchar(50)        NOT NULL,
    PreferenceValue      varchar(100)       NOT NULL,
    CONSTRAINT CustomerPreference_PK PRIMARY KEY (CustomerPreferenceID),
    CONSTRAINT CustomerPreference_FK FOREIGN KEY (CustomerID) REFERENCES dbo.Customer (CustomerID)
);
GO

CREATE TABLE dbo.PurchaseOrder
(
    PurchaseOrderID int IDENTITY(1,1) NOT NULL,
    SupplierID      int                NOT NULL,
    EmployeeID      int                NOT NULL,
    OrderDate       date               NOT NULL,
    TotalCost       decimal(10,2)      NOT NULL,
    Status          varchar(20)        NOT NULL,
    CONSTRAINT PurchaseOrder_PK PRIMARY KEY (PurchaseOrderID),
    CONSTRAINT PurchaseOrder_FK1 FOREIGN KEY (SupplierID) REFERENCES dbo.Supplier (SupplierID),
    CONSTRAINT PurchaseOrder_FK2 FOREIGN KEY (EmployeeID) REFERENCES dbo.Employee (EmployeeID),
    CONSTRAINT TotalCost_CHK CHECK (TotalCost >= 0),
    CONSTRAINT PurchaseOrderStatus_CHK CHECK (Status IN ('Pending', 'Received', 'Cancelled'))  -- P5
);
GO

CREATE TABLE dbo.[Order]
(
    OrderID          int IDENTITY(1,1) NOT NULL,
    CustomerID       int                NOT NULL,
    PointOfSaleID    int                NULL,          -- NULL = online order, no physical terminal
    OrderDate        datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    OrderStatus      varchar(20)        NOT NULL,
    OrderTotalAmount decimal(10,2)      NOT NULL,
    TaxAmount        decimal(10,2)      NOT NULL,
    DiscountAmount   decimal(10,2)      NOT NULL DEFAULT (0),
    FinalAmount      decimal(10,2)      NOT NULL,
    CreatedAt        datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    UpdatedAt        datetime2          NULL,
    CONSTRAINT Order_PK PRIMARY KEY (OrderID),
    CONSTRAINT Order_FK1 FOREIGN KEY (CustomerID) REFERENCES dbo.Customer (CustomerID),
    CONSTRAINT Order_FK2 FOREIGN KEY (PointOfSaleID) REFERENCES dbo.PointOfSale (PointOfSaleID),
    CONSTRAINT OrderTotalAmount_CHK CHECK (OrderTotalAmount >= 0),
    CONSTRAINT OrderAmounts_CHK CHECK (TaxAmount >= 0 AND DiscountAmount >= 0 AND FinalAmount >= 0),  -- P5
    CONSTRAINT OrderStatus_CHK CHECK (OrderStatus IN ('Processing', 'Completed', 'Cancelled'))          -- P5
);
GO

CREATE TABLE dbo.BookTradeIn
(
    BookTradeInID       int IDENTITY(1,1) NOT NULL,
    CustomerID          int                NOT NULL,
    EmployeeID          int                NOT NULL,
    TotalTradeInAmount  decimal(10,2)      NOT NULL,
    Status              varchar(20)        NOT NULL,
    CreatedAt           datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    CONSTRAINT BookTradeIn_PK PRIMARY KEY (BookTradeInID),
    CONSTRAINT BookTradeIn_FK1 FOREIGN KEY (CustomerID) REFERENCES dbo.Customer (CustomerID),
    CONSTRAINT BookTradeIn_FK2 FOREIGN KEY (EmployeeID) REFERENCES dbo.Employee (EmployeeID),
    CONSTRAINT TotalTradeInAmount_CHK CHECK (TotalTradeInAmount >= 0),
    CONSTRAINT TradeInStatus_CHK CHECK (Status IN ('Pending', 'Completed', 'Rejected'))  -- P5
);
GO

CREATE TABLE dbo.ShiftAssignment
(
    ShiftAssignmentID int IDENTITY(1,1) NOT NULL,
    EmployeeID        int                NOT NULL,
    ShiftID           int                NOT NULL,
    CONSTRAINT ShiftAssignment_PK PRIMARY KEY (ShiftAssignmentID),
    CONSTRAINT ShiftAssignment_FK1 FOREIGN KEY (EmployeeID) REFERENCES dbo.Employee (EmployeeID),
    CONSTRAINT ShiftAssignment_FK2 FOREIGN KEY (ShiftID) REFERENCES dbo.Shift (ShiftID)
);
GO

CREATE TABLE dbo.Inventory
(
    InventoryID  int IDENTITY(1,1) NOT NULL,
    BookID       int                NOT NULL,
    InventoryQty int                NOT NULL,
    MinimumQty   int                NOT NULL,
    LastUpdated  datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    CONSTRAINT Inventory_PK PRIMARY KEY (InventoryID),
    CONSTRAINT Inventory_FK FOREIGN KEY (BookID) REFERENCES dbo.Book (BookID),
    CONSTRAINT BookID_UQ UNIQUE (BookID),
    CONSTRAINT InventoryQty_CHK CHECK (InventoryQty >= 0),
    CONSTRAINT MinimumQty_CHK CHECK (MinimumQty >= 0)  -- P5
);
GO

CREATE TABLE dbo.PurchaseOrderLine
(
    PurchaseOrderLineID int IDENTITY(1,1) NOT NULL,
    PurchaseOrderID     int                NOT NULL,
    BookID              int                NOT NULL,
    Qty                 int                NOT NULL,
    UnitCost            decimal(10,2)      NOT NULL,
    LineTotal           decimal(10,2)      NOT NULL,
    CONSTRAINT PurchaseOrderLine_PK PRIMARY KEY (PurchaseOrderLineID),
    CONSTRAINT PurchaseOrderLine_FK1 FOREIGN KEY (PurchaseOrderID) REFERENCES dbo.PurchaseOrder (PurchaseOrderID),
    CONSTRAINT PurchaseOrderLine_FK2 FOREIGN KEY (BookID) REFERENCES dbo.Book (BookID),
    CONSTRAINT PurchaseOrderLineQty_CHK CHECK (Qty > 0)
);
GO

CREATE TABLE dbo.Payment
(
    PaymentID     int IDENTITY(1,1) NOT NULL,
    OrderID       int                NOT NULL,
    PaymentMethod varchar(20)        NOT NULL,
    PaymentStatus varchar(20)        NOT NULL,
    PaymentDate   datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    AmountPaid    decimal(10,2)      NOT NULL,
    CONSTRAINT Payment_PK PRIMARY KEY (PaymentID),
    CONSTRAINT Payment_FK FOREIGN KEY (OrderID) REFERENCES dbo.[Order] (OrderID),
    CONSTRAINT AmountPaid_CHK CHECK (AmountPaid >= 0),
    CONSTRAINT PaymentMethod_CHK CHECK (PaymentMethod IN ('Card', 'Cash', 'PayPal', 'Gift Card')),           -- P5
    CONSTRAINT PaymentStatus_CHK CHECK (PaymentStatus IN ('Pending', 'Completed', 'Refunded', 'Failed'))     -- P5
);
GO

CREATE TABLE dbo.OrderLine
(
    OrderLineID int IDENTITY(1,1) NOT NULL,
    OrderID     int                NOT NULL,
    BookID      int                NOT NULL,
    Qty         int                NOT NULL,
    UnitPrice   decimal(10,2)      NOT NULL,
    LineTotal   decimal(10,2)      NOT NULL,
    CONSTRAINT OrderLine_PK PRIMARY KEY (OrderLineID),
    CONSTRAINT OrderLine_FK1 FOREIGN KEY (OrderID) REFERENCES dbo.[Order] (OrderID),
    CONSTRAINT OrderLine_FK2 FOREIGN KEY (BookID) REFERENCES dbo.Book (BookID),
    CONSTRAINT OrderLineQty_CHK CHECK (Qty > 0)
);
GO

CREATE TABLE dbo.BookTradeInLine
(
    BookTradeInLineID int IDENTITY(1,1) NOT NULL,
    BookTradeInID     int                NOT NULL,
    BookID            int                NOT NULL,
    TradeInValue      decimal(10,2)      NOT NULL,
    Qty               int                NOT NULL,
    Condition         varchar(20)        NOT NULL,
    CONSTRAINT BookTradeInLine_PK PRIMARY KEY (BookTradeInLineID),
    CONSTRAINT BookTradeInLine_FK1 FOREIGN KEY (BookTradeInID) REFERENCES dbo.BookTradeIn (BookTradeInID),
    CONSTRAINT BookTradeInLine_FK2 FOREIGN KEY (BookID) REFERENCES dbo.Book (BookID),
    CONSTRAINT BookTradeInLineQty_CHK CHECK (Qty > 0),
    CONSTRAINT Condition_CHK CHECK (Condition IN ('Like New', 'Good', 'Fair', 'Poor'))  -- P5
);
GO

CREATE TABLE dbo.StockChange
(
    StockChangeID int IDENTITY(1,1) NOT NULL,
    InventoryID   int                NOT NULL,
    ChangeDate    datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    QtyChange     int                NOT NULL,
    ChangeType    varchar(20)        NOT NULL,
    CONSTRAINT StockChange_PK PRIMARY KEY (StockChangeID),
    CONSTRAINT StockChange_FK FOREIGN KEY (InventoryID) REFERENCES dbo.Inventory (InventoryID),
    CONSTRAINT ChangeType_CHK CHECK (ChangeType IN ('Initial', 'Restock', 'Sale', 'Return', 'TradeIn', 'Adjustment'))  -- P5
);
GO

-- P5: supporting tables for the trigger and stored-procedure error handling

CREATE TABLE dbo.OrderAudit
(
    OrderAuditID    int IDENTITY(1,1) NOT NULL,
    OrderID         int                NOT NULL,   -- no FK: audit history must outlive a deleted order
    ActionType      varchar(10)        NOT NULL,
    OldOrderStatus  varchar(20)        NULL,
    NewOrderStatus  varchar(20)        NULL,
    OldFinalAmount  decimal(10,2)      NULL,
    NewFinalAmount  decimal(10,2)      NULL,
    ChangedBy       nvarchar(128)      NOT NULL DEFAULT (SUSER_SNAME()),
    ChangedAt       datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    CONSTRAINT OrderAudit_PK PRIMARY KEY (OrderAuditID),
    CONSTRAINT OrderAuditAction_CHK CHECK (ActionType IN ('INSERT', 'UPDATE', 'DELETE'))
);
GO

CREATE TABLE dbo.ErrorLog
(
    ErrorLogID     int IDENTITY(1,1) NOT NULL,
    ErrorTime      datetime2          NOT NULL DEFAULT (SYSDATETIME()),
    ProcedureName  nvarchar(128)      NULL,
    ErrorNumber    int                NULL,
    ErrorSeverity  int                NULL,
    ErrorState     int                NULL,
    ErrorLine      int                NULL,
    ErrorMessage   nvarchar(4000)     NULL,
    UserName       nvarchar(128)      NOT NULL DEFAULT (SUSER_SNAME()),
    CONSTRAINT ErrorLog_PK PRIMARY KEY (ErrorLogID)
);
GO

PRINT 'BookstoreDB schema created successfully.';
GO
