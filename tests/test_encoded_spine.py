import posixpath
from urllib.parse import quote, unquote
from zipfile import ZipFile

import pytest
from lxml import etree

from epub3itizer.cli import main
from epub3itizer.conversion import convert_epub2_to_epub3
from epub3itizer.repair import repair_epub


PATHS = [
    "My Text/ch1.xhtml", "中文/首頁.xhtml", "Text/章 節.xhtml",
    "中文 目錄/子 目錄/第 一章.xhtml", "正文/第二章.xhtml", "Text/page 2.xhtml",
]


def make_encoded_book(source, missing=False, *, epub3=False):
    hrefs = [quote(path) for path in PATHS]
    hrefs[3] = hrefs[3].replace(quote("中文"), "中文").replace(quote("章"), "章")
    hrefs[4] = hrefs[4].lower()
    items = "".join(f'<item id="c{i}" href="{href}" media-type="application/xhtml+xml"/>'
                    for i, href in enumerate(hrefs))
    refs = '<itemref idref="dangling"/>' + "".join(f'<itemref idref="c{i}"/>' for i in range(len(PATHS)))
    version = "3.0" if epub3 else "2.0"
    modified = '<meta property="dcterms:modified">2025-01-01T00:00:00Z</meta>' if epub3 else ""
    with ZipFile(source, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        if epub3:
            items += '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            z.writestr("OPS/nav.xhtml", f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="{hrefs[0]}">First</a></li></ol></nav></body></html>')
        z.writestr("OPS/book.opf", f"""<package xmlns="http://www.idpf.org/2007/opf" version="{version}" unique-identifier="uid">
          <metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:uuid:12345678-1234-4321-8321-123456789abc</dc:identifier><dc:title>Book</dc:title><dc:language>en</dc:language>{modified}</metadata>
          <manifest>{items}</manifest><spine>{refs}</spine></package>""")
        for i, path in enumerate(PATHS):
            if missing and i == 1:
                continue
            link = "../" * path.count("/") + hrefs[(i + 1) % len(PATHS)]
            z.writestr("OPS/" + path, f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en"><head><title>Chapter {i}</title></head><body><p>Chapter {i}</p><a href="{link}">Next</a></body></html>')


@pytest.mark.parametrize("repair", [True, False])
@pytest.mark.parametrize("cli", [True, False])
@pytest.mark.parametrize("missing", [False, True])
def test_encoded_spine(tmp_path, repair, cli, missing, capsys):
    source, out = tmp_path / "in.epub", tmp_path / "out.epub"
    make_encoded_book(source, missing, epub3=repair)
    before = source.read_bytes()
    out.write_bytes(b"keep\xff")
    operation = repair_epub if repair else convert_epub2_to_epub3
    if cli:
        args = ["--repair-only"] if repair else []
        assert main([str(source), "-o", str(out), "--overwrite", *args]) == int(missing)
    elif missing:
        with pytest.raises(ValueError, match="c1"):
            operation(source, out)
    else:
        operation(source, out)
    assert source.read_bytes() == before
    if missing:
        if cli:
            assert "c1" in capsys.readouterr().err
        assert out.read_bytes() == b"keep\xff"
        return
    assert "dangling" in capsys.readouterr().err
    with ZipFile(out) as z:
        package = etree.fromstring(z.read("OPS/book.opf"))
        manifest = {item.get("id"): "OPS/" + unquote(item.get("href"))
                    for item in package.findall("{*}manifest/{*}item")}
        assert set(manifest.values()) <= set(z.namelist())
        refs = package.findall("{*}spine/{*}itemref")
        assert [ref.get("idref") for ref in refs] == [f"c{i}" for i in range(len(PATHS))]
        for mid, path in manifest.items():
            doc = etree.fromstring(z.read(path))
            for a in doc.findall(".//{*}a"):
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(a.get("href").split("#")[0])))
                assert target in z.namelist()
                if mid.startswith("c"):
                    assert target == manifest[f"c{(int(mid[1:]) + 1) % len(PATHS)}"]


@pytest.mark.parametrize("unsafe", [
    "%2e%2e/out.xhtml", "%2Foutside.xhtml", "C%3A/out.xhtml", "%5C%5Cserver/share.xhtml",
])
def test_decoded_path_cannot_escape_package(tmp_path, unsafe):
    from epub3itizer.compat import EpubBookAdapter

    source = tmp_path / "input.epub"
    make_encoded_book(source)
    with EpubBookAdapter.open(source) as book:
        with pytest.raises(ValueError, match="Unsafe EPUB path"):
            book.resolve_bookpath(unsafe)
        assert book.resolve_bookpath("OPS/%2520.xhtml#part") == book.root_dir / "OPS/%20.xhtml"
