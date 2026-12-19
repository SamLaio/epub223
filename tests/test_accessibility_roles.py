from lxml import etree
from epub3itizer.repair import repair_accessibility_roles


def test_roles_preserve_visible_content_links_and_existing_choices(tmp_path):
    opf = tmp_path / 'book.opf'
    opf.write_text('<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml"/></manifest></package>', encoding='utf-8')
    page = tmp_path / 'nav.xhtml'
    page.write_text('''<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body>
    <nav id="toc" epub:type="toc"><a href="#n">目錄</a></nav><nav id="pages" epub:type="page-list" role=" ">頁碼</nav>
    <a id="ref" href="#n" epub:type="noteref">註</a><a id="back" href="#ref" epub:type="backlink">返回</a><aside id="n" epub:type="footnote">註腳</aside>
    <nav id="chosen" epub:type="toc" role="navigation">自訂角色</nav><span id="wrong" epub:type="toc">保留</span>
    <a id="nolink" epub:type="noteref">沒有連結</a><nav id="ambiguous" epub:type="toc page-list">語意不明</nav>
    </body></html>''', encoding='utf-8')
    before = etree.fromstring(page.read_bytes())
    repair_accessibility_roles(tmp_path, 'book.opf')
    root = etree.fromstring(page.read_bytes())
    assert ''.join(root.itertext()) == ''.join(before.itertext())
    assert root.xpath('//@href') == before.xpath('//@href')
    for anchor, role in [('toc', 'doc-toc'), ('pages', 'doc-pagelist'), ('ref', 'doc-noteref'), ('back', 'doc-backlink'), ('n', 'doc-footnote'), ('chosen', 'navigation')]:
        assert root.xpath('//*[@id=$v]/@role', v=anchor) == [role]
    for anchor in ['wrong', 'nolink', 'ambiguous']:
        assert not root.xpath('//*[@id=$v]/@role', v=anchor)
    once = page.read_bytes()
    repair_accessibility_roles(tmp_path, 'book.opf')
    assert page.read_bytes() == once
    assert b'schema:accessibility' not in opf.read_bytes()


def test_epub2_and_unlisted_documents_are_unchanged(tmp_path):
    opf = tmp_path / 'book.opf'
    opf.write_text('<package xmlns="http://www.idpf.org/2007/opf" version="2.0"><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml"/></manifest></package>', encoding='utf-8')
    page = tmp_path / 'nav.xhtml'
    page.write_text('<nav xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" epub:type="toc"/>', encoding='utf-8')
    before = page.read_bytes()
    repair_accessibility_roles(tmp_path, 'book.opf')
    assert page.read_bytes() == before
    opf.write_text('<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest/></package>', encoding='utf-8')
    repair_accessibility_roles(tmp_path, 'book.opf')
    assert page.read_bytes() == before


def test_div_footnotes_preserve_structure_styles_and_existing_roles(tmp_path):
    (tmp_path / 'book.opf').write_text('<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest><item id="notes" href="notes.xhtml" media-type="application/xhtml+xml"/></manifest></package>', encoding='utf-8')
    page = tmp_path / 'notes.xhtml'
    page.write_text('''<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body>
    <div id="notes" class="footnotes" epub:type="footnotes"><ol><li>
    <div id="n" class="footnote" style="margin:0" epub:type="footnote"><p>已核實註腳<a href="#ref">↺</a></p></div>
    </li></ol></div><div id="chosen" epub:type="footnote" role="note">保留角色</div>
    <div id="ordinary">正文</div></body></html>''', encoding='utf-8')
    before = etree.fromstring(page.read_bytes())
    repair_accessibility_roles(tmp_path, 'book.opf')
    root = etree.fromstring(page.read_bytes())
    assert root.xpath('//*[@id="n"]/@role') == ['doc-footnote']
    assert root.xpath('//*[@id="chosen"]/@role') == ['note']
    assert not root.xpath('//*[@id="notes" or @id="ordinary"]/@role')
    root.xpath('//*[@id="n"]')[0].attrib.pop('role')
    assert etree.tostring(root) == etree.tostring(before)
    once = page.read_bytes()
    repair_accessibility_roles(tmp_path, 'book.opf')
    assert page.read_bytes() == once
