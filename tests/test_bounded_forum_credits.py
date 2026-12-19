from lxml import etree
import pytest
from epub3itizer.conversion import remove_known_source_ad_paragraphs, XHTML_NS

LINES=['輕書架×天使動漫錄入組','作者：測試作者','插畫：測試畫家','譯者：測試譯者','錄入：kid','輕書架：https://www.lightnovel.life','天使動漫：www.tsdm.live','僅供個人學習交流使用，禁作商業用途','下載後請在24小時內刪除，天使動漫與輕書架不負擔任何責任','請尊重翻譯、掃圖、錄入、校對的辛勤勞動，轉載請保留資訊']
@pytest.mark.parametrize('layout',['paragraphs','spans'])
def test_verified_credit_blocks_keep_names_and_afterword(layout):
 lines=['——————————————',*LINES,'——————————————']
 block=''.join('<p>'+v+'</p>' for v in lines) if layout=='paragraphs' else '<p>'+ '<br/>'.join('<span>'+v+'</span>' for v in lines)+'</p>'
 root=etree.fromstring(f'<html xmlns="{XHTML_NS}"><body><h2>後記</h2>{block}<p>我感謝購買本書的讀者。正文仍完整。</p></body></html>')
 remove_known_source_ad_paragraphs(root)
 text=''.join(root.itertext())
 assert '錄入組' not in text and 'lightnovel' not in text and 'tsdm' not in text
 assert all(v in text for v in ['作者：測試作者','插畫：測試畫家','譯者：測試譯者','我感謝購買本書的讀者。正文仍完整。'])
 before=etree.tostring(root);remove_known_source_ad_paragraphs(root);assert etree.tostring(root)==before
@pytest.mark.parametrize('extra',['<span>不明正文</span>','<span id="keep"></span>','<a href="#note">註腳</a>'])
def test_unknown_mixed_or_anchored_credit_not_flattened(extra):
 block='<p>'+'<br/>'.join(LINES)+extra+'</p>'
 root=etree.fromstring(f'<html xmlns="{XHTML_NS}"><body>{block}<p>後記正文</p></body></html>')
 remove_known_source_ad_paragraphs(root)
 assert '錄入組' in ''.join(root.itertext()) and '後記正文' in ''.join(root.itertext())
