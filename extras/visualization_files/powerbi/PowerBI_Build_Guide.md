# Power BI build guide: Bookstore Operations Dashboard

**The dashboard is already built.** You don't need this guide to use it:

| File | Use |
|---|---|
| `Bookstore_Dashboard.pbix` | The finished report with data included. Opens in Power BI Desktop with no database needed. |
| `Bookstore_Dashboard.pdf` | Power BI's own PDF export of the three pages. |
| `screenshots/` | PNGs of those pages; `report/build_report.py` puts them in `visualization_report.pdf`. |
| `measures.dax`, `bookstore_theme.json` | Measures and theme, for the manual build below. |

The editable source of the `.pbix` (a Power BI Project generated from the database) is kept outside the
submission, in the repository's `extras/powerbi_project/` folder.

The rest of this guide builds a similar dashboard **by hand** in Power BI Desktop, for anyone who wants to
learn the steps or rebuild it from scratch (about 30–45 minutes).

Before you start, run the SQL scripts in order (create_tables, insert_script, psm_script,
indexes_script, encryption_script) so the views exist. If you can't reach the database, use the CSV
files in `../data` instead. They hold the same views, so the steps below work unchanged (Get data > Text/CSV).

---

## 1. Load the reporting views

1. **Home > Get data > SQL Server**.
   - Server: `localhost` (or `localhost\SQLEXPRESS`, whatever your instance is called)
   - Database: `BookstoreDB`
   - Data connectivity mode: **Import**
2. Sign in with **Windows** credentials (use the current user). If asked about encryption, choose to connect without it, since this is a local server.
3. In the Navigator, tick these views and click **Transform Data**:
   - `vw_SalesDetail` (the fact table, one row per order line)
   - `vw_CustomerSummary`
   - `vw_InventoryStatus`
   - `vw_BookPerformance`
   - `vw_SupplierPurchaseSummary`
   - `vw_MonthlySalesSummary`
   - `vw_MembershipProgramPerformance`
4. In Power Query, **rename each query to drop the `dbo ` prefix** (for example `dbo vw_SalesDetail` becomes
   `vw_SalesDetail`). The measures in `measures.dax` use these names.
5. In `vw_SalesDetail`, set `OrderDay` and `OrderMonth` to type **Date**. Click **Close & Apply**.

Do not import `vw_CustomerContact` or `vw_EmployeePayroll`. They decrypt personal data and the dashboard does not need them.

## 2. Model

1. **Modeling > New table**, paste the `Date` table from `measures.dax`.
   - **Table tools > Mark as date table**, column `Date`.
   - Select `Date[Month]` > **Column tools > Sort by column > Month Number**.
2. **Model view**: create these relationships (all single direction, many-to-one from `vw_SalesDetail`):

   | From (many) | To (one) |
   |---|---|
   | `vw_SalesDetail[OrderDay]` | `Date[Date]` |
   | `vw_SalesDetail[CustomerID]` | `vw_CustomerSummary[CustomerID]` |
   | `vw_SalesDetail[BookID]` | `vw_BookPerformance[BookID]` |
   | `vw_SalesDetail[BookID]` | `vw_InventoryStatus[BookID]` |

   Delete any relationship Power BI auto-detected that is not in this list.
   `vw_SupplierPurchaseSummary`, `vw_MonthlySalesSummary` and `vw_MembershipProgramPerformance` stay unrelated (they are already summaries).
3. **Modeling > New measure** for each measure in `measures.dax` (paste one block at a time).
   Format: `Net Sales`, `Gross Sales`, `Member Discounts`, `Avg Order Value`, `Inventory Retail Value`,
   `Purchase Spend` as **Currency**; `Online Share`, `Net Sales MoM %`, `VIP Spend Share` as **Percentage**.

## 3. Theme

**View > Themes > Browse for themes** and choose `bookstore_theme.json`. Series 1 is blue (in-store), series 2 is orange (online).

## 4. Page 1: Overview

Canvas: 16:9. Title text box: **Bookstore Operations Dashboard**.

