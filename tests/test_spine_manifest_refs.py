from zipfile import ZipFile

import pytest
from lxml import etree

from epub3itizer.cli import main
from epub3itizer.conversion import Opf_Converter


OPF = """<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">urn:uuid:12345678-1234-1234-1234-123456789abc</dc:identifier>
<dc:title>Test</dc:title><dc:language>en</dc:language></metadata>
<manifest>
<item id="1" href="extra.xhtml" media-type="application/xhtml+xml"/>
<item id="main" href="main.xhtml" media-type="application/xhtml+xml"/>
</manifest><spine>
<itemref idref="missing"/><itemref idref="id_1"/><itemref/><itemref idref=""/><itemref idref="  "/>
<itemref idref="main"/><itemref idref="1" linear="no"/>
</spine></package>"""


def check_spine(data):
    root = etree.fromstring(data)
    items = {e.get("id"): e for e in root.findall("{*}manifest/{*}item")}
    refs = root.findall("{*}spine/{*}itemref")
    assert all(ref.get("idref") in items for ref in refs)
    assert [(e.get("idref"), e.get("linear", "yes")) for e in refs
            if items[e.get("idref")].get("properties") != "nav"] == [
        ("main", "yes"), ("id_1", "no")
    ]


INVALID = OPF.replace('<itemref idref="main"/><itemref idref="1" linear="no"/>', '')


def check_warnings(stderr):
    assert "Warning: skipping invalid spine idref 'missing'" in stderr
    assert "Warning: skipping invalid spine idref ''" in stderr


def test_opf_converter_checks_original_ids(capsys):
    check_spine(Opf_Converter(OPF, {}, {}, {}, ["1", "main"]).get_opf3().encode())
    check_warnings(capsys.readouterr().err)


def test_converter_rejects_all_invalid():
    with pytest.raises(ValueError, match="no valid spine"):
        Opf_Converter(INVALID, {}, {}, {}, ["1", "main"]).get_opf3()


def make_source(tmp_path, opf):
    source = tmp_path / "source.epub"
    with ZipFile(source, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr("content.opf", opf)
        for name in ("main", "extra"):
            link = '<a href="extra.xhtml">Extra</a>' if name == "main" else ""
            z.writestr(name + ".xhtml", f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{name}</title></head><body><p>{name}{link}</p></body></html>')
    return source


def test_conversion_ignores_dangling_ref_matching_remapped_id(tmp_path, capsys):
    source = make_source(tmp_path, OPF)
    output = tmp_path / "out.epub"
    before = source.read_bytes()
    assert main([str(source), "-o", str(output)]) == 0
    check_warnings(capsys.readouterr().err)
    with ZipFile(output) as z:
        assert z.testzip() is None
        check_spine(z.read("content.opf"))
    assert source.read_bytes() == before


@pytest.mark.parametrize("existing", [False, True])
def test_cli_rejects_all_invalid_before_writing(tmp_path, capsys, existing):
    source = make_source(tmp_path, INVALID)
    before = source.read_bytes()
    output = tmp_path / "out.epub"
    if existing:
        output.write_bytes(b"keep")
    assert main([str(source), "-o", str(output)]) == 1
    assert "Error: no valid spine" in capsys.readouterr().err
    assert source.read_bytes() == before
    if existing:
        assert output.read_bytes() == b"keep"
    else:
        assert not output.exists()
