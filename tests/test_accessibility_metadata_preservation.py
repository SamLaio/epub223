from lxml import etree
from epub3itizer.conversion import cleanup_opf_manifest


def test_reserved_accessibility_metadata_survives_cleanup_without_prefix_declaration(tmp_path):
    page = tmp_path / 'body.xhtml'
    page.write_text('<html xmlns="http://www.w3.org/1999/xhtml"><head><title>正文</title></head><body><p>正文保留</p></body></html>', encoding='utf-8')
    metadata = '''<meta property="schema:accessMode">textual</meta>
    <meta property="schema:accessMode">visual</meta>
    <meta property="schema:accessModeSufficient">textual</meta>
    <meta property="schema:accessibilityFeature">tableOfContents</meta>
    <meta property="schema:accessibilityHazard">unknown</meta>
    <meta property="schema:accessibilitySummary" xml:lang="zh-Hant">圖片替代文字待核實。</meta>
    <meta property="schema:softwareVersion">既有製作資訊</meta>
    <meta property="a11y:certifiedBy">既有出版者聲明</meta>
    <meta property="custom:note">明確宣告的自訂資料</meta>
    <meta property="undeclared:residue">未宣告殘留</meta>'''
    opf = tmp_path / 'content.opf'
    opf.write_text(f'''<package xmlns="http://www.idpf.org/2007/opf" version="3.0" prefix="custom: https://example.org/vocab/">
    <metadata>{metadata}</metadata><manifest><item id="body" href="body.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="body"/></spine></package>''', encoding='utf-8')
    def entries():
        return [(m.get('property'), m.text, m.get('{http://www.w3.org/XML/1998/namespace}lang')) for m in etree.parse(str(opf)).xpath('//*[local-name()="meta"][@property]') if m.get('property') != 'dcterms:modified']
    expected = [e for e in entries() if not e[0].startswith('undeclared:')]
    original_body = page.read_bytes()
    for _ in range(2):
        cleanup_opf_manifest(tmp_path, 'content.opf')
        assert entries() == expected
        assert page.read_bytes() == original_body
