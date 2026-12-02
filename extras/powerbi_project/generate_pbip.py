"""
Generates the Power BI project for the BookstoreDB dashboard (Group 5):

    Bookstore_Dashboard.pbip                 <- open this in Power BI Desktop
    Bookstore_Dashboard.SemanticModel/       model.bim: the reporting views, a Date table,
                                             relationships and every measure
    Bookstore_Dashboard.Report/              PBIR report: Overview, Products & inventory,
                                             Customers & membership

Column definitions are read from the database, so the model always matches the views.
After opening the .pbip, click Refresh and allow the SQL Server connection.

This project is the editable source of the submitted report
extras/visualization_files/powerbi/Bookstore_Dashboard.pbix (File > Save as > .pbix in Power BI Desktop),
which is shipped inside P5/visualization_files.zip.
The report theme is read from extras/visualization_files/powerbi/bookstore_theme.json.

    python generate_pbip.py                     # localhost / BookstoreDB, Windows login
    python generate_pbip.py --server MYPC\\SQLEXPRESS

Requires Power BI Desktop 2.160 or later (PBIR report format) and pyodbc.
"""
from __future__ import annotations

import argparse
import json
import shutil
import uuid
from pathlib import Path

import pyodbc

HERE = Path(__file__).resolve().parent
THEME_FILE = HERE.parent / "visualization_files" / "powerbi" / "bookstore_theme.json"
NAME = "Bookstore_Dashboard"
PBI_THEMES = Path(r"C:\Program Files\Microsoft Power BI Desktop\bin\WebView2Resources\minerva\sharedresources\BaseThemes")
BASE_THEME = "CY26SU11"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VERSIONS = {"visual": "2.15.0", "page": "2.1.0", "report": "3.4.0"}
NS = uuid.UUID("5b0c5e1e-6f0e-4c55-9d3a-0b5c00d1a5e5")

VIEWS = ["vw_SalesDetail", "vw_CustomerSummary", "vw_InventoryStatus", "vw_BookPerformance",
         "vw_SupplierPurchaseSummary", "vw_MonthlySalesSummary", "vw_MembershipProgramPerformance"]
EXCLUDED_COLUMNS = {("vw_CustomerSummary", "Email")}  # PII not needed by the dashboard

USD0 = "\\$#,0;(\\$#,0);\\$#,0"
USD2 = "\\$#,0.00;(\\$#,0.00);\\$#,0.00"
PCT1 = "0.0%;-0.0%;0.0%"
INT = "#,0"

