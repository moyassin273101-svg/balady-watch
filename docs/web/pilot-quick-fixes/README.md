# Pilot quick fixes: browser check (2026-12-13)

Screenshots of `fix/web-pilot-quick-fixes`, taken with Playwright MCP on a production build
against the local demo database (invented data, `@deraah.test`; 13 cases).

| File | User | What it shows |
|---|---|---|
| `01-manager-cases-13.png` | licensing.manager | The board with all 13 cases («إجمالي الحالات: 13»), the three filters, and a sidebar without «إدارة النظام», «سجل الأحداث», «التقارير» |
| `02-manager-cases-table-filter.png` | licensing.manager | The table filtered to «بانتظار إجراء بشري»; every row is a link to its case |
| `03-manager-no-permission-admin.png` | licensing.manager | `/admin` typed by hand: the shared "no permission" page inside the app shell |
| `04-load-more-small-pages.png` | licensing.manager | «تحميل المزيد» with «عرض 5 من 13 حالة». The page size was cut to 5 for this browser only (request rewriting), since the demo has fewer cases than one page of 50 |
| `05-officer-no-permission-robots.png` | officer.ryd001 | `/robots` typed by hand: "no permission", no retry button, no API call |
| `06-officer-cases-sidebar.png` | officer.ryd001 | The officer's two cases and six sidebar links |
| `07-accountant-no-permission-robots.png` | accountant | `/robots` typed by hand: "no permission" |
| `08-accountant-cases-13.png` | accountant | All 13 cases |
