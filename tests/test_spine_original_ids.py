import zipfile

import pytest
from lxml import etree

from epub3itizer.conversion import convert_epub2_to_epub3
from epub3itizer.repair import repair_epub


def make_book(tmp_path, refs, *, epub3=False):
    path = tmp_path / "input.epub"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        version = "3.0" if epub3 else "2.0"
        modified = '<meta property="dcterms:modified">2025-01-01T00:00:00Z</meta>' if epub3 else ""
        nav = ""
        if epub3:
            nav = '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            z.writestr("nav.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="a.xhtml">First</a></li></ol></nav></body></html>')
        z.writestr("book.opf", f"""<package xmlns="http://www.idpf.org/2007/opf" version="{version}" unique-identifier="uid">
          <metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">book</dc:identifier><dc:title>Book</dc:title><dc:language>en</dc:language>{modified}</metadata>
          <manifest>{nav}
            <item id="1" href="a.xhtml" media-type="application/xhtml+xml"/>
            <item id="id_1" href="b.xhtml" media-type="application/xhtml+xml"/>
            <item id="navigation" href="c.xhtml" media-type="application/xhtml+xml"/>
            <item id="drawing" href="drawing.svg" media-type="image/svg+xml"/>
          </manifest><spine>{refs}</spine></package>""")
        z.writestr("drawing.svg", '<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"/></svg>')
        for name in "abc":
            z.writestr(name + ".xhtml", f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{name}</title></head><body><p>Chapter {name}</p><a href="a.xhtml">Appendix</a></body></html>')
    return path


def test_spine_matches_original_ids_before_normalization(tmp_path, capsys):
    source = make_book(tmp_path, '<itemref idref="id_1_2"/><itemref idref="navigation"/><itemref idref="id_1"/><itemref idref="1" linear="no"/>')
    with zipfile.ZipFile(convert_epub2_to_epub3(source)) as z:
        root = etree.fromstring(z.read("book.opf"))
    manifest = {i.get("id"): i.get("href") for i in root.findall("{*}manifest/{*}item")}
    refs = root.findall("{*}spine/{*}itemref")
    assert [(manifest[r.get("idref")], r.get("linear")) for r in refs] == [
        ("c.xhtml", None), ("b.xhtml", None), ("a.xhtml", "no")
    ]
    assert manifest["id_1"] == "b.xhtml"
    assert "id_1_2" in capsys.readouterr().err


def test_mixed_svg_spine_warns_when_dropping_duplicate(tmp_path, capsys):
    source = make_book(tmp_path, '<itemref idref="drawing"/><itemref idref="id_1"/><itemref idref="id_1"/>')
    with zipfile.ZipFile(convert_epub2_to_epub3(source)) as z:
        root = etree.fromstring(z.read("book.opf"))
    assert [r.get("idref") for r in root.findall("{*}spine/{*}itemref")] == ["drawing", "id_1"]
    assert "id_1" in capsys.readouterr().err


def test_invalid_spine_leaves_output_intact(tmp_path):
    source = make_book(tmp_path, '<itemref/><itemref idref="missing"/>')
    output = tmp_path / "existing.epub"
    output.write_bytes(b"original")
    with pytest.raises(ValueError, match="spine"):
        convert_epub2_to_epub3(source, output)
    assert output.read_bytes() == b"original"


def convert_opf(ids, refs):
    from src.opf_converter import Opf_Converter

    items = "".join(
        f'<item id="{mid}" href="{mid}.xhtml" media-type="application/xhtml+xml"/>'
        for mid in ids
    )
    opf = f"""<package xmlns="http://www.idpf.org/2007/opf" version="2.0">
        <metadata/><manifest>{items}</manifest><spine>{refs}</spine></package>"""
    return etree.fromstring(Opf_Converter(opf, {}, {}, {}, ids).get_opf3().encode())


def test_direct_converter_skips_dangling_refs_before_mapping(capsys):
    root = convert_opf(["1"], '<itemref idref="id_1"/><itemref idref="missing"/><itemref idref="1" linear="no"/>')
    refs = root.findall("{*}spine/{*}itemref")
    assert [(r.get("idref"), r.get("linear")) for r in refs] == [
        ("id_1", "no"), ("navid", None)
    ]
    warnings = capsys.readouterr().err
    assert "id_1" in warnings and "missing" in warnings


@pytest.mark.parametrize("refs", ['<itemref idref="id_1"/>', '<itemref/>', '<itemref idref="navid"/>'])
def test_direct_converter_rejects_all_invalid_refs(refs):
    with pytest.raises(ValueError, match="spine"):
        convert_opf(["1"], refs)


def test_direct_converter_preserves_real_collision_and_order():
    root = convert_opf(["1", "id_1"], '<itemref idref="id_1" linear="no"/><itemref idref="1"/>')
    refs = root.findall("{*}spine/{*}itemref")
    assert [(r.get("idref"), r.get("linear")) for r in refs] == [
        ("id_1", "no"), ("id_1_2", None), ("navid", None)
    ]


def test_direct_converter_accepts_empty_spine():
    root = convert_opf(["1"], "")
    assert [r.get("idref") for r in root.findall("{*}spine/{*}itemref")] == ["navid"]


def repair_source(tmp_path, refs, ids=("1",), write_files=True):
    source = tmp_path / "repair.epub"
    with zipfile.ZipFile(source, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        items = "".join(
            f'<item id="{mid}" href="{mid}.xhtml" media-type="application/xhtml+xml"/>'
            for mid in ids
        )
        z.writestr("book.opf", f"""<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
            <metadata/><manifest>{items}</manifest><spine>{refs}</spine></package>""")
        if not write_files:
            return source
        for mid in ids:
            z.writestr(mid + ".xhtml", f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{mid}</title></head><body><p>{mid}</p><a href="1.xhtml">Appendix</a></body></html>')
    return source


def test_repair_only_preserves_collision_order(tmp_path, capsys):
    refs = '<itemref idref="id_1"/><itemref idref="missing"/><itemref idref="1" linear="no"/>'
    source = repair_source(tmp_path, refs, ("1", "id_1"))
    with zipfile.ZipFile(repair_epub(source)) as z:
        root = etree.fromstring(z.read("book.opf"))
    manifest = {i.get("id"): i.get("href") for i in root.findall("{*}manifest/{*}item")}
    assert [(manifest[r.get("idref")], r.get("linear")) for r in root.findall("{*}spine/{*}itemref")] == [
        ("id_1.xhtml", None), ("1.xhtml", "no")
    ]
    assert "missing" in capsys.readouterr().err


@pytest.mark.parametrize("bad_id", ["id_1", "missing"])
def test_repair_only_rejects_dangling_before_second_cleanup(tmp_path, bad_id, capsys):
    source = repair_source(tmp_path, f'<itemref idref="{bad_id}"/>')
    output = tmp_path / "existing.epub"
    output.write_bytes(b"original")
    with pytest.raises(ValueError, match="spine"):
        repair_epub(source, output)
    assert output.read_bytes() == b"original"
    assert bad_id in capsys.readouterr().err


def test_repair_only_still_populates_empty_spine(tmp_path):
    with zipfile.ZipFile(repair_epub(repair_source(tmp_path, ""))) as z:
        root = etree.fromstring(z.read("book.opf"))
    assert [r.get("idref") for r in root.findall("{*}spine/{*}itemref")] == ["id_1"]


@pytest.mark.parametrize("repair", [False, True])
@pytest.mark.parametrize("cli", [False, True])
@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("refs", [
    '<itemref idref="1"/>', '', '<itemref idref="id_1"/>',
    '<itemref idref="navigation"/><itemref idref="1" linear="no"/>',
])
def test_missing_physical_chapter(tmp_path, repair, cli, existing, refs, capsys):
    from epub3itizer.cli import main

    if "navigation" in refs:
        source = repair_source(tmp_path, refs, ("navigation", "1"), write_files=False)
        with zipfile.ZipFile(source, "a") as z:
            z.writestr("1.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body>Extra</body></html>')
    else:
        source = repair_source(tmp_path, refs, write_files=False)
    before = source.read_bytes()
    output = tmp_path / "out.epub"
    if existing:
        output.write_bytes(b"keep\x00\xff")
    if cli:
        args = ["--repair-only"] if repair else []
        assert main([str(source), "-o", str(output), "--overwrite", *args]) == 1
        assert "spine" in capsys.readouterr().err
    else:
        with pytest.raises(ValueError, match="spine"):
            (repair_epub if repair else convert_epub2_to_epub3)(source, output)
    assert source.read_bytes() == before
    if existing:
        assert output.read_bytes() == b"keep\x00\xff"
    else:
        assert not output.exists()


@pytest.mark.parametrize("operation", [repair_epub, convert_epub2_to_epub3])
def test_empty_spine_fallback_uses_xhtml_order(tmp_path, operation):
    source = make_book(tmp_path, "", epub3=operation is repair_epub)
    with zipfile.ZipFile(operation(source)) as z:
        root = etree.fromstring(z.read("book.opf"))
    assert [r.get("idref") for r in root.findall("{*}spine/{*}itemref")] == [
        "id_1_2", "id_1", "navigation"
    ]


def test_direct_converter_uses_actual_manifest():
    from src.opf_converter import Opf_Converter

    opf = """<package xmlns="http://www.idpf.org/2007/opf" version="2.0">
        <metadata/><manifest><item id="1" href="a.xhtml" media-type="application/xhtml+xml"/>
        </manifest><spine><itemref idref="id_1"/></spine></package>"""
    with pytest.raises(ValueError, match="spine"):
        Opf_Converter(opf, {}, {}, {}, ["1", "id_1"]).get_opf3()


@pytest.mark.parametrize("operation", [repair_epub, convert_epub2_to_epub3])
def test_empty_spine_with_encoded_svg_only(tmp_path, operation):
    source = repair_source(tmp_path, "", write_files=False)
    with zipfile.ZipFile(source) as z:
        entries = {name: z.read(name) for name in z.namelist()}
    entries["book.opf"] = entries["book.opf"].replace(
        b'1.xhtml" media-type="application/xhtml+xml', b'page%201.svg" media-type="image/svg+xml'
    )
    entries["page 1.svg"] = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"/></svg>'
    with zipfile.ZipFile(source, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
    with zipfile.ZipFile(operation(source)) as z:
        root = etree.fromstring(z.read("book.opf"))
        item = root.find("{*}manifest/{*}item[@id='id_1']")
        assert item.get("media-type") == "image/svg+xml"
        assert z.read(item.get("href"))
    assert [r.get("idref") for r in root.findall("{*}spine/{*}itemref")] == ["id_1"]
