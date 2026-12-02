import streamlit as st

from db import DbError, call, money, query, run, text, blank_to_none
from ui import actions, flash, show_flash

ADD_BOOK = """
SET NOCOUNT ON;
DECLARE @BookID int;
EXEC dbo.usp_AddBook @Title = ?, @Author = ?, @Genre = ?, @Publisher = ?, @Edition = ?, @Volume = ?,
                     @ListPrice = ?, @InitialQty = ?, @MinimumQty = ?, @BookID = @BookID OUTPUT;
SELECT @BookID AS BookID;
"""

UPDATE_BOOK = """
SET NOCOUNT ON; SET XACT_ABORT ON;
DECLARE @BookID int = ?;
BEGIN TRANSACTION;
    UPDATE dbo.Book
    SET Title = ?, Author = ?, Genre = ?, Publisher = ?, Edition = ?, Volume = ?, ListPrice = ?
    WHERE BookID = @BookID;
    UPDATE dbo.Inventory SET MinimumQty = ?, LastUpdated = SYSDATETIME() WHERE BookID = @BookID;
COMMIT TRANSACTION;
"""

DELETE_BOOK = """
SET NOCOUNT ON; SET XACT_ABORT ON;
DECLARE @BookID int = ?;
IF EXISTS (SELECT 1 FROM dbo.OrderLine WHERE BookID = @BookID)
   OR EXISTS (SELECT 1 FROM dbo.PurchaseOrderLine WHERE BookID = @BookID)
   OR EXISTS (SELECT 1 FROM dbo.BookTradeInLine WHERE BookID = @BookID)
    THROW 50901, 'This book has sales, purchase or trade-in history, so it cannot be deleted.', 1;
BEGIN TRANSACTION;
    DELETE sc FROM dbo.StockChange sc JOIN dbo.Inventory i ON i.InventoryID = sc.InventoryID WHERE i.BookID = @BookID;
    DELETE FROM dbo.Inventory WHERE BookID = @BookID;
    DELETE FROM dbo.Book WHERE BookID = @BookID;
COMMIT TRANSACTION;
"""

genres = query("SELECT DISTINCT Genre FROM dbo.Book WHERE Genre IS NOT NULL ORDER BY Genre").Genre.tolist()


def book_fields(prefix: str, book: dict | None = None) -> dict:
    book = book or {}
    c1, c2 = st.columns(2)
    values = {
        "title": c1.text_input("Title", text(book.get("Title")), key=f"{prefix}_title"),
        "author": c2.text_input("Author", text(book.get("Author")), key=f"{prefix}_author"),
    }
    current = text(book.get("Genre"))
    options = genres if current in genres or not current else genres + [current]
    values["genre"] = c1.selectbox("Genre", options, index=options.index(current) if current else None,
                                   accept_new_options=True, placeholder="Choose or type a genre",
                                   key=f"{prefix}_genre")
    values["publisher"] = c2.text_input("Publisher", text(book.get("Publisher")), key=f"{prefix}_publisher")
    values["edition"] = c1.text_input("Edition", text(book.get("Edition")), key=f"{prefix}_edition")
    values["volume"] = c2.text_input("Volume", text(book.get("Volume")), key=f"{prefix}_volume")
    values["price"] = c1.number_input("List price ($)", min_value=0.01, step=1.0, format="%.2f",
                                      value=float(book.get("ListPrice") or 14.99), key=f"{prefix}_price")
    min_qty = book.get("MinimumQty")
    values["min_qty"] = c2.number_input("Minimum stock", min_value=0, step=1,
                                        value=5 if min_qty is None or min_qty != min_qty else int(min_qty),
                                        key=f"{prefix}_minqty")
    return values


