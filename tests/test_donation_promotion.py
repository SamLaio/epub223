import hashlib

import pytest
from lxml import etree

from epub3itizer import conversion as conv

TEXT = '如果你願意支援整理者，可以透過微信或支付寶掃碼打賞。感謝你的支援！'


@pytest.mark.parametrize('extra,shared,unknown', [('', False, False), ('<p>小說正文</p>', False, False), ('', True, False), ('', False, True)])
def test_verified_donation_page_needs_complete_text_and_known_images(tmp_path, monkeypatch, extra, shared, unknown):
    image = tmp_path / 'qr.jpg'
    image.write_bytes(b'known qr bytes')
    monkeypatch.setattr(conv, 'KNOWN_PROMOTIONAL_IMAGE_SHA256', set() if unknown else {hashlib.sha256(image.read_bytes()).hexdigest()})
    page = tmp_path / 'support.xhtml'
    page.write_text(f'<html xmlns="{conv.XHTML_NS}"><head><title>支援整理者</title></head><body><h2>支援整理者</h2><p>{TEXT}</p><div>微信<img src="qr.jpg"/></div><div>支付寶<img src="qr.jpg"/></div>{extra}</body></html>', encoding='utf8')
    link = '<img src="qr.jpg"/>' if shared else ''
    chapter = tmp_path / 'chapter.xhtml'
    chapter.write_text(f'<html xmlns="{conv.XHTML_NS}"><body><p>正文</p>{link}<a href="support.xhtml">附頁</a></body></html>', encoding='utf8')
    manifest = etree.fromstring(f'<manifest xmlns="{conv.OPF_NS}"><item id="s" href="support.xhtml"/><item id="q" href="qr.jpg"/><item id="c" href="chapter.xhtml"/></manifest>')
    conv.remove_known_image_only_promotions(tmp_path, '.', manifest, set())
    removed = not extra and not unknown
    assert page.exists() != removed
    assert image.exists() == (not removed or shared)
    assert ('href="support.xhtml"' in chapter.read_text(encoding='utf8')) != removed
    assert '正文' in chapter.read_text(encoding='utf8')
    snapshot = {p.name:p.read_bytes() for p in tmp_path.iterdir()}
    conv.remove_known_image_only_promotions(tmp_path, '.', manifest, set())
    assert snapshot == {p.name:p.read_bytes() for p in tmp_path.iterdir()}
