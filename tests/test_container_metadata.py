from pathlib import Path

import pytest
from lxml import etree

from epub3itizer.repair import repair_container_metadata

NS = 'urn:oasis:names:tc:opendocument:xmlns:container'
DS = 'http://www.w3.org/2000/09/xmldsig#'


def package(tmp_path, index=''):
    meta = tmp_path / 'META-INF'
    meta.mkdir()
    (tmp_path / 'book.opf').write_text('<package/>', encoding='utf-8')
    (tmp_path / 'body.xhtml').write_text('<html><body>正文保留</body></html>', encoding='utf-8')
    container = meta / 'container.xml'
    container.write_text(f'<container xmlns="{NS}" version="1.0"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles>{index}</container>', encoding='utf-8')
    return container


INDEX = '<files words="4" encrypt="true"><file uri="body.xhtml" words="4" encrypt="true"/></files>'


def test_known_index_and_unsigned_shell_cleanup_preserves_resources(tmp_path):
    container = package(tmp_path, INDEX)
    signatures = tmp_path / 'META-INF/signatures.xml'
    signatures.write_text(f'<signatures xmlns="{NS}" xmlns:d="{DS}"><d:Signature><d:SignedInfo/></d:Signature></signatures>', encoding='utf-8')
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file() and p != container}
    repair_container_metadata(tmp_path)
    root = etree.fromstring(container.read_bytes())
    assert root.find(f'{{{NS}}}files') is None
    assert root.find(f'{{{NS}}}rootfiles/{{{NS}}}rootfile').get('full-path') == 'book.opf'
    assert not signatures.exists()
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file() and p != container}
    once = container.read_bytes()
    repair_container_metadata(tmp_path)
    assert container.read_bytes() == once


@pytest.mark.parametrize('index', [INDEX.replace('body.xhtml', '../outside.xhtml'), INDEX.replace('body.xhtml', 'missing.xhtml'), INDEX.replace('words="4" encrypt="true"><file', 'extra="unknown" words="4" encrypt="true"><file'), INDEX.replace('/></files>', '/><unknown/></files>')])
def test_unknown_or_unresolvable_index_is_preserved(tmp_path, index):
    container = package(tmp_path, index)
    before = container.read_bytes()
    repair_container_metadata(tmp_path)
    assert container.read_bytes() == before


def test_encryption_declaration_and_complete_signature_are_preserved(tmp_path):
    container = package(tmp_path, INDEX)
    encryption = tmp_path / 'META-INF/encryption.xml'
    encryption.write_text('<encryption/>', encoding='utf-8')
    signatures = tmp_path / 'META-INF/signatures.xml'
    signatures.write_text(f'<signatures xmlns="{NS}" xmlns:d="{DS}"><d:Signature><d:SignedInfo/><d:SignatureValue>abc</d:SignatureValue></d:Signature></signatures>', encoding='utf-8')
    before = {p: p.read_bytes() for p in [container, encryption, signatures]}
    repair_container_metadata(tmp_path)
    assert all(p.read_bytes() == data for p, data in before.items())