# ----------------------------------------------------------------------------- measures
MEASURES = {
    "vw_SalesDetail": [
        ("Net Sales", 'CALCULATE ( SUM ( vw_SalesDetail[NetAmount] ), vw_SalesDetail[OrderStatus] <> "Cancelled" )', USD0),
        ("Gross Sales", 'CALCULATE ( SUM ( vw_SalesDetail[GrossAmount] ), vw_SalesDetail[OrderStatus] <> "Cancelled" )', USD0),
        ("Member Discounts",
         'CALCULATE ( SUM ( vw_SalesDetail[AllocatedDiscount] ), vw_SalesDetail[OrderStatus] <> "Cancelled", '
         'vw_SalesDetail[MembershipAtPurchase] <> "No Membership" )', USD0),
        ("Orders", 'CALCULATE ( DISTINCTCOUNT ( vw_SalesDetail[OrderID] ), vw_SalesDetail[OrderStatus] <> "Cancelled" )', INT),
        ("Cancelled Orders", 'CALCULATE ( DISTINCTCOUNT ( vw_SalesDetail[OrderID] ), vw_SalesDetail[OrderStatus] = "Cancelled" )', INT),
        ("Units Sold", 'CALCULATE ( SUM ( vw_SalesDetail[Qty] ), vw_SalesDetail[OrderStatus] <> "Cancelled" )', INT),
        ("Avg Order Value", "DIVIDE ( [Net Sales], [Orders] )", USD2),
        ("Online Share", 'DIVIDE ( CALCULATE ( [Net Sales], vw_SalesDetail[SalesChannel] = "Online" ), [Net Sales] )', PCT1),
        ("Net Sales Previous Month", "CALCULATE ( [Net Sales], DATEADD ( 'Date'[Date], -1, MONTH ) )", USD0),
        ("Net Sales MoM %", "DIVIDE ( [Net Sales] - [Net Sales Previous Month], [Net Sales Previous Month] )", PCT1),
        ("Active Customers", 'CALCULATE ( DISTINCTCOUNT ( vw_SalesDetail[CustomerID] ), vw_SalesDetail[OrderStatus] <> "Cancelled" )', INT),
        # helpers for specific visuals
        ("Avg Order Value (10+ orders)", "IF ( [Orders] >= 10, [Avg Order Value] )", USD2),
        ("AOV Bar Color", 'IF ( SELECTEDVALUE ( vw_SalesDetail[MembershipAtPurchase] ) = "No Membership", "#257DE0", "#C9CED6" )', None),
        ("Net Sales (Top 8 Genres)",
         "VAR CurrentSales = [Net Sales]\n"
         "VAR GenreRank = RANKX ( ALLSELECTED ( vw_SalesDetail[Genre] ), [Net Sales] )\n"
         "RETURN IF ( NOT ISBLANK ( CurrentSales ) && GenreRank <= 8, CurrentSales )", USD0),
        ("Net Sales (Top 10 Titles)",
         "VAR CurrentSales = [Net Sales]\n"
         "VAR TitleRank = RANKX ( ALLSELECTED ( vw_SalesDetail[Title] ), [Net Sales] )\n"
         "RETURN IF ( NOT ISBLANK ( CurrentSales ) && TitleRank <= 10, CurrentSales )", USD0),
    ],
    "vw_InventoryStatus": [
        ("Titles", "COUNTROWS ( vw_InventoryStatus )", INT),
        ("Titles To Reorder", 'CALCULATE ( COUNTROWS ( vw_InventoryStatus ), vw_InventoryStatus[StockStatus] IN { "Reorder Now", "Out of Stock" } )', INT),
        ("Units In Stock", "SUM ( vw_InventoryStatus[InventoryQty] )", INT),
        ("Inventory Retail Value", "SUM ( vw_InventoryStatus[RetailValue] )", USD0),
        ("Status Color", 'SWITCH ( SELECTEDVALUE ( vw_InventoryStatus[StockStatus] ), "Healthy", "#0AAC23", "Low", "#FBB315", "#DC3C3D" )', None),
        ("Watch List In Stock", 'IF ( SELECTEDVALUE ( vw_InventoryStatus[StockStatus] ) <> "Healthy", SUM ( vw_InventoryStatus[InventoryQty] ) )', INT),
    ],
    "vw_CustomerSummary": [
        ("Registered Customers", "COUNTROWS ( vw_CustomerSummary )", INT),
        ("Customer Spend", "VAR Spend = SUM ( vw_CustomerSummary[LifetimeSpend] ) RETURN IF ( Spend > 0, Spend )", USD0),
        ("VIP Spend Share",
         'DIVIDE ( CALCULATE ( SUM ( vw_CustomerSummary[LifetimeSpend] ), vw_CustomerSummary[CustomerSegment] = "VIP" ), '
         "SUM ( vw_CustomerSummary[LifetimeSpend] ) )", PCT1),
        ("Top 10 Customer Spend",
         "VAR Spend = SUM ( vw_CustomerSummary[LifetimeSpend] )\n"
         "VAR SpendRank = RANKX ( ALL ( vw_CustomerSummary ), CALCULATE ( SUM ( vw_CustomerSummary[LifetimeSpend] ) ) )\n"
         "RETURN IF ( SpendRank <= 10, Spend )", USD0),
    ],
    "vw_SupplierPurchaseSummary": [
        ("Purchase Spend", "VAR Spend = SUM ( vw_SupplierPurchaseSummary[TotalSpend] ) RETURN IF ( Spend > 0, Spend )", USD0),
        ("Pending Purchase Orders", "SUM ( vw_SupplierPurchaseSummary[PendingOrders] )", INT),
    ],
}

