/* =====================================================================
   Group 5 - Bookstore Database (BookstoreDB)
   psm_script.sql  -  user-defined functions, views, triggers and
                      stored procedures

   Run after create_tables.sql and insert_script.sql. Every object uses
   CREATE OR ALTER, so the script can be re-run safely.

   Contents
   1. User-defined functions (5)
        fn_GetCustomerDiscountRate     scalar  - member discount on a date
        fn_CalculateSalesTax           scalar  - 8.5% sales tax, rounded
        fn_GetTradeInValue             scalar  - credit offered for a used book
        fn_GetLowStockBooks            table   - books at/near minimum stock
        fn_GetCustomerPurchaseHistory  table   - every book a customer bought
   2. Views for reporting (7)
        vw_SalesDetail                 order-line grain fact for Power BI
        vw_MonthlySalesSummary         revenue by month and channel
        vw_BookPerformance             sales, trade-ins and rank per title
        vw_InventoryStatus             stock status, cover and reorder flags
        vw_CustomerSummary             lifetime value and segment per customer
        vw_SupplierPurchaseSummary     spend and volume per supplier
        vw_MembershipProgramPerformance  sales and discounts per program
   3. DML triggers (2)
        trg_OrderLine_ReduceInventory  business rule: stock check + deduction
        trg_Order_Audit                audit trail of order changes
   4. Stored procedures (5 + error logger)
        usp_LogError                   helper used by every CATCH block
        usp_PlaceOrder                 create order, lines and payment
        usp_CancelOrder                cancel order, restock, refund
        usp_ReceivePurchaseOrder       receive supplier delivery into stock
        usp_ProcessTradeIn             buy a used book from a customer
        usp_AddBook                    add a title and its inventory record
   ===================================================================== */

USE [BookstoreDB];
GO

/* =====================================================================
   1. USER-DEFINED FUNCTIONS
   ===================================================================== */

-- Highest discount rate from the customer's membership(s) active on @AsOfDate.
-- Returns 0 for customers without an active membership.
CREATE OR ALTER FUNCTION dbo.fn_GetCustomerDiscountRate
(
    @CustomerID int,
    @AsOfDate   date
)
RETURNS decimal(4,2)
AS
BEGIN
    DECLARE @Rate decimal(4,2);

    SELECT @Rate = MAX(mp.DiscountRate)
    FROM dbo.Enrollment e
    JOIN dbo.MembershipProgram mp ON mp.MembershipProgramID = e.MembershipProgramID
    WHERE e.CustomerID = @CustomerID
      AND e.StartDate <= @AsOfDate
      AND (e.EndDate IS NULL OR e.EndDate >= @AsOfDate);

    RETURN ISNULL(@Rate, 0);
END;
GO

-- Sales tax on a taxable amount (after discounts), rounded to the cent.
CREATE OR ALTER FUNCTION dbo.fn_CalculateSalesTax
(
    @TaxableAmount decimal(10,2)
)
RETURNS decimal(10,2)
AS
BEGIN
    DECLARE @TaxRate decimal(5,4) = 0.0850;
    RETURN ROUND(ISNULL(@TaxableAmount, 0) * @TaxRate, 2);
END;
GO

-- Store credit offered per copy of a used book: a share of list price that
-- depends on condition. Returns NULL for an unknown book or condition.
CREATE OR ALTER FUNCTION dbo.fn_GetTradeInValue
(
    @BookID    int,
    @Condition varchar(20)
)
RETURNS decimal(10,2)
AS
BEGIN
    DECLARE @ListPrice decimal(10,2) = (SELECT ListPrice FROM dbo.Book WHERE BookID = @BookID);
    DECLARE @Factor decimal(4,2) =
        CASE @Condition
            WHEN 'Like New' THEN 0.50
            WHEN 'Good'     THEN 0.40
            WHEN 'Fair'     THEN 0.25
            WHEN 'Poor'     THEN 0.10
        END;

    RETURN ROUND(@ListPrice * @Factor, 2);
END;
GO

-- Books whose stock is at or below MinimumQty + @BufferQty, with the quantity
-- already on order and a suggested reorder quantity (target = 3 x minimum).
CREATE OR ALTER FUNCTION dbo.fn_GetLowStockBooks
(
    @BufferQty int
)
RETURNS TABLE
AS
RETURN
(
    SELECT
        b.BookID,
        b.Title,
        b.Genre,
        i.InventoryQty,
        i.MinimumQty,
        ISNULL(po.QtyOnOrder, 0) AS QtyOnOrder,
        CASE WHEN i.MinimumQty * 3 - i.InventoryQty - ISNULL(po.QtyOnOrder, 0) > 0
             THEN i.MinimumQty * 3 - i.InventoryQty - ISNULL(po.QtyOnOrder, 0)
             ELSE 0
        END AS SuggestedReorderQty
    FROM dbo.Inventory i
    JOIN dbo.Book b ON b.BookID = i.BookID
    OUTER APPLY
    (
        SELECT SUM(pol.Qty) AS QtyOnOrder
        FROM dbo.PurchaseOrderLine pol
        JOIN dbo.PurchaseOrder p ON p.PurchaseOrderID = pol.PurchaseOrderID
        WHERE p.Status = 'Pending'
          AND pol.BookID = i.BookID
    ) po
    WHERE i.InventoryQty <= i.MinimumQty + ISNULL(@BufferQty, 0)
);
GO

