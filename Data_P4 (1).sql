
USE [BookstoreDB];
GO

-- MembershipProgram

INSERT INTO dbo.MembershipProgram (ProgramName, PerksDescription) VALUES
('Basic', 'Free standard shipping on all orders'),
('Silver', '5% discount on new releases'),
('Gold', '10% discount plus early access to events'),
('Platinum', '15% discount, free shipping, and VIP event invitations'),
('Student', '10% discount with valid student ID'),
('Senior', '10% discount for members aged 65 and over'),
('Family', 'Shared discount across up to four linked accounts'),
('Educator', '15% discount for verified teachers and professors'),
('Book Club Elite', 'Monthly curated book plus a 20% discount'),
('Corporate', 'Bulk order discounts for business accounts');
GO

-- Supplier

INSERT INTO dbo.Supplier (SupplierName, ActiveFlag, RelationshipType, ContactEmail, ContactPhone) VALUES
('Penguin Random House Distribution', 1, 'Primary', 'orders@prhdist.com', '212-555-0101'),
('HarperCollins Wholesale', 1, 'Primary', 'wholesale@harpercollins.com', '212-555-0102'),
('Ingram Book Company', 1, 'Distributor', 'support@ingrambook.com', '615-555-0103'),
('Simon and Schuster Supply', 1, 'Primary', 'supply@simonschuster.com', '212-555-0104'),
('Macmillan Distribution', 1, 'Primary', 'orders@macmillan.com', '646-555-0105'),
('Used Books Exchange Co-op', 1, 'Secondary', 'info@usedbooksco.com', '617-555-0106'),
('Hachette Book Group Supply', 1, 'Primary', 'supply@hachette.com', '212-555-0107'),
('Small Press Distribution', 1, 'Secondary', 'orders@spdbooks.org', '510-555-0108'),
('Scholastic Wholesale', 1, 'Primary', 'wholesale@scholastic.com', '212-555-0109'),
('Independent Publishers Alliance', 0, 'Secondary', 'contact@ipalliance.com', '312-555-0110');
GO


-- Customer

INSERT INTO dbo.Customer (FirstName, MiddleName, LastName, Street, City, State, ZipCode, PhoneNumber, Email) VALUES
('Emily', 'A', 'Carter', '12 Boylston St', 'Boston', 'MA', '02116', '617-555-0201', 'emily.carter@email.com'),
('Noah', NULL, 'Patel', '88 Huntington Ave', 'Boston', 'MA', '02115', '617-555-0202', 'noah.patel@email.com'),
('Sofia', 'M', 'Gomez', '210 Tremont St', 'Boston', 'MA', '02111', '617-555-0203', 'sofia.gomez@email.com'),
('Liam', 'J', 'Nguyen', '45 Newbury St', 'Boston', 'MA', '02116', '617-555-0204', 'liam.nguyen@email.com'),
('Ava', NULL, 'Robinson', '300 Mass Ave', 'Cambridge', 'MA', '02139', '617-555-0205', 'ava.robinson@email.com'),
('Mason', 'K', 'Lee', '77 Summer St', 'Boston', 'MA', '02110', '617-555-0206', 'mason.lee@email.com'),
('Isabella', NULL, 'Martinez', '22 Beacon St', 'Boston', 'MA', '02108', '617-555-0207', 'isabella.martinez@email.com'),
('Ethan', 'R', 'Brooks', '150 Harvard St', 'Brookline', 'MA', '02446', '617-555-0208', 'ethan.brooks@email.com'),
('Mia', NULL, 'Johnson', '5 Commonwealth Ave', 'Boston', 'MA', '02116', '617-555-0209', 'mia.johnson@email.com'),
('Lucas', 'T', 'Kim', '60 State St', 'Boston', 'MA', '02109', '617-555-0210', 'lucas.kim@email.com'),
('Charlotte', NULL, 'Davis', '19 Charles St', 'Boston', 'MA', '02114', '617-555-0211', 'charlotte.davis@email.com'),
('Benjamin', 'P', 'Wilson', '400 Albany St', 'Boston', 'MA', '02118', '617-555-0212', 'benjamin.wilson@email.com'),
('Amelia', NULL, 'Clark', '85 Main St', 'Cambridge', 'MA', '02142', '617-555-0213', 'amelia.clark@email.com'),
('James', 'Q', 'Anderson', '10 Park Plaza', 'Boston', 'MA', '02116', '617-555-0214', 'james.anderson@email.com'),
('Harper', NULL, 'Thompson', '500 Commonwealth Ave', 'Boston', 'MA', '02215', '617-555-0215', 'harper.thompson@email.com');
GO


