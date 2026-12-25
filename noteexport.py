"""A note out of the desk: Markdown (with its images), PDF (through the LaTeX engine Write uses, so equations are
typeset properly) or Word. Word goes through Pandoc when it is installed, which turns $...$ into real, editable Word
equations; without Pandoc a small built-in writer keeps headings, emphasis, lists, tables and images, and writes each
equation as its LaTeX source.

Notes are Markdown with LaTeX math. Their images live in <data>/note-files/<note id>/ and appear in the text as
![caption](/note-files/<note id>/<file>)."""
import base64
import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile
from xml.sax.saxutils import escape as xesc

IMG_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp", "image/svg+xml": "svg"}
MAX_IMAGE = 15 * 1024 * 1024
IMG_REF = re.compile(r"!\[([^\]]*)\]\((/note-files/[^)\s]+)\)")


def files_dir(data_dir, nid=None):
    d = os.path.join(data_dir, "note-files")
    if nid is not None:
        if not re.fullmatch(r"[\w-]{1,64}", nid or ""):
            raise ValueError("Bad note id.")
        d = os.path.join(d, nid)
    return d


def image_path(data_dir, rel):
    """/note-files/<id>/<file> to a path on disk, refusing anything outside the notes' folder."""
    m = re.fullmatch(r"/?note-files/([\w-]{1,64})/([\w.-]{1,80})", rel or "")
    if not m:
        raise ValueError("No such image.")
    return os.path.join(files_dir(data_dir, m.group(1)), m.group(2))


def save_image(data_dir, nid, data=None, mime="", url=""):
    """Keep an image with a note: pasted or dropped bytes, or a copy of a picture from a pasted web page."""
    if url:
        if not re.match(r"^https?://", url):
            raise ValueError("Only web images can be fetched.")
        req = urllib.request.Request(url, headers={"User-Agent": "ResearchDesk/1.0", "Accept": "image/*"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read(MAX_IMAGE + 1)
            mime = (r.headers.get("Content-Type") or "").split(";")[0].strip()
    if not data:
        raise ValueError("No image.")
    if len(data) > MAX_IMAGE:
        raise ValueError("Images over 15 MB are not kept.")
    ext = IMG_TYPES.get(mime) or {b"\x89PNG": "png", b"\xff\xd8\xff": "jpg", b"GIF8": "gif"}.get(
        next((k for k in (b"\x89PNG", b"\xff\xd8\xff", b"GIF8") if data.startswith(k)), b""), "")
    if not ext:
        raise ValueError("That is not an image Research Desk can keep (PNG, JPEG, GIF, WebP or SVG).")
    d = files_dir(data_dir, nid)
    os.makedirs(d, exist_ok=True)
    name = hashlib.sha1(data).hexdigest()[:16] + "." + ext
    with open(os.path.join(d, name), "wb") as f:
        f.write(data)
    return "/note-files/%s/%s" % (nid, name)


def remove_files(data_dir, nid):
    shutil.rmtree(files_dir(data_dir, nid), ignore_errors=True)


def used_images(data_dir, body):
    out = []
    for _, rel in IMG_REF.findall(body or ""):
        try:
            p = image_path(data_dir, rel)
        except ValueError:
            continue
        if os.path.isfile(p) and rel not in [r for r, _ in out]:
            out.append((rel, p))
    return out


# ---------------------------------------------------------------- Markdown
def markdown_export(data_dir, title, body):
    """(bytes, extension): a .md file, or a .zip with the note and an images/ folder when it has pictures."""
    text = ("# %s\n\n" % title if title and not (body or "").lstrip().startswith("#") else "") + (body or "")
    imgs = used_images(data_dir, body)
    if not imgs:
        return text.encode("utf-8"), "md"
    for rel, p in imgs:
        text = text.replace("(%s)" % rel, "(images/%s)" % os.path.basename(p))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("note.md", text)
        for _, p in imgs:
            z.write(p, "images/" + os.path.basename(p))
    return buf.getvalue(), "zip"


# ---------------------------------------------------------------- LaTeX (for PDF)
MATH = re.compile(r"\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|(?<!\\)\$[^$\n]+?(?<!\\)\$|"
                  r"\\begin\{(equation|align|gather|multline|eqnarray)\*?\}[\s\S]+?\\end\{\1\*?\}")


def _tex_escape(t):
    t = t.replace("\\", "\x01")
    t = re.sub(r"([&%#_{}$])", r"\\\1", t)
    return t.replace("~", r"\textasciitilde{}").replace("^", r"\textasciicircum{}").replace("\x01", r"\textbackslash{}")


def _tex_inline(t, images):
    keep = []

    def hold(s):
        keep.append(s)
        return "\x00%d\x00" % (len(keep) - 1)
    t = MATH.sub(lambda m: hold(m.group(0) if not m.group(0).startswith("$$") else "\\[" + m.group(0)[2:-2] + "\\]"), t)
    t = re.sub(r"`([^`]+)`", lambda m: hold("\\texttt{%s}" % _tex_escape(m.group(1))), t)
    t = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", lambda m: hold(images(m.group(2), m.group(1))), t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", lambda m: hold("\\href{%s}{%s}" % (m.group(2).replace("%", "\\%").replace("#", "\\#"), _tex_escape(m.group(1)))), t)
    t = re.sub(r"(?<![\w(])(https?://[^\s<>)]+)", lambda m: hold("\\url{%s}" % m.group(1).replace("%", "\\%").replace("#", "\\#")), t)
    t = _tex_escape(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", t)
    t = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"\\emph{\1}", t)
    t = re.sub(r"(?<![\w\\])_(?!\s)(.+?)(?<!\s)_(?!\w)", r"\\emph{\1}", t)
    return re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], t)