-- Every book a customer has bought, one row per order line.
CREATE OR ALTER FUNCTION dbo.fn_GetCustomerPurchaseHistory
(
    @CustomerID int
)
RETURNS TABLE
AS
RETURN
(
    SELECT
        o.OrderID,
        o.OrderDate,
        o.OrderStatus,
        CASE WHEN o.PointOfSaleID IS NULL THEN 'Online' ELSE 'In-Store' END AS SalesChannel,
        b.BookID,
        b.Title,
        b.Author,
        b.Genre,
        ol.Qty,
        ol.UnitPrice,
        ol.LineTotal
    FROM dbo.[Order] o
    JOIN dbo.OrderLine ol ON ol.OrderID = o.OrderID
    JOIN dbo.Book b       ON b.BookID = ol.BookID
    WHERE o.CustomerID = @CustomerID
);
GO

/* =====================================================================
   2. VIEWS (reporting / Power BI data sources)
   ===================================================================== */

-- One row per order line with the order, customer, channel and book
-- attributes needed for slicing. Includes cancelled orders (filter on
-- OrderStatus). Order-level discounts are allocated to lines by value.
CREATE OR ALTER VIEW dbo.vw_SalesDetail
AS
SELECT
    ol.OrderLineID,
    o.OrderID,
    o.OrderDate,
    CAST(o.OrderDate AS date)                                       AS OrderDay,
    DATEFROMPARTS(YEAR(o.OrderDate), MONTH(o.OrderDate), 1)         AS OrderMonth,
    o.OrderStatus,
    CASE WHEN o.PointOfSaleID IS NULL THEN 'Online' ELSE 'In-Store' END AS SalesChannel,
    ISNULL(pos.Location, 'Online')                                  AS TerminalLocation,
    pay.PaymentMethod,
    c.CustomerID,
    CONCAT(c.FirstName, ' ', c.LastName)                            AS CustomerName,
    c.City                                                          AS CustomerCity,
    ISNULL(mem.ProgramName, 'No Membership')                        AS MembershipAtPurchase,
    b.BookID,
    b.Title,
    b.Author,
    b.Genre,
    b.Publisher,
    ol.Qty,
    ol.UnitPrice,
    ol.LineTotal                                                    AS GrossAmount,
    CAST(ISNULL(ol.LineTotal * o.DiscountAmount / NULLIF(o.OrderTotalAmount, 0), 0) AS decimal(10,2)) AS AllocatedDiscount,
    CAST(ol.LineTotal - ISNULL(ol.LineTotal * o.DiscountAmount / NULLIF(o.OrderTotalAmount, 0), 0) AS decimal(10,2)) AS NetAmount
FROM dbo.OrderLine ol
JOIN dbo.[Order] o            ON o.OrderID = ol.OrderID
JOIN dbo.Customer c           ON c.CustomerID = o.CustomerID
JOIN dbo.Book b               ON b.BookID = ol.BookID
LEFT JOIN dbo.PointOfSale pos ON pos.PointOfSaleID = o.PointOfSaleID
OUTER APPLY
(
    SELECT TOP (1) p.PaymentMethod
    FROM dbo.Payment p
    WHERE p.OrderID = o.OrderID
    ORDER BY p.PaymentID
) pay
OUTER APPLY
(
    SELECT TOP (1) mp.ProgramName
    FROM dbo.Enrollment e
    JOIN dbo.MembershipProgram mp ON mp.MembershipProgramID = e.MembershipProgramID
    WHERE e.CustomerID = o.CustomerID
      AND e.StartDate <= CAST(o.OrderDate AS date)
      AND (e.EndDate IS NULL OR e.EndDate >= CAST(o.OrderDate AS date))
    ORDER BY mp.DiscountRate DESC
) mem;
GO

-- Monthly sales by channel (cancelled orders excluded).
CREATE OR ALTER VIEW dbo.vw_MonthlySalesSummary
AS
SELECT
    DATEFROMPARTS(YEAR(o.OrderDate), MONTH(o.OrderDate), 1)         AS MonthStart,
    YEAR(o.OrderDate)                                               AS SalesYear,
    MONTH(o.OrderDate)                                              AS SalesMonth,
    CASE WHEN o.PointOfSaleID IS NULL THEN 'Online' ELSE 'In-Store' END AS SalesChannel,
    COUNT(*)                                                        AS OrderCount,
    SUM(l.Units)                                                    AS UnitsSold,
    SUM(o.OrderTotalAmount)                                         AS GrossSales,
    SUM(o.DiscountAmount)                                           AS Discounts,
    SUM(o.OrderTotalAmount - o.DiscountAmount)                      AS NetSales,
    SUM(o.TaxAmount)                                                AS TaxCollected,
    SUM(o.FinalAmount)                                              AS TotalCollected,
    CAST(AVG(o.OrderTotalAmount - o.DiscountAmount) AS decimal(10,2)) AS AvgOrderValue
FROM dbo.[Order] o
CROSS APPLY (SELECT SUM(ol.Qty) AS Units FROM dbo.OrderLine ol WHERE ol.OrderID = o.OrderID) l
WHERE o.OrderStatus <> 'Cancelled'
GROUP BY
    DATEFROMPARTS(YEAR(o.OrderDate), MONTH(o.OrderDate), 1),
    YEAR(o.OrderDate),
    MONTH(o.OrderDate),
    CASE WHEN o.PointOfSaleID IS NULL THEN 'Online' ELSE 'In-Store' END;
GO

-- Sales, trade-ins, stock and revenue rank for every title.
CREATE OR ALTER VIEW dbo.vw_BookPerformance
AS
SELECT
    b.BookID,
    b.Title,
    b.Author,
    b.Genre,
    b.Publisher,
    b.ListPrice,
    ISNULL(s.UnitsSold, 0)      AS UnitsSold,
    ISNULL(s.OrderCount, 0)     AS OrderCount,
    ISNULL(s.Revenue, 0)        AS Revenue,
    ISNULL(t.UnitsTradedIn, 0)  AS UnitsTradedIn,
    ISNULL(i.InventoryQty, 0)   AS InventoryQty,
    RANK() OVER (ORDER BY ISNULL(s.Revenue, 0) DESC)                      AS RevenueRank,
    RANK() OVER (PARTITION BY b.Genre ORDER BY ISNULL(s.Revenue, 0) DESC) AS RankInGenre
