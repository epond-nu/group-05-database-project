# Bookstore manager (GUI, bonus)

A Streamlit front end for BookstoreDB that performs CRUD operations through the database objects
built in P5. It never writes around them: orders, cancellations, deliveries, trade-ins, new books and
new customers all go through the stored procedures, so the triggers, validation, encryption and
error logging apply to everything done in the GUI.

| Page | Create | Read | Update | Delete |
|---|---|---|---|---|
| **Orders** | Place an order (`usp_PlaceOrder`) | Recent orders, order details, payment, audit trail | Cancel and refund (`usp_CancelOrder`) | n/a (orders are cancelled, never deleted) |
| **Books** | Add a title with its stock (`usp_AddBook`) | Catalog with stock status (`vw_InventoryStatus`), search and genre filter | Edit details, price, minimum stock | Delete a title with no history |
| **Customers** | Add a customer with an encrypted phone (`usp_AddCustomer`) | Customers with decrypted phone (`vw_CustomerContact`) and value segment | Edit details; phone re-encrypted (`usp_UpdateCustomerPhone`) | Delete a customer with no orders |
| **Stock** | Trade-in (`usp_ProcessTradeIn`, credit from `fn_GetTradeInValue`) | Low stock (`fn_GetLowStockBooks`), pending purchase orders | Receive a delivery (`usp_ReceivePurchaseOrder`) | n/a |

Errors raised by the database, for example *Insufficient stock for "Echoes of Avalon"* from the
`trg_OrderLine_ReduceInventory` trigger, are shown in the app and are also written to `dbo.ErrorLog`.

## Run it

Requires Python 3.10+, the **ODBC Driver 18 (or 17) for SQL Server**, and a BookstoreDB built with
the five P5 scripts.

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The app connects to `localhost` / `BookstoreDB` with your Windows login. For another server or a SQL login, set
environment variables before starting it:

```
set BOOKSTORE_SQL_SERVER=localhost\SQLEXPRESS
set BOOKSTORE_SQL_USER=sa
set BOOKSTORE_SQL_PASSWORD=...
```

Phone numbers only decrypt for logins allowed to use the encryption key (sysadmin/dbo, or members of the
`PIIReader` role from the optional `extras/encryption_access_demo.sql`). Other logins see the customer list without
phone numbers.

## Files

- `streamlit_app.py`: navigation and connection check
- `app_pages/`: one script per page
- `db.py`: connection, parameterized query helpers, friendly error messages
- `ui.py`: small shared UI helpers