-- PointOfSale

INSERT INTO dbo.PointOfSale (TerminalNumber, TerminalStatus, SoftwareVersion, Location) VALUES
('POS-001', 'Active', 'v3.2.1', 'Front Register 1'),
('POS-002', 'Active', 'v3.2.1', 'Front Register 2'),
('POS-003', 'Active', 'v3.2.0', 'Back Counter'),
('POS-004', 'Inactive', 'v3.1.0', 'Storage Room (retired)'),
('POS-005', 'Active', 'v3.2.1', 'Cafe Counter'),
('POS-006', 'Active', 'v3.2.1', 'Front Register 3'),
('POS-007', 'Maintenance', 'v3.2.0', 'Front Register 4'),
('POS-008', 'Active', 'v3.2.1', 'Mobile Terminal 1'),
('POS-009', 'Active', 'v3.2.1', 'Mobile Terminal 2'),
('POS-010', 'Active', 'v3.2.1', 'Event Kiosk');
GO


-- Shift

INSERT INTO dbo.Shift (Hours, DaysOfWeek) VALUES
('9AM-5PM', 'Monday'),
('9AM-5PM', 'Tuesday'),
('9AM-5PM', 'Wednesday'),
('9AM-5PM', 'Thursday'),
('9AM-5PM', 'Friday'),
('10AM-6PM', 'Saturday'),
('11AM-4PM', 'Sunday'),
('5PM-9PM', 'Monday'),
('5PM-9PM', 'Wednesday'),
('12PM-8PM', 'Saturday');
GO


-- Employee

INSERT INTO dbo.Employee (FirstName, MiddleName, LastName, Title, StartDate, EndDate, Wage, EmploymentStatus) VALUES
('Dana', NULL, 'Whitfield', 'Store Manager', '2023-02-01', NULL, 32.50, 'Active'),
('Marcus', 'L', 'Oliveira', 'Assistant Manager', '2023-03-15', NULL, 26.00, 'Active'),
('Priya', NULL, 'Nair', 'Senior Associate', '2024-01-10', NULL, 19.50, 'Active'),
('Jordan', 'T', 'Kim', 'Associate', '2024-04-22', NULL, 17.25, 'Active'),
('Luis', NULL, 'Fernandez', 'Associate', '2024-06-01', NULL, 17.25, 'Active'),
('Ava', NULL, 'Thompson', 'Associate', '2024-07-19', NULL, 17.25, 'Active'),
('Grace', NULL, 'Park', 'Cashier', '2024-08-10', NULL, 16.50, 'Active'),
('Henry', 'M', 'Boateng', 'Cashier', '2024-09-05', NULL, 16.50, 'Active'),
('Olivia', NULL, 'Santos', 'Inventory Clerk', '2024-05-12', NULL, 18.00, 'Active'),
('Daniel', 'R', 'Osei', 'Inventory Clerk', '2024-10-01', NULL, 18.00, 'Active'),
('Zoe', NULL, 'Bennett', 'Former Associate', '2023-05-01', '2025-01-15', 17.00, 'Terminated'),
('Caleb', 'J', 'Morales', 'Supervisor', '2023-09-01', NULL, 24.00, 'Active');
GO


-- Book

