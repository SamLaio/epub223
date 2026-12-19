"""以引用可達性清理固定版面匯出器殘留；不調整有效 CSS 的 cascade。"""
from pathlib import Path
import warnings
from urllib.parse import unquote, urlsplit

from lxml import etree

OPF = 'http://www.idpf.org/2007/opf'


def unused_fixed_layout_css(root_dir: Path, package, opf: Path) -> set[Path]:
    # 部分圖片漫畫匯出器漏寫 rendition:layout；book-type 只決定是否
    # 啟用完整引用圖分析，實際刪除仍須證明所有文件與匯入鏈均不可達。
    if not package.xpath('//*[local-name()="meta" and ((@property="rendition:layout" and text()="pre-paginated") or (@name="book-type" and @content="comic"))]'):
        return set()
    try:
        import tinycss2
    except ModuleNotFoundError as exc:
        if exc.name != 'tinycss2':
            raise
        warnings.warn('未安裝 tinycss2，保留未引用的漫畫樣式表。')
        return set()
    root_dir = root_dir.resolve()
    styles = {}
    for item in package.findall(f'{{{OPF}}}manifest/{{{OPF}}}item'):
        if item.get('media-type') != 'text/css':
            continue
        uri = urlsplit(item.get('href', ''))
        path = (opf.parent / unquote(uri.path)).resolve()
        if uri.scheme or uri.netloc or not path.is_relative_to(root_dir) or not path.is_file():
            return set()
        styles[path] = item
    if not styles:
        return set()
    pending = set()
    seen = set()

    def reference(value, base, stylesheet=False):
        uri = urlsplit(value.strip())
        if uri.scheme or uri.netloc:
            # 遠端樣式不可完整解析，保守保留包內 CSS。
            if stylesheet or uri.path.lower().endswith('.css'):
                raise ValueError('遠端 CSS')
            return
        target = (base / unquote(uri.path)).resolve()
        if stylesheet and target not in styles:
            raise ValueError('未登錄或無法解析的樣式表')
        if target in styles:
            pending.add(target)

    def css_references(tokens, base):
        for token in tokens:
            kind = token.type
            if kind == 'error':
                raise ValueError('無法解析 CSS')
            if kind == 'url':
                reference(token.value, base)
            elif kind == 'function' and token.lower_name == 'url':
                values = [v for v in token.arguments if v.type not in ('whitespace', 'comment')]
                if len(values) != 1 or values[0].type != 'string':
                    raise ValueError('無法判讀 url()')
                reference(values[0].value, base)
            elif kind == 'at-rule' and token.lower_at_keyword == 'import':
                values = [v for v in token.prelude if v.type not in ('whitespace', 'comment')]
                if values and values[0].type == 'string':
                    reference(values[0].value, base, stylesheet=True)
                elif values and values[0].type == 'url':
                    reference(values[0].value, base, stylesheet=True)
                elif values and values[0].type == 'function' and values[0].lower_name == 'url':
                    args = [v for v in values[0].arguments if v.type not in ('whitespace', 'comment')]
                    if len(args) != 1 or args[0].type != 'string':
                        raise ValueError('無法解析 import url')
                    reference(args[0].value, base, stylesheet=True)
                else:
                    raise ValueError('無法解析 import')
            for attribute in ('prelude', 'content', 'arguments'):
                children = getattr(token, attribute, None)
                if children:
                    css_references(children, base)

    try:
        documents = set(root_dir.rglob('*.xhtml')) | set(root_dir.rglob('*.html')) | set(root_dir.rglob('*.htm')) | set(root_dir.rglob('*.svg'))
        for item in package.findall(f'{{{OPF}}}manifest/{{{OPF}}}item'):
            if item.get('media-type') in ('application/xhtml+xml', 'image/svg+xml', 'text/html'):
                uri = urlsplit(item.get('href', ''))
                if uri.scheme or uri.netloc:
                    raise ValueError('遠端文件')
                documents.add((opf.parent / unquote(uri.path)).resolve())
        for path in documents:
            if not path.resolve().is_relative_to(root_dir):
                raise ValueError('包外文件')
            tree = etree.parse(str(path), etree.XMLParser(resolve_entities=False, no_network=True))
            if tree.xpath('//*[@xml:base] | //*[local-name()="base" or local-name()="script"]', namespaces={'xml': 'http://www.w3.org/XML/1998/namespace'}):
                raise ValueError('動態內容或自訂基準')
            if tree.xpath('//processing-instruction("xml-stylesheet")'):
                raise ValueError('樣式處理指令')
            for node in tree.iter():
                if isinstance(node, etree._Entity):
                    raise ValueError('未展開的 XML 實體')
                if not isinstance(node.tag, str):
                    continue
                if etree.QName(node).localname == 'link' and 'stylesheet' in node.get('rel', '').lower().split():
                    reference(node.get('href', ''), path.parent, stylesheet=True)
                for name, value in node.attrib.items():
                    if etree.QName(name).localname.lower().startswith('on'):
                        raise ValueError('動態事件屬性')
                    if etree.QName(name).localname in ('href', 'src', 'data'):
                        reference(value, path.parent)
                    elif name == 'style':
                        css_references(tinycss2.parse_component_value_list(value), path.parent)
                if etree.QName(node).localname == 'style':
                    css_references(tinycss2.parse_stylesheet(''.join(node.itertext())), path.parent)
        while pending - seen:
            path = next(iter(pending - seen))
            seen.add(path)
            css_references(tinycss2.parse_stylesheet(path.read_text(encoding='utf-8-sig')), path.parent)
        # 有未登錄 CSS 時，不能證明其依賴關係；不清理。
        if any(path.resolve() not in styles for path in root_dir.rglob('*.css')):
            return set()
    except (OSError, UnicodeError, ValueError, etree.XMLSyntaxError):
        return set()
    return set(styles) - seen


def repair_reader_resources(root_dir: Path, opf_href: str) -> None:
    root_dir = root_dir.resolve()
    opf = root_dir / opf_href
    tree = etree.parse(str(opf), etree.XMLParser(resolve_entities=False, no_network=True))
    changed = False
    for meta in tree.xpath('//*[local-name()="metadata"]/*[local-name()="meta" and @name="cover"]'):
        if next(iter(meta.attrib), None) != 'name':
            attributes = dict(meta.attrib)
            meta.attrib.clear()
            meta.set('name', attributes.pop('name'))
            meta.attrib.update(attributes)
            changed = True
    removed = unused_fixed_layout_css(root_dir, tree.getroot(), opf)
    manifest = tree.find(f'{{{OPF}}}manifest')
    if manifest is not None:
        for item in list(manifest):
            path = (opf.parent / unquote(urlsplit(item.get('href', '')).path)).resolve()
            if item.get('media-type') == 'text/css' and path in removed:
                manifest.remove(item)
                changed = True
    if changed:
        opf.write_bytes(etree.tostring(tree, encoding='utf-8', xml_declaration=True))
        for path in removed:
            path.unlink()
