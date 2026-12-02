/* =====================================================================
   Group 5 - Bookstore Database (BookstoreDB)
   demo_script.sql  -  demonstrates every function, view, trigger and
                       stored procedure, including the error handling.

   Run after all other scripts. It CHANGES DATA (places, cancels and
   receives orders). To get back to the original dataset afterwards, re-run
   create_tables.sql and insert_script.sql, then the other scripts.

   Tip: in SSMS, read the Messages tab alongside the Results grids.
   ===================================================================== */

USE [BookstoreDB];
GO
SET NOCOUNT ON;
GO

/* ---------------------------------------------------------------------
   1. USER-DEFINED FUNCTIONS
   --------------------------------------------------------------------- */
PRINT '=== 1. User-defined functions ===';

SELECT
    dbo.fn_GetCustomerDiscountRate(1, '2026-02-01') AS Customer1_Rate_Feb2026,   -- Basic member  -> 0.00
    dbo.fn_GetCustomerDiscountRate(1, '2026-11-30') AS Customer1_Rate_Nov2026,   -- upgraded to Gold -> 0.10
    dbo.fn_CalculateSalesTax(100.00)                AS Tax_On_100,               -- 8.50
    dbo.fn_GetTradeInValue(1, 'Good')               AS TradeIn_Book1_Good,       -- 40% of 15.99
    dbo.fn_GetTradeInValue(1, 'Mint')               AS TradeIn_BadCondition;     -- NULL

SELECT * FROM dbo.fn_GetLowStockBooks(2) ORDER BY InventoryQty;
SELECT TOP (10) * FROM dbo.fn_GetCustomerPurchaseHistory(1) ORDER BY OrderDate DESC;
GO

/* ---------------------------------------------------------------------
   2. VIEWS
   --------------------------------------------------------------------- */
PRINT '=== 2. Views ===';

SELECT TOP (5) * FROM dbo.vw_SalesDetail ORDER BY OrderDate DESC;
SELECT * FROM dbo.vw_MonthlySalesSummary ORDER BY MonthStart, SalesChannel;
SELECT TOP (10) * FROM dbo.vw_BookPerformance ORDER BY RevenueRank;
SELECT * FROM dbo.vw_InventoryStatus WHERE StockStatus <> 'Healthy' ORDER BY InventoryQty;
SELECT TOP (10) * FROM dbo.vw_CustomerSummary ORDER BY LifetimeSpend DESC;
SELECT * FROM dbo.vw_SupplierPurchaseSummary ORDER BY TotalSpend DESC;
SELECT * FROM dbo.vw_MembershipProgramPerformance ORDER BY MemberNetSales DESC;
GO

/* ---------------------------------------------------------------------
   3. usp_PlaceOrder  (+ trigger trg_OrderLine_ReduceInventory,
                         trigger trg_Order_Audit)
   --------------------------------------------------------------------- */
PRINT '=== 3. usp_PlaceOrder ===';

DECLARE @OrderID int, @FinalAmount decimal(10,2);

SELECT BookID, InventoryQty AS QtyBefore FROM dbo.Inventory WHERE BookID IN (1, 7);

-- 3a. Success: customer 1 (Gold member, 10% off) buys 2 x book 1 and 1 x book 7 at Front Register 1
EXEC dbo.usp_PlaceOrder
     @CustomerID    = 1,
     @PointOfSaleID = 1,
     @OrderLines    = N'[{"BookID":1,"Qty":2},{"BookID":7,"Qty":1}]',
     @PaymentMethod = 'Card',
     @OrderID       = @OrderID     OUTPUT,
     @FinalAmount   = @FinalAmount OUTPUT;

PRINT CONCAT('Placed order ', @OrderID, ' for $', @FinalAmount);