DATE_TABLE_DAX = """ADDCOLUMNS (
    CALENDAR (
        DATE ( YEAR ( MIN ( vw_SalesDetail[OrderDay] ) ), 1, 1 ),
        DATE ( YEAR ( MAX ( vw_SalesDetail[OrderDay] ) ), 12, 31 )
    ),
    "Year", YEAR ( [Date] ),
    "Month Number", MONTH ( [Date] ),
    "Month", FORMAT ( [Date], "MMM" ),
    "Month Start", DATE ( YEAR ( [Date] ), MONTH ( [Date] ), 1 )
)"""

RELATIONSHIPS = [
    ("vw_SalesDetail", "OrderDay", "Date", "Date"),
    ("vw_SalesDetail", "CustomerID", "vw_CustomerSummary", "CustomerID"),
    ("vw_SalesDetail", "BookID", "vw_BookPerformance", "BookID"),
    ("vw_SalesDetail", "BookID", "vw_InventoryStatus", "BookID"),
]


def tag(*parts: str) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- semantic model
def column_format(name: str, sql_type: str) -> str | None:
    n = name.lower()
    if sql_type in ("decimal", "numeric", "money", "float", "real"):
        if "rate" in n:
            return "0%"
        if "daysofcover" in n:
            return "0.0"
        return USD2
    if sql_type in ("int", "bigint", "smallint", "tinyint"):
        return "0"
    if sql_type == "date":
        return "Short Date"
    if sql_type in ("datetime2", "datetime", "smalldatetime"):
        return "General Date"
    return None


def data_type(sql_type: str) -> str:
    return {
        "int": "int64", "bigint": "int64", "smallint": "int64", "tinyint": "int64",
        "decimal": "double", "numeric": "double", "money": "double", "float": "double", "real": "double",
        "date": "dateTime", "datetime2": "dateTime", "datetime": "dateTime", "smalldatetime": "dateTime",
        "bit": "boolean",
    }.get(sql_type, "string")


def build_model(view_columns: dict[str, list[tuple[str, str]]]) -> dict:
    tables = []
    for view in VIEWS:
        excluded = [c for (v, c) in EXCLUDED_COLUMNS if v == view]
        m = ["let",
             "    Source = Sql.Database(Server, Database),",
             f'    View = Source{{[Schema = "dbo", Item = "{view}"]}}[Data]' + ("," if excluded else "")]
        if excluded:
            m.append(f"    Result = Table.RemoveColumns(View, {{{', '.join(json.dumps(c) for c in excluded)}}})")
        m += ["in", "    Result" if excluded else "    View"]
        columns = []
        for col, sql_type in view_columns[view]:
            if (view, col) in EXCLUDED_COLUMNS:
                continue
            c = {"name": col, "dataType": data_type(sql_type), "sourceColumn": col,
                 "lineageTag": tag(view, col), "summarizeBy": "none",
                 "annotations": [{"name": "SummarizationSetBy", "value": "User"}]}
            fmt = column_format(col, sql_type)
            if fmt:
                c["formatString"] = fmt
            columns.append(c)
        table = {"name": view, "lineageTag": tag(view), "columns": columns,
                 "partitions": [{"name": view, "mode": "import", "source": {"type": "m", "expression": m}}],
                 "annotations": [{"name": "PBI_ResultType", "value": "Table"}]}
        if view in MEASURES:
            table["measures"] = []
            for mname, expr, fmt in MEASURES[view]:
                meas = {"name": mname, "expression": expr.split("\n"), "lineageTag": tag(view, "measure", mname)}
                if fmt:
                    meas["formatString"] = fmt
                table["measures"].append(meas)
        tables.append(table)

    date_cols = [("Date", "dateTime", "Short Date"), ("Year", "int64", "0"), ("Month Number", "int64", "0"),
                 ("Month", "string", None), ("Month Start", "dateTime", "mmm yyyy")]
    columns = []
    for col, dtype, fmt in date_cols:
        c = {"type": "calculatedTableColumn", "name": col, "dataType": dtype, "isNameInferred": True,
             "isDataTypeInferred": True, "sourceColumn": f"[{col}]", "lineageTag": tag("Date", col),
             "summarizeBy": "none", "annotations": [{"name": "SummarizationSetBy", "value": "User"}]}
        if fmt:
            c["formatString"] = fmt
        if col == "Date":
            c["isKey"] = True
        if col == "Month":
            c["sortByColumn"] = "Month Number"
        columns.append(c)
    tables.append({"name": "Date", "lineageTag": tag("Date"), "dataCategory": "Time", "columns": columns,
                   "partitions": [{"name": "Date", "mode": "import",
                                   "source": {"type": "calculated", "expression": DATE_TABLE_DAX.split("\n")}}]})

    relationships = [{"name": tag("rel", f, fc, t, tc), "fromTable": f, "fromColumn": fc, "toTable": t, "toColumn": tc}
                     for f, fc, t, tc in RELATIONSHIPS]

    def parameter(name: str, value: str) -> dict:
        return {"name": name, "kind": "m",
                "expression": f'"{value}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
                "lineageTag": tag("param", name), "annotations": [{"name": "PBI_ResultType", "value": "Text"}]}

    return {
        "compatibilityLevel": 1567,
        "model": {
            "culture": "en-US",
            "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "sourceQueryCulture": "en-US",
            "tables": tables,
            "relationships": relationships,
            "expressions": [],  # filled by main() with the server/database parameters
            "annotations": [
                {"name": "__PBI_TimeIntelligenceEnabled", "value": "0"},
                {"name": "PBI_QueryOrder", "value": json.dumps(["Server", "Database"] + VIEWS)},
            ],
        },
        "_parameter": parameter,
    }