FROM dbo.Book b
LEFT JOIN
(
    SELECT ol.BookID,
           SUM(ol.Qty)                AS UnitsSold,
           COUNT(DISTINCT ol.OrderID) AS OrderCount,
           SUM(ol.LineTotal)          AS Revenue
    FROM dbo.OrderLine ol
    JOIN dbo.[Order] o ON o.OrderID = ol.OrderID
    WHERE o.OrderStatus <> 'Cancelled'
    GROUP BY ol.BookID
) s ON s.BookID = b.BookID
LEFT JOIN
(
    SELECT tl.BookID, SUM(tl.Qty) AS UnitsTradedIn
    FROM dbo.BookTradeInLine tl
    JOIN dbo.BookTradeIn t ON t.BookTradeInID = tl.BookTradeInID
    WHERE t.Status = 'Completed'
    GROUP BY tl.BookID
) t ON t.BookID = b.BookID
LEFT JOIN dbo.Inventory i ON i.BookID = b.BookID;
GO

-- Current stock position per title. "Last 90 days" is measured back from the
-- most recent order so the view stays meaningful on a static dataset.
CREATE OR ALTER VIEW dbo.vw_InventoryStatus
AS
SELECT
    b.BookID,
    b.Title,
    b.Genre,
    b.ListPrice,
    i.InventoryQty,
    i.MinimumQty,
    ISNULL(po.QtyOnOrder, 0)      AS QtyOnOrder,
    ISNULL(s90.UnitsSold90d, 0)   AS UnitsSoldLast90Days,
    CAST(CASE WHEN ISNULL(s90.UnitsSold90d, 0) = 0 THEN NULL
              ELSE i.InventoryQty / (s90.UnitsSold90d / 90.0)
         END AS decimal(8,1))     AS DaysOfCover,
    CASE WHEN i.InventoryQty = 0                 THEN 'Out of Stock'
         WHEN i.InventoryQty <= i.MinimumQty     THEN 'Reorder Now'
         WHEN i.InventoryQty <= i.MinimumQty * 2 THEN 'Low'
         ELSE 'Healthy'
    END                           AS StockStatus,
    CAST(i.InventoryQty * b.ListPrice AS decimal(12,2)) AS RetailValue,
    lr.LastRestockDate,
    i.LastUpdated
FROM dbo.Inventory i
JOIN dbo.Book b ON b.BookID = i.BookID
CROSS JOIN (SELECT MAX(OrderDate) AS AsOf FROM dbo.[Order]) ref
OUTER APPLY
(
    SELECT SUM(pol.Qty) AS QtyOnOrder
    FROM dbo.PurchaseOrderLine pol
    JOIN dbo.PurchaseOrder p ON p.PurchaseOrderID = pol.PurchaseOrderID
    WHERE p.Status = 'Pending'
      AND pol.BookID = i.BookID
) po
OUTER APPLY
(
    SELECT SUM(ol.Qty) AS UnitsSold90d
    FROM dbo.OrderLine ol
    JOIN dbo.[Order] o ON o.OrderID = ol.OrderID
    WHERE ol.BookID = i.BookID
      AND o.OrderStatus <> 'Cancelled'
      AND o.OrderDate > DATEADD(day, -90, ref.AsOf)
) s90
OUTER APPLY
(
    SELECT MAX(sc.ChangeDate) AS LastRestockDate
    FROM dbo.StockChange sc
    WHERE sc.InventoryID = i.InventoryID
      AND sc.ChangeType = 'Restock'
) lr;
GO

-- One row per customer: membership, order history, value segment, trade-ins.
-- Contact details beyond city/email are deliberately left out (PII).
CREATE OR ALTER VIEW dbo.vw_CustomerSummary
AS
SELECT
    c.CustomerID,
    CONCAT(c.FirstName, ' ', c.LastName)       AS CustomerName,
    c.City,
    c.State,
    c.Email,
    CAST(c.CreatedAt AS date)                  AS CustomerSince,
    ISNULL(m.ProgramName, 'No Membership')     AS CurrentMembership,
    ISNULL(m.DiscountRate, 0)                  AS CurrentDiscountRate,
    o.OrderCount,
    ISNULL(o.LifetimeSpend, 0)                 AS LifetimeSpend,
    o.AvgOrderValue,
    o.FirstOrderDate,
    o.LastOrderDate,
    DATEDIFF(day, o.LastOrderDate, ref.AsOf)   AS DaysSinceLastOrder,
    CASE WHEN ISNULL(o.LifetimeSpend, 0) >= 500 THEN 'VIP'
         WHEN ISNULL(o.LifetimeSpend, 0) >= 250 THEN 'Regular'
         WHEN ISNULL(o.LifetimeSpend, 0) >  0   THEN 'Occasional'
         ELSE 'No Purchases'
    END                                        AS CustomerSegment,
    t.TradeIns,
    ISNULL(t.TradeInCredit, 0)                 AS TradeInCredit