@st.dialog("Add book", width="medium")
def add_book_dialog():
    with st.form("add_book", border=False):
        v = book_fields("add")
        initial = st.number_input("Copies in stock now", min_value=0, step=1, value=0, key="add_initial")
        submitted = st.form_submit_button("Add book", type="primary", icon=":material/add:")
    if submitted:
        try:
            result = call(ADD_BOOK, [blank_to_none(v["title"]), blank_to_none(v["author"]), blank_to_none(v["genre"]),
                                     blank_to_none(v["publisher"]), blank_to_none(v["edition"]),
                                     blank_to_none(v["volume"]), money(v["price"]), int(initial), int(v["min_qty"])])
            flash(f"Added book #{int(result['BookID'])}: {v['title'].strip()}.")
            st.rerun()
        except DbError as e:
            st.error(str(e), title="Book not added")


@st.dialog("Edit book", width="medium")
def edit_book_dialog(book: dict):
    book_id = int(book["BookID"])
    with st.form(f"edit_book_{book_id}", border=False):
        v = book_fields(f"edit_{book_id}", book)
        submitted = st.form_submit_button("Save changes", type="primary", icon=":material/save:")
    if submitted:
        if not v["title"].strip() or not v["author"].strip():
            st.error("Title and author are required.")
            return
        try:
            run(UPDATE_BOOK, [book_id, v["title"].strip(), v["author"].strip(), blank_to_none(v["genre"]),
                              blank_to_none(v["publisher"]), blank_to_none(v["edition"]), blank_to_none(v["volume"]),
                              money(v["price"]), int(v["min_qty"])])
            flash(f"Saved book #{book_id}: {v['title'].strip()}.")
            st.rerun()
        except DbError as e:
            st.error(str(e), title="Changes not saved")


@st.dialog("Delete book")
def delete_book_dialog(book: dict):
    book_id = int(book["BookID"])
    st.write(f"Delete **{book['Title']}** by {book['Author']} (book #{book_id}) and its inventory record?")
    st.caption("Only books with no sales, purchase or trade-in history can be deleted.")
    if st.button("Delete book", type="primary", icon=":material/delete:", key=f"confirm_delete_book_{book_id}"):
        try:
            run(DELETE_BOOK, [book_id])
            flash(f"Deleted book #{book_id}: {book['Title']}.")
            st.rerun()
        except DbError as e:
            st.error(str(e), title="Book not deleted")


show_flash()

books = query("""
    SELECT b.BookID, b.Title, b.Author, b.Genre, b.Publisher, b.Edition, b.Volume, b.ListPrice,
           s.InventoryQty, s.MinimumQty, s.StockStatus
    FROM dbo.Book b
    LEFT JOIN dbo.vw_InventoryStatus s ON s.BookID = b.BookID
    ORDER BY b.Title
""")

with st.container(horizontal=True, vertical_alignment="bottom"):
    search = st.text_input("Search books", placeholder="Search by title or author", key="book_search")
    genre_filter = st.multiselect("Genre", genres, key="book_genre_filter", placeholder="All genres")
    if st.button("Add book", type="primary", icon=":material/add:", key="open_add_book"):
        add_book_dialog()

view = books
if search:
    mask = (view.Title.str.contains(search, case=False, regex=False)
            | view.Author.str.contains(search, case=False, regex=False))
    view = view[mask]
if genre_filter:
    view = view[view.Genre.isin(genre_filter)]
view = view.reset_index(drop=True)
view["Actions"] = actions(len(view), [":material/edit: Edit", ":material/delete: Delete"])

st.caption(f"{len(view)} of {len(books)} titles")
st.dataframe(
    view,
    hide_index=True,
    alt="Book catalog with list price, stock on hand, minimum stock and stock status",
    column_config={
        "BookID": st.column_config.NumberColumn("ID", width="small"),
        "ListPrice": st.column_config.NumberColumn("List price", format="$%.2f"),
        "InventoryQty": st.column_config.NumberColumn("In stock"),
        "MinimumQty": st.column_config.NumberColumn("Minimum"),
        "StockStatus": st.column_config.TextColumn("Stock status"),
        "Actions": st.column_config.ButtonColumn("Actions", key="book_action", pinned=True),
    },
)

click = st.session_state.get("book_action")
if click is not None:
    row = view.iloc[click["row"]].to_dict()
    if click["label"].endswith("Edit"):
        edit_book_dialog(row)
    else:
        delete_book_dialog(row)