def to_latex(title, body, image_file):
    """Markdown with math to a complete LaTeX document. image_file(rel) gives the file name to \\includegraphics."""
    def images(src, alt):
        f = image_file(src)
        if not f:
            return _tex_escape("[image: %s]" % (alt or src))
        f, _, px = f.partition("|")  # "name|pixel width": small pictures keep their size (at 150 dpi), large ones fit the page
        size = "width=%.2fin" % (int(px) / 150) if px.isdigit() and int(px) / 150 < 5.5 else "width=0.85\\linewidth"
        fig = "\\begin{center}\\includegraphics[%s,keepaspectratio]{%s}%s\\end{center}" % (
            size, f, ("\\\\[2pt]{\\small %s}" % _tex_escape(alt)) if alt else "")
        return fig
    out, para, lst, table, code = [], [], [], [], None
    inl = lambda s: _tex_inline(s, images)

    def flush():
        if para:
            out.append(inl(" ".join(para)) + "\n")
            para.clear()
        if lst:
            env = "enumerate" if lst[0][0] else "itemize"
            out.append("\\begin{%s}\n%s\\end{%s}\n" % (env, "".join("  \\item %s\n" % inl(i) for _, i in lst), env))
            lst.clear()
        if table:
            cols = max(len(r) for r in table)
            rows = [r + [""] * (cols - len(r)) for r in table]
            body_rows = " \\\\\n".join(" & ".join(inl(c) for c in r) for r in rows)
            out.append("\\begin{center}\\begin{tabular}{%s}\n\\hline\n%s \\\\\n\\hline\n\\end{tabular}\\end{center}\n"
                       % ("l" * cols, body_rows.replace(" \\\\\n", " \\\\\n\\hline\n", 1) if len(rows) > 1 else body_rows))
            table.clear()
    lines = (body or "").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if code is not None:
            if re.match(r"^\s*```", line):
                out.append("\\begin{verbatim}\n%s\n\\end{verbatim}\n" % "\n".join(code))
                code = None
            else:
                code.append(line)
            i += 1
            continue
        if re.match(r"^\s*```", line):
            flush()
            code = []
        elif re.match(r"^\s*\$\$", line) and not re.match(r"^\s*\$\$.*\$\$\s*$", line):  # a display equation over several lines
            flush()
            block = [line.strip()[2:]]
            i += 1
            while i < len(lines) and "$$" not in lines[i]:
                block.append(lines[i])
                i += 1
            if i < len(lines):
                block.append(lines[i].split("$$")[0])
            out.append("\\[\n%s\n\\]\n" % "\n".join(block).strip())
        elif re.match(r"^\s*\\begin\{(equation|align|gather|multline)\*?\}", line):
            flush()
            env = re.match(r"^\s*\\begin\{(\w+\*?)\}", line).group(1)
            block = [line]
            while i + 1 < len(lines) and "\\end{%s}" % env not in block[-1]:
                i += 1
                block.append(lines[i])
            out.append("\n".join(block) + "\n")
        elif re.match(r"^(#{1,6})\s+", line):
            flush()
            n = len(re.match(r"^(#+)", line).group(1))
            cmd = ["section", "section", "subsection", "subsubsection", "paragraph", "paragraph"][n - 1]
            out.append("\\%s*{%s}\n" % (cmd, inl(line.lstrip("#").strip())))
        elif re.match(r"^\s*\|.*\|\s*$", line):
            if para or lst:
                flush()
            if not re.match(r"^\s*\|[\s:|-]+\|\s*$", line):
                table.append([c.strip() for c in line.strip()[1:-1].split("|")])
        elif re.match(r"^\s*([-*+]|\d+[.)])\s+", line):
            m = re.match(r"^\s*([-*+]|\d+[.)])\s+(.*)", line)
            numbered = m.group(1)[0].isdigit()
            if para or table or (lst and lst[0][0] != numbered):
                flush()
            lst.append((numbered, m.group(2)))
        elif re.match(r"^\s*>\s?", line):
            flush()
            out.append("\\begin{quote}%s\\end{quote}\n" % inl(re.sub(r"^\s*>\s?", "", line)))
        elif not line.strip():
            flush()
        elif lst and re.match(r"^\s{2,}", line):
            lst[-1] = (lst[-1][0], lst[-1][1] + " " + line.strip())
        else:
            if lst or table:
                flush()
            para.append(line.strip())
        i += 1
    if code is not None:
        out.append("\\begin{verbatim}\n%s\n\\end{verbatim}\n" % "\n".join(code))
    flush()
    head = ("\\documentclass[11pt]{article}\n\\usepackage{iftex}\n\\ifPDFTeX\\usepackage[utf8]{inputenc}\\usepackage[T1]{fontenc}"
            "\\usepackage{lmodern}\\fi\n\\usepackage[margin=2.5cm]{geometry}\n\\usepackage{amsmath,amssymb,graphicx}\n"
            "\\usepackage[hidelinks]{hyperref}\n\\setlength{\\parindent}{0pt}\\setlength{\\parskip}{6pt}\n")
    top = "\\begin{center}{\\Large\\bfseries %s}\\end{center}\n\n" % _tex_escape(title) if title else ""
    return head + "\\begin{document}\n" + top + "\n".join(out) + "\\end{document}\n"