FROM dbo.Customer c
CROSS JOIN (SELECT CAST(MAX(OrderDate) AS date) AS AsOf FROM dbo.[Order]) ref
OUTER APPLY
(
    SELECT TOP (1) mp.ProgramName, mp.DiscountRate
    FROM dbo.Enrollment e
    JOIN dbo.MembershipProgram mp ON mp.MembershipProgramID = e.MembershipProgramID
    WHERE e.CustomerID = c.CustomerID
      AND e.StartDate <= CAST(SYSDATETIME() AS date)
      AND (e.EndDate IS NULL OR e.EndDate >= CAST(SYSDATETIME() AS date))
    ORDER BY mp.DiscountRate DESC, e.StartDate DESC
) m
OUTER APPLY
(
    SELECT COUNT(*)                                AS OrderCount,
           SUM(ord.FinalAmount)                    AS LifetimeSpend,
           CAST(AVG(ord.FinalAmount) AS decimal(10,2)) AS AvgOrderValue,
           CAST(MIN(ord.OrderDate) AS date)        AS FirstOrderDate,
           CAST(MAX(ord.OrderDate) AS date)        AS LastOrderDate
    FROM dbo.[Order] ord
    WHERE ord.CustomerID = c.CustomerID
      AND ord.OrderStatus <> 'Cancelled'
) o
OUTER APPLY
(
    SELECT COUNT(*) AS TradeIns, SUM(bt.TotalTradeInAmount) AS TradeInCredit
    FROM dbo.BookTradeIn bt
    WHERE bt.CustomerID = c.CustomerID
      AND bt.Status = 'Completed'
) t;
GO

-- Purchasing volume and spend per supplier (cancelled POs excluded).
CREATE OR ALTER VIEW dbo.vw_SupplierPurchaseSummary
AS
SELECT
    s.SupplierID,
    s.SupplierName,
    s.RelationshipType,
    CASE WHEN s.ActiveFlag = 1 THEN 'Active' ELSE 'Inactive' END AS SupplierStatus,
    p.PurchaseOrders,
    ISNULL(p.ReceivedOrders, 0) AS ReceivedOrders,
    ISNULL(p.PendingOrders, 0)  AS PendingOrders,
    ISNULL(p.TotalSpend, 0)     AS TotalSpend,
    ISNULL(l.UnitsOrdered, 0)   AS UnitsOrdered,
    l.AvgUnitCost,
    l.TitlesSupplied,
    p.FirstOrderDate,
    p.LastOrderDate
FROM dbo.Supplier s
OUTER APPLY
(
    SELECT COUNT(*)                                            AS PurchaseOrders,
           SUM(CASE WHEN po.Status = 'Received' THEN 1 ELSE 0 END) AS ReceivedOrders,
           SUM(CASE WHEN po.Status = 'Pending'  THEN 1 ELSE 0 END) AS PendingOrders,
           SUM(po.TotalCost)                                   AS TotalSpend,
           MIN(po.OrderDate)                                   AS FirstOrderDate,
           MAX(po.OrderDate)                                   AS LastOrderDate
    FROM dbo.PurchaseOrder po
    WHERE po.SupplierID = s.SupplierID
      AND po.Status <> 'Cancelled'
) p
OUTER APPLY
(
    SELECT SUM(pol.Qty)                                                  AS UnitsOrdered,
           CAST(SUM(pol.LineTotal) / NULLIF(SUM(pol.Qty), 0) AS decimal(10,2)) AS AvgUnitCost,
           COUNT(DISTINCT pol.BookID)                                    AS TitlesSupplied
    FROM dbo.PurchaseOrderLine pol
    JOIN dbo.PurchaseOrder po ON po.PurchaseOrderID = pol.PurchaseOrderID
    WHERE po.SupplierID = s.SupplierID
      AND po.Status <> 'Cancelled'
) l;
GO

-- Enrollment counts plus the sales and discounts attributable to each
-- membership program (an order counts toward the program that was active
-- for the customer on the order date).
CREATE OR ALTER VIEW dbo.vw_MembershipProgramPerformance
AS
WITH OrderMembership AS
(
    SELECT o.OrderID, o.OrderTotalAmount, o.DiscountAmount, m.MembershipProgramID
    FROM dbo.[Order] o
    CROSS APPLY
    (
        SELECT TOP (1) e.MembershipProgramID
        FROM dbo.Enrollment e
        JOIN dbo.MembershipProgram mp ON mp.MembershipProgramID = e.MembershipProgramID
        WHERE e.CustomerID = o.CustomerID
          AND e.StartDate <= CAST(o.OrderDate AS date)
          AND (e.EndDate IS NULL OR e.EndDate >= CAST(o.OrderDate AS date))
        ORDER BY mp.DiscountRate DESC
    ) m
    WHERE o.OrderStatus <> 'Cancelled'
),
ProgramSales AS
(
    SELECT MembershipProgramID,
           COUNT(*)                                AS MemberOrders,
           SUM(OrderTotalAmount - DiscountAmount)  AS MemberNetSales,
           SUM(DiscountAmount)                     AS DiscountsGiven
    FROM OrderMembership
    GROUP BY MembershipProgramID
),
ProgramEnrollment AS
(
    SELECT MembershipProgramID,
           COUNT(*) AS TotalEnrollments,
           SUM(CASE WHEN EndDate IS NULL OR EndDate >= CAST(SYSDATETIME() AS date) THEN 1 ELSE 0 END) AS ActiveMembers
    FROM dbo.Enrollment
    GROUP BY MembershipProgramID
)
SELECT
    mp.MembershipProgramID,
    mp.ProgramName,
    mp.DiscountRate,
    ISNULL(pe.TotalEnrollments, 0) AS TotalEnrollments,
    ISNULL(pe.ActiveMembers, 0)    AS ActiveMembers,
    ISNULL(ps.MemberOrders, 0)     AS MemberOrders,
    ISNULL(ps.MemberNetSales, 0)   AS MemberNetSales,
    ISNULL(ps.DiscountsGiven, 0)   AS DiscountsGiven,
    CAST(ps.MemberNetSales / NULLIF(ps.MemberOrders, 0) AS decimal(10,2)) AS AvgOrderValue
