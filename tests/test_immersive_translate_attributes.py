import pytest
from lxml import etree
from epub3itizer.conversion import normalize_epubcheck_xhtml, sanitize_css, XHTML_NS


def test_translation_attributes_keep_values_text_links_and_foreign_attributes():
    root = etree.fromstring(f'<html xmlns="{XHTML_NS}" xmlns:f="urn:foreign" imt-state="dual"><head/><body imt-translation-dir="rtl" imt-trans-position="before"><p data-imt-unknown="keep" f:imt-state="foreign"><a href="#a" id="a">English 中文</a></p></body></html>')
    before = ''.join(root.itertext())
    normalize_epubcheck_xhtml(root)
    body = root.find(f'{{{XHTML_NS}}}body')
    assert root.get('data-imt-state') == 'dual' and root.get('imt-state') is None
    assert body.get('data-imt-translation-dir') == 'rtl'
    assert body.get('data-imt-trans-position') == 'before'
    assert ''.join(root.itertext()) == before
    assert root.xpath('//*[@id="a"]')[0].get('href') == '#a'
    assert root.xpath('//*[@data-imt-unknown]')[0].get('{urn:foreign}imt-state') == 'foreign'
    once = etree.tostring(root)
    normalize_epubcheck_xhtml(root)
    assert etree.tostring(root) == once


def test_translation_css_updates_only_attribute_names_in_selectors():
    css = '[imt-state="dual"] :is([imt-trans-position="before"],.x){content:"[imt-state]";--example:[imt-state]}@media screen{[imt-translation-dir=rtl]{color:red}}[data-imt-state=dual],[f|imt-state=dual],[imt-unknown=dual]{color:blue}'
    result = sanitize_css(css)
    assert '[data-imt-state="dual"] :is([data-imt-trans-position="before"],.x)' in result
    assert 'content:"[imt-state]";--example:[imt-state]' in result
    assert '[data-imt-translation-dir=rtl]' in result
    assert '[f|imt-state=dual],[imt-unknown=dual]' in result
    assert sanitize_css(result) == result


def test_conflicting_translation_attribute_values_are_not_overwritten():
    root = etree.fromstring(f'<html xmlns="{XHTML_NS}" imt-state="dual" data-imt-state="translation"><head/><body/></html>')
    with pytest.raises(ValueError, match='imt-state'):
        normalize_epubcheck_xhtml(root)
    assert root.get('imt-state') == 'dual' and root.get('data-imt-state') == 'translation'