def pdf_export(cfg, data_dir, writer, nid, title, body):
    """Compile the note with the LaTeX engine Write uses. (pdf bytes, None) or (None, error list)."""
    pid = "_note-" + nid  # a scratch folder among Write's projects (not in its list), removed afterwards
    d = os.path.join(writer.root(data_dir), pid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    try:
        names = {}
        skip_images = [False]

        def image_file(src):
            if skip_images[0]:
                return ""
            try:
                p = image_path(data_dir, src)
            except ValueError:
                return ""
            if not os.path.isfile(p) or p.endswith((".svg", ".webp", ".gif")):
                return ""  # LaTeX cannot place these directly
            names[src] = "img-" + os.path.basename(p)
            shutil.copy(p, os.path.join(d, names[src]))
            with open(p, "rb") as f:
                size = _image_size(f.read())
            return names[src] + ("|%d" % size[0] if size else "")
        for attempt in (1, 2):
            with open(os.path.join(d, "main.tex"), "w", encoding="utf-8") as f:
                f.write(to_latex(title, body, image_file))
            res = writer.compile_project(cfg, data_dir, {"id": pid, "main": "main.tex", "settings": "{}", "name": title or "Note"})
            pdf = os.path.join(d, ".out", "main.pdf")
            if res.get("pdf") or os.path.isfile(pdf):
                with open(pdf, "rb") as f:
                    return f.read(), ([{"message": "An image could not be read, so the PDF was made without images."}] if skip_images[0] else None)
            errs = res.get("errors") or [{"message": "The note did not compile."}]
            # a damaged picture should not cost the whole PDF: try once more without images
            if attempt == 1 and names and any(re.search(r"png|jpe?g|image|graphic", e.get("message", ""), re.I) for e in errs):
                skip_images[0] = True
                continue
            return None, errs
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- Word
def pandoc_path():
    p = shutil.which("pandoc")
    if p:
        return p
    for c in ("/opt/homebrew/bin/pandoc", "/usr/local/bin/pandoc", "/usr/bin/pandoc",
              os.path.expandvars(r"%LOCALAPPDATA%\Pandoc\pandoc.exe"), r"C:\Program Files\Pandoc\pandoc.exe"):
        if os.path.isfile(c):
            return c
    return ""


def docx_export(data_dir, title, body):
    """(bytes, how): Word through Pandoc (real equations) when it is installed, else the built-in writer."""
    pandoc = pandoc_path()
    if pandoc:
        work = tempfile.mkdtemp(prefix="note-docx-")
        try:
            text = body or ""
            for rel, p in used_images(data_dir, body):
                shutil.copy(p, os.path.join(work, os.path.basename(p)))
                text = text.replace("(%s)" % rel, "(%s)" % os.path.basename(p))
            src = os.path.join(work, "note.md")
            with open(src, "w", encoding="utf-8") as f:
                f.write(text)
            out = os.path.join(work, "note.docx")
            argv = [pandoc, src, "-f", "markdown+tex_math_dollars+tex_math_single_backslash+pipe_tables", "-o", out]
            if title:
                argv += ["--metadata", "title=" + title]
            r = subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=120)
            if r.returncode == 0 and os.path.isfile(out):
                with open(out, "rb") as f:
                    return f.read(), "pandoc"
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return simple_docx(data_dir, title, body), "built-in"