FROM dbo.MembershipProgram mp
LEFT JOIN ProgramSales ps      ON ps.MembershipProgramID = mp.MembershipProgramID
LEFT JOIN ProgramEnrollment pe ON pe.MembershipProgramID = mp.MembershipProgramID;
GO

/* =====================================================================
   3. DML TRIGGERS
   ===================================================================== */

-- Business rule: a book can only be sold if it is in stock. Every new order
-- line deducts its quantity from Inventory and is written to StockChange as a
-- 'Sale', so stock history stays complete no matter how the line is inserted.
-- Handles multi-row inserts (several lines, or several lines for one book).
CREATE OR ALTER TRIGGER dbo.trg_OrderLine_ReduceInventory
ON dbo.OrderLine
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM inserted)
        RETURN;

    DECLARE @Demand TABLE (BookID int PRIMARY KEY, Qty int NOT NULL);
    DECLARE @Msg nvarchar(400);

    INSERT INTO @Demand (BookID, Qty)
    SELECT BookID, SUM(Qty)
    FROM inserted
    GROUP BY BookID;

    IF EXISTS (SELECT 1
               FROM @Demand d
               LEFT JOIN dbo.Inventory i ON i.BookID = d.BookID
               WHERE i.InventoryID IS NULL)
    BEGIN
        SELECT TOP (1) @Msg = CONCAT('Order line rejected: BookID ', d.BookID, ' has no inventory record.')
        FROM @Demand d
        LEFT JOIN dbo.Inventory i ON i.BookID = d.BookID
        WHERE i.InventoryID IS NULL;

        THROW 50101, @Msg, 1;  -- an error in a trigger rolls back the whole statement/transaction
    END;

    IF EXISTS (SELECT 1
               FROM @Demand d
               JOIN dbo.Inventory i ON i.BookID = d.BookID
               WHERE i.InventoryQty < d.Qty)
    BEGIN
        SELECT TOP (1) @Msg = CONCAT('Insufficient stock for "', b.Title, '" (BookID ', d.BookID,
                                     '): requested ', d.Qty, ', available ', i.InventoryQty, '.')
        FROM @Demand d
        JOIN dbo.Inventory i ON i.BookID = d.BookID
        JOIN dbo.Book b      ON b.BookID = d.BookID
        WHERE i.InventoryQty < d.Qty;

        THROW 50102, @Msg, 1;
    END;

    UPDATE i
    SET    i.InventoryQty = i.InventoryQty - d.Qty,
           i.LastUpdated  = SYSDATETIME()
    FROM dbo.Inventory i
    JOIN @Demand d ON d.BookID = i.BookID;

    INSERT INTO dbo.StockChange (InventoryID, ChangeDate, QtyChange, ChangeType)
    SELECT i.InventoryID, SYSDATETIME(), -d.Qty, 'Sale'
    FROM @Demand d
    JOIN dbo.Inventory i ON i.BookID = d.BookID;
END;
GO

-- Audit trail: records every new order, every change to an order's status or
-- final amount, and every deleted order in dbo.OrderAudit (who and when).
CREATE OR ALTER TRIGGER dbo.trg_Order_Audit
ON dbo.[Order]
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.OrderAudit (OrderID, ActionType, OldOrderStatus, NewOrderStatus, OldFinalAmount, NewFinalAmount)
    SELECT
        COALESCE(i.OrderID, d.OrderID),
        CASE WHEN i.OrderID IS NOT NULL AND d.OrderID IS NOT NULL THEN 'UPDATE'
             WHEN i.OrderID IS NOT NULL THEN 'INSERT'
             ELSE 'DELETE'
        END,
        d.OrderStatus,
        i.OrderStatus,
        d.FinalAmount,
        i.FinalAmount
    FROM inserted i
    FULL OUTER JOIN deleted d ON d.OrderID = i.OrderID
    WHERE i.OrderID IS NULL                                   -- delete
       OR d.OrderID IS NULL                                   -- insert
       OR i.OrderStatus <> d.OrderStatus                      -- status change
       OR i.FinalAmount <> d.FinalAmount;                     -- amount change
END;
GO

/* =====================================================================
   4. STORED PROCEDURES
   Pattern used by every procedure:
     - SET XACT_ABORT ON so any runtime error dooms the transaction
     - validate inputs, THROW a numbered business error (50000+) if invalid
     - do all writes inside one BEGIN TRANSACTION ... COMMIT
     - CATCH: roll back, log to dbo.ErrorLog, re-THROW so the caller gets
       the original error number and message (SQL Server does not pass
       OUTPUT parameters back to the caller when a procedure fails)
   ===================================================================== */

-- Writes the current error to dbo.ErrorLog. Call it from inside a CATCH block
-- (after rolling back) so the ERROR_*() functions are populated.
CREATE OR ALTER PROCEDURE dbo.usp_LogError
    @ProcedureName nvarchar(128) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.ErrorLog (ProcedureName, ErrorNumber, ErrorSeverity, ErrorState, ErrorLine, ErrorMessage)
    VALUES (COALESCE(@ProcedureName, ERROR_PROCEDURE()), ERROR_NUMBER(), ERROR_SEVERITY(),
            ERROR_STATE(), ERROR_LINE(), ERROR_MESSAGE());
END;
GO