INSERT INTO dbo.Book (Title, Author, Edition, Volume, Genre, Publisher) VALUES
('The Silent Orchard', 'Rina Hale', '1st', NULL, 'Fiction', 'Penguin Random House'),
('Midnight in Lisbon', 'Thomas Oduya', '2nd', NULL, 'Mystery', 'HarperCollins'),
('The Algorithm of Us', 'Dana Park', '1st', NULL, 'Sci-Fi', 'Macmillan'),
('Harbor Lights', 'Evelyn Cross', '1st', NULL, 'Romance', 'Simon and Schuster'),
('A Thousand Quiet Mornings', 'Noor Siddiqui', '3rd', NULL, 'Non-Fiction', 'Hachette'),
('The Cartographer''s Daughter', 'Felix Grant', '1st', NULL, 'Historical Fiction', 'Penguin Random House'),
('Signal and Noise', 'Anya Volkov', '1st', NULL, 'Thriller', 'HarperCollins'),
('The Last Bookshop', 'Clara Jennings', '2nd', NULL, 'Fiction', 'Macmillan'),
('Echoes of Avalon', 'Rowan Blake', '1st', 'Vol. 1', 'Fantasy', 'Scholastic'),
('The Paper Kingdom', 'Mei Lin Zhao', '1st', NULL, 'Fantasy', 'Scholastic'),
('Salt and Starlight', 'Diego Marin', '1st', NULL, 'Poetry', 'Small Press Distribution'),
('The Longest Winter', 'Greta Johansson', '1st', NULL, 'Historical Fiction', 'Hachette'),
('Clockwork Hearts', 'Priya Deshmukh', '1st', 'Vol. 2', 'Sci-Fi', 'Macmillan'),
('Wild Orchid Country', 'Samuel Okoro', '1st', NULL, 'Biography', 'HarperCollins'),
('Beneath the Amber Sky', 'Lucia Ferraro', '1st', NULL, 'Fiction', 'Penguin Random House');
GO


-- Enrollment (CustomerID 1-10, MembershipProgramID 1-10)

INSERT INTO dbo.Enrollment (CustomerID, MembershipProgramID, StartDate, EndDate) VALUES
(1, 1, '2025-01-10', NULL),
(2, 2, '2025-02-14', NULL),
(3, 3, '2025-03-01', NULL),
(4, 1, '2025-03-20', NULL),
(5, 4, '2024-11-05', NULL),
(6, 2, '2025-04-12', NULL),
(7, 5, '2025-05-01', NULL),
(8, 3, '2025-01-22', NULL),
(9, 6, '2025-06-15', NULL),
(10, 1, '2025-07-01', NULL);
GO


-- CustomerPreference

INSERT INTO dbo.CustomerPreference (CustomerID, PreferenceType, PreferenceValue) VALUES
(1, 'Genre', 'Mystery'),
(2, 'Genre', 'Sci-Fi'),
(3, 'Format', 'Hardcover'),
(4, 'Genre', 'Fantasy'),
(5, 'Format', 'Paperback'),
(6, 'Genre', 'Romance'),
(7, 'Author', 'Rowan Blake'),
(8, 'Genre', 'Non-Fiction'),
(9, 'Format', 'Audiobook'),
(10, 'Genre', 'Historical Fiction');
GO


-- PurchaseOrder (SupplierID 1-10, EmployeeID 1-12)

INSERT INTO dbo.PurchaseOrder (SupplierID, EmployeeID, OrderDate, TotalCost, Status) VALUES
(1, 1, '2026-09-01', 1250.00, 'Received'),
(2, 2, '2026-09-05', 980.50, 'Received'),
(3, 3, '2026-09-10', 2100.00, 'Received'),
(4, 4, '2026-09-15', 750.00, 'Pending'),
(5, 5, '2026-09-20', 1600.75, 'Received'),
(6, 6, '2026-09-25', 430.00, 'Received'),
(1, 1, '2026-10-01', 1980.00, 'Pending'),
(2, 2, '2026-10-05', 860.25, 'Received'),
(9, 9, '2026-10-10', 1340.00, 'Received'),
(3, 3, '2026-10-15', 2250.50, 'Pending');
GO


