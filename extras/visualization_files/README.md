# Visualization files: Group 5 BookstoreDB

Everything used to produce `visualization_report.pdf`, the Power BI dashboard, and the optional GUI.

| Folder | Contents |
|---|---|
| `data/` | CSV extracts of the seven reporting views from `psm_script.sql` (customer emails removed). Power BI or Tableau can import these when the database is not available. |
| `charts/` | The report's charts as SVG files (vector, open in any browser). |
| `powerbi/` | **`Bookstore_Dashboard.pbix`** (finished Power BI report, data included), Power BI's PDF export, page `screenshots/`, plus `measures.dax`, `bookstore_theme.json` and a manual `PowerBI_Build_Guide.md`. |
| `report/` | `build_report.py` regenerates the CSVs, charts and `visualization_report.pdf` from the live database; `report.html` is the source of the PDF. |
| `gui/` | Bonus: Streamlit CRUD application (see `gui/README.md`). |

## Regenerate the report

```
cd report
pip install -r requirements.txt
python build_report.py            # options: --server, --database, --user, --password, --out
```

Needs the ODBC Driver for SQL Server and Microsoft Edge (or Chrome) for the PDF step. If PNG screenshots
are present in `powerbi/screenshots/`, they become the report's dashboard section. The PDF is written next to
this folder (in the team repository, where this folder lives in `extras/`, it goes to `P5/`).
