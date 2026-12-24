import sys
sys.path.insert(0, r"C:\Users\Asus\Documents\CARSO_AI\backend")
from bs4 import BeautifulSoup
from app.documents.html_to_docx import HtmlToDocxConverter, compute_style, default_root_style, Stylesheet
html = '<html><body><table><tr><th style="background-color:#1a2332;color:#111111">Phase</th></tr></table></body></html>'
soup = BeautifulSoup(html, "html.parser")
conv = HtmlToDocxConverter()
conv.stylesheet = Stylesheet("")
body = soup.find("body")
root = compute_style(body, default_root_style(), conv.stylesheet)
table = body.find("table")
ts = compute_style(table, root, conv.stylesheet)
tr = table.find("tr")
trs = compute_style(tr, ts, conv.stylesheet)
th = tr.find("th")
ths = compute_style(th, trs, conv.stylesheet)
print("th style:", {k: ths.get(k) for k in ("color","background-color","font-size-pt","bold")})
