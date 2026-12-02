/* =====================================================================
   Group 5 - Bookstore Database (BookstoreDB)
   indexes_script.sql  -  non-clustered indexes for performance

   Every primary key already has a clustered index, and Email_UQ / BookID_UQ
   have unique indexes. SQL Server does NOT index foreign keys automatically,
   so the indexes below cover the foreign-key joins and the filters used by
   the views and stored procedures in psm_script.sql.

   INCLUDE columns make an index "covering": the query reads everything it
   needs from the index and never touches the base table.

   Re-runnable: each index is dropped first if it already exists.
   ===================================================================== */

USE [BookstoreDB];
GO

-- 1. Orders by customer: vw_CustomerSummary, fn_GetCustomerPurchaseHistory,
--    and the Order -> Customer foreign-key join.
DROP INDEX IF EXISTS IX_Order_CustomerID ON dbo.[Order];
CREATE NONCLUSTERED INDEX IX_Order_CustomerID
    ON dbo.[Order] (CustomerID)
    INCLUDE (OrderDate, OrderStatus, FinalAmount);
GO

-- 2. Orders by date: monthly / date-range reporting (vw_MonthlySalesSummary,
--    Power BI date filters) and MAX(OrderDate) used by the inventory and
--    customer views.
DROP INDEX IF EXISTS IX_Order_OrderDate ON dbo.[Order];
CREATE NONCLUSTERED INDEX IX_Order_OrderDate
    ON dbo.[Order] (OrderDate)
    INCLUDE (CustomerID, PointOfSaleID, OrderStatus, OrderTotalAmount, DiscountAmount, TaxAmount, FinalAmount);
GO

-- 3. Filtered index: the fulfilment queue of open online orders. Only rows
--    with OrderStatus = 'Processing' are stored, so it stays tiny.
DROP INDEX IF EXISTS IX_Order_Processing ON dbo.[Order];
CREATE NONCLUSTERED INDEX IX_Order_Processing
    ON dbo.[Order] (OrderDate)
    INCLUDE (CustomerID, FinalAmount)
    WHERE OrderStatus = 'Processing';
GO

-- 4. Lines of an order: every sales view joins OrderLine to [Order];
--    usp_CancelOrder reads the lines of one order.
DROP INDEX IF EXISTS IX_OrderLine_OrderID ON dbo.OrderLine;
CREATE NONCLUSTERED INDEX IX_OrderLine_OrderID
    ON dbo.OrderLine (OrderID)
    INCLUDE (BookID, Qty, UnitPrice, LineTotal);
GO

-- 5. Sales of a book: vw_BookPerformance and the 90-day sales in
--    vw_InventoryStatus.
DROP INDEX IF EXISTS IX_OrderLine_BookID ON dbo.OrderLine;
CREATE NONCLUSTERED INDEX IX_OrderLine_BookID
    ON dbo.OrderLine (BookID)
    INCLUDE (OrderID, Qty, LineTotal);
GO

-- 6. Payment of an order: vw_SalesDetail (payment method) and
--    usp_CancelOrder (refund).
DROP INDEX IF EXISTS IX_Payment_OrderID ON dbo.Payment;
CREATE NONCLUSTERED INDEX IX_Payment_OrderID
    ON dbo.Payment (OrderID)
    INCLUDE (PaymentMethod, PaymentStatus, AmountPaid);
GO

-- 7. Active membership lookup: fn_GetCustomerDiscountRate (called for every
--    new order) and the "membership at purchase" lookups in the views.
DROP INDEX IF EXISTS IX_Enrollment_CustomerID ON dbo.Enrollment;
CREATE NONCLUSTERED INDEX IX_Enrollment_CustomerID
    ON dbo.Enrollment (CustomerID, StartDate)
    INCLUDE (EndDate, MembershipProgramID);
GO

-- 8. Stock history of a book in date order (time-series analysis, last
--    restock date in vw_InventoryStatus).
DROP INDEX IF EXISTS IX_StockChange_InventoryID_ChangeDate ON dbo.StockChange;
CREATE NONCLUSTERED INDEX IX_StockChange_InventoryID_ChangeDate
    ON dbo.StockChange (InventoryID, ChangeDate)
    INCLUDE (QtyChange, ChangeType);
GO

-- 9. Quantity on order per book: fn_GetLowStockBooks and vw_InventoryStatus.
DROP INDEX IF EXISTS IX_PurchaseOrderLine_BookID ON dbo.PurchaseOrderLine;
CREATE NONCLUSTERED INDEX IX_PurchaseOrderLine_BookID
    ON dbo.PurchaseOrderLine (BookID)
    INCLUDE (PurchaseOrderID, Qty);
GO

-- 10. Lines of a purchase order: usp_ReceivePurchaseOrder and
--     vw_SupplierPurchaseSummary.
DROP INDEX IF EXISTS IX_PurchaseOrderLine_PurchaseOrderID ON dbo.PurchaseOrderLine;
CREATE NONCLUSTERED INDEX IX_PurchaseOrderLine_PurchaseOrderID
    ON dbo.PurchaseOrderLine (PurchaseOrderID)
    INCLUDE (BookID, Qty, LineTotal);
GO

-- 11. Customer lookup by name at the register / in the GUI search box.
DROP INDEX IF EXISTS IX_Customer_LastName_FirstName ON dbo.Customer;
CREATE NONCLUSTERED INDEX IX_Customer_LastName_FirstName
    ON dbo.Customer (LastName, FirstName)
    INCLUDE (Email, City);
GO

-- Verify: list the non-clustered indexes created above
SELECT
    OBJECT_NAME(i.object_id)                                   AS TableName,
    i.name                                                     AS IndexName,
    STRING_AGG(CASE WHEN ic.is_included_column = 0 THEN c.name END, ', ')
        WITHIN GROUP (ORDER BY ic.key_ordinal)                 AS KeyColumns,
    STRING_AGG(CASE WHEN ic.is_included_column = 1 THEN c.name END, ', ')
                                                               AS IncludedColumns,
    i.filter_definition                                        AS FilterDefinition
FROM sys.indexes i
JOIN sys.tables t         ON t.object_id = i.object_id AND t.is_ms_shipped = 0
JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
JOIN sys.columns c        ON c.object_id = ic.object_id AND c.column_id = ic.column_id
WHERE i.type_desc = 'NONCLUSTERED'
  AND i.name LIKE 'IX[_]%'
GROUP BY i.object_id, i.name, i.filter_definition
ORDER BY TableName, IndexName;
GO

/* Example: see an index being used
   In SSMS turn on "Include Actual Execution Plan" (Ctrl+M) and run:

       SELECT OrderID, OrderDate, FinalAmount
       FROM dbo.[Order]
       WHERE CustomerID = 19;

   The plan shows an Index Seek on IX_Order_CustomerID instead of a
   Clustered Index Scan of the whole Order table.
*/

PRINT 'BookstoreDB non-clustered indexes created successfully.';
GO
