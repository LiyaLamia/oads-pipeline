"""Post-process a pptxgenjs deck: remove paragraph-property blocks (<a:pPr>) that pptxgenjs writes after a run inside a
paragraph. Only the first <a:pPr> of a paragraph is valid; the stray ones switch bullets off on lines that mix plain
and bold text. Usage: python fix_pptx.py deck.pptx"""
import re, sys, zipfile, shutil, os, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textclean import clean

src = sys.argv[1]
tmp = src + ".tmp"
STRAY = re.compile(r"(</a:r>)(?:<a:pPr\b[^>]*/>|<a:pPr\b[^>]*>(?:(?!</a:pPr>).)*</a:pPr>)", re.S)
n = 0
with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        if re.match(r"ppt/(slides/slide|notesSlides/notesSlide)\d+\.xml$", item.filename):
            s = data.decode("utf8")
            while True:
                s2, k = STRAY.subn(r"\1", s)
                n += k
                if not k:
                    break
                s = s2
            s = re.sub(r"(<a:t>)([^<]*)(</a:t>)", lambda m: m.group(1) + html.escape(clean(html.unescape(m.group(2))), quote=False) + m.group(3), s)
            s = re.sub(r'(descr=")([^"]*)(")', lambda m: m.group(1) + html.escape(clean(html.unescape(m.group(2)))) + m.group(3), s)
            data = s.encode("utf8")
        zout.writestr(item, data)
shutil.move(tmp, src)
print("removed", n, "stray paragraph-property blocks")