| # | Visual | Fields | Settings |
|---|---|---|---|
| 1 | **Slicers** (top row) | `Date[Month Start]` (Between), `vw_SalesDetail[SalesChannel]` (Tile), `vw_SalesDetail[Genre]` (Dropdown) | One row across the top. They filter every visual on the page |
| 2 | **Card** ×5 | `[Net Sales]`, `[Orders]`, `[Avg Order Value]`, `[Active Customers]`, `[Titles To Reorder]` | Net Sales first and largest. Display units: Auto |
| 3 | **Stacked column chart**: Net sales by month and channel | X: `Date[Month Start]` (hierarchy off, type Categorical) · Y: `[Net Sales]` · Legend: `SalesChannel` | Data labels: off; turn on **Total labels** only. Gridlines light |
| 4 | **Clustered bar chart**: Net sales by genre | Y: `Genre` · X: `[Net Sales]` | Sort descending by Net Sales; data labels on; one color |
| 5 | **100% stacked bar**: Titles by stock status | Legend: `vw_InventoryStatus[StockStatus]` · X: Count of `BookID` (from vw_InventoryStatus) | Colors: Healthy `#0aac23`, Low `#fbb315`, Reorder Now `#dc3c3d` |
| 6 | **Clustered bar chart**: Avg order value by membership | Y: `MembershipAtPurchase` · X: `[Avg Order Value]` | Filter: `[Orders]` ≥ 10. Color *No Membership* blue, the rest gray `#c9ced6` (Format > Bars > Colors > show all) |

## 5. Page 2: Products & inventory

| Visual | Fields | Settings |
|---|---|---|
| **Bar chart**: Top 10 titles | Y: `vw_SalesDetail[Title]` · X: `[Net Sales]` | Filters pane: Title > Top N = 10 by Net Sales |
| **Table**: Reorder list | `vw_InventoryStatus`: Title, StockStatus, InventoryQty, MinimumQty, QtyOnOrder, UnitsSoldLast90Days, DaysOfCover | Filter StockStatus ≠ Healthy. Conditional formatting > Icons on StockStatus |
| **Bar chart**: Purchase spend by supplier | `vw_SupplierPurchaseSummary`: SupplierName, TotalSpend | Sort descending |
| **Cards** | `[Inventory Retail Value]`, `[Units In Stock]`, `[Pending Purchase Orders]` | |

## 6. Page 3: Customers & membership

| Visual | Fields | Settings |
|---|---|---|
| **100% stacked bar**: Spend by segment | Legend: `vw_CustomerSummary[CustomerSegment]` · X: Sum of `LifetimeSpend` | Order VIP, Regular, Occasional; blues dark to light |
| **Table**: Membership programs | `vw_MembershipProgramPerformance`: ProgramName, DiscountRate, ActiveMembers, MemberOrders, MemberNetSales, AvgOrderValue, DiscountsGiven | Sort by MemberNetSales |
| **Table**: Top customers | `vw_CustomerSummary`: CustomerName, CurrentMembership, OrderCount, LifetimeSpend, LastOrderDate | Top N = 10 by LifetimeSpend |
| **Cards** | `[Registered Customers]`, `[Active Customers]`, `[VIP Spend Share]` | |

## 7. Save, refresh, add to the report

1. **Save as** `Bookstore_Dashboard.pbix` in this folder.
2. After any data change, run **Home > Refresh**.
3. Screenshot each page (Win+Shift+S, or **File > Export > Export to PDF** and then screenshot) and save them as
   `screenshots/01_Overview.png`, `screenshots/02_Products_and_Inventory.png`,
   `screenshots/03_Customers_and_Membership.png`.
4. Rebuild the report so it uses the Power BI pages as its dashboard section:
   ```
   cd ../report
   pip install -r requirements.txt
   python build_report.py
   ```
   This regenerates `P5/visualization_report.pdf`.

## Check your numbers

With the unmodified dataset (fresh run of all scripts, demo_script.sql **not** run), the Overview cards should show:
Net Sales **$19.5K** (19,520.96), Orders **546**, Avg Order Value **$35.75**, Active Customers **63**, Titles To Reorder **3**.
