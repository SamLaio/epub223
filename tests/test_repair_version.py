from urllib.parse import quote, unquote
from zipfile import ZipFile

import pytest
from lxml import etree

from epub3itizer.cli import main
from epub3itizer.conversion import convert_epub2_to_epub3
from epub3itizer.repair import repair_epub


FONT = bytes(range(256)) * 8
ALGORITHM = "http://www.idpf.org/2008/embedding"


def make_package(path, version="2.0", font=False):
    epub3 = version == "3.0"
    metadata = '<meta property="dcterms:modified">2025-01-01T00:00:00Z</meta>' if epub3 else ""
    toc = "" if epub3 else ' toc="ncx"'
    doctype = "" if epub3 else '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">'
    with ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        if epub3:
            items = '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            z.writestr("OPS/nav.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="a.xhtml">First</a></li></ol></nav></body></html>')
        else:
            items = '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
            z.writestr("OPS/toc.ncx", """<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
            <head><meta name="dtb:uid" content="urn:example:book"/><meta name="dtb:depth" content="1"/><meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>
            <docTitle><text>Book</text></docTitle><navMap><navPoint id="first" playOrder="1"><navLabel><text>First</text></navLabel><content src="a.xhtml"/></navPoint></navMap></ncx>""")
        style = ""
        if font:
            name = "字 型/Test Font.otf"
            z.writestr("OPS/" + name, FONT)
            z.writestr("OPS/style.css", '@font-face{font-family:Test;src:url("' + quote(name) + '")}p{font-family:Test}')
            style = '<link rel="stylesheet" type="text/css" href="style.css"/>'
            items += f'<item id="font" href="{quote(name)}" media-type="application/vnd.ms-opentype"/><item id="css" href="style.css" media-type="text/css"/>'
            z.writestr("META-INF/encryption.xml", f"""<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" xmlns:enc="http://www.w3.org/2001/04/xmlenc#">
            <enc:EncryptedData><enc:EncryptionMethod Algorithm="{ALGORITHM}"/><enc:CipherData><enc:CipherReference URI="OPS/{quote(name)}"/></enc:CipherData></enc:EncryptedData></encryption>""")
        z.writestr("OPS/book.opf", f"""<package xmlns="http://www.idpf.org/2007/opf" version="{version}" unique-identifier="uid">
        <metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:example:book</dc:identifier><dc:title>Book</dc:title><dc:language>en</dc:language>{metadata}</metadata>
        <manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>{items}</manifest><spine{toc}><itemref idref="a"/></spine></package>""")
        z.writestr("OPS/a.xhtml", f'{doctype}<html xmlns="http://www.w3.org/1999/xhtml"><head><title>First</title>{style}</head><body><p>First</p></body></html>')


@pytest.mark.parametrize("cli", [False, True])
@pytest.mark.parametrize("existing", [False, True])
def test_reject_epub2(tmp_path, cli, existing, capsys):
    source, out = tmp_path / "two.epub", tmp_path / "out.epub"
    make_package(source)
    before = source.read_bytes()
    if existing:
        out.write_bytes(b"previous")
    if cli:
        assert main([str(source), "--repair-only", "--overwrite", "-o", str(out)]) == 1
        assert "EPUB2" in capsys.readouterr().err
    else:
        with pytest.raises(ValueError, match="EPUB2"):
            repair_epub(source, out)
    assert source.read_bytes() == before
    assert out.read_bytes() == b"previous" if existing else not out.exists()
    assert main([str(source), "-o", str(out), "--overwrite"]) == 0
    with ZipFile(out) as z:
        assert etree.fromstring(z.read("OPS/book.opf")).get("version") == "3.0"


