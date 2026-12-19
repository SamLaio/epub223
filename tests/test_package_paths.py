from urllib.parse import quote, unquote
from zipfile import ZipFile

import pytest
from lxml import etree

from epub3itizer.conversion import convert_epub2_to_epub3, sanitize_package_filenames
from epub3itizer.repair import repair_epub
from src.opf_converter import Opf_Converter
from test_encoded_spine import make_encoded_book


@pytest.mark.parametrize("href", ["missing.xhtml", "empty.xhtml", "../%2e%2e/out.xhtml", "A.xhtml"])
def test_direct_context(tmp_path, href):
    (tmp_path / "OPS").mkdir()
    (tmp_path / "OPS/a.xhtml").write_bytes(b"chapter")
    (tmp_path / "OPS/empty.xhtml").touch()
    opf = f"""<package xmlns="http://www.idpf.org/2007/opf" version="2.0">
    <metadata/><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>
    <item id="b" href="{href}" media-type="application/xhtml+xml"/></manifest>
    <spine><itemref idref="a"/><itemref idref="b" linear="no"/></spine></package>"""
    assert Opf_Converter(opf, {}, {}, {}, []).get_opf3()
    with pytest.raises(ValueError):
        Opf_Converter(opf, {}, {}, {}, [], package_root=tmp_path, opf_path="OPS/book.opf")
    fixed = opf.replace(href, "OPS/a.xhtml")
    result = Opf_Converter(fixed, {}, {}, {}, [], package_root=tmp_path, opf_path="OPS/book.opf")
    assert 'href="OPS/a.xhtml"' not in result.get_opf3()


@pytest.mark.parametrize("operation", [convert_epub2_to_epub3, repair_epub])
@pytest.mark.parametrize("both", [True, False])
def test_prefix_and_spaces(tmp_path, operation, both):
    source, out = tmp_path / "in.epub", tmp_path / "out.epub"
    make_encoded_book(tmp_path / "base.epub", epub3=operation is repair_epub)
    with ZipFile(tmp_path / "base.epub") as base, ZipFile(source, "w") as z:
        for name in base.namelist():
            data = base.read(name)
            if name.endswith(".opf"):
                data = data.replace(b'My%20Text/', b'OPS/My%20Text/')
            z.writestr(name, data)
        if both:
            z.writestr("OPS/OPS/My Text/ch1.xhtml", base.read("OPS/My Text/ch1.xhtml").replace(b"Chapter 0", b"Nested"))
    operation(source, out)
    with ZipFile(out) as z:
        opf = etree.fromstring(z.read("OPS/book.opf"))
        path = "OPS/" + unquote(opf.find(".//{*}item[@id='c0']").get("href"))
        assert (b"Nested" in z.read(path)) == both
        assert all(" " not in name for name in z.namelist())


def test_directory_collision_and_links(tmp_path):
    for folder in ("章 一", "章_一"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "b.svg").write_text(folder, encoding="utf8")
    href = quote("章 一/b.svg")
    (tmp_path / "a.smil").write_text(f'<text src="{href}#p"/>')
    (tmp_path / "a.css").write_text(f'p{{background:url({href})}}')
    (tmp_path / "章 一/a.svg").write_text('<use xlink:href="../%E7%AB%A0_%E4%B8%80/b.svg#x"/>')
    sanitize_package_filenames(tmp_path)
    target = tmp_path / "章_一_1/b.svg"
    assert target.read_text(encoding="utf8") == "章 一"
    assert (tmp_path / "章_一/b.svg").read_text(encoding="utf8") == "章_一"
    assert "章_一_1/b.svg#p" in unquote((tmp_path / "a.smil").read_text())
    assert "章_一_1/b.svg" in unquote((tmp_path / "a.css").read_text())
    assert "../章_一/b.svg#x" in unquote(target.with_name("a.svg").read_text())