def _runs(text):
    """Inline Markdown to WordprocessingML runs: bold, italic, code, links (as text), math (as its LaTeX)."""
    parts = re.split(r"(\*\*.+?\*\*|(?<![*\w])\*(?!\s).+?(?<!\s)\*(?!\*)|`[^`]+`|\$\$.+?\$\$|(?<!\\)\$[^$]+?\$|\[[^\]]+\]\(https?://[^)\s]+\))", text)
    out = []
    for p in parts:
        if not p:
            continue
        props, t = "", p
        if p.startswith("**") and p.endswith("**") and len(p) > 4:
            props, t = "<w:b/>", p[2:-2]
        elif p.startswith("`") and p.endswith("`"):
            props, t = '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>', p[1:-1]
        elif p.startswith("$"):
            props = '<w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/><w:color w:val="1F4E79"/>'
        elif p.startswith("*") and p.endswith("*") and len(p) > 2:
            props, t = "<w:i/>", p[1:-1]
        elif re.match(r"^\[[^\]]+\]\(", p):
            m = re.match(r"^\[([^\]]+)\]\(([^)]+)\)", p)
            props, t = '<w:color w:val="2B579A"/><w:u w:val="single"/>', "%s (%s)" % (m.group(1), m.group(2))
        out.append('<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % ("<w:rPr>%s</w:rPr>" % props if props else "", xesc(t)))
    return "".join(out)


def simple_docx(data_dir, title, body):
    """A small .docx without Pandoc: headings, paragraphs, emphasis, lists, tables, code, quotes and images."""
    paras, media, rels = [], [], []

    def para(runs, style=""):
        return "<w:p>%s%s</w:p>" % ('<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % style if style else "", runs)

    def picture(rel, alt):
        try:
            p = image_path(data_dir, rel)
        except ValueError:
            return para(_runs("[image: %s]" % (alt or rel)))
        if not os.path.isfile(p) or not p.endswith((".png", ".jpg", ".gif")):
            return para(_runs("[image: %s]" % (alt or rel)))
        with open(p, "rb") as f:
            data = f.read()
        w, h = _image_size(data) or (800, 600)
        cx = min(6 * 914400, w * 9525)  # at most 6 inches wide
        cy = int(cx * h / max(w, 1))
        n = len(media) + 1
        rid = "rIdImg%d" % n
        name = "image%d.%s" % (n, p.rsplit(".", 1)[-1])
        media.append((name, data))
        rels.append('<Relationship Id="%s" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/%s"/>' % (rid, name))
        drawing = ('<w:r><w:drawing><wp:inline><wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="%s" descr="%s"/>'
                   '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                   '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="%d" name="%s"/><pic:cNvPicPr/></pic:nvPicPr>'
                   '<pic:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                   '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
                   '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>') % (cx, cy, n, name, xesc(alt or ""), n, name, rid, cx, cy)
        return para(drawing) + (para(_runs(alt), "Caption") if alt else "")
    if title:
        paras.append(para(_runs(title), "Title"))
    lines, i, code, table = (body or "").split("\n"), 0, None, []

    def flush_table():
        if not table:
            return
        rows = "".join("<w:tr>%s</w:tr>" % "".join('<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/></w:tcPr>%s</w:tc>' % para(_runs(c)) for c in r) for r in table)
        paras.append('<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="0" w:type="auto"/>'
                     '<w:tblBorders><w:top w:val="single" w:sz="4"/><w:bottom w:val="single" w:sz="4"/><w:insideH w:val="single" w:sz="4"/>'
                     '<w:left w:val="single" w:sz="4"/><w:right w:val="single" w:sz="4"/><w:insideV w:val="single" w:sz="4"/></w:tblBorders></w:tblPr>%s</w:tbl>' % rows)
        table.clear()
    while i < len(lines):
        line = lines[i]
        i += 1
        if code is not None:
            if re.match(r"^\s*```", line):
                code = None
            else:
                paras.append(para(_runs("`%s`" % line) if line.strip() else ""))
            continue
        if not re.match(r"^\s*\|.*\|\s*$", line):
            flush_table()
        if re.match(r"^\s*```", line):
            code = []
        elif re.match(r"^\s*\$\$", line) and not re.match(r"^\s*\$\$.*\$\$\s*$", line):
            block = [line.strip()[2:]]
            while i < len(lines) and "$$" not in lines[i]:
                block.append(lines[i])
                i += 1
            if i < len(lines):
                block.append(lines[i].split("$$")[0])
                i += 1
            paras.append(para(_runs("$$%s$$" % " ".join(b.strip() for b in block if b.strip())), "Equation"))
        elif re.match(r"^(#{1,6})\s+", line):
            n = min(3, len(re.match(r"^(#+)", line).group(1)))
            paras.append(para(_runs(line.lstrip("#").strip()), "Heading%d" % n))
        elif re.match(r"^\s*\|.*\|\s*$", line):
            if not re.match(r"^\s*\|[\s:|-]+\|\s*$", line):
                table.append([c.strip() for c in line.strip()[1:-1].split("|")])
        elif re.match(r"^\s*!\[[^\]]*\]\(/note-files/[^)]+\)\s*$", line):
            m = re.match(r"^\s*!\[([^\]]*)\]\(([^)]+)\)", line)
            paras.append(picture(m.group(2), m.group(1)))
        elif re.match(r"^\s*([-*+])\s+", line):
            paras.append(para(_runs("• " + re.sub(r"^\s*[-*+]\s+", "", line)), "ListParagraph"))
        elif re.match(r"^\s*\d+[.)]\s+", line):
            paras.append(para(_runs(line.strip()), "ListParagraph"))
        elif re.match(r"^\s*>\s?", line):
            paras.append(para(_runs(re.sub(r"^\s*>\s?", "", line)), "Quote"))
        elif line.strip():
            paras.append(para(_runs(IMG_REF.sub(lambda m: "[image: %s]" % (m.group(1) or "picture"), line.strip()))))
    flush_table()
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
           'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"><w:body>%s'
           '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1418" w:right="1418" w:bottom="1418" w:left="1418"/></w:sectPr>'
           '</w:body></w:document>') % "".join(paras)
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
              + "".join('<w:style w:type="paragraph" w:styleId="%s"><w:name w:val="%s"/><w:basedOn w:val="Normal"/><w:pPr>%s</w:pPr><w:rPr>%s</w:rPr></w:style>' % s for s in (
                  ("Title", "Title", '<w:spacing w:after="240"/>', '<w:b/><w:sz w:val="36"/>'),
                  ("Heading1", "heading 1", '<w:spacing w:before="240" w:after="120"/><w:outlineLvl w:val="0"/>', '<w:b/><w:sz w:val="30"/>'),
                  ("Heading2", "heading 2", '<w:spacing w:before="200" w:after="100"/><w:outlineLvl w:val="1"/>', '<w:b/><w:sz w:val="26"/>'),
                  ("Heading3", "heading 3", '<w:spacing w:before="160" w:after="80"/><w:outlineLvl w:val="2"/>', '<w:b/><w:sz w:val="23"/>'),
                  ("ListParagraph", "List Paragraph", '<w:ind w:left="360"/>', ""),
                  ("Quote", "Quote", '<w:ind w:left="567"/>', "<w:i/>"),
                  ("Equation", "Equation", '<w:jc w:val="center"/>', ""),
                  ("Caption", "caption", '<w:jc w:val="center"/>', '<w:i/><w:sz w:val="18"/>')))
              + '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
                   '<Default Extension="jpg" ContentType="image/jpeg"/><Default Extension="gif" ContentType="image/gif"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                   '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                  '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/_rels/document.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>%s</Relationships>' % "".join(rels))
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
        for name, data in media:
            z.writestr("word/media/" + name, data)
    return buf.getvalue()


def _image_size(data):
    """Pixel width and height of a PNG, JPEG or GIF, read from its header."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:4] == b"GIF8":
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker, size = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
            i += 2 + size
    return None


def data_url_bytes(url):
    m = re.match(r"^data:(image/[\w.+-]+);base64,(.+)$", url or "", re.S)
    if not m:
        raise ValueError("Not an image.")
    return base64.b64decode(m.group(2)), m.group(1)


def safe_name(title, ext):
    base = re.sub(r"[^\w\- ]+", "", title or "note").strip()[:80] or "note"
    return urllib.parse.quote(base) + "." + ext
