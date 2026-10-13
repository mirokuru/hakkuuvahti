"""Kokoaa hälytyslistasivun julkaistavaksi: web/halytyslista.src.html + Suomen ääriviiva -> out/web/halytyslista.html."""
import pathlib

root = pathlib.Path(__file__).parent
src = (root / "halytyslista.src.html").read_text()
out = root.parent / "out" / "web"
out.mkdir(parents=True, exist_ok=True)
html = src.replace("__SUOMI__", (root / "suomi_3067km.json").read_text())
(out / "halytyslista.html").write_text(html)
(out / "check.js").write_text(html.split("<script>")[1].split("</script>")[0])
print(out / "halytyslista.html", len(html))
