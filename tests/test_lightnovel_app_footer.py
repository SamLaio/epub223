from lxml import etree
from epub3itizer.conversion import remove_known_source_ad_paragraphs


def test_lightnovel_app_footer_keeps_afterword_credits_quotes_and_anchors():
    pitches = ['下載後請在24小時內刪除，輕書架不負擔任何責任', '請尊重翻譯、掃圖、錄入、校對的辛勤勞動，未經允許禁止轉載', '請尊重翻譯、掃圖、錄入、校對的辛勤勞動，轉載請保留資訊']
    root = etree.fromstring(('<html xmlns="http://www.w3.org/1999/xhtml"><body><p>輕書架：www.lightnovel.app</p><p>作者：古宮九時</p><p>翻譯：大夕陽</p>' + ''.join('<p>'+s+'</p>' for s in pitches) + '<blockquote><p>'+pitches[0]+'</p></blockquote><p id="keep">'+pitches[0]+'</p><p>作者後記：感謝閱讀。</p></body></html>').encode())
    remove_known_source_ad_paragraphs(root)
    paragraphs = root.xpath('/*[local-name()="html"]/*[local-name()="body"]/*[local-name()="p"]')
    assert all(''.join(p.itertext()) not in pitches for p in paragraphs if not p.get('id'))
    text = ''.join(root.itertext())
    assert '作者：古宮九時' in text and '翻譯：大夕陽' in text and '作者後記：感謝閱讀。' in text
    assert text.count(pitches[0]) == 2
    before = etree.tostring(root)
    remove_known_source_ad_paragraphs(root)
    assert etree.tostring(root) == before
    unrelated = etree.fromstring(('<html xmlns="http://www.w3.org/1999/xhtml"><body><p>'+pitches[0]+'</p></body></html>').encode())
    before = etree.tostring(unrelated)
    remove_known_source_ad_paragraphs(unrelated)
    assert etree.tostring(unrelated) == before


def test_tsdm_me_url_keeps_translator_afterword_and_quoted_url():
    root=etree.fromstring('<html xmlns="http://www.w3.org/1999/xhtml"><body><p>天使動漫：www.tsdm.me</p><p>譯者：陳士晉</p><blockquote><p>天使動漫：www.tsdm.me</p></blockquote><p>感謝各位閱讀本書。</p></body></html>'.encode())
    remove_known_source_ad_paragraphs(root)
    text=''.join(root.itertext())
    assert text.count('www.tsdm.me')==1
    assert '譯者：陳士晉' in text and '感謝各位閱讀本書。' in text