@pytest.mark.parametrize("operation", [convert_epub2_to_epub3, repair_epub])
@pytest.mark.parametrize("pair", [("Text/A.xhtml", "Text/a.xhtml"), ("Text/A.xhtml", "text/b.xhtml")])
def test_case_sensitive_zip(tmp_path, operation, pair):
    source, out = tmp_path / "in.epub", tmp_path / "out.epub"
    make_encoded_book(tmp_path / "base.epub", epub3=operation is repair_epub)
    with ZipFile(tmp_path / "base.epub") as base, ZipFile(source, "w") as z:
        for name in ("mimetype", "META-INF/container.xml", "OPS/book.opf"):
            data = base.read(name)
            if name.endswith(".opf"):
                package = etree.fromstring(data)
                for section in ("manifest", "spine"):
                    parent = package.find("{*}" + section)
                    for child in list(parent):
                        if child.get("properties") != "nav":
                            parent.remove(child)
                if operation is repair_epub:
                    z.writestr("OPS/nav.xhtml", base.read("OPS/nav.xhtml").replace(b"My%20Text/ch1.xhtml", pair[0].encode()))
                for i, href in enumerate(pair):
                    mid = f"ch{i}"
                    etree.SubElement(package.find("{*}manifest"), "item", id=mid, href=href,
                                     **{"media-type": "application/xhtml+xml"})
                    etree.SubElement(package.find("{*}spine"), "itemref", idref=mid)
                    z.writestr("OPS/" + href, f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{mid}</title></head><body><p>{mid}</p></body></html>')
                data = etree.tostring(package)
            z.writestr(name, data)
    operation(source, out)
    with ZipFile(out) as z:
        package = etree.fromstring(z.read("OPS/book.opf"))
        for mid in ("ch0", "ch1"):
            href = package.find(f".//{{*}}item[@id='{mid}']").get("href")
            assert mid.encode() in z.read("OPS/" + unquote(href))


@pytest.mark.parametrize("operation", [convert_epub2_to_epub3, repair_epub])
def test_opf_parent_renamed(tmp_path, operation):
    make_encoded_book(tmp_path / "base.epub", epub3=operation is repair_epub)
    source, out = tmp_path / "in.epub", tmp_path / "out.epub"
    with ZipFile(tmp_path / "base.epub") as base, ZipFile(source, "w") as z:
        for name in base.namelist():
            data = base.read(name)
            if name == "META-INF/container.xml":
                data = data.replace(b"OPS/", "書 包/".encode())
            z.writestr(name.replace("OPS/", "書 包/"), data)
    operation(source, out)
    with ZipFile(out) as z:
        container = etree.fromstring(z.read("META-INF/container.xml"))
        assert container.find(".//{*}rootfile").get("full-path") == "書_包/book.opf"
        assert "書_包/book.opf" in z.namelist()


@pytest.mark.parametrize("operation", [convert_epub2_to_epub3, repair_epub])
@pytest.mark.parametrize("href", ["OPS/My%20Text/CH1.xhtml", "OPS/../My%20Text/missing.xhtml",
                                  "OPS/%2e%2e/%2e%2e/%2e%2e/My%20Text/ch1.xhtml"])
def test_no_prefix_guess_or_escape(tmp_path, operation, href):
    make_encoded_book(tmp_path / "base.epub", epub3=operation is repair_epub)
    source, out = tmp_path / "in.epub", tmp_path / "out.epub"
    with ZipFile(tmp_path / "base.epub") as base, ZipFile(source, "w") as z:
        for name in base.namelist():
            data = base.read(name)
            if name.endswith(".opf"):
                data = data.replace(b"My%20Text/ch1.xhtml", href.encode())
            z.writestr(name, data)
    before = source.read_bytes()
    out.write_bytes(b"keep")
    with pytest.raises(ValueError, match="Unsafe EPUB path|c0"):
        operation(source, out)
    assert source.read_bytes() == before and out.read_bytes() == b"keep"
