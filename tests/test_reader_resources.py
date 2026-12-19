from importlib.util import find_spec
from lxml import etree
import pytest
from epub3itizer.reader_resources import repair_reader_resources


KEEP_UNUSED = find_spec("tinycss2") is None


def setup_book(tmp_path, extra=''):
    (tmp_path / 'page.xhtml').write_text(f'<html xmlns="http://www.w3.org/1999/xhtml"><head><link href="used.css" rel="stylesheet"/>{extra}</head><body><img src="page.jpg"/></body></html>', encoding='utf-8')
    (tmp_path / 'used.css').write_text('@import "nested.css";body{margin:0}', encoding='utf-8')
    (tmp_path / 'nested.css').write_text('img{width:100%}', encoding='utf-8')
    (tmp_path / 'orphan.css').write_text('@import "cycle.css";.x{color:red}', encoding='utf-8')
    (tmp_path / 'cycle.css').write_text('@import "orphan.css";', encoding='utf-8')
    (tmp_path / 'page.jpg').write_bytes(b'image')
    items = ''.join(f'<item id="{name}" href="{name}.css" media-type="text/css"/>' for name in ('used', 'nested', 'orphan', 'cycle'))
    (tmp_path / 'content.opf').write_text(f'<package xmlns="http://www.idpf.org/2007/opf"><metadata><meta content="image" name="cover"/><meta property="rendition:layout">pre-paginated</meta></metadata><manifest>{items}<item id="page" href="page.xhtml" media-type="application/xhtml+xml"/><item id="image" href="page.jpg" media-type="image/jpeg"/></manifest><spine><itemref idref="page"/></spine></package>', encoding='utf-8')


def test_unused_cycle_removed_and_used_imports_content_preserved(tmp_path):
    setup_book(tmp_path)
    protected = {name: (tmp_path / name).read_bytes() for name in ('page.xhtml', 'page.jpg', 'used.css', 'nested.css')}
    repair_reader_resources(tmp_path, 'content.opf')
    assert (tmp_path / 'orphan.css').exists() == KEEP_UNUSED
    assert (tmp_path / 'cycle.css').exists() == KEEP_UNUSED
    assert protected == {name: (tmp_path / name).read_bytes() for name in protected}
    tree = etree.parse(str(tmp_path / 'content.opf'))
    assert tree.xpath('//*[local-name()="item"]/@id') == ['used', 'nested', *(['orphan', 'cycle'] if KEEP_UNUSED else []), 'page', 'image']
    meta = tree.xpath('//*[local-name()="meta" and @name="cover"]')[0]
    assert list(meta.attrib) == ['name', 'content'] and meta.get('content') == 'image'
    before = (tmp_path / 'content.opf').read_bytes()
    repair_reader_resources(tmp_path, 'content.opf')
    assert (tmp_path / 'content.opf').read_bytes() == before


@pytest.mark.parametrize('extra', ['<base href="elsewhere/"/>', '<script/>', '<style>@import "https://example.com/a.css";</style>', '<style>@import "orphan.css";</style>', '<style>body{background:url("orphan.css")}</style>'])
def test_ambiguous_or_inline_references_preserve_css(tmp_path, extra):
    setup_book(tmp_path, extra)
    repair_reader_resources(tmp_path, 'content.opf')
    assert (tmp_path / 'orphan.css').exists()
    assert (tmp_path / 'cycle.css').exists()


def test_non_fixed_layout_and_unmanifested_css_are_preserved(tmp_path):
    setup_book(tmp_path)
    opf = tmp_path / 'content.opf'
    opf.write_text(opf.read_text().replace('pre-paginated', 'reflowable'))
    repair_reader_resources(tmp_path, 'content.opf')
    assert (tmp_path / 'orphan.css').exists()

    opf.write_text(opf.read_text().replace('reflowable', 'pre-paginated'))
    (tmp_path / 'unknown.css').write_text('@import "orphan.css";')
    repair_reader_resources(tmp_path, 'content.opf')
    assert (tmp_path / 'orphan.css').exists()


def test_extensionless_unmanifested_import_is_not_assumed_unused(tmp_path):
    setup_book(tmp_path)
    (tmp_path / 'used.css').write_text('@import url("unknown");')
    (tmp_path / 'unknown').write_text('@import "orphan.css";')
    repair_reader_resources(tmp_path, 'content.opf')
    assert (tmp_path / 'orphan.css').exists()


def test_comic_without_layout_removes_only_unreachable_styles(tmp_path):
    setup_book(tmp_path)
    opf = tmp_path / 'content.opf'
    opf.write_text(opf.read_text().replace('<meta property="rendition:layout">pre-paginated</meta>', '<meta name="book-type" content="comic"/>'))
    (tmp_path / 'nav.xhtml').write_text('<html xmlns="http://www.w3.org/1999/xhtml"><head><link rel="stylesheet" href="nav.css"/></head><body>目錄</body></html>', encoding='utf-8')
    (tmp_path / 'nav.css').write_text('nav{color:red}', encoding='utf-8')
    opf.write_text(opf.read_text().replace('</manifest>', '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="navcss" href="nav.css" media-type="text/css"/></manifest>'))
    protected = {name: (tmp_path / name).read_bytes() for name in ('page.xhtml', 'page.jpg', 'used.css', 'nested.css', 'nav.xhtml', 'nav.css')}
    repair_reader_resources(tmp_path, 'content.opf')
    assert (tmp_path / 'orphan.css').exists() == KEEP_UNUSED
    assert protected == {name: (tmp_path / name).read_bytes() for name in protected}
    assert 'rendition:layout' not in opf.read_text()