SELECT * FROM dbo.[Order]     WHERE OrderID = @OrderID;
SELECT * FROM dbo.OrderLine   WHERE OrderID = @OrderID;
SELECT * FROM dbo.Payment     WHERE OrderID = @OrderID;
SELECT BookID, InventoryQty AS QtyAfter FROM dbo.Inventory WHERE BookID IN (1, 7);   -- reduced by the trigger
SELECT TOP (2) * FROM dbo.StockChange ORDER BY StockChangeID DESC;                   -- 'Sale' rows from the trigger
SELECT * FROM dbo.OrderAudit  WHERE OrderID = @OrderID;                              -- 'INSERT' row from the audit trigger

-- 3b. Failure: more copies than are in stock. The trigger raises error 50102,
--     the procedure rolls back, logs the error and re-throws it.
DECLARE @OrdersBefore int = (SELECT COUNT(*) FROM dbo.[Order]);
SET @OrderID = NULL;
BEGIN TRY
    EXEC dbo.usp_PlaceOrder 2, 1, N'[{"BookID":3,"Qty":999}]', 'Card', @OrderID OUTPUT, @FinalAmount OUTPUT;
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;
DECLARE @OrdersAfter int = (SELECT COUNT(*) FROM dbo.[Order]);
PRINT CONCAT('Orders before: ', @OrdersBefore, ', after: ', @OrdersAfter,
             ' (unchanged - the order header was rolled back with its lines).');

-- 3c. Failure: validation errors
BEGIN TRY
    EXEC dbo.usp_PlaceOrder 2, NULL, N'[{"BookID":3,"Qty":1}]', 'Cash', @OrderID OUTPUT, @FinalAmount OUTPUT;
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;

BEGIN TRY
    EXEC dbo.usp_PlaceOrder 2, 1, N'not json', 'Card', @OrderID OUTPUT, @FinalAmount OUTPUT;
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;

BEGIN TRY
    EXEC dbo.usp_PlaceOrder 9999, 1, N'[{"BookID":3,"Qty":1}]', 'Card', @OrderID OUTPUT, @FinalAmount OUTPUT;
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;
GO

/* ---------------------------------------------------------------------
   4. Trigger trg_OrderLine_ReduceInventory on a direct INSERT
   --------------------------------------------------------------------- */
PRINT '=== 4. Trigger blocks an order line with no stock behind it ===';

DECLARE @AnyOrder int = (SELECT MAX(OrderID) FROM dbo.[Order]);
BEGIN TRY
    INSERT INTO dbo.OrderLine (OrderID, BookID, Qty, UnitPrice, LineTotal)
    VALUES (@AnyOrder, 5, 500, 20.99, 10495.00);
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;
GO

/* ---------------------------------------------------------------------
   5. usp_CancelOrder
   --------------------------------------------------------------------- */
PRINT '=== 5. usp_CancelOrder ===';

DECLARE @LastOrder int = (SELECT MAX(OrderID) FROM dbo.[Order]);
DECLARE @Refund decimal(10,2), @Units int;

EXEC dbo.usp_CancelOrder @OrderID = @LastOrder, @RefundAmount = @Refund OUTPUT, @UnitsRestocked = @Units OUTPUT;
PRINT CONCAT('Cancelled order ', @LastOrder, ': refunded $', @Refund, ', restocked ', @Units, ' copies');

SELECT OrderID, OrderStatus, UpdatedAt FROM dbo.[Order] WHERE OrderID = @LastOrder;
SELECT * FROM dbo.Payment    WHERE OrderID = @LastOrder;          -- Refunded
SELECT * FROM dbo.OrderAudit WHERE OrderID = @LastOrder;          -- INSERT + UPDATE (Completed -> Cancelled)

BEGIN TRY
    EXEC dbo.usp_CancelOrder @LastOrder, @Refund OUTPUT, @Units OUTPUT;   -- second time
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;
GO

/* ---------------------------------------------------------------------
   6. usp_ReceivePurchaseOrder
   --------------------------------------------------------------------- */
PRINT '=== 6. usp_ReceivePurchaseOrder ===';

DECLARE @PO int = (SELECT MIN(PurchaseOrderID) FROM dbo.PurchaseOrder WHERE Status = 'Pending');
DECLARE @Lines int, @UnitsIn int;