# ----------------------------------------------------------------------------- report helpers
def lit(value) -> dict:
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (int, float)):
        text = f"{value}D"
    else:
        text = "'" + str(value).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": text}}}


def col(entity: str, prop: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def meas(entity: str, prop: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field: dict, display: str | None = None) -> dict:
    kind = "Column" if "Column" in field else "Measure"
    entity = field[kind]["Expression"]["SourceRef"]["Entity"]
    prop = field[kind]["Property"]
    p = {"field": field, "queryRef": f"{entity}.{prop}", "nativeQueryRef": prop}
    if display:
        p["displayName"] = display
    return p


def query(roles: dict[str, list[dict]], sort: tuple[dict, str] | None = None) -> dict:
    q = {"queryState": {role: {"projections": projs} for role, projs in roles.items()}}
    if sort:
        q["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": True}
    return q


class Page:
    def __init__(self, name: str, display: str):
        self.name, self.display, self.visuals = name, display, []

    def add(self, vname: str, vtype: str, box: tuple[int, int, int, int], *, query_=None, objects=None,
            title: str | None = None, subtitle: str | None = None, border: bool = True,
            hide_header: bool = False) -> None:
        x, y, w, h = box
        visual = {"visualType": vtype}
        if query_:
            visual["query"] = query_
        if objects:
            visual["objects"] = objects
        container = {}
        if title:
            container["title"] = [{"properties": {"show": lit(True), "text": lit(title), "fontSize": lit(12),
                                                  "bold": lit(True)}}]
        if subtitle:
            container["subTitle"] = [{"properties": {"show": lit(True), "text": lit(subtitle), "fontSize": lit(9)}}]
        if border:
            container["border"] = [{"properties": {"show": lit(True), "color": {"solid": {"color": lit("#E3E3E3")}},
                                                   "radius": lit(8)}}]
        container["dropShadow"] = [{"properties": {"show": lit(False)}}]
        if hide_header:
            container["visualHeader"] = [{"properties": {"show": lit(False),
                                                         "showFilterRestatementButton": lit(False)}}]
        if container:
            visual["visualContainerObjects"] = container
        visual["drillFilterOtherVisuals"] = True
        z = len(self.visuals) * 1000
        self.visuals.append({
            "$schema": f"{SCHEMA}/visualContainer/{VERSIONS['visual']}/schema.json",
            "name": vname,
            "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
            "visual": visual,
        })

    # visual builders -----------------------------------------------------------------
    def textbox(self, vname, box, lines: list[tuple[str, str, str]]):
        paragraphs = [{"textRuns": [{"value": text, "textStyle": {"fontSize": size, "fontWeight": weight,
                                                                   "color": "#191919" if weight == "bold" else "#666666"}}]}
                      for text, size, weight in lines]
        self.add(vname, "textbox", box, objects={"general": [{"properties": {"paragraphs": paragraphs}}]}, border=False)

    def card(self, vname, box, field):
        self.add(vname, "card", box, query_=query({"Values": [proj(field)]}),
                 objects={"labels": [{"properties": {"fontSize": lit(24), "labelDisplayUnits": lit(1)}}],
                          "categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(10)}}]})

    def slicer(self, vname, box, field, title):
        self.add(vname, "slicer", box, query_=query({"Values": [proj(field)]}),
                 objects={"data": [{"properties": {"mode": lit("Dropdown")}}],
                          "header": [{"properties": {"show": lit(True), "text": lit(title)}}]}, border=False)

    def bar(self, vname, box, category, value, title, subtitle=None, color_measure=None, sort_desc=True,
            category_font=None):
        cat_props = {"showAxisTitle": lit(False)}
        if category_font:
            cat_props["fontSize"] = lit(category_font)
        objects = {"labels": [{"properties": {"show": lit(True)}}],
                   "categoryAxis": [{"properties": cat_props}],
                   "valueAxis": [{"properties": {"show": lit(False), "showAxisTitle": lit(False)}}]}
        if color_measure:
            objects["dataPoint"] = [{"properties": {"fill": {"solid": {"color": {"expr": color_measure}}}},
                                     "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]
        self.add(vname, "clusteredBarChart", box,
                 query_=query({"Category": [proj(category)], "Y": [proj(value)]},
                              sort=(value, "Descending") if sort_desc else (category, "Ascending")),
                 objects=objects, title=title, subtitle=subtitle)

    def table(self, vname, box, fields, title, subtitle=None, sort=None):
        self.add(vname, "tableEx", box, query_=query({"Values": [proj(f, d) for f, d in fields]}, sort=sort),
                 objects={"total": [{"properties": {"totals": lit(False)}}]},
                 title=title, subtitle=subtitle, hide_header=True)

    def write(self, root: Path, index: int) -> None:
        pdir = root / "definition" / "pages" / self.name
        write_json(pdir / "page.json", {
            "$schema": f"{SCHEMA}/page/{VERSIONS['page']}/schema.json",
            "name": self.name, "displayName": self.display, "displayOption": "FitToPage",
            "height": 720, "width": 1280,
        })
        for v in self.visuals:
            write_json(pdir / "visuals" / v["name"] / "visual.json", v)


def build_pages() -> list[Page]:
    S, I, C, P = "vw_SalesDetail", "vw_InventoryStatus", "vw_CustomerSummary", "vw_SupplierPurchaseSummary"
    pages = []

    # ---- Overview
    p = Page("overview", "Overview")
    p.textbox("title", (20, 2, 620, 76), [("Bookstore Operations Dashboard", "18pt", "bold"),
                                          ("Group 5 · BookstoreDB · net sales after member discounts, before tax; "
                                           "cancelled orders excluded", "10pt", "normal")])
    p.slicer("slicer_month", (650, 10, 195, 58), col("Date", "Month"), "Month")
    p.slicer("slicer_channel", (855, 10, 195, 58), col(S, "SalesChannel"), "Channel")
    p.slicer("slicer_genre", (1060, 10, 200, 58), col(S, "Genre"), "Genre")
    for i, (name, ent, m) in enumerate([("card_net_sales", S, "Net Sales"), ("card_orders", S, "Orders"),
                                        ("card_aov", S, "Avg Order Value"), ("card_customers", S, "Active Customers"),
                                        ("card_reorder", I, "Titles To Reorder")]):
        p.card(name, (20 + i * 250, 80, 240, 96), meas(ent, m))
    p.add("monthly_sales", "columnChart", (20, 186, 1240, 260),
          query_=query({"Category": [proj(col("Date", "Month"))], "Series": [proj(col(S, "SalesChannel"))],
                        "Y": [proj(meas(S, "Net Sales"))]}, sort=(col("Date", "Month"), "Ascending")),
          objects={"legend": [{"properties": {"show": lit(True), "position": lit("Top"), "showTitle": lit(False)}}],
                   "categoryAxis": [{"properties": {"showAxisTitle": lit(False)}}],
                   "valueAxis": [{"properties": {"showAxisTitle": lit(False)}}]},
          title="Net sales by month and channel")
    p.bar("genre_sales", (20, 456, 410, 254), col(S, "Genre"), meas(S, "Net Sales (Top 8 Genres)"),
          "Net sales by genre", subtitle="Top 8 of 13 genres")
    p.bar("stock_status", (440, 456, 400, 254), col(I, "StockStatus"), meas(I, "Titles"), "Titles by stock status",
          subtitle="Reorder Now = at or below minimum stock", color_measure=meas(I, "Status Color"))
    p.bar("aov_membership", (850, 456, 410, 254), col(S, "MembershipAtPurchase"), meas(S, "Avg Order Value (10+ orders)"),
          "Avg order value by membership", subtitle="Membership on the order date; programs with 10+ orders",
          color_measure=meas(S, "AOV Bar Color"))
    pages.append(p)

    # ---- Products & inventory
    p = Page("products", "Products & inventory")
    p.textbox("title", (20, 2, 900, 76), [("Products & inventory", "18pt", "bold"),
                                          ("Best sellers, titles that need reordering, and purchasing by supplier",
                                           "10pt", "normal")])
    for i, (name, ent, m) in enumerate([("card_units", S, "Units Sold"), ("card_stock_value", I, "Inventory Retail Value"),
                                        ("card_reorder", I, "Titles To Reorder"),
                                        ("card_pending_po", P, "Pending Purchase Orders")]):
        p.card(name, (20 + i * 312.5, 80, 302.5, 96), meas(ent, m))
    p.bar("top_titles", (20, 186, 620, 524), col(S, "Title"), meas(S, "Net Sales (Top 10 Titles)"),
          "Top 10 titles by net sales")
    p.table("watch_list", (650, 186, 610, 250),
            [(col(I, "Title"), "Title"), (col(I, "StockStatus"), "Status"), (meas(I, "Watch List In Stock"), "Stock"),
             (col(I, "MinimumQty"), "Min"), (col(I, "QtyOnOrder"), "On order"),
             (col(I, "UnitsSoldLast90Days"), "Sold 90d"), (col(I, "DaysOfCover"), "Cover (days)")],
            "Reorder watch list", subtitle="Titles that are not Healthy",
            sort=(meas(I, "Watch List In Stock"), "Ascending"))
    p.bar("supplier_spend", (650, 446, 610, 264), col(P, "SupplierName"), meas(P, "Purchase Spend"),
          "Purchase spend by supplier", category_font=8)
    pages.append(p)

    # ---- Customers & membership
    p = Page("customers", "Customers & membership")
    p.textbox("title", (20, 2, 900, 76), [("Customers & membership", "18pt", "bold"),
                                          ("Who buys, how much, and what the membership programs cost", "10pt", "normal")])
    for i, (name, ent, m) in enumerate([("card_registered", C, "Registered Customers"), ("card_active", S, "Active Customers"),
                                        ("card_vip_share", C, "VIP Spend Share"),
                                        ("card_discounts", S, "Member Discounts")]):
        p.card(name, (20 + i * 312.5, 80, 302.5, 96), meas(ent, m))
    p.bar("segment_spend", (20, 186, 500, 196), col(C, "CustomerSegment"), meas(C, "Customer Spend"),
          "Customer spend by segment", subtitle="VIP $500+, Regular $250-499, Occasional under $250")
    p.table("top_customers", (20, 392, 500, 318),
            [(col(C, "CustomerName"), "Customer"), (col(C, "CurrentMembership"), "Membership"),
             (col(C, "OrderCount"), "Orders"), (meas(C, "Top 10 Customer Spend"), "Lifetime spend")],
            "Top 10 customers", sort=(meas(C, "Top 10 Customer Spend"), "Descending"))
    M = "vw_MembershipProgramPerformance"
    p.table("programs", (530, 186, 730, 524),
            [(col(M, "ProgramName"), "Program"), (col(M, "DiscountRate"), "Discount"),
             (col(M, "ActiveMembers"), "Active members"), (col(M, "MemberOrders"), "Orders"),
             (col(M, "MemberNetSales"), "Net sales"), (col(M, "AvgOrderValue"), "Avg order"),
             (col(M, "DiscountsGiven"), "Discounts given")],
            "Membership programs", subtitle="Orders count toward the program held on the order date",
            sort=(col(M, "MemberNetSales"), "Descending"))
    pages.append(p)
    return pages


# ----------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", default="localhost")
    ap.add_argument("--database", default="BookstoreDB")
    ap.add_argument("--out", type=Path, default=HERE)
    args = ap.parse_args()

    drivers = pyodbc.drivers()
    driver = next(d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server") if d in drivers)
    conn = pyodbc.connect(f"DRIVER={{{driver}}};SERVER={args.server};DATABASE={args.database};"
                          "Trusted_Connection=yes;TrustServerCertificate=yes;")
    rows = conn.cursor().execute(
        "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
        f"WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME IN ({', '.join('?' * len(VIEWS))}) "
        "ORDER BY TABLE_NAME, ORDINAL_POSITION", VIEWS).fetchall()
    conn.close()
    view_columns: dict[str, list[tuple[str, str]]] = {v: [] for v in VIEWS}
    for t, c, d in rows:
        view_columns[t].append((c, d))
    missing = [v for v, cols in view_columns.items() if not cols]
    if missing:
        raise SystemExit(f"Views not found in {args.database}: {missing}. Run psm_script.sql first.")

    out: Path = args.out
    sm, rp = out / f"{NAME}.SemanticModel", out / f"{NAME}.Report"
    for d in (sm, rp):
        if d.exists():
            shutil.rmtree(d)

    # .pbip
    write_json(out / f"{NAME}.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}})

    # semantic model
    model = build_model(view_columns)
    parameter = model.pop("_parameter")
    model["model"]["expressions"] = [parameter("Server", args.server), parameter("Database", args.database)]
    write_json(sm / "model.bim", model)
    write_json(sm / "definition.pbism", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}})
    write_json(sm / ".platform", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": tag("semanticModel")}})

    # report
    write_json(rp / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(rp / ".platform", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": tag("report")}})
    write_json(rp / "definition" / "version.json",
               {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})

    base_theme_src = PBI_THEMES / f"{BASE_THEME}.json"
    if not base_theme_src.exists():
        raise SystemExit(f"Base theme {base_theme_src} not found - is Power BI Desktop 2.160+ installed?")
    shared = rp / "StaticResources" / "SharedResources" / "BaseThemes" / f"{BASE_THEME}.json"
    shared.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(base_theme_src, shared)
    custom_name = "BookstoreTheme.json"
    custom = rp / "StaticResources" / "RegisteredResources" / custom_name
    custom.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(THEME_FILE, custom)

    write_json(rp / "definition" / "report.json", {
        "$schema": f"{SCHEMA}/report/{VERSIONS['report']}/schema.json",
        "themeCollection": {
            "baseTheme": {"name": BASE_THEME, "reportVersionAtImport": VERSIONS, "type": "SharedResources"},
            "customTheme": {"name": custom_name, "reportVersionAtImport": VERSIONS, "type": "RegisteredResources"},
        },
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": custom_name, "path": custom_name, "type": "CustomTheme"}]},
        ],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True},
    })

    pages = build_pages()
    for i, page in enumerate(pages):
        page.write(rp, i)
    write_json(rp / "definition" / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})

    (out / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n", encoding="utf-8")
    print(f"wrote {out / (NAME + '.pbip')} ({sum(len(p.visuals) for p in pages)} visuals on {len(pages)} pages)")


if __name__ == "__main__":
    main()
