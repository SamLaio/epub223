import zipfile

import pytest
from lxml import etree

from epub3itizer.compat import EpubBookAdapter


def package(tmp_path, tail=''):
    path = tmp_path / 'input.epub'
    opf = ('<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
           '<metadata/><manifest><item id="c" href="c.xhtml" media-type="application/xhtml+xml"/>'
           '</manifest><spine><itemref idref="c"/>' + tail + '</package>')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('META-INF/container.xml', '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="content.opf"/></rootfiles></container>')
        z.writestr('content.opf', opf)
        z.writestr('c.xhtml', '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>章</title></head><body><p>正文</p></body></html>')
    return path


def test_missing_final_spine_close_is_repaired_without_losing_order(tmp_path):
    path = package(tmp_path)
    before = path.read_bytes()
    with EpubBookAdapter.open(path) as book:
        assert book.epub_version() == '3.0'
        root = etree.parse(str(book.root_dir / 'content.opf'))
        assert root.xpath('//*[local-name()="spine"]/*/@idref') == ['c']
        assert root.xpath('//*[local-name()="manifest"]/*/@href') == ['c.xhtml']
        assert '正文' in (book.root_dir / 'c.xhtml').read_text(encoding='utf8')
        once = (book.root_dir / 'content.opf').read_bytes()
        book._load()
        assert (book.root_dir / 'content.opf').read_bytes() == once
    assert path.read_bytes() == before


@pytest.mark.parametrize('tail', ['<broken>', '<guide/>', '</spine><broken>', 'unexpected text', '<itemref idref="c"><extra/></itemref>'])
def test_ambiguous_or_other_malformed_package_is_not_guessed(tmp_path, tail):
    path = package(tmp_path, tail)
    before = path.read_bytes()
    with pytest.raises((etree.XMLSyntaxError, ValueError)):
        with EpubBookAdapter.open(path):
            pass
    assert path.read_bytes() == before