SELECT pol.BookID, i.InventoryQty AS QtyBefore, pol.Qty AS QtyArriving
FROM dbo.PurchaseOrderLine pol JOIN dbo.Inventory i ON i.BookID = pol.BookID
WHERE pol.PurchaseOrderID = @PO;

EXEC dbo.usp_ReceivePurchaseOrder @PurchaseOrderID = @PO, @LinesReceived = @Lines OUTPUT, @UnitsReceived = @UnitsIn OUTPUT;
PRINT CONCAT('Received PO ', @PO, ': ', @Lines, ' line(s), ', @UnitsIn, ' unit(s)');

SELECT pol.BookID, i.InventoryQty AS QtyAfter
FROM dbo.PurchaseOrderLine pol JOIN dbo.Inventory i ON i.BookID = pol.BookID
WHERE pol.PurchaseOrderID = @PO;

BEGIN TRY
    EXEC dbo.usp_ReceivePurchaseOrder @PO, @Lines OUTPUT, @UnitsIn OUTPUT;   -- already received
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;
GO

/* ---------------------------------------------------------------------
   7. usp_ProcessTradeIn
   --------------------------------------------------------------------- */
PRINT '=== 7. usp_ProcessTradeIn ===';

DECLARE @TradeInID int, @Credit decimal(10,2);

EXEC dbo.usp_ProcessTradeIn
     @CustomerID = 3, @EmployeeID = 3, @BookID = 9, @Qty = 2, @Condition = 'Good',
     @BookTradeInID = @TradeInID OUTPUT, @CreditAmount = @Credit OUTPUT;
PRINT CONCAT('Trade-in ', @TradeInID, ': store credit $', @Credit);

SELECT * FROM dbo.BookTradeIn     WHERE BookTradeInID = @TradeInID;
SELECT * FROM dbo.BookTradeInLine WHERE BookTradeInID = @TradeInID;

BEGIN TRY
    EXEC dbo.usp_ProcessTradeIn 3, 11, 9, 1, 'Good', @TradeInID OUTPUT, @Credit OUTPUT;   -- employee 11 is terminated
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;

BEGIN TRY
    EXEC dbo.usp_ProcessTradeIn 3, 3, 9, 1, 'Mint', @TradeInID OUTPUT, @Credit OUTPUT;   -- invalid condition
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;
GO

/* ---------------------------------------------------------------------
   8. usp_AddBook
   --------------------------------------------------------------------- */
PRINT '=== 8. usp_AddBook ===';

DECLARE @NewBook int;

EXEC dbo.usp_AddBook
     @Title = 'The Harbor Almanac', @Author = 'June Calder', @Genre = 'Non-Fiction',
     @Publisher = 'Hachette', @ListPrice = 19.99, @InitialQty = 12, @MinimumQty = 4,
     @BookID = @NewBook OUTPUT;
PRINT CONCAT('Added BookID ', @NewBook);

SELECT b.*, i.InventoryQty, i.MinimumQty
FROM dbo.Book b JOIN dbo.Inventory i ON i.BookID = b.BookID
WHERE b.BookID = @NewBook;

BEGIN TRY
    EXEC dbo.usp_AddBook @Title = 'The Harbor Almanac', @Author = 'June Calder', @ListPrice = 19.99,
                         @BookID = @NewBook OUTPUT;   -- duplicate
END TRY
BEGIN CATCH
    PRINT CONCAT('Expected error ', ERROR_NUMBER(), ': ', ERROR_MESSAGE());
END CATCH;
GO

/* ---------------------------------------------------------------------
   9. Error log and audit trail
   --------------------------------------------------------------------- */
PRINT '=== 9. dbo.ErrorLog and dbo.OrderAudit ===';

SELECT * FROM dbo.ErrorLog   ORDER BY ErrorLogID;
SELECT * FROM dbo.OrderAudit ORDER BY OrderAuditID;
GO