def test_mixed_batch(tmp_path, capsys):
    books, out = tmp_path / "books", tmp_path / "out"
    books.mkdir()
    out.mkdir()
    for name in ("old", "new"):
        make_package(books / f"{name}.epub")
    make_package(books / "three.epub", "3.0")
    (out / "old_repaired.epub").write_bytes(b"previous")
    assert main([str(books), "--repair-only", "--output-dir", str(out), "--overwrite"]) == 1
    log = capsys.readouterr()
    assert "1 repaired, 2 failed" in log.out and "EPUB2" in log.err
    assert (out / "old_repaired.epub").read_bytes() == b"previous"
    assert not (out / "new_repaired.epub").exists()
    assert (out / "three_repaired.epub").is_file()


@pytest.mark.parametrize("operation", [repair_epub, convert_epub2_to_epub3])
def test_font_reference_from_package_root(tmp_path, operation):
    source, out = tmp_path / "font.epub", tmp_path / "out.epub"
    make_package(source, "3.0" if operation is repair_epub else "2.0", font=True)
    before = source.read_bytes()
    operation(source, out)
    assert source.read_bytes() == before
    with ZipFile(out) as z:
        encryption = etree.fromstring(z.read("META-INF/encryption.xml"))
        assert encryption.find(".//{*}EncryptionMethod").get("Algorithm") == ALGORITHM
        uri = encryption.find(".//{*}CipherReference").get("URI")
        assert unquote(uri) == "OPS/字_型/Test_Font.otf"
        assert z.read(unquote(uri)) == FONT
        opf = etree.fromstring(z.read("OPS/book.opf"))
        href = opf.find(".//{*}item[@id='font']").get("href")
        assert "OPS/" + unquote(href) == unquote(uri)
        assert unquote(href) in unquote(z.read("OPS/style.css").decode())


@pytest.mark.parametrize("version", ["", "1.0", "3.invalid", "4.0"])
def test_non_epub3_version_is_rejected(tmp_path, version):
    source = tmp_path / "book.epub"
    make_package(source, version)
    with pytest.raises(ValueError, match="EPUB3"):
        repair_epub(source, tmp_path / "out.epub")
    assert not (tmp_path / "out.epub").exists()

@pytest.mark.parametrize("version", ["2.0", "3.0"])
def test_batch_extensionless_selectors_and_per_book_warning(tmp_path, monkeypatch, capsys, version):
    import sys
    monkeypatch.setitem(sys.modules, "tinycss2", None)
    seed = tmp_path / "seed.epub"
    make_package(seed, version)
    books = tmp_path / "books"
    books.mkdir()
    for name in ("first", "second", "quiet"):
        with ZipFile(seed) as src, ZipFile(books / f"{name}.epub", "x") as dst:
            for entry in src.namelist():
                data = src.read(entry)
                if entry.endswith(".opf"):
                    data = data.replace(b"</manifest>", b'<item id="css" href="sheet" media-type="text/css"/></manifest>')
                    if name != "quiet":
                        data = data.replace(b"<spine", b'<spine page-progression-direction="rtl"')
                if entry.endswith("a.xhtml"):
                    data = data.replace(b"</head>", b'<link rel="stylesheet" type="text/css" href="sheet"/></head>')
                    data = data.replace(b"<p>First</p>", b'<p><cc imt-state="dual">First</cc></p>')
                dst.writestr(entry, data)
            dst.writestr("OPS/sheet", "cc[imt-state=dual]{color:red}.cc{color:blue}/* cc */")
    out = tmp_path / "out"
    args = ["--repair-only"] if version == "3.0" else []
    assert main([str(books), "--output-dir", str(out), *args]) == 0
    errors = capsys.readouterr().err
    assert errors.count("tinycss2") == 2
    assert "first.epub" in errors and "second.epub" in errors and "quiet.epub" not in errors
    results = list(out.glob("*.epub"))
    assert len(results) == 3
    for result in results:
        with ZipFile(result) as book:
            assert b"span.epub223-cc[data-imt-state=dual]{color:red}.cc{color:blue}" in book.read("OPS/sheet")
            assert b'data-imt-state="dual"' in book.read("OPS/a.xhtml")
            assert b'epub223-cc' in book.read("OPS/a.xhtml")