/* usp_PlaceOrder
   Creates an order with its lines and payment in one transaction.
   - Prices come from Book.ListPrice; the member discount comes from
     fn_GetCustomerDiscountRate and tax from fn_CalculateSalesTax.
   - Stock is checked and deducted by trigger trg_OrderLine_ReduceInventory;
     if any book is short, the trigger's error rolls back the whole order.
   - In-store orders are Completed/paid immediately; online orders start as
     Processing with a Pending payment.

   @OrderLines is a JSON array, e.g.  N'[{"BookID":1,"Qty":2},{"BookID":7,"Qty":1}]'
*/
CREATE OR ALTER PROCEDURE dbo.usp_PlaceOrder
    @CustomerID    int,
    @PointOfSaleID int = NULL,             -- NULL = online order
    @OrderLines    nvarchar(max),
    @PaymentMethod varchar(20),
    @OrderID       int           OUTPUT,
    @FinalAmount   decimal(10,2) OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SELECT @OrderID = NULL, @FinalAmount = NULL;

    DECLARE @Raw   TABLE (BookID int NULL, Qty int NULL);
    DECLARE @Lines TABLE (BookID int PRIMARY KEY, Qty int NOT NULL, UnitPrice decimal(10,2) NOT NULL);
    DECLARE @Subtotal decimal(10,2), @Discount decimal(10,2), @Tax decimal(10,2), @Total decimal(10,2);
    DECLARE @IsOnline bit = CASE WHEN @PointOfSaleID IS NULL THEN 1 ELSE 0 END;

    BEGIN TRY
        -- Validate inputs ------------------------------------------------
        IF NOT EXISTS (SELECT 1 FROM dbo.Customer WHERE CustomerID = @CustomerID)
            THROW 50001, 'Customer does not exist.', 1;

        IF @IsOnline = 0 AND NOT EXISTS (SELECT 1 FROM dbo.PointOfSale
                                         WHERE PointOfSaleID = @PointOfSaleID AND TerminalStatus = 'Active')
            THROW 50002, 'Point-of-sale terminal does not exist or is not active.', 1;

        IF @PaymentMethod IS NULL OR @PaymentMethod NOT IN ('Card', 'Cash', 'PayPal', 'Gift Card')
            THROW 50003, 'Payment method must be Card, Cash, PayPal or Gift Card.', 1;

        IF @IsOnline = 1 AND @PaymentMethod = 'Cash'
            THROW 50004, 'Cash is only accepted for in-store orders.', 1;

        IF ISNULL(ISJSON(@OrderLines), 0) = 0
            THROW 50005, 'OrderLines must be a JSON array such as [{"BookID":1,"Qty":2}].', 1;

        INSERT INTO @Raw (BookID, Qty)
        SELECT BookID, Qty
        FROM OPENJSON(@OrderLines) WITH (BookID int '$.BookID', Qty int '$.Qty');

        IF NOT EXISTS (SELECT 1 FROM @Raw)
            THROW 50006, 'An order needs at least one line.', 1;

        IF EXISTS (SELECT 1 FROM @Raw WHERE BookID IS NULL OR Qty IS NULL OR Qty <= 0)
            THROW 50007, 'Every order line needs a BookID and a positive Qty.', 1;

        IF EXISTS (SELECT 1 FROM @Raw r LEFT JOIN dbo.Book b ON b.BookID = r.BookID WHERE b.BookID IS NULL)
            THROW 50008, 'The order contains a BookID that does not exist.', 1;

        -- Price the order --------------------------------------------------
        INSERT INTO @Lines (BookID, Qty, UnitPrice)
        SELECT r.BookID, SUM(r.Qty), b.ListPrice
        FROM @Raw r
        JOIN dbo.Book b ON b.BookID = r.BookID
        GROUP BY r.BookID, b.ListPrice;

        SELECT @Subtotal = SUM(Qty * UnitPrice) FROM @Lines;
        SET @Discount = ROUND(@Subtotal * dbo.fn_GetCustomerDiscountRate(@CustomerID, CAST(SYSDATETIME() AS date)), 2);
        SET @Tax      = dbo.fn_CalculateSalesTax(@Subtotal - @Discount);
        SET @Total    = @Subtotal - @Discount + @Tax;

        -- Write ------------------------------------------------------------
        BEGIN TRANSACTION;

            INSERT INTO dbo.[Order] (CustomerID, PointOfSaleID, OrderDate, OrderStatus,
                                     OrderTotalAmount, TaxAmount, DiscountAmount, FinalAmount, CreatedAt)
            VALUES (@CustomerID, @PointOfSaleID, SYSDATETIME(),
                    CASE WHEN @IsOnline = 1 THEN 'Processing' ELSE 'Completed' END,
                    @Subtotal, @Tax, @Discount, @Total, SYSDATETIME());

            SET @OrderID = SCOPE_IDENTITY();

            -- trg_OrderLine_ReduceInventory checks and deducts stock here
            INSERT INTO dbo.OrderLine (OrderID, BookID, Qty, UnitPrice, LineTotal)
            SELECT @OrderID, BookID, Qty, UnitPrice, Qty * UnitPrice
            FROM @Lines;

            INSERT INTO dbo.Payment (OrderID, PaymentMethod, PaymentStatus, PaymentDate, AmountPaid)
            VALUES (@OrderID, @PaymentMethod,
                    CASE WHEN @IsOnline = 1 THEN 'Pending' ELSE 'Completed' END,
                    SYSDATETIME(), @Total);

        COMMIT TRANSACTION;

        SET @FinalAmount = @Total;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        EXEC dbo.usp_LogError @ProcedureName = N'dbo.usp_PlaceOrder';
        THROW;
    END CATCH;
END;
GO