-- [Order] (CustomerID 1-15, PointOfSaleID 1-10 or NULL for online)

INSERT INTO dbo.[Order] (CustomerID, PointOfSaleID, OrderDate, OrderStatus, OrderTotalAmount, TaxAmount, DiscountAmount, FinalAmount) VALUES
(1, 1, '2026-10-01', 'Completed', 45.98, 3.91, 0, 49.89),
(2, NULL, '2026-10-02', 'Completed', 22.99, 1.95, 0, 24.94),
(3, 3, '2026-10-03', 'Completed', 67.50, 5.74, 5.00, 68.24),
(4, 1, '2026-10-04', 'Completed', 15.99, 1.36, 0, 17.35),
(5, NULL, '2026-10-05', 'Completed', 33.98, 2.89, 0, 36.87),
(6, 2, '2026-10-06', 'Completed', 89.97, 7.65, 10.00, 87.62),
(7, 5, '2026-10-07', 'Completed', 12.99, 1.10, 0, 14.09),
(8, NULL, '2026-10-08', 'Processing', 55.98, 4.76, 0, 60.74),
(9, 6, '2026-10-09', 'Completed', 28.99, 2.46, 0, 31.45),
(10, 1, '2026-10-10', 'Completed', 41.98, 3.57, 0, 45.55),
(11, NULL, '2026-10-11', 'Completed', 19.99, 1.70, 0, 21.69),
(12, 8, '2026-10-12', 'Completed', 76.97, 6.54, 5.00, 78.51);
GO


-- BookTradeIn (CustomerID 1-15, EmployeeID 1-12)

INSERT INTO dbo.BookTradeIn (CustomerID, EmployeeID, TotalTradeInAmount, Status, CreatedAt) VALUES
(1, 3, 15.00, 'Completed', '2026-09-01'),
(2, 4, 8.50, 'Completed', '2026-09-05'),
(3, 3, 22.00, 'Completed', '2026-09-10'),
(4, 9, 5.00, 'Completed', '2026-09-12'),
(5, 5, 30.00, 'Completed', '2026-09-15'),
(6, 3, 12.50, 'Completed', '2026-09-18'),
(7, 4, 18.00, 'Completed', '2026-09-20'),
(8, 9, 9.00, 'Pending', '2026-09-22'),
(9, 5, 27.50, 'Completed', '2026-09-25'),
(10, 3, 14.00, 'Completed', '2026-09-28');
GO


-- ShiftAssignment (EmployeeID 1-12, ShiftID 1-10)

INSERT INTO dbo.ShiftAssignment (EmployeeID, ShiftID) VALUES
(1, 1),
(2, 1),
(3, 2),
(4, 3),
(5, 4),
(6, 5),
(7, 6),
(8, 7),
(9, 2),
(10, 3),
(12, 8),
(3, 9);
GO


-- Inventory (one row per Book, BookID 1-15)

INSERT INTO dbo.Inventory (BookID, InventoryQty, MinimumQty) VALUES
(1, 25, 5),
(2, 18, 5),
(3, 12, 5),
(4, 30, 5),
(5, 20, 5),
(6, 8, 5),
(7, 15, 5),
(8, 22, 5),
(9, 10, 5),
(10, 17, 5),
(11, 6, 3),
(12, 19, 5),
(13, 11, 5),
(14, 9, 5),
(15, 14, 5);
GO


-- PurchaseOrderLine (PurchaseOrderID 1-10, BookID 1-15)

INSERT INTO dbo.PurchaseOrderLine (PurchaseOrderID, BookID, Qty, UnitCost, LineTotal) VALUES
(1, 1, 20, 12.50, 250.00),
(1, 2, 15, 13.00, 195.00),
(2, 3, 25, 14.00, 350.00),
(3, 4, 30, 10.50, 315.00),
(3, 5, 10, 15.00, 150.00),
(4, 6, 20, 11.00, 220.00),
(5, 7, 18, 16.00, 288.00),
(5, 8, 12, 13.50, 162.00),
(6, 9, 15, 9.00, 135.00),
(7, 10, 22, 14.50, 319.00),
(7, 11, 10, 20.00, 200.00),
(8, 12, 16, 12.00, 192.00),
(9, 13, 14, 15.50, 217.00),
(9, 14, 12, 13.00, 156.00),
(10, 15, 17, 14.00, 238.00);
GO


