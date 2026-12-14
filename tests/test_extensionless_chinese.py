from epub3itizer.chinese import convert_chinese_in_package

def test_converts_manifest_xhtml_without_extension_and_preserves_other_files(tmp_path):
    ops=tmp_path/'OPS';ops.mkdir();(ops/'Text').mkdir()
    (ops/'content.opf').write_text('<package xmlns="http://www.idpf.org/2007/opf"><manifest><item href="Text/chapter%201" media-type="application/xhtml+xml"/></manifest></package>',encoding='utf-8')
    doc=ops/'Text/chapter 1';doc.write_text('<html xmlns="http://www.w3.org/1999/xhtml"><body><p>实时信息</p></body></html>',encoding='utf-8')
    other=ops/'binary';other.write_bytes(b'\xff\x00')
    convert_chinese_in_package(tmp_path,'s2tw')
    assert '即時資訊' in doc.read_text(encoding='utf-8')
    assert other.read_bytes()==b'\xff\x00'
    before=doc.read_bytes();convert_chinese_in_package(tmp_path,'s2tw');assert doc.read_bytes()==before

def test_full_conversion_retains_extensionless_spine_and_converts_body(tmp_path):
    import zipfile
    from lxml import etree as E
    from epub3itizer.conversion import convert_epub2_to_epub3
    source=tmp_path/'source.epub';output=tmp_path/'converted.epub'
    with zipfile.ZipFile(source,'w') as z:
        z.writestr('mimetype','application/epub+zip')
        z.writestr('META-INF/container.xml','<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr('content.opf','<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="uid"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>測試</dc:title><dc:language>zh</dc:language><dc:identifier id="uid">test-id</dc:identifier></metadata><manifest><item id="ch" href="chapter" media-type="application/xhtml+xml"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/></manifest><spine toc="ncx"><itemref idref="ch"/></spine></package>')
        z.writestr('chapter','<html xmlns="http://www.w3.org/1999/xhtml"><head><title>正文</title></head><body><p>实时信息</p></body></html>')
        z.writestr('toc.ncx','<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="test-id"/></head><docTitle><text>測試</text></docTitle><navMap><navPoint id="p1" playOrder="1"><navLabel><text>正文</text></navLabel><content src="chapter"/></navPoint></navMap></ncx>')
    convert_epub2_to_epub3(source,output,convert_chinese='s2tw')
    with zipfile.ZipFile(output) as z:
        package=E.fromstring(z.read('content.opf'));ns={'o':'http://www.idpf.org/2007/opf'}
        assert package.find('o:manifest/o:item[@id="ch"]',ns).get('media-type')=='application/xhtml+xml'
        assert package.find('o:spine/o:itemref[@idref="ch"]',ns) is not None
        assert '即時資訊' in z.read('chapter').decode('utf-8')