/* usp_CancelOrder
   Cancels (or returns) an order: puts every book back into stock with a
   'Return' stock change, marks the payment Refunded and sets the order to
   Cancelled. trg_Order_Audit records the status change.
*/
CREATE OR ALTER PROCEDURE dbo.usp_CancelOrder
    @OrderID        int,
    @RefundAmount   decimal(10,2) OUTPUT,
    @UnitsRestocked int           OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SELECT @RefundAmount = NULL, @UnitsRestocked = NULL;

    DECLARE @Status varchar(20), @Amount decimal(10,2);
    DECLARE @Returned TABLE (BookID int PRIMARY KEY, Qty int NOT NULL);

    BEGIN TRY
        BEGIN TRANSACTION;

            -- lock the order row so two cancellations cannot both succeed
            SELECT @Status = OrderStatus, @Amount = FinalAmount
            FROM dbo.[Order] WITH (UPDLOCK, HOLDLOCK)
            WHERE OrderID = @OrderID;

            IF @Status IS NULL
                THROW 50011, 'Order does not exist.', 1;

            IF @Status = 'Cancelled'
                THROW 50012, 'Order is already cancelled.', 1;

            INSERT INTO @Returned (BookID, Qty)
            SELECT BookID, SUM(Qty)
            FROM dbo.OrderLine
            WHERE OrderID = @OrderID
            GROUP BY BookID;

            UPDATE i
            SET    i.InventoryQty = i.InventoryQty + r.Qty,
                   i.LastUpdated  = SYSDATETIME()
            FROM dbo.Inventory i
            JOIN @Returned r ON r.BookID = i.BookID;

            INSERT INTO dbo.StockChange (InventoryID, ChangeDate, QtyChange, ChangeType)
            SELECT i.InventoryID, SYSDATETIME(), r.Qty, 'Return'
            FROM @Returned r
            JOIN dbo.Inventory i ON i.BookID = r.BookID;

            UPDATE dbo.Payment
            SET    PaymentStatus = 'Refunded'
            WHERE  OrderID = @OrderID
              AND  PaymentStatus IN ('Completed', 'Pending');

            UPDATE dbo.[Order]
            SET    OrderStatus = 'Cancelled',
                   UpdatedAt   = SYSDATETIME()
            WHERE  OrderID = @OrderID;

        COMMIT TRANSACTION;

        SET @RefundAmount   = @Amount;
        SET @UnitsRestocked = ISNULL((SELECT SUM(Qty) FROM @Returned), 0);
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        EXEC dbo.usp_LogError @ProcedureName = N'dbo.usp_CancelOrder';
        THROW;
    END CATCH;
END;
GO

/* usp_ReceivePurchaseOrder
   Books a supplier delivery into stock: adds each line's quantity to
   Inventory (creating the inventory record for a first-time title), writes a
   'Restock' stock change per title and marks the purchase order Received.
*/
CREATE OR ALTER PROCEDURE dbo.usp_ReceivePurchaseOrder
    @PurchaseOrderID int,
    @LinesReceived   int OUTPUT,
    @UnitsReceived   int OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SELECT @LinesReceived = NULL, @UnitsReceived = NULL;

    DECLARE @Status varchar(20), @Msg nvarchar(200);
    DECLARE @Received TABLE (BookID int PRIMARY KEY, Qty int NOT NULL);

    BEGIN TRY
        BEGIN TRANSACTION;

            SELECT @Status = Status
            FROM dbo.PurchaseOrder WITH (UPDLOCK, HOLDLOCK)
            WHERE PurchaseOrderID = @PurchaseOrderID;

            IF @Status IS NULL
                THROW 50021, 'Purchase order does not exist.', 1;

            IF @Status <> 'Pending'
            BEGIN
                SET @Msg = CONCAT('Purchase order ', @PurchaseOrderID, ' is ', @Status,
                                  '; only Pending purchase orders can be received.');
                THROW 50022, @Msg, 1;
            END;

            INSERT INTO @Received (BookID, Qty)
            SELECT BookID, SUM(Qty)
            FROM dbo.PurchaseOrderLine
            WHERE PurchaseOrderID = @PurchaseOrderID
            GROUP BY BookID;

            IF NOT EXISTS (SELECT 1 FROM @Received)
                THROW 50023, 'Purchase order has no lines to receive.', 1;

            -- first delivery of a title: create its inventory record
            INSERT INTO dbo.Inventory (BookID, InventoryQty, MinimumQty, LastUpdated)
            SELECT r.BookID, 0, 5, SYSDATETIME()
            FROM @Received r
            WHERE NOT EXISTS (SELECT 1 FROM dbo.Inventory i WHERE i.BookID = r.BookID);

            UPDATE i
            SET    i.InventoryQty = i.InventoryQty + r.Qty,
                   i.LastUpdated  = SYSDATETIME()
            FROM dbo.Inventory i
            JOIN @Received r ON r.BookID = i.BookID;

            INSERT INTO dbo.StockChange (InventoryID, ChangeDate, QtyChange, ChangeType)
            SELECT i.InventoryID, SYSDATETIME(), r.Qty, 'Restock'
            FROM @Received r
            JOIN dbo.Inventory i ON i.BookID = r.BookID;

            UPDATE dbo.PurchaseOrder
            SET    Status = 'Received'
            WHERE  PurchaseOrderID = @PurchaseOrderID;

        COMMIT TRANSACTION;

        SELECT @LinesReceived = COUNT(*), @UnitsReceived = SUM(Qty)
        FROM dbo.PurchaseOrderLine
        WHERE PurchaseOrderID = @PurchaseOrderID;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        EXEC dbo.usp_LogError @ProcedureName = N'dbo.usp_ReceivePurchaseOrder';
        THROW;
    END CATCH;
END;
GO

