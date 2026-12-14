import pytest
from lxml import etree
from epub3itizer.conversion import repair_missing_xhtml_references, XHTML_NS, EPUB_NS

@pytest.mark.parametrize('duplicate,valid',[(False,False),(True,False),(False,True)])
def test_stale_nav_fragment_only_matches_unique_heading_in_same_split_group(tmp_path,duplicate,valid):
    nav=tmp_path/'nav.xhtml'
    nav.write_text(f'<html xmlns="{XHTML_NS}" xmlns:epub="{EPUB_NS}"><body><nav epub:type="toc"><ol><li><a href="part0003_split_000.xhtml#old">第一章 測試</a></li></ol></nav></body></html>',encoding='utf8')
    first=tmp_path/'part0003_split_000.xhtml'
    first.write_text(f'<html xmlns="{XHTML_NS}"><body><p'+(' id="old"' if valid else '')+'>章前內容</p></body></html>',encoding='utf8')
    body=f'<html xmlns="{XHTML_NS}"><body><h1 id="calibre_pb_0">第一章 測試</h1><p>正文完整保留</p></body></html>'
    (tmp_path/'part0003_split_001.xhtml').write_text(body,encoding='utf8')
    if duplicate:(tmp_path/'part0003_split_002.xhtml').write_text(body,encoding='utf8')
    (tmp_path/'unrelated.xhtml').write_text(body,encoding='utf8')
    originals={p.name:p.read_bytes() for p in tmp_path.iterdir() if p.name!='nav.xhtml'}
    repair_missing_xhtml_references(tmp_path)
    href=etree.parse(str(nav)).xpath('//*[local-name()="a"]/@href')[0]
    expected='part0003_split_000.xhtml#old' if valid else 'part0003_split_000.xhtml' if duplicate else 'part0003_split_001.xhtml#calibre_pb_0'
    assert href==expected
    assert originals=={p.name:p.read_bytes() for p in tmp_path.iterdir() if p.name!='nav.xhtml'}
    once=nav.read_bytes();repair_missing_xhtml_references(tmp_path);assert nav.read_bytes()==once