-- Payment (one row per Order, OrderID 1-12)

INSERT INTO dbo.Payment (OrderID, PaymentMethod, PaymentStatus, AmountPaid) VALUES
(1, 'Card', 'Completed', 49.89),
(2, 'PayPal', 'Completed', 24.94),
(3, 'Card', 'Completed', 68.24),
(4, 'Card', 'Completed', 17.35),
(5, 'PayPal', 'Completed', 36.87),
(6, 'Card', 'Completed', 87.62),
(7, 'Cash', 'Completed', 14.09),
(8, 'PayPal', 'Pending', 60.74),
(9, 'Card', 'Completed', 31.45),
(10, 'Card', 'Completed', 45.55),
(11, 'PayPal', 'Completed', 21.69),
(12, 'Card', 'Completed', 78.51);
GO


-- OrderLine (OrderID 1-12, BookID 1-15)

INSERT INTO dbo.OrderLine (OrderID, BookID, Qty, UnitPrice, LineTotal) VALUES
(1, 1, 2, 15.99, 31.98),
(1, 7, 1, 12.99, 12.99),
(2, 3, 1, 22.99, 22.99),
(3, 4, 2, 15.99, 31.98),
(3, 9, 1, 17.99, 17.99),
(3, 2, 1, 17.53, 17.53),
(4, 6, 1, 15.99, 15.99),
(5, 8, 1, 16.99, 16.99),
(5, 13, 1, 16.99, 16.99),
(6, 1, 3, 15.99, 47.97),
(6, 5, 2, 20.99, 41.98),
(7, 11, 1, 12.99, 12.99),
(8, 10, 2, 15.99, 31.98),
(8, 14, 1, 23.99, 23.99),
(9, 15, 1, 16.99, 16.99),
(9, 2, 1, 11.99, 11.99),
(10, 3, 1, 22.99, 22.99),
(10, 6, 1, 18.99, 18.99),
(11, 9, 1, 17.99, 17.99),
(12, 12, 2, 19.99, 39.98);
GO


-- BookTradeInLine (BookTradeInID 1-10, BookID 1-15)

INSERT INTO dbo.BookTradeInLine (BookTradeInID, BookID, TradeInValue, Qty, Condition) VALUES
(1, 3, 7.50, 1, 'Good'),
(1, 8, 7.50, 1, 'Fair'),
(2, 1, 8.50, 1, 'Good'),
(3, 5, 11.00, 1, 'Good'),
(3, 9, 11.00, 1, 'Fair'),
(4, 2, 5.00, 1, 'Fair'),
(5, 6, 15.00, 1, 'Good'),
(5, 10, 15.00, 1, 'Good'),
(6, 12, 12.50, 1, 'Good'),
(7, 4, 18.00, 1, 'Good'),
(8, 14, 9.00, 1, 'Fair'),
(9, 7, 27.50, 1, 'Good');
GO


-- StockChange (InventoryID 1-15)

INSERT INTO dbo.StockChange (InventoryID, QtyChange, ChangeType) VALUES
(1, 20, 'Restock'),
(2, 15, 'Restock'),
(3, -3, 'Sale'),
(4, 30, 'Restock'),
(5, -2, 'Sale'),
(6, 8, 'Restock'),
(7, -1, 'Sale'),
(8, 22, 'Restock'),
(9, -4, 'Sale'),
(10, 17, 'Restock'),
(11, -1, 'Sale'),
(12, 19, 'Restock'),
(13, -2, 'Sale'),
(14, 9, 'Restock'),
(15, -3, 'Sale');
GO

PRINT 'BookstoreDB seed data inserted successfully.';
GO
