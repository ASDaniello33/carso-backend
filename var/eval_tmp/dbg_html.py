import io, re, zipfile, sys
sys.path.insert(0, r"C:\Users\Asus\Documents\CARSO_AI\backend")
from app.documents.html_to_docx import html_string_to_docx_bytes
html = ('<html><body><table>'
 '<tr><th style="background-color:#1a2332;color:#111111">Phase</th></tr>'
 '<tr><td>1</td></tr></table></body></html>')
xml = zipfile.ZipFile(io.BytesIO(html_string_to_docx_bytes(html))).read("word/document.xml").decode()
print(re.findall(r"<w:tr[ >].*?</w:tr>", xml, re.S)[0][:1500])
