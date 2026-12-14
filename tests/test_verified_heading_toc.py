import pytest
from epub3itizer.verified_toc import append_verified_heading_toc

def fixture(tmp_path):
    nav=tmp_path/'nav.xhtml';nav.write_text('<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="toc"><ol><li><a href="cover.xhtml">開始</a></li></ol></nav></body></html>',encoding='utf8')
    for name,label in [('a.xhtml','第一章'),('b.xhtml','第二章')]:
        (tmp_path/name).write_text(f'<html xmlns="http://www.w3.org/1999/xhtml"><body><h2 id="chapter">{label}</h2><p>正文保留</p></body></html>',encoding='utf8')
    (tmp_path/'book.opf').write_text('<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="a" href="a.xhtml"/><item id="b" href="b.xhtml"/></manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>',encoding='utf8')
    return nav,[('a.xhtml','chapter','第一章'),('b.xhtml','chapter','第二章')]

def test_explicit_existing_heading_plan_preserves_body_and_original_entry(tmp_path):
    nav,entries=fixture(tmp_path);before=(tmp_path/'a.xhtml').read_bytes()
    append_verified_heading_toc(tmp_path,entries,'nav.xhtml','book.opf')
    text=nav.read_text(encoding='utf8');assert '開始' in text and 'a.xhtml#chapter' in text and 'b.xhtml#chapter' in text
    assert (tmp_path/'a.xhtml').read_bytes()==before

@pytest.mark.parametrize('bad',['label','id','order','outside'])
def test_invalid_heading_plan_never_partially_writes(tmp_path,bad):
    nav,entries=fixture(tmp_path);before=nav.read_bytes()
    if bad=='label':entries[1]=('b.xhtml','chapter','第三章')
    if bad=='id':entries[1]=('b.xhtml','missing','第二章')
    if bad=='order':entries.reverse()
    if bad=='outside':entries[1]=('../outside.xhtml','chapter','第二章')
    with pytest.raises(ValueError):append_verified_heading_toc(tmp_path,entries,'nav.xhtml','book.opf')
    assert nav.read_bytes()==before