/* usp_ProcessTradeIn
   Buys used copies of a book from a customer. The credit per copy comes from
   fn_GetTradeInValue (share of list price by condition). Creates the trade-in
   and its line, and adds the copies to stock as a 'TradeIn' stock change.
*/
CREATE OR ALTER PROCEDURE dbo.usp_ProcessTradeIn
    @CustomerID    int,
    @EmployeeID    int,
    @BookID        int,
    @Qty           int = 1,
    @Condition     varchar(20),
    @BookTradeInID int           OUTPUT,
    @CreditAmount  decimal(10,2) OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SELECT @BookTradeInID = NULL, @CreditAmount = NULL;

    DECLARE @UnitValue decimal(10,2), @NewID int, @Credit decimal(10,2);

    BEGIN TRY
        IF NOT EXISTS (SELECT 1 FROM dbo.Customer WHERE CustomerID = @CustomerID)
            THROW 50031, 'Customer does not exist.', 1;

        IF NOT EXISTS (SELECT 1 FROM dbo.Employee WHERE EmployeeID = @EmployeeID AND EmploymentStatus = 'Active')
            THROW 50032, 'Employee does not exist or is not active.', 1;

        IF NOT EXISTS (SELECT 1 FROM dbo.Book WHERE BookID = @BookID)
            THROW 50033, 'Book does not exist.', 1;

        IF @Qty IS NULL OR @Qty <= 0
            THROW 50034, 'Quantity must be at least 1.', 1;

        SET @UnitValue = dbo.fn_GetTradeInValue(@BookID, @Condition);

        IF @UnitValue IS NULL
            THROW 50035, 'Condition must be Like New, Good, Fair or Poor.', 1;

        SET @Credit = @UnitValue * @Qty;

        BEGIN TRANSACTION;

            INSERT INTO dbo.BookTradeIn (CustomerID, EmployeeID, TotalTradeInAmount, Status, CreatedAt)
            VALUES (@CustomerID, @EmployeeID, @Credit, 'Completed', SYSDATETIME());

            SET @NewID = SCOPE_IDENTITY();

            INSERT INTO dbo.BookTradeInLine (BookTradeInID, BookID, TradeInValue, Qty, Condition)
            VALUES (@NewID, @BookID, @UnitValue, @Qty, @Condition);

            IF NOT EXISTS (SELECT 1 FROM dbo.Inventory WHERE BookID = @BookID)
                INSERT INTO dbo.Inventory (BookID, InventoryQty, MinimumQty, LastUpdated)
                VALUES (@BookID, 0, 5, SYSDATETIME());

            UPDATE dbo.Inventory
            SET    InventoryQty = InventoryQty + @Qty,
                   LastUpdated  = SYSDATETIME()
            WHERE  BookID = @BookID;

            INSERT INTO dbo.StockChange (InventoryID, ChangeDate, QtyChange, ChangeType)
            SELECT InventoryID, SYSDATETIME(), @Qty, 'TradeIn'
            FROM dbo.Inventory
            WHERE BookID = @BookID;

        COMMIT TRANSACTION;

        SELECT @BookTradeInID = @NewID, @CreditAmount = @Credit;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        EXEC dbo.usp_LogError @ProcedureName = N'dbo.usp_ProcessTradeIn';
        THROW;
    END CATCH;
END;
GO

/* usp_AddBook
   Adds a title to the catalog together with its inventory record and an
   'Initial' stock change, so a book can never exist without stock tracking.
*/
CREATE OR ALTER PROCEDURE dbo.usp_AddBook
    @Title       varchar(200),
    @Author      varchar(100),
    @Genre       varchar(50)  = NULL,
    @Publisher   varchar(100) = NULL,
    @Edition     varchar(20)  = NULL,
    @Volume      varchar(20)  = NULL,
    @ListPrice   decimal(10,2),
    @InitialQty  int = 0,
    @MinimumQty  int = 5,
    @BookID      int OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SET @BookID = NULL;

    DECLARE @NewBookID int, @NewInventoryID int;

    BEGIN TRY
        IF NULLIF(LTRIM(RTRIM(@Title)), '') IS NULL OR NULLIF(LTRIM(RTRIM(@Author)), '') IS NULL
            THROW 50041, 'Title and Author are required.', 1;

        IF @ListPrice IS NULL OR @ListPrice <= 0
            THROW 50042, 'List price must be greater than zero.', 1;

        IF @InitialQty < 0 OR @MinimumQty < 0
            THROW 50043, 'Quantities cannot be negative.', 1;

        IF EXISTS (SELECT 1 FROM dbo.Book
                   WHERE Title = @Title AND Author = @Author
                     AND ISNULL(Edition, '') = ISNULL(@Edition, '')
                     AND ISNULL(Volume, '')  = ISNULL(@Volume, ''))
            THROW 50044, 'This title, author, edition and volume is already in the catalog.', 1;

        BEGIN TRANSACTION;

            INSERT INTO dbo.Book (Title, Author, Edition, Volume, Genre, Publisher, ListPrice)
            VALUES (@Title, @Author, @Edition, @Volume, @Genre, @Publisher, @ListPrice);

            SET @NewBookID = SCOPE_IDENTITY();

            INSERT INTO dbo.Inventory (BookID, InventoryQty, MinimumQty, LastUpdated)
            VALUES (@NewBookID, @InitialQty, @MinimumQty, SYSDATETIME());

            SET @NewInventoryID = SCOPE_IDENTITY();

            IF @InitialQty > 0
                INSERT INTO dbo.StockChange (InventoryID, ChangeDate, QtyChange, ChangeType)
                VALUES (@NewInventoryID, SYSDATETIME(), @InitialQty, 'Initial');

        COMMIT TRANSACTION;

        SET @BookID = @NewBookID;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        EXEC dbo.usp_LogError @ProcedureName = N'dbo.usp_AddBook';
        THROW;
    END CATCH;
END;
GO

PRINT 'BookstoreDB functions, views, triggers and stored procedures created successfully.';
GO
