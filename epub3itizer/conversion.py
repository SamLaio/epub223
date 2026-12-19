#!/usr/bin/env python3
from __future__ import annotations

import html
import json
import hashlib
import mimetypes
import posixpath
import re
import sys
import uuid
import zipfile
from html.parser import HTMLParser
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote, unquote, urlsplit

from lxml import etree
try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional BMP repair dependency
    Image = None

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from html_namedentities import named_entities  # noqa: E402
from opf_converter import Opf_Converter, PackagePaths  # noqa: E402
from .chinese import convert_chinese_in_package  # noqa: E402
from .compat import EpubBookAdapter, update_cipher_references  # noqa: E402

XHTML_NS = "http://www.w3.org/1999/xhtml"
OPF_NS = "http://www.idpf.org/2007/opf"
DC_NS = "http://purl.org/dc/elements/1.1/"
XLINK_NS = "http://www.w3.org/1999/xlink"
NCX_NS = "http://www.daisy.org/z3986/2005/ncx/"
EPUB_NS = "http://www.idpf.org/2007/ops"
RECOVER_XML_PARSER = etree.XMLParser(
    remove_blank_text=False,
    resolve_entities=False,
    load_dtd=False,
    no_network=True,
    huge_tree=True,
    recover=True,
)
HTML5_HTTP_EQUIV = {
    "content-type",
    "default-style",
    "x-ua-compatible",
    "refresh",
    "content-security-policy",
}
HTML5_DIMENSION_ELEMENTS = {"canvas", "embed", "iframe", "img", "input", "object", "source", "video"}
JAVASCRIPT_MEDIA_TYPES = {"application/javascript", "application/ecmascript", "text/javascript", "text/ecmascript"}
CALIBRE_BOOKMARKS = {"meta-inf/calibre_bookmarks.txt"}
PRIVATE_RESIDUE_FILENAMES = {"provider.txt", "calibre_bookmarks.txt"}
# 人工逐張確認的純網站宣傳圖；檔名、站名或一般漫畫圖片不作判斷依據。
KNOWN_PROMOTIONAL_IMAGE_SHA256 = {
    "a1b3ed0f6d4c8be6c3d9f4503ed399480a6366fd07643ce6755bb53c2f34d235",  # 整理者支付寶打賞QR圖
    "d831bd081198bb702d77706c4d8fedddf8c7d163d83ed4f251f99e22e539fec1",  # 整理者微信打賞QR圖
    "2668f1cbea3d25969bed79d4b4ec08c606c878513632305b19d096320a4c057c",  # 鏡文學延伸閱讀純QR碼
    "ab274662baf612f8a6794791fbd847af98808a60f39622da182d07d50dbe9e18",  # 滿屋書香純導流圖片
    "65371dd5bedfb6295665c2b2d52d0dc1bfff038734ed8e446cd7bcf3d6242fdd",
    "cef0217bfcd76756642941eb395a4a3cd3c87afd5bdd66eea8e47f8d2b8fe8b0",
    "f273f91290fce6aae15b722b0b4e6c4534d32c6cdb8653b9a2099f6e89fadcc3",
    "1d447b7c06b90cb2eddd07d49ec43ec02f1b5616f5ddc1372f845f9f9fc530df",
    "5634c760fe6c86ed50cfaef972ba03c478646a5e43c87eca30d40c07973876e6",  # 周讀／幸福的味道純宣傳頁QR圖
}
# 去除空白後的完整純宣傳頁文字指紋；增添正文或署名便不再匹配。
KNOWN_PROMOTIONAL_DOCUMENT_TEXT_SHA256 = {
    "b850a8f1f2a1c52cffbc85bf75afb0305434ae30155a0f6810120d33c0e66986",  # 已核對完整整理者打賞頁
    "c571076734b4ae64b966d46799e93aabe6490cdd5db3fa730400d844cc114716",
}
# 正文／註解後完整宣傳區塊指紋；須同時驗證每張圖片，不能按起始句刪尾段。
KNOWN_PROMOTIONAL_SUFFIX_TEXT_SHA256 = {
    "7b76b7761a31ed0db4dc42b3a29dec203cf449b799f0e353eb28a9c3084d6053",
}
PRIVATE_CSS_PROPERTIES = {"duokan-text-indent", "text-spacing-trim"}
LIST_CONTAINER_ELEMENTS = {"menu", "ol", "ul"}
FOREIGN_IMAGE_SUFFIXES = {".emf", ".wmf"}
RASTER_IMAGE_SUFFIXES = {".gif", ".jpeg", ".jpg", ".png", ".webp"}
PRIVATE_XHTML_ATTRS = {"active", "aid", "kimageraw", "kmoetag"}
PHRASING_PARENT_ELEMENTS = {
    "a",
    "abbr",
    "b",
    "bdi",
    "bdo",
    "cite",
    "code",
    "data",
    "del",
    "dfn",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "i",
    "ins",
    "kbd",
    "mark",
    "p",
    "q",
    "s",
    "samp",
    "small",
    "span",
    "strong",
    "sub",
    "sup",
    "time",
    "u",
    "var",
}
BLOCK_TO_INLINE_ELEMENTS = {"address", "article", "aside", "blockquote", "div", "dl", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "li", "nav", "ol", "p", "section", "table", "ul"}
XHTML_TAG_RENAMES = {
    "case": "div",
    "cc": "span",
    "chmetcnv": "span",
    "chsdate": "span",
    "debagame": "div",
    "defaultcase": "div",
    "do": "span",
    "fa": "span",
    "h": "p",
    "la": "span",
    "mi": "span",
    "order": "span",
    "ploc": "span",
    "pubu": "div",
    "r": "span",
    "re": "span",
    "si": "span",
    "so": "span",
    "spen": "span",
    "spine": "div",
    "ti": "span",
    "tt": "span",
}
SAFE_RENAMED_TAG_ATTRS = {"class", "id", "lang", "style", "title", "xml:lang"}
HTML5_NAME_ELEMENTS = {"button", "fieldset", "form", "iframe", "input", "map", "meta", "object", "output", "param", "select", "textarea"}
HTML_TAG_NAME_ATTR_RESIDUES = (
    PHRASING_PARENT_ELEMENTS
    | BLOCK_TO_INLINE_ELEMENTS
    | HTML5_DIMENSION_ELEMENTS
    | LIST_CONTAINER_ELEMENTS
    | {"br", "caption", "col", "colgroup", "dd", "dt", "figcaption", "hr", "label", "tbody", "tfoot", "thead", "th", "tr"}
)
XML_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.:-]*$")
OPF_PROPERTY_TOKEN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.:-]*$")
DC_METADATA_ELEMENTS = {
    "contributor",
    "coverage",
    "creator",
    "date",
    "description",
    "format",
    "identifier",
    "language",
    "publisher",
    "relation",
    "rights",
    "source",
    "subject",
    "title",
    "type",
    "meta",
}

_guide_epubtype_map = {
    "acknowledgements": "acknowledgments",
    "other.afterword": "afterword",
    "other.appendix": "appendix",
    "other.backmatter": "backmatter",
    "bibliography": "bibliography",
    "text": "bodymatter",
    "other.chapter": "chapter",
    "colophon": "colophon",
    "other.conclusion": "conclusion",
    "other.contributors": "contributors",
    "copyright-page": "copyright-page",
    "cover": "cover",
    "dedication": "dedication",
    "other.division": "division",
    "epigraph": "epigraph",
    "other.epilogue": "epilogue",
    "other.errata": "errata",
    "other.footnotes": "footnotes",
    "foreword": "foreword",
    "other.frontmatter": "frontmatter",
    "glossary": "glossary",
    "other.halftitlepage": "halftitlepage",
    "other.imprint": "imprint",
    "other.imprimatur": "imprimatur",
    "index": "index",
    "other.introduction": "introduction",
    "other.landmarks": "landmarks",
    "other.loa": "loa",
    "loi": "loi",
    "lot": "lot",
    "other.lov": "lov",
    "notes": "",
    "other.notice": "notice",
    "other.other-credits": "other-credits",
    "other.part": "part",
    "other.preamble": "preamble",
    "preface": "preface",
    "other.prologue": "prologue",
    "other.rearnotes": "rearnotes",
    "other.subchapter": "subchapter",
    "title-page": "titlepage",
    "toc": "toc",
    "other.volume": "volume",
    "other.warning": "warning",
}

IS_NAMED_ENTITY = re.compile(r"(&\w+;)")
IS_MISSING_SEMICOLON_ENTITY = re.compile(r"&([A-Za-z][A-Za-z0-9]+)(?=[\"'\s/>])")

XML_PARSER = etree.XMLParser(
    remove_blank_text=False,
    resolve_entities=False,
    load_dtd=False,
    no_network=True,
    huge_tree=True,
)


@dataclass
class TocNode:
    label: str
    href: str
    children: List["TocNode"]


def convert_named_entities(text: str) -> str:
    pieces = IS_NAMED_ENTITY.split(text)
    for i in range(1, len(pieces), 2):
        piece = pieces[i]
        sval = named_entities.get(piece[1:], "")
        if sval != "":
            pieces[i] = "&#%d;" % ord(sval)
    text = "".join(pieces)

    def replace_missing_semicolon(match: re.Match[str]) -> str:
        sval = named_entities.get(match.group(1), "")
        if not sval:
            return match.group(0)
        return "&#%d;" % ord(sval)

    return IS_MISSING_SEMICOLON_ENTITY.sub(replace_missing_semicolon, text)


def read_text_file(path: Path) -> str:
    data = path.read_bytes()
    declared = re.search(br"""encoding\s*=\s*["']([^"']+)["']""", data[:256], re.IGNORECASE)
    encodings = ["utf-8", "utf-8-sig"]
    if declared:
        try:
            encodings.insert(0, declared.group(1).decode("ascii", errors="ignore"))
        except Exception:
            pass
    encodings.extend(["cp950", "big5", "gb18030"])
    seen: set[str] = set()
    for encoding in encodings:
        normalized = encoding.lower()
        if normalized in seen:
            continue
        seen.add(normalized)
        try:
            return data.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("utf-8", errors="strict")


def write_text_file(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8", newline="\n")


def strip_fragment(href: str) -> str:
    return href.split("#", 1)[0]


def split_href(href: str) -> Tuple[str, str]:
    base, frag = href.split("#", 1) if "#" in href else (href, "")
    if frag:
        return base, "#" + frag
    return base, ""


def resolve_zip_href(base_dir: str, href: str) -> str:
    base, frag = split_href(href)
    parts = urlsplit(base)
    if parts.scheme or parts.netloc:
        return href
    if base == "":
        return href
    joined = posixpath.normpath(posixpath.join(base_dir, base))
    if joined == ".":
        joined = ""
    return joined + frag


def rel_href(from_href: str, target_href: str) -> str:
    from_base = posixpath.dirname(from_href) or "."
    base, frag = split_href(target_href)
    parts = urlsplit(base)
    if parts.scheme or parts.netloc:
        return target_href
    if base == "":
        return target_href
    rel = posixpath.relpath(posixpath.normpath(base), start=from_base)
    if rel == ".":
        rel = posixpath.basename(base)
    return rel + frag


def encode_local_href(value: str) -> str:
    if not value:
        return value
    base, frag = split_href(value)
    parts = urlsplit(base)
    if parts.scheme or parts.netloc or base.startswith("data:"):
        return value
    return quote(unquote(base), safe="/:@!$&'()*+,;=-._~") + frag


def prepare_package_paths(book: EpubBookAdapter) -> None:
    # Check against original names before a rename could mask a missing chapter.
    opf = book.get_opfbookpath()
    paths = PackagePaths(book.root_dir, unquote(opf))
    package = etree.fromstring(convert_named_entities(book.readotherfile(opf)).encode(), XML_PARSER)
    refs = {node.get("idref") for node in package.findall("{*}spine/{*}itemref")}
    changed = False
    for node in package.findall("{*}manifest/{*}item") + package.findall("{*}guide/{*}reference"):
        href = node.get("href", "")
        required = (node.get("media-type") in {"application/xhtml+xml", "image/svg+xml", "text/html"}
                    and (not refs or node.get("id") in refs))
        if not href or (not required and is_external_href(href)):
            continue
        fixed, path = paths.resolve(href)
        if required and path is None:
            raise ValueError(f"no valid spine document for idref {node.get('id')!r}: missing or empty {href!r}")
        if fixed != href:
            node.set("href", fixed)
            changed = True
    if changed:
        book.writeotherfile(opf, etree.tostring(package, encoding="unicode"))
    sanitize_package_filenames(book.root_dir)
    book._load()


def sanitize_package_filenames(root_dir: Path) -> None:
    entries = sorted(p.relative_to(root_dir).as_posix() for p in root_dir.rglob("*"))
    reserved = {name.casefold() for name in entries}
    mapping = {}
    # Rename children before parents, then compose the final document paths.
    renamed = {}
    for name in reversed(entries):
        path = root_dir / name
        if path.is_file():
            mapping[name] = name
        if " " not in path.name:
            continue
        clean = path.name.replace(" ", "_")
        stem, suffix = posixpath.splitext(clean)
        target = clean
        counter = 0
        while posixpath.join(posixpath.dirname(name), target).casefold() in reserved:
            counter += 1
            target = f"{stem}_{counter}{suffix}"
        reserved.add(posixpath.join(posixpath.dirname(name), target).casefold())
        path.rename(path.with_name(target))
        renamed[name] = target
    if not renamed:
        return
    for name in entries:
        parent, leaf = posixpath.split(name)
        renamed[name] = posixpath.join(renamed.get(parent, ""), renamed.get(name, leaf))
        if name in mapping:
            mapping[name] = renamed[name]
    text_suffixes = {".css", ".html", ".htm", ".ncx", ".opf", ".xhtml", ".xml", ".svg", ".smil"}
    reference = re.compile(
        r"""(?P<prefix>\b(?:href|src|poster|data|full-path|textref|URI)\s*=\s*|url\(\s*|@import\s+)"""
        r"""(?P<quote>["'])(?P<value>.*?)(?P=quote)|url\(\s*(?P<bare>[^)"']+)\)""",
        re.I,
    )
    for original, final in mapping.items():
        path = root_dir / final
        if original == "META-INF/encryption.xml":
            update_cipher_references(path, mapping)
            continue
        if path.suffix.lower() not in text_suffixes:
            continue
        try:
            data = read_text_file(path)
        except UnicodeDecodeError:
            continue
        directory = posixpath.dirname(original) or "."

        def rewrite(match: re.Match) -> str:
            value = match["value"] if match["bare"] is None else match["bare"].strip()
            boundary = re.search(r"[?#]", value)
            end = boundary.start() if boundary else len(value)
            base, fragment = html.unescape(value[:end]), value[end:]
            if not base or is_external_href(base):
                return match[0]
            full_path = (match["prefix"] or "").lower().startswith("full-path")
            start = "." if full_path else directory
            old = posixpath.normpath(posixpath.join(start, unquote(base)))
            if old not in mapping or mapping[old] == old:
                return match[0]
            if full_path:
                new = html.escape(mapping[old])
            else:
                dest = posixpath.dirname(final) or "."
                new = quote(posixpath.relpath(mapping[old], dest), safe="/-._~") + fragment
            if match["bare"] is not None:
                return f"url({new})"
            return match["prefix"] + match["quote"] + new + match["quote"]

        updated = reference.sub(rewrite, data)
        if updated != data:
            write_text_file(path, updated)


def add_epub_namespace(root: etree._Element) -> etree._Element:
    nsmap = {key: value for key, value in dict(root.nsmap or {}).items() if value != XHTML_NS}
    if isinstance(root.tag, str) and etree.QName(root).namespace == XHTML_NS:
        nsmap[None] = XHTML_NS
    nsmap["epub"] = EPUB_NS
    new_root = etree.Element(root.tag, nsmap=nsmap)
    for key, value in root.attrib.items():
        new_root.set(key, value)
    new_root.text = root.text
    new_root.tail = root.tail
    for child in list(root):
        new_root.append(child)
    return new_root


def ensure_xhtml_document_namespace(root: etree._Element) -> etree._Element:
    if not isinstance(root.tag, str) or etree.QName(root).localname != "html":
        return root
    for elem in root.iter():
        if not isinstance(elem.tag, str):
            continue
        qname = etree.QName(elem)
        if not qname.namespace:
            elem.tag = f"{{{XHTML_NS}}}{qname.localname}"
    return add_epub_namespace(root)


def sanitize_namespace_declarations(data: str) -> str:
    data = data.replace("clasＶs=", "class=")
    data = re.sub(
        r"""xmlns=(['"])https?://www\.w3\.org/[^'"]*xhtml\1""",
        'xmlns="%s"' % XHTML_NS,
        data,
        flags=re.IGNORECASE,
    )
    replacements = {
        'xmlns="https://www.w3.org/1999/xhtml"': 'xmlns="%s"' % XHTML_NS,
        'xmlns="http://www.w3.org/1999/xhtml/epub"': 'xmlns="%s"' % XHTML_NS,
        'xmlns="https://www.idpf.org/2007/opf"': 'xmlns="%s"' % OPF_NS,
        'xmlns="http://www.idpf.org/2007/opf/v3"': 'xmlns="%s"' % OPF_NS,
        'xmlns:dc="http://purl.org/dc/elements/1.0/"': 'xmlns:dc="%s"' % DC_NS,
    }
    for old, new in replacements.items():
        data = data.replace(old, new)
    data = re.sub(r"<？xml[^>]*>", "", data, flags=re.IGNORECASE)
    data = re.sub(r"""\s+xmlns:xmlns\s*=\s*(['"]).*?\1""", "", data)
    data = re.sub(r"""\s+xmlns:xml\s*=\s*(['"])(?!http://www\.w3\.org/XML/1998/namespace).*?\1""", "", data)

    def dedupe_xmlns(match: re.Match[str]) -> str:
        seen: set[str] = set()

        def keep_first(attr_match: re.Match[str]) -> str:
            name = attr_match.group(1)
            if name in seen:
                return ""
            seen.add(name)
            return attr_match.group(0)

        return re.sub(r"""\s+(xmlns(?::[A-Za-z_][\w.-]*)?)\s*=\s*(['"])[^'"]*\2""", keep_first, match.group(0))

    return re.sub(r"<(?![!?/])[^<>]+>", dedupe_xmlns, data)


def repair_xhtml_paragraph_boundaries(data: str) -> str:
    """只改錯誤 p 邊界；原始文字、屬性、註解與外來命名空間不重序列化。"""
    offsets = [0]
    for match in re.finditer("\n", data):
        offsets.append(match.end())
    edits = []

    class Paragraphs(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.in_body = False
            self.open_p = False

        def position(self):
            line, column = self.getpos()
            return offsets[line - 1] + column

        def handle_starttag(self, tag, attrs):
            if tag == "body":
                self.in_body = True
            if self.in_body and tag == "p":
                if self.open_p:
                    pos = self.position()
                    edits.append((pos, pos, "</p>"))
                self.open_p = True

        def handle_endtag(self, tag):
            if not self.in_body:
                return
            pos = self.position()
            if tag == "p":
                if not self.open_p:
                    edits.append((pos, data.index(">", pos) + 1, ""))
                self.open_p = False
            elif tag == "body":
                if self.open_p:
                    edits.append((pos, pos, "</p>"))
                self.open_p = False
                self.in_body = False

    parser = Paragraphs()
    parser.feed(data)
    for start, end, replacement in reversed(edits):
        data = data[:start] + replacement + data[end:]
    return data


def parse_xml_recovering(data: str) -> etree._Element:
    data = sanitize_namespace_declarations(data)
    if data.strip() and "<" not in data:
        body = html.escape(data.strip())
        data = (
            f'<html xmlns="{XHTML_NS}"><head><title>Untitled</title></head>'
            f"<body><p>{body}</p></body></html>"
        )
    data = re.sub(r"<([\u3400-\u9fff][^<>\s/]*)\s*/>", r"&lt;\1/&gt;", data)
    try:
        return etree.fromstring(data.encode("utf-8"), XML_PARSER)
    except etree.XMLSyntaxError:
        if XHTML_NS in data and re.search(r"<body\b", data, re.I):
            repaired = repair_xhtml_paragraph_boundaries(data)
            try:
                return etree.fromstring(repaired.encode("utf-8"), XML_PARSER)
            except etree.XMLSyntaxError:
                pass
        return etree.fromstring(data.encode("utf-8"), RECOVER_XML_PARSER)


def make_xml_id(candidate: str, used: set[str]) -> str:
    candidate = re.sub(r"[^A-Za-z0-9_.:-]", "_", candidate or "id")
    if not re.match(r"^[A-Za-z_]", candidate):
        candidate = "id_" + candidate
    value = candidate or "id"
    counter = 2
    while value in used:
        value = "%s_%d" % (candidate, counter)
        counter += 1
    used.add(value)
    return value


def append_style(elem: etree._Element, declaration: str) -> None:
    style = elem.get("style", "").strip()
    if style and not style.endswith(";"):
        style += ";"
    elem.set("style", sanitize_style_value((style + " " + declaration).strip()))


def dedupe_css_declaration_list(value: str) -> str:
    declarations: dict[str, Tuple[str, str]] = {}
    for decl in value.split(";"):
        decl = decl.strip()
        if not decl:
            continue
        if "url(" in decl and ")" not in decl:
            decl += ")"
        if ":" not in decl:
            continue
        prop, val = decl.split(":", 1)
        prop = prop.strip()
        if not re.fullmatch(r"-?[A-Za-z][A-Za-z0-9_-]*", prop):
            continue
        if prop.lower() in PRIVATE_CSS_PROPERTIES:
            continue
        val = val.strip()
        if not val:
            continue
        if re.search(r"url\(\s*(['\"]?)(?:https?://|file:|res:/)[^)]+\)", val, flags=re.IGNORECASE):
            continue
        declarations[prop.lower()] = (prop, val)
    return "; ".join("%s: %s" % (prop, val) for prop, val in declarations.values())


def sanitize_style_value(value: str) -> str:
    return dedupe_css_declaration_list(value)


def dedupe_css_rule_block(value: str) -> str:
    seen: set[str] = set()
    duplicate_found = False
    declarations: dict[str, Tuple[str, str]] = {}
    for decl in value.split(";"):
        decl = decl.strip()
        if not decl or ":" not in decl:
            continue
        prop, val = decl.split(":", 1)
        prop = prop.strip()
        if not re.fullmatch(r"-?[A-Za-z][A-Za-z0-9_-]*", prop):
            continue
        if prop.lower() in PRIVATE_CSS_PROPERTIES:
            continue
        key = prop.lower()
        if key in seen:
            duplicate_found = True
        seen.add(key)
        val = val.strip()
        if val:
            declarations[key] = (prop, val)
    if not duplicate_found:
        return value
    return " " + "; ".join("%s: %s" % (prop, val) for prop, val in declarations.values()) + "; "


def normalize_language_tag(value: str) -> str:
    value = (value or "").strip().replace("—", "-").replace("–", "-").replace("－", "-").replace("_", "-")
    if not value:
        return "zh-Hant"
    if re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", value):
        parts = value.split("-")
        return "-".join([parts[0].lower(), *parts[1:]])
    return "zh-Hant"


def legacy_length_to_css(value: str) -> Optional[str]:
    value = value.strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        return "%spx" % value
    if re.fullmatch(r"\d+(?:\.\d+)?(?:%|px|em|rem|pt|pc|cm|mm|in|ex|ch|vw|vh|vmin|vmax)", value):
        return value
    if value.lower() == "auto":
        return "auto"
    return None


def fix_package_relative_href(value: str, book_href: str) -> str:
    if not value:
        return value
    base, frag = split_href(value)
    parts = urlsplit(base)
    if parts.scheme or parts.netloc or base.startswith("data:") or not base:
        return value
    doc_dir = posixpath.dirname(book_href) or "."
    if doc_dir == ".":
        return value
    first_segment = book_href.split("/", 1)[0]
    if first_segment and base.startswith(first_segment + "/") and not base.startswith(doc_dir + "/"):
        return posixpath.relpath(posixpath.normpath(base), start=doc_dir) + frag
    return value


def normalize_element_ids(root: etree._Element) -> None:
    seen: set[str] = set()
    for elem in root.iter():
        if not isinstance(elem.tag, str):
            continue
        value = elem.get("id")
        if value is not None and not value.strip():
            elem.attrib.pop("id", None)
            continue
        if not value:
            continue
        if XML_ID_RE.match(value) and value not in seen:
            seen.add(value)
        else:
            elem.set("id", make_xml_id(value, seen))


def append_text_in_place_of_element(elem: etree._Element, text: str) -> None:
    parent = elem.getparent()
    if parent is None:
        return
    replacement = text + "".join(elem.itertext()) + (elem.tail or "")
    previous = elem.getprevious()
    if previous is not None:
        previous.tail = (previous.tail or "") + replacement
    else:
        parent.text = (parent.text or "") + replacement
    parent.remove(elem)


def suspicious_ocr_text_tag(elem: etree._Element, local: str) -> bool:
    attrs = list(elem.attrib.items())
    if len(attrs) < 8:
        return False
    empty_attrs = sum(1 for _name, value in attrs if not value)
    if empty_attrs < len(attrs) * 0.8:
        return False
    if local in {"html", "head", "body", "p", "div", "span", "a", "img", "table", "tr", "td", "ol", "ul", "li"}:
        return False
    return True


def ocr_text_from_fake_tag(elem: etree._Element, local: str) -> str:
    words = [local]
    for name, value in elem.attrib.items():
        attr_name = etree.QName(name).localname if name.startswith("{") else name
        words.append(attr_name)
        if value:
            words.append(value)
    return " " + " ".join(word for word in words if word).strip()


def wrap_body_bare_text(root: etree._Element) -> None:
    for body in root.xpath("//*[local-name()='body']"):
        children = [child for child in body if isinstance(child.tag, str)]
        if body.text and body.text.strip():
            p = body.makeelement(f"{{{XHTML_NS}}}p")
            p.text = body.text.strip()
            body.text = "\n  "
            p.tail = "\n  " if children else "\n"
            body.insert(0, p)
            children.insert(0, p)
        for child in list(children):
            if child.tail and child.tail.strip():
                p = body.makeelement(f"{{{XHTML_NS}}}p")
                p.text = child.tail.strip()
                child.tail = "\n  "
                p.tail = "\n  "
                body.insert(body.index(child) + 1, p)


def normalize_definition_lists(root: etree._Element) -> None:
    for dl in root.xpath(".//*[local-name()='dl']"):
        if dl.text and dl.text.strip():
            dd = dl.makeelement(f"{{{XHTML_NS}}}dd")
            dd.text = dl.text.strip()
            dl.text = "\n  "
            dd.tail = "\n  "
            dl.insert(0, dd)
        for child in list(dl):
            if not isinstance(child.tag, str):
                continue
            qname = etree.QName(child)
            local = qname.localname
            if qname.namespace == XHTML_NS and local not in {"dt", "dd"}:
                child.tag = f"{{{XHTML_NS}}}dd"
                local = "dd"
            if qname.namespace == XHTML_NS and local == "dd":
                previous_terms = [
                    sibling for sibling in child.itersiblings(preceding=True)
                    if isinstance(sibling.tag, str) and etree.QName(sibling).localname == "dt"
                ]
                if not previous_terms:
                    child.tag = f"{{{XHTML_NS}}}div"
            if child.tail and child.tail.strip():
                dd = dl.makeelement(f"{{{XHTML_NS}}}dd")
                dd.text = child.tail.strip()
                child.tail = "\n  "
                dd.tail = "\n  "
                dl.insert(dl.index(child) + 1, dd)
        seen_dt = False
        for child in list(dl):
            if not isinstance(child.tag, str) or etree.QName(child).namespace != XHTML_NS:
                continue
            local = etree.QName(child).localname
            if local == "dt":
                seen_dt = True
            elif local == "dd" and not seen_dt:
                child.tag = f"{{{XHTML_NS}}}div"
        if any(
            isinstance(child.tag, str) and etree.QName(child).localname not in {"dt", "dd"}
            for child in dl
        ):
            dl.tag = f"{{{XHTML_NS}}}div"
            for child in dl:
                if isinstance(child.tag, str) and etree.QName(child).localname in {"dt", "dd"}:
                    child.tag = f"{{{XHTML_NS}}}div"


def normalize_ruby_fallbacks(root: etree._Element) -> None:
    def flatten_ruby(ruby: etree._Element) -> None:
        ruby.tag = f"{{{XHTML_NS}}}span"
        for child in ruby.xpath(".//*[local-name()='rp' or local-name()='rt']"):
            parent = child.getparent()
            if parent is not None:
                if child.tail:
                    previous = child.getprevious()
                    if previous is not None:
                        previous.tail = (previous.tail or "") + child.tail
                    else:
                        parent.text = (parent.text or "") + child.tail
                parent.remove(child)

    for ruby in root.xpath(".//*[local-name()='ruby']"):
        if any(
            isinstance(child.tag, str) and etree.QName(child).localname == "rt" and not "".join(child.itertext()).strip()
            for child in ruby
        ) or any(
            isinstance(child.tag, str) and etree.QName(child).localname == "rt" and child.tail and child.tail.strip()
            for child in ruby
        ):
            flatten_ruby(ruby)
            continue
        for child in list(ruby):
            if not isinstance(child.tag, str) or etree.QName(child).localname != "rt":
                continue
            index = ruby.index(child)
            before = ruby[index - 1] if index > 0 else None
            if before is None or not isinstance(before.tag, str) or etree.QName(before).localname != "rp":
                rp_open = ruby.makeelement(f"{{{XHTML_NS}}}rp")
                rp_open.text = "("
                ruby.insert(index, rp_open)
                index += 1
            after = ruby[index + 1] if index + 1 < len(ruby) else None
            if after is None or not isinstance(after.tag, str) or etree.QName(after).localname != "rp":
                rp_close = ruby.makeelement(f"{{{XHTML_NS}}}rp")
                rp_close.text = ")"
                ruby.insert(index + 1, rp_close)


def normalize_head_text(root: etree._Element) -> None:
    allowed = {"base", "link", "meta", "script", "style", "template", "title"}
    for head in root.xpath(".//*[local-name()='head']"):
        if head.text:
            head.text = "\n"
        for child in list(head):
            child_local = etree.QName(child).localname if isinstance(child.tag, str) else ""
            if child_local == "span" and not head.xpath("./*[local-name()='title']") and "".join(child.itertext()).strip():
                child.tag = f"{{{XHTML_NS}}}title"
                child.attrib.clear()
                child.text = "".join(child.itertext()).strip()
                child[:] = []
                child.tail = "\n"
                continue
            if isinstance(child.tag, str) and child_local not in allowed:
                if child.tail:
                    previous = child.getprevious()
                    if previous is not None:
                        previous.tail = (previous.tail or "") + child.tail
                head.remove(child)
                continue
            if child.tail:
                child.tail = "\n"


def normalize_head_meta_children(root: etree._Element) -> None:
    for head in root.xpath(".//*[local-name()='head']"):
        for node in list(head):
            if not isinstance(node.tag, str):
                continue
            local = etree.QName(node).localname
            value = node.get("content", "") if local == "meta" else (node.text or "")
            # 只清完整已核實的下載器占位廣告，不觸碰正文或一般聯絡資訊。
            if local in {"title", "meta"} and re.fullmatch(
                r"下[载載]器[购購][买買][请請](?:联系|聯繫|聯絡)作者QQ[xX]{6}或者微信[xX]{7}",
                re.sub(r"\s+", "", value),
            ):
                if local == "title":
                    node.text = "正文"
                else:
                    head.remove(node)
        for meta in list(head.xpath("./*[local-name()='meta']")):
            insert_at = head.index(meta) + 1
            for child in list(meta):
                meta.remove(child)
                child.tail = "\n"
                head.insert(insert_at, child)
                insert_at += 1
            meta.text = None


def dedupe_head_charset_metas(root: etree._Element) -> None:
    for head in root.xpath(".//*[local-name()='head']"):
        charset_seen = False
        for meta in list(head.xpath("./*[local-name()='meta']")):
            has_charset = meta.get("charset") is not None or "charset" in (meta.get("content") or "").lower()
            if not has_charset:
                continue
            meta.attrib.clear()
            meta.set("charset", "utf-8")
            if charset_seen:
                parent = meta.getparent()
                if parent is not None:
                    if meta.tail:
                        previous = meta.getprevious()
                        if previous is not None:
                            previous.tail = (previous.tail or "") + meta.tail
                        else:
                            parent.text = (parent.text or "") + meta.tail
                    parent.remove(meta)
                continue
            charset_seen = True


def normalize_html_root_structure(root: etree._Element) -> None:
    if not isinstance(root.tag, str) or etree.QName(root).localname != "html":
        return
    head = next((child for child in root if isinstance(child.tag, str) and etree.QName(child).localname == "head"), None)
    body = next((child for child in root if isinstance(child.tag, str) and etree.QName(child).localname == "body"), None)
    if body is None:
        body = root.makeelement(f"{{{XHTML_NS}}}body")
        if head is not None:
            root.insert(root.index(head) + 1, body)
        else:
            root.append(body)
    for child in list(root):
        if not isinstance(child.tag, str):
            continue
        local = etree.QName(child).localname
        if local in {"head", "body"}:
            continue
        root.remove(child)
        body.append(child)
    if body.tail and body.tail.strip():
        p = body.makeelement(f"{{{XHTML_NS}}}p")
        p.text = body.tail.strip()
        body.tail = "\n"
        body.append(p)


def normalize_list_structures(root: etree._Element) -> None:
    for list_elem in root.xpath(".//*[local-name()='ul' or local-name()='ol' or local-name()='menu']"):
        if list_elem.text and list_elem.text.strip():
            li = list_elem.makeelement(f"{{{XHTML_NS}}}li")
            li.text = list_elem.text.strip()
            list_elem.text = "\n  "
            li.tail = "\n  "
            list_elem.insert(0, li)
        for child in list(list_elem):
            if not isinstance(child.tag, str):
                continue
            qname = etree.QName(child)
            if qname.namespace == XHTML_NS and qname.localname not in {"li", "script", "template"}:
                child.tag = f"{{{XHTML_NS}}}li"
            if child.tail and child.tail.strip():
                li = list_elem.makeelement(f"{{{XHTML_NS}}}li")
                li.text = child.tail.strip()
                child.tail = "\n  "
                li.tail = "\n  "
                list_elem.insert(list_elem.index(child) + 1, li)


def normalize_table_structures(root: etree._Element) -> None:
    allowed_table_children = {"caption", "colgroup", "script", "tbody", "template", "tfoot", "thead", "tr"}
    for table in root.xpath(".//*[local-name()='table']"):
        for child in list(table):
            if not isinstance(child.tag, str):
                continue
            qname = etree.QName(child)
            if qname.namespace == XHTML_NS and qname.localname == "span" and not "".join(child.itertext()).strip() and len(child) == 0:
                if child.tail and child.tail.strip():
                    previous = child.getprevious()
                    if previous is not None:
                        previous.tail = (previous.tail or "") + child.tail
                    else:
                        table.text = (table.text or "") + child.tail
                table.remove(child)
        direct_children = [child for child in table if isinstance(child.tag, str)]
        if any(
            etree.QName(child).namespace == XHTML_NS and etree.QName(child).localname not in allowed_table_children | {"col"}
            for child in direct_children
        ):
            table.tag = f"{{{XHTML_NS}}}div"
            continue
        current_colgroup: Optional[etree._Element] = None
        for child in list(table):
            if not isinstance(child.tag, str) or etree.QName(child).namespace != XHTML_NS:
                continue
            local = etree.QName(child).localname
            if local == "col":
                if current_colgroup is None or current_colgroup.getparent() is not table:
                    current_colgroup = table.makeelement(f"{{{XHTML_NS}}}colgroup")
                    table.insert(table.index(child), current_colgroup)
                table.remove(child)
                current_colgroup.append(child)
            elif local != "colgroup":
                current_colgroup = None


def normalize_epubcheck_xhtml(root: etree._Element, book_href: str = "") -> None:
    # 在私有屬性被正規化前核對完整空廣告占位，保留所有尾端正文。
    for elem in list(root.iter(f"{{{XHTML_NS}}}divclass")):
        if dict(elem.attrib) != {'__contentadv_': ''} or elem.text or len(elem):
            continue
        parent = elem.getparent()
        if parent is None:
            continue
        previous = elem.getprevious()
        if previous is not None:
            previous.tail = (previous.tail or '') + (elem.tail or '')
        else:
            parent.text = (parent.text or '') + (elem.tail or '')
        parent.remove(elem)
    normalize_element_ids(root)
    normalize_html_root_structure(root)
    normalize_head_meta_children(root)
    normalize_head_text(root)
    dedupe_head_charset_metas(root)
    wrap_body_bare_text(root)
    normalize_definition_lists(root)
    normalize_list_structures(root)
    normalize_ruby_fallbacks(root)
    normalize_table_structures(root)
    for elem in list(root.iter()):
        if not isinstance(elem.tag, str):
            continue
        qname = etree.QName(elem)
        local = qname.localname
        namespace = qname.namespace
        renamed_from_fake_tag = False
        if local.lower() in {"switch", "case", "default", "defaultcase"}:
            elem.tag = f"{{{XHTML_NS}}}div"
            local = "div"
            namespace = XHTML_NS
            renamed_from_fake_tag = True
        elif namespace == XHTML_NS:
            normalized_local = XHTML_TAG_RENAMES.get(local.lower(), local.lower())
            if normalized_local == local and local.lower().startswith("title_"):
                normalized_local = "div"
            if normalized_local == local and re.fullmatch(r"[a-z]_{2,}", local.lower()):
                normalized_local = "span"
            if normalized_local != local:
                if local.lower() == "cc":
                    elem.set("class", " ".join(dict.fromkeys([*elem.get("class", "").split(), "epub223-cc"])))
                elem.tag = f"{{{XHTML_NS}}}{normalized_local}"
                local = normalized_local
                renamed_from_fake_tag = True

        if namespace == XHTML_NS and local == "html":
            lang = elem.get("{http://www.w3.org/XML/1998/namespace}lang") or elem.get("lang")
            lang = normalize_language_tag(lang)
            if lang:
                elem.set("lang", lang)
                elem.set("{http://www.w3.org/XML/1998/namespace}lang", lang)

        if namespace == XHTML_NS and local == "script":
            parent = elem.getparent()
            if parent is not None:
                parent.remove(elem)
            continue

        if namespace == XHTML_NS and local == "base":
            parent = elem.getparent()
            if parent is not None:
                parent.remove(elem)
            continue

        parent = elem.getparent()
        parent_local = etree.QName(parent).localname if parent is not None and isinstance(parent.tag, str) else ""
        # Transparent HTML containers inherit the surrounding content model.
        content_parent = parent
        while content_parent is not None and content_parent.tag in {
            f"{{{XHTML_NS}}}a", f"{{{XHTML_NS}}}ins", f"{{{XHTML_NS}}}del"
        }:
            content_parent = content_parent.getparent()
        content_parent_local = etree.QName(content_parent).localname if content_parent is not None else ""
        if parent is not None and namespace == XHTML_NS and suspicious_ocr_text_tag(elem, local):
            append_text_in_place_of_element(elem, ocr_text_from_fake_tag(elem, local))
            continue
        if namespace == XHTML_NS and local == "caption" and parent_local != "table":
            elem.tag = f"{{{XHTML_NS}}}{'figcaption' if parent_local == 'figure' else 'div'}"
            local = etree.QName(elem).localname
        if namespace == XHTML_NS and local in {"form", "button", "input", "select", "textarea"}:
            if parent is not None:
                if elem.tail:
                    previous = elem.getprevious()
                    if previous is not None:
                        previous.tail = (previous.tail or "") + elem.tail
                    else:
                        parent.text = (parent.text or "") + elem.tail
                parent.remove(elem)
            continue
        if namespace == XHTML_NS and local == "source" and (parent_local not in {"audio", "picture", "video"} or not elem.get("src")):
            if parent is not None:
                parent.remove(elem)
            continue
        if namespace == XHTML_NS and local == "iframe":
            src_base = split_href(elem.get("src", ""))[0] if elem.get("src") else ""
            src_parts = urlsplit(src_base)
            if src_parts.scheme or src_parts.netloc or not src_base:
                if parent is not None:
                    parent.remove(elem)
                continue
        if local == "span" and parent_local in {"table", "tbody", "thead", "tfoot", "tr"}:
            if not (elem.text or "").strip() and len(elem) == 0:
                if elem.tail and elem.tail.strip():
                    previous = elem.getprevious()
                    if previous is not None:
                        previous.tail = (previous.tail or "") + elem.tail
                    elif parent is not None:
                        parent.text = (parent.text or "") + elem.tail
                if parent is not None:
                    parent.remove(elem)
                continue

        if namespace == XHTML_NS and parent_local != "head" and local in {"meta", "style"}:
            if elem.tail:
                elem.tail = (elem.text or "") + elem.tail
            parent = elem.getparent()
            if parent is not None:
                parent.remove(elem)
            continue

        if namespace == XHTML_NS and parent_local == "head" and local == "style" and elem.text:
            elem.text = sanitize_css(elem.text)

        if namespace == XHTML_NS and local == "link":
            # Legacy exporters sometimes put stylesheet targets in src instead of href.
            if not elem.get("href") and elem.get("src"):
                elem.set("href", elem.attrib.pop("src"))
            rel_tokens = set(elem.get("rel", "").lower().split())
            link_type = elem.get("type", "").strip()
            if "stylesheet" in rel_tokens and link_type:
                if not re.fullmatch(r"(?!\.{1,2}/)[^/\s]+/[^/\s]+(?:\s*;.*)?", link_type):
                    # EPUB requires a MIME type here; legacy exports sometimes put a path in it.
                    elem.set("type", "text/css")
                elif link_type.lower().split(";", 1)[0].strip() != "text/css":
                    parent = elem.getparent()
                    if parent is not None:
                        parent.remove(elem)
                    continue

        if namespace == XHTML_NS and parent_local != "head" and local == "title":
            elem.tag = f"{{{XHTML_NS}}}span"
            local = "span"

        if namespace == XHTML_NS and local == "br" and elem.text:
            elem.tail = (elem.text or "") + (elem.tail or "")
            elem.text = None

        if namespace == XHTML_NS and local == "img" and not elem.get("src"):
            haystack = " ".join(part for part in (elem.text, elem.tail) if part)
            match = re.search(r"([A-Za-z0-9_./%:-]+\.(?:jpe?g|png|gif|webp|svg))", haystack, flags=re.IGNORECASE)
            if match:
                elem.set("src", match.group(1))
                if elem.tail:
                    elem.tail = elem.tail.replace(match.group(0), "").replace("/>", "").replace("/&gt;", "")
            else:
                parent = elem.getparent()
                if parent is not None:
                    parent.remove(elem)
                continue

        if local == "meta":
            http_equiv = elem.get("http-equiv")
            if http_equiv and http_equiv.lower() not in HTML5_HTTP_EQUIV:
                parent = elem.getparent()
                if parent is not None:
                    parent.remove(elem)
                continue
            name = elem.get("name", "").lower()
            if http_equiv and http_equiv.lower() == "content-type" and not elem.get("content"):
                elem.attrib.clear()
                elem.set("charset", "utf-8")
            elif name == "viewport" and not elem.get("content"):
                content = elem.attrib.pop("content", "") or elem.attrib.pop("value", "") or elem.attrib.pop("width", "")
                if content:
                    elem.set("content", content if re.match(r"\s*[\w-]+\s*=", content) else "width=%s" % content)
            if not any(elem.get(attr) for attr in ("charset", "http-equiv", "name")):
                parent = elem.getparent()
                if parent is not None:
                    parent.remove(elem)
                continue
            if (elem.get("http-equiv") or elem.get("name")) and not elem.get("content"):
                parent = elem.getparent()
                if parent is not None:
                    parent.remove(elem)
                continue

        if namespace == XHTML_NS and local == "center":
            elem.tag = f"{{{XHTML_NS}}}div"
            append_style(elem, "text-align: center")
            local = "div"

        if namespace == XHTML_NS and local == "font":
            elem.tag = f"{{{XHTML_NS}}}span"
            color = elem.attrib.pop("color", "")
            face = elem.attrib.pop("face", "")
            elem.attrib.pop("size", None)
            if color:
                append_style(elem, "color: %s" % color)
            if face:
                append_style(elem, "font-family: %s" % face)
            local = "span"

        if namespace == XHTML_NS and local == "image":
            elem.tag = f"{{{XHTML_NS}}}img"
            local = "img"

        if namespace == XHTML_NS and local == "strike":
            elem.tag = f"{{{XHTML_NS}}}s"
            local = "s"

        if namespace == XHTML_NS and local == "hr":
            size = elem.attrib.pop("size", "")
            css_size = legacy_length_to_css(size) if size else None
            if css_size:
                append_style(elem, "height: %s" % css_size)
                append_style(elem, "border: none")
                append_style(elem, "background-color: black")
            if content_parent_local in PHRASING_PARENT_ELEMENTS:
                elem.tag = f"{{{XHTML_NS}}}span"
                append_style(elem, "display: block")
                append_style(elem, "border-top: 1px solid black")
                local = "span"

        if namespace == XHTML_NS and local in {"col", "colgroup"}:
            if (local == "col" and parent_local != "colgroup") or (local == "colgroup" and parent_local != "table"):
                if parent is not None:
                    if elem.tail:
                        previous = elem.getprevious()
                        if previous is not None:
                            previous.tail = (previous.tail or "") + elem.tail
                        else:
                            parent.text = (parent.text or "") + elem.tail
                    parent.remove(elem)
                continue

        if namespace == XHTML_NS and local in {"tbody", "thead", "tfoot", "tr", "td", "th"}:
            valid_parent = {
                "tbody": {"table"},
                "thead": {"table"},
                "tfoot": {"table"},
                "tr": {"table", "tbody", "thead", "tfoot"},
                "td": {"tr"},
                "th": {"tr"},
            }
            if parent_local not in valid_parent.get(local, set()):
                elem.tag = f"{{{XHTML_NS}}}{'span' if content_parent_local in PHRASING_PARENT_ELEMENTS else 'div'}"
                local = etree.QName(elem).localname

        if parent is not None and namespace == XHTML_NS and local in BLOCK_TO_INLINE_ELEMENTS:
            if content_parent_local == "p":
                content_parent.tag = f"{{{XHTML_NS}}}div"
            elif content_parent_local in PHRASING_PARENT_ELEMENTS or content_parent_local == "pre":
                elem.tag = f"{{{XHTML_NS}}}span"
                local = "span"
            elif local == "li" and parent_local not in LIST_CONTAINER_ELEMENTS:
                elem.tag = f"{{{XHTML_NS}}}p"
                local = "p"

        if namespace == XHTML_NS and local == "img" and Path(unquote(split_href(elem.get("src", ""))[0])).suffix.lower() in FOREIGN_IMAGE_SUFFIXES:
            parent = elem.getparent()
            if parent is not None:
                if elem.tail:
                    previous = elem.getprevious()
                    if previous is not None:
                        previous.tail = (previous.tail or "") + elem.tail
                    else:
                        parent.text = (parent.text or "") + elem.tail
                parent.remove(elem)
            continue

        if namespace == XHTML_NS and local == "a":
            has_ancestor_anchor = any(
                isinstance(ancestor.tag, str) and etree.QName(ancestor).namespace == XHTML_NS and etree.QName(ancestor).localname == "a"
                for ancestor in elem.iterancestors()
            )
            href_base = split_href(elem.get("href", ""))[0] if elem.get("href") else ""
            links_to_nav_doc = posixpath.basename(unquote(href_base)).lower() in {"nav.xhtml", "nav.html"}
            current_doc_is_nav = posixpath.basename(unquote(strip_fragment(book_href))).lower() in {"nav.xhtml", "nav.html"}
            if has_ancestor_anchor or not elem.get("href") or resource_kind(href_base) == "image" or (links_to_nav_doc and not current_doc_is_nav):
                elem.attrib.pop("href", None)
                elem.tag = f"{{{XHTML_NS}}}span"
                local = "span"

        for attr in list(elem.attrib):
            attr_local = etree.QName(attr).localname if attr.startswith("{") else attr
            attr_lower = attr_local.lower()
            if attr == f"{{{EPUB_NS}}}footnote" and not elem.attrib[attr].strip():
                del elem.attrib[attr]
                continue
            if namespace == XHTML_NS and (
                attr_lower == local or (not elem.attrib[attr].strip() and attr_lower in HTML_TAG_NAME_ATTR_RESIDUES)
            ):
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr in IMMERSIVE_TRANSLATE_ATTRIBUTES:
                target = "data-" + attr
                if target in elem.attrib and elem.attrib[target] != elem.attrib[attr]:
                    raise ValueError(f"翻譯外掛屬性衝突：{attr} 與 {target}")
                elem.set(target, elem.attrib.pop(attr))
            elif namespace == XHTML_NS and attr == "shizuku666":
                del elem.attrib[attr]
            elif attr_lower.startswith("data-amznremoved"):
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower.startswith("v-"):
                del elem.attrib[attr]
            elif renamed_from_fake_tag and namespace == XHTML_NS and attr_lower not in SAFE_RENAMED_TAG_ATTRS:
                del elem.attrib[attr]
            elif attr_lower.startswith("on"):
                del elem.attrib[attr]
            elif attr_lower.startswith("zy-") or attr_lower == "_" or (
                attr_lower == "value" and local not in {"button", "data", "input", "meter", "option", "progress"}
            ):
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower == "a":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower == "summary":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower == "cite":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower == "body":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and (attr_lower in PRIVATE_XHTML_ATTRS or attr_lower.startswith("kmoe-")):
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower in {"times", "new", "roman", "serif", "tooltip"}:
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower == "download":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower in {"colspan", "rowspan"} and local not in {"td", "th"}:
                del elem.attrib[attr]
            elif attr_lower == "gallery":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and local == "body" and attr_lower in {"link", "vlink", "alink"}:
                del elem.attrib[attr]
            elif attr_lower == "required-namespace":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and "_" in attr_lower:
                del elem.attrib[attr]
            elif attr_lower in {"activestate", "bgcolor", "border", "cellpadding", "cellspacing", "cid", "clear", "frame", "frameborder", "marginheight", "marginwidth", "page-progression-direction", "rules", "toc", "valign"}:
                del elem.attrib[attr]
            elif attr_lower == "placeholder" and local not in {"input", "textarea"}:
                del elem.attrib[attr]
            elif attr_lower == "target":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower == "role":
                # EPUB semantics stay in epub:type; EPUBCheck deprecates ARIA doc-* roles.
                roles = [role for role in elem.attrib[attr].split() if not role.lower().startswith("doc-")]
                if roles:
                    elem.attrib[attr] = " ".join(roles)
                else:
                    del elem.attrib[attr]
            elif attr_lower == "style":
                style = sanitize_style_value(elem.attrib[attr])
                if style:
                    elem.attrib[attr] = style
                else:
                    del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower == "name" and local not in HTML5_NAME_ELEMENTS:
                del elem.attrib[attr]
            elif attr_lower in {"lang", "xml:lang"} and not elem.attrib[attr].strip():
                del elem.attrib[attr]
            elif not attr.startswith("{") and namespace == XHTML_NS and attr_lower == "type" and local not in {"button", "embed", "input", "link", "object", "script", "source", "style", "track"}:
                del elem.attrib[attr]
            elif attr_lower == "align":
                value = elem.attrib.pop(attr, "").lower()
                if namespace == XHTML_NS and local == "hr" and value == "center":
                    append_style(elem, "margin: 0 auto")
                elif value in {"left", "right", "center", "justify"}:
                    append_style(elem, "text-align: %s" % value)
            elif attr_lower == "size":
                del elem.attrib[attr]
            elif namespace == XHTML_NS and attr_lower in {"height", "width"}:
                value = elem.attrib[attr].strip()
                if local in HTML5_DIMENSION_ELEMENTS and re.fullmatch(r"\d+", value):
                    continue
                css_value = legacy_length_to_css(elem.attrib.pop(attr, ""))
                if css_value:
                    append_style(elem, "%s: %s" % (attr_lower, css_value))
            elif attr_lower in {"href", "src"}:
                base, _frag = split_href(elem.attrib[attr])
                if re.fullmatch(r"X{8,}", base):
                    del elem.attrib[attr]
                    continue
                elem.attrib[attr] = encode_local_href(fix_package_relative_href(elem.attrib[attr], book_href))

        if namespace == XHTML_NS and local == "link":
            link_type = elem.get("type", "")
            if link_type == "application/vnd.adobe-page-template+xml":
                parent = elem.getparent()
                if parent is not None:
                    parent.remove(elem)


SOURCE_AD_PATTERNS = [
    re.compile(r"qinkan\.net", re.IGNORECASE),
    re.compile(r"xuanshu\.com", re.IGNORECASE),
    re.compile(r"(?:請|请)看小(?:說|说)(?:網|网)", re.IGNORECASE),
]

YANQINGTU_AD_PATTERNS = [
    re.compile(r"yanqingtu\.com", re.IGNORECASE),
    re.compile(r"言情兔", re.IGNORECASE),
]

SOURCE_AD_INLINE_PATTERNS = [
    re.compile(r'(?<![「『“\"])[（(]此[書书]更多分享搜索@雅[書书]B[）)](?![」』”\"])'),
    re.compile(r'(?<![「『“\"])[（(]更d[書书]f享搜索雅\s*[書书]\.YabooK[）)](?![」』”\"])'),
    re.compile(r'(?<![「『“\"])[（(]Free[書书]分享更多搜雅[書书][）)](?![」』”\"])'),
    re.compile(
        r'(?<![「『“\"])\[最新[電电]子[書书][免][費费]分享社群[，,]群主V信\s*1107308023\s*新增[備备][註注][電电]子[書书]\](?![」』”\"])',
        re.IGNORECASE,
    ),
    re.compile(r"☆奇[書书][網网]の(?:www\.)?qinkan\.net★", re.IGNORECASE),
    re.compile(r"\[(?:www\.)?qinkan\.net奇`[書书]`[網网]\]", re.IGNORECASE),
    re.compile(r"\*\*(?:www\.)?qinkan\.net\*\*", re.IGNORECASE),
    re.compile(
        r"[\[\［【（(]?\s*(?:www\.)?qinkan\.net\s*(?:請|请)看小(?:說|说)(?:網|网)\s*[\]\］】）)]?",
        re.IGNORECASE,
    ),
    re.compile(
        r"[\[\［【（(]?\s*(?:請|请)看小(?:說|说)(?:網|网)[·・\s]*(?:電子|电子)書下載樂園[—\-－\s]*w[ｗwＷW]{2}\.[qQＱ][iIＩ][sSＳ][uUＵ][uUＵ]\.[cCＣ][oOＯ][mMＭ]\s*[\]\］】）)]?",
        re.IGNORECASE,
    ),
]


def remove_known_source_ad_paragraphs(root: etree._Element) -> None:
    # 群名與完整群號同頁才移除已核實的導流句，保留翻譯署名及正文提及。
    page_text = re.sub(r'\s+', '', ''.join(root.itertext())).replace('衆', '眾').replace('爲', '為')
    if '眾籌吃土教導院' in page_text and '630368941' in page_text:
        pitches = {
            'QQ群630368941', '眾籌QQ群630368941', 'QQ群（漢化支持方式）630368941',
            '轉載請注明出處，眾籌不易請珍惜。', '轉載請註明出處，眾籌不易請珍惜。',
            '本翻譯為眾籌付費翻譯。請喜歡的朋友入群支持翻譯',
            '本翻譯為眾籌付費翻譯。請喜歡的朋友入群支持翻譯持續進行。',
            '本漢化為真愛眾籌翻譯。請大家珍惜。',
            '僅供個人學習交流使用，禁作商業用途。', '僅供個人學習交流使用，禁作商業用途',
            '下載後請在24小時內刪除，翻譯組不負擔任何責任。',
            '轉載時，請注明以上信息，尊重翻譯者的辛勤勞動。',
            '轉載時，請註明以上信息，尊重翻譯者的辛勤勞動。',
        }
        for elem in list(root.xpath("//*[local-name()='p']")):
            text = re.sub(r'\s+', '', ''.join(elem.itertext())).replace('衆', '眾').replace('爲', '為')
            notice = re.fullmatch(r'(?:另外)?因為10卷下內容較為特殊所以到時候網絡發布版均為刪減版。完全版盡在群內有限放出請大家知曉謝謝', text)
            if (text not in pitches and not notice) or any(
                not isinstance(e.tag, str) or etree.QName(e).localname not in {'p', 'span', 'br'} or e.get('id') or e.get('href')
                for e in elem.iter()
            ) or any(etree.QName(e).localname in {'blockquote', 'q', 'pre', 'code'} or e.get('id') or e.get('href') for e in elem.iterancestors()):
                continue
            elem.clear(keep_tail=True)
            if notice:
                elem.text = text.split('。', 1)[0] + '。'
            else:
                append_text_in_place_of_element(elem, '')
    # 已核實的完整站台／App 指紋；只刪宣傳文字，保留嵌在同段的前後正文。
    inline_pitches = (
        r'【鳳\/凰\/ 更新快 無彈窗 請搜尋f/h/xiao/shuo/c/o/m】', '新八一中文網首發',
        '天才3秒記住本站網址【筆迷閣 .】', 'ァ新ヤ~⑧~1~中文網ωωω.χ~⒏~1zщ.còм',
        '新81中文網更新最快 手機端：://', '新81中文網更新最快 電腦端:/',
    )
    exact_pitches = {
        '看無防盜裡面更新速度快、廣告少、章節完整、破防盜',
        'Ps:書友們，我是聖騎士的傳說，推薦一款免費App，支援下載、聽書、零廣告、多種閱讀模式。請您關注（）書友們快關注起來吧！',
        'https:///book_22963/l',
        '天才一秒記住本站地址：.。頂點筆趣閣手機版閱讀網址：m.',
        '天才一秒記住本站地址：.。手機版閱讀網址：m.',
        '天才一秒記住本站地址：.手機版閱讀網址：m.',
        '天才一秒記住本站地址：。手機版閱讀網址：',
        '先給自己定個小目標：比如收藏筆趣閣：. 手機版網址：m.',
        '佰度搜尋 噺八壹中文網 м. 無廣告詞',
        '噺⑧壹中文網щщщ.x^8^1`z^òм 無廣告`更新`最快新八一中文`小`説`網',
        '噺⑧壹中文網ωωω.χ⒏òм 哽噺繓赽捌㈠小説蛧',
        '老鐵先定個小目標^記住新八一中文網  м.',
        '更新最快(的新八一中文網  (м.ō)m',
        '關注更新請訪問:http://www.ixdzs.com/d/153/153676/',
        '手機訪問:http://m.ixdzs.com/d/153676',
        '天才本站地址：.。手機版閱讀網址：m.',
        '天才本站地址：。手機版閱讀網址：',
        '請記住本書首發域名：。手機版閱讀網址：',
        '請記住本書首發域名：.。手機版更新最快網址：m.',
        '本書來自 品書網 https:百度搜尋品.書,網更新最快的站！',
        '書客居閱讀網址：', '閱讀網址：m.', '閱讀網址：',
        '。樂文手機版更新最快網址：13', '手機版更新最快網址：7',
    }
    for elem in list(root.xpath("//*[local-name()='p']")):
        if len(elem) or set(elem.attrib) - {'class'} or any(
            e.get('id') or e.get('href') or etree.QName(e).localname in {'pre', 'code', 'samp', 'kbd', 'blockquote', 'q'}
            for e in elem.iterancestors()
        ):
            continue
        text = elem.text or ''
        if text.strip() in exact_pitches or (
            text.strip() == '手機閱讀'
            and '本書來自 品書網 https:百度搜尋品.書,網更新最快的站！' in ''.join(root.itertext())
        ):
            elem.text = ''
            append_text_in_place_of_element(elem, '')
        else:
            for pitch in inline_pitches:
                text = text.replace(pitch, '')
            text = re.sub(r'(?: \.更新最快|頂點更新最快|(?<=[。！？])品書網)$', '', text)
            elem.text = text
    # 只清理緊接 END 的末尾純錄入組署名，正文提及及正式製作資訊保留。
    for body in root.xpath("//*[local-name()='body']"):
        nodes = list(body)
        if len(nodes) < 2:
            continue
        credit, ending = nodes[-1], nodes[-2]
        if all(isinstance(n.tag, str) and etree.QName(n).localname == 'p' and not (set(n.attrib) - {'class'}) and not len(n) for n in (credit, ending)) and (ending.text or '').strip() == 'END' and (credit.text or '').strip() in {'兔子家族製作', '兔子家族制作'} and not (credit.tail or '').strip() and not (ending.tail or '').strip():
            body.remove(credit)
    # 完整已知錄入框線／單段清單才清理；逐行核對並保留正式署名。
    headers = {'台版轉自輕之國度', '輕之國度錄入組錄入', '輕之國度×天使動漫錄入組', '輕書架×天使動漫錄入組'}
    border_pattern = r'[─≡—]{8,}'
    credit_pattern = (
        r'(?:作者|插畫|插圖|譯者|圖源|錄入|修圖|掃圖|校對|二校)：[^「」『』]+'
        r'|(?:輕之國度|輕書架|天使動漫)：(?:https?://)?www\.(?:lightnovel\.(?:cn|fun|life)|tsdm(?:39)?\.(?:com|net|me|live))/?'
        r'|僅供個人學習交流使用，禁作商業用途'
        r'|下載後請在24小時[內内][刪删]除，(?:輕之國度|LK(?:與TSDM)?|天使動漫與輕書架)不負擔任何責任'
        r'|請尊重翻譯、掃圖[、。]錄入、(?:修圖、)?校對的辛勤勞動(?:，轉載請保留(?:信息|資訊))?'
        r'|轉載請保留完整的資訊，否則往後一律禁止'
        r'|本文特[別别]嚴禁轉載至SF輕小說頻道(?:及|和)輕小說文庫'
        r'|所錄入的每[一壹]本書[裡裏里]，掃圖者有很大一部分功勞！'
        r'|www\.lightnovel\.cn'
    )
    def credit_lines(node):
        pieces = []
        def visit(el):
            if not isinstance(el.tag, str):
                if el.tail: pieces.append(el.tail)
                return
            if etree.QName(el).localname == 'br': pieces.append('\n')
            if el.text: pieces.append(el.text)
            for child in el: visit(child)
            if el.tail and el is not node: pieces.append(el.tail)
        visit(node)
        return [re.sub(r'\s+', '', line) for line in ''.join(pieces).splitlines() if line.strip()]
    def safe_credit_node(node):
        if not isinstance(node.tag, str) or etree.QName(node).localname != 'p' or (node.tail or '').strip(): return False
        if any(isinstance(e.tag, str) and (etree.QName(e).localname not in {'p','span','br','a'} or e.get('id') or e.get('name') or set(e.attrib) - {'class','style','href','target'}) for e in node.iter()): return False
        # 僅允許明確的外部論壇連結；包內錨點與其他連結不動。
        if any(e.get('href') and not re.fullmatch(r'https?://www\.(?:lightnovel\.(?:cn|fun|life)|tsdm(?:39)?\.(?:com|net|me|live))/?',e.get('href'),re.I) for e in node.iter() if isinstance(e.tag,str)): return False
        return not any(isinstance(e.tag,str) and (e.get('id') or e.get('href') or etree.QName(e).localname in {'blockquote','q','pre','code'}) for e in node.iterancestors())
    def verified_credit(lines):
        content = [v for v in lines if not re.fullmatch(border_pattern,v)]
        return (bool(content) and content[0] in headers and len(content)>4
                and all(re.fullmatch(credit_pattern,v) for v in content[1:])
                and any(v.startswith('作者：') for v in content)
                and any('www.lightnovel.' in v for v in content)
                and any('24小時' in v for v in content))
    def replace_credit(block, lines):
        kept = [v for v in lines if re.match(r'^(?:作者|插畫|插圖|譯者)：',v)]
        first=block[0]
        for child in list(first): first.remove(child)
        first.text = None
        for i,value in enumerate(kept):
            if i==0: first.text=value
            else: etree.SubElement(first,f'{{{XHTML_NS}}}br').tail=value
        for node in block[1:]: node.getparent().remove(node)
    for body in root.xpath("//*[local-name()='body']"):
        nodes = list(body)[:26]
        for node in nodes:
            if safe_credit_node(node):
                lines=credit_lines(node)
                if verified_credit(lines): replace_credit([node],lines)
        for index, opening in enumerate(nodes[:-1]):
            if opening.getparent() is None: continue
            lines=credit_lines(opening) if safe_credit_node(opening) else []
            if len(lines)!=1 or not re.fullmatch(border_pattern,lines[0]): continue
            end=next((j for j in range(index+2,len(nodes)) if safe_credit_node(nodes[j]) and (credit_lines(nodes[j])==lines or lines[0].startswith('—') and len(credit_lines(nodes[j]))==1 and re.fullmatch(r'—{8,}',credit_lines(nodes[j])[0]))),None)
            if end is None: continue
            block=nodes[index:end+1]
            if not all(safe_credit_node(n) for n in block): continue
            values=[v for n in block for v in credit_lines(n)]
            if verified_credit(values): replace_credit(block,values)
    # 只清除首頁完整框線內的已核實群號宣傳，任何正文／錨點混入即保留。
    for body in root.xpath("//*[local-name()='body']"):
        nodes = list(body)[:11]
        normalize = lambda s: re.sub(r'\s+', '', s).replace('羣', '群').replace('爲', '為')
        expected = [
            '★—————————————————————————————————★', '',
            '|歡迎加入典盡春衣畫流年小說群|', '',
            '|群號碼：75687572微信訂閱號：典盡春衣畫流年（每日推薦）|', '',
            '「進群請報兩本小說書名字敲門，為防小號空號廣告，預設要拿資料全的大號加群哦。」', '',
            '【附：本小說來自網際網路,本人不做任何負責,小說內容版權歸作者所有】', '',
            '★—————————————————————————————————★',
        ]
        if len(nodes) != 11 or any(not isinstance(n.tag, str) for n in nodes) or [normalize(''.join(n.itertext())) for n in nodes] != expected:
            continue
        if any(not isinstance(e.tag, str) or etree.QName(e).localname not in {'p', 'span', 'br'} or e.get('id') or e.get('href')
               for n in nodes for e in n.iter()) or any((n.tail or '').strip() for n in nodes):
            continue
        for n in nodes:
            body.remove(n)

    def is_known_source_ad_text(text: str) -> bool:
        plain = re.sub(r'\s+', '', text)
        if re.fullmatch(r'更多精彩[熱热][門门]日本[輕轻]小[說说]、[動动]漫小[說说]，[輕轻]小[說说]文[庫库]\(https?://(?:www\.)?wenku8\.(?:com|cn)\)[為为]你一[網网]打[盡尽]！', plain):
            return True
        if re.fullmatch(r'[請请]收藏本站[：:]https?://\.bg60。[筆笔]趣[閣阁]手[機机]版[：:]https?://m\.bg60', plain):
            return True
        if re.fullmatch(r'[^|「」“”]+小說作品集\|[^|「」“”]+\|鳳鳴軒言情小說書庫', plain):
            return True
        if re.fullmatch(r'位置：首頁作家列表[^|「」“”]+字體大小默認字型9pt10pt11pt12pt13pt14pt15pt16pt17pt18pt20pt25pt30pt35pt40pt45pt50pt背景顏色牋牋牋牋', plain):
            return True
        if plain in {'＊＊＊牋鳳鳴軒獨家制作牋＊＊＊牋bbs.fmx.cn牋＊＊＊', '＊＊＊牋鳳鳴軒獨家製作牋＊＊＊牋bbs.fmx.cn牋＊＊＊'}:
            return True
        if re.sub(r'\s+', '', text) in {
            '名牌球鞋NIKE,ADIDAS通通1200(臺幣)',
            'LV,GUCCI,Chanel,NIKE,ADIDAS,Timberland,ROLEX,OMEGA,Cartier,Armani,AF,APE..',
        }:
            return True
        if re.sub(r'\s+', '', text) in {
            '姊妹們，請支持《九重紫》進前十，在首頁的榜單上做做廣告！謝謝大家。O（∩_∩）O～',
            '姊妹们，请支持《九重紫》进前十，在首页的榜单上做做广告！谢谢大家。O（∩_∩）O～',
        }:
            return True
        compact = re.sub(r'[\s“”「」\"]+', '', text)
        site = r"叉叉[電电]子[書书][（(](?:www\.)?xxdzs2\.com[）)]"
        if re.fullmatch(r"[★☆]+輕小說文庫\((?:www\.)?wenku8\.(?:cn|com)\)[★☆]+", compact, re.IGNORECASE):
            return True
        if re.fullmatch(site + r"(?:(?:免費|免费)(?:[電电]子[書书]下[載载]|TXT小[說说]下[載载]|小[說说][在]線[閱阅][讀读]|小[說说]在线[閱阅][讀读])|txt[電电]子[書书]下[載载])", compact, re.IGNORECASE):
            return True
        if re.fullmatch(r"本[電电]子[書书]由" + site + r"[網网]友上[傳传]分享[，,][網网]址[:：]https?://(?:www\.)?xxdzs2\.com", compact, re.IGNORECASE):
            return True
        long_pitch = '免費txt小說電子書下載網站，並支持支持在線閱讀！我們提供的均為全本，'
        ending = '提供最簡單直接的閱讀、下載方式,是讀者的寶藏'
        if re.fullmatch(site + re.escape(long_pitch) + site + re.escape(ending), compact, re.IGNORECASE):
            return True
        if re.fullmatch(r"宣告:本書由奇書網\((?:www\.)?qinkan\.net\)自網路收集整理製作,僅供交流學習使用,版權歸原作者和出版社所有,如果喜歡,請支援正版\.", compact, re.IGNORECASE):
            return True
        if compact in {
            '本書由滿屋書香整理，如果你不知道讀什麼書或者想獲得更多免費電子書請加小編微信：sisijuan2012或QQ：151680600小編也可以結交一些喜歡讀書的朋友。或者關注小編個人微信公眾號名稱：滿屋書香。為了方便書友朋友找書和看書，小編自己還在簡書也開闢了一方樂土，簡書的網址：https://www.jianshu.com/u/0aea96a9af60',
            '本书由满屋书香整理，如果你不知道读什么书或者想获得更多免费电子书请加小编微信：sisijuan2012或QQ：151680600小编也可以结交一些喜欢读书的朋友。或者关注小编个人微信公众号名称：满屋书香。为了方便书友朋友找书和看书，小编自己还在简书也开辟了一方乐土，简书的网址：https://www.jianshu.com/u/0aea96a9af60',
            "本電子書內容收集於網絡，本書僅供個人學習排版之用，請於下載二十四小時內刪除，不得用作任何商業用途。如有喜歡，請支持正版。",
            "本电子书内容收集于网络，本书仅供个人学习排版之用，请于下载二十四小时内删除，不得用作任何商业用途。如有喜欢，请支持正版。",
            "説明：文中需掃碼閲讀的請掃此付費二維碼。",
            "說明：文中需掃碼閱讀的請掃此付費二維碼。",
            "说明：文中需扫码阅读的请扫此付费二维码。",
            "掃碼下載湛廬閱讀App，搜索鞋狗，獲取更多本書信息。",
            "扫码下载湛庐阅读App，搜索鞋狗，获取更多本书信息。",
        }:
            return True
        if len(compact) <= 600 and compact.startswith(("如果你不知道讀什麼書或者想獲得更多免費電子書請加小編QQ：2338856113", "如果你不知道读什么书或者想获得更多免费电子书请加小编QQ：2338856113")):
            if "www.ireadweek.com" in compact and compact.endswith(("如果打不開，可以qq聯繫我", "如果打不开，可以qq联系我")):
                return True
        if re.fullmatch(
            r"本[書书]由[『']?行行[』']?整理[，,]如果你不知道[讀读]什[麼么][書书]或者想[獲获]得更多免[費费][電电]子[書书][請请]加小[編编]微信或QQ[：:]491256034"
            r"小[編编]也和[結结]交一些喜[歡欢][讀读][書书]的朋友或者[關关]注小[編编][個个]人微信公[眾众][號号]id[：:]d716-716"
            r"[為为]了方便[書书]友朋友找[書书]和看[書书][，,]小[編编]自己做了一[個个][電电]子[書书]下[載载][網网]站[，,][網网]址[：:]www\.ireadweek\.comQQ群[：:]550338315",
            compact,
        ):
            return True
        if re.fullmatch(
            r"本[書书]由[『']?行行[』']?整理[，,]如果你不知道[讀读]什[麼么][書书]或者想[獲获]得更多[免][費费][電电]子[書书][請请]加小[編编]微信或QQ[：:]2338856113"
            r"小[編编]也和[結结]交一些喜[歡欢][讀读][書书]的朋友或者[關关]注小[編编][個个]人微信公[眾众][號号]名[稱称][：:]幸福的味道id[：:]d716-716"
            r"[為为]了方便[書书]友朋友找[書书]和看[書书][，,]小[編编]自己做了一[個个][電电]子[書书]下[載载][網网]站[，,][網网]站的名[稱称][為为][：:]周[讀读][網网]址[：:]http://www\.ireadweek\.com",
            compact,
        ):
            return True
        if re.fullmatch(r"Txt,Epub,Mobi(?:www\.)?qinkan\.net", compact, re.IGNORECASE):
            return True
        if re.fullmatch(
            r"本[書书]由epubw\.com整理[,，]epubw\.com提供最新最全的[優优][質质][電电]子[書书]下[載载][!！]+",
            compact, re.IGNORECASE,
        ):
            return True
        if len(text) <= 500:
            has_qinkan_pitch = "更多精彩" in text or "更多好書" in text or "更多好书" in text
            if has_qinkan_pitch and any(pattern.search(text) for pattern in SOURCE_AD_PATTERNS):
                return True
        if len(text) <= 900 and any(pattern.search(text) for pattern in YANQINGTU_AD_PATTERNS):
            yanqingtu_pitch_words = [
                "更多精彩",
                "免費下載",
                "免费下载",
                "下載24小時",
                "下载24小时",
                "購買正版",
                "购买正版",
                "僅用於",
                "仅用于",
            ]
            return any(word in text for word in yanqingtu_pitch_words)
        return False

    ns = {"x": XHTML_NS}
    forum_credit_page = bool(re.search(r"(?:lightnovel\.(?:cn|fun|app|life)|sosg\.net|tsdm\d*\.(?:com|net|me|live)|yidm\.com)", "".join(root.itertext()), re.IGNORECASE))
    for elem in list(root.xpath(".//x:p | .//x:div | .//x:span", namespaces=ns)):
        text = "".join(elem.itertext()).strip()
        # 完整空廣告標記或已核實站台宣傳才清理；引用、錨點及未知變體保留。
        if (elem.tag == f"{{{XHTML_NS}}}p" and not len(elem)
                and not (set(elem.attrib) - {'class'})
                and not any(e.get('id') or e.get('href') or etree.QName(e).localname in {'pre', 'code', 'samp', 'kbd', 'blockquote', 'q'} for e in elem.iterancestors())):
            pitches = {
                '爱下电子书Txt版阅读,下载和分享更多电子书请访问，简体:https://ixdzs8.com,繁体:https://ixdzs8.tw,E-mail:support@ixdzs.com',
                '愛下電子書Txt版閱讀,下載和分享更多電子書請訪問，簡體:https://ixdzs8.com,繁體:https://ixdzs8.tw,E-mail:support@ixdzs.com',
                '欢迎关注公众号“丹青拾字”',
                '歡迎關注公眾號「丹青拾字」',
            }
            if text == '<divclass="contentadv">' or text in pitches:
                if text in pitches and (elem.tail or '').strip() in {'------章节内容开始-------', '------章節內容開始-------'}:
                    elem.tail = ''
                elem.text = ''
                append_text_in_place_of_element(elem, '')
                continue
        if elem.tag == f"{{{XHTML_NS}}}p" and len(elem) == 0 and re.sub(r'\s+', '', text) in {
            '原版未篡改内容请移至#官!网。如已在，请，关闭广告拦截功能并且退出浏览器阅读模式',
            '原版未篡改內容請移至#官!網。如已在，請，關閉廣告攔截功能並且退出瀏覽器閱讀模式',
        } and not any(e.get('id') or e.get('href') for e in (*elem.iter(), *elem.iterancestors())):
            elem.text = ''
            append_text_in_place_of_element(elem, '')
            continue
        if elem.tag == f"{{{XHTML_NS}}}p" and re.fullmatch(
            r"附[：:]【本作品[來来]自[網网](?:際網路|络)及出版[圖图][書书][,，]本人不做任何[負负][責责]】[內内]容版[權权][歸归]作者所有",
            re.sub(r'\s+', '', text),
        ) and not any(e.get('id') or e.get('href') for e in elem.iter()) and not (elem.tail or '').strip():
            elem.getparent().remove(elem)
            continue
        # 同頁論壇網域加完整文字指紋；署名、引用、錨點及相鄰尾文保留。
        if forum_credit_page and elem.tag == f"{{{XHTML_NS}}}p" and re.fullmatch(
            r"(?:本文僅供個人學習交流使用，禁作商業用途|如需轉載請經過(?:翻譯)?本人同意(?:並保留所有信息)?|推薦使用『多看閱讀』"
            r"|下載後請在24小時內刪除|禁止SF轉載|如需轉載請聯[系繫]本人"
            r"|轉載時，請[注註]明以上信息(?:，尊重翻譯者的辛勤勞動。)?)",
            re.sub(r'\s+', '', text),
        ) and not any(e.get('id') or e.get('href') for e in elem.iter()) and not (elem.tail or '').strip() and not any(
            e.get('id') or e.get('href') or etree.QName(e).localname in {'pre','code','samp','kbd','blockquote','q'} for e in elem.iterancestors()
        ):
            elem.getparent().remove(elem)
            continue
        if 'wenku8' in text.lower() and any(e.get('id') or e.get('href') for e in (*elem.iter(), *elem.iterancestors())):
            continue  # 完整宣傳也不能刪除有效錨點或連結。
        if 'bg60' in text and any(e.get('id') or e.get('href') for e in (*elem.iter(), *elem.iterancestors())):
            continue  # 精確來源頁尾也不能移除錨點或內部連結。
        if '鳳鳴軒' in text and any(e.get('id') or e.get('href') for e in elem.iter()):
            continue  # 導覽／宣傳含錨點時保留，不能因文字指紋而造成斷鏈。
        if forum_credit_page and elem.tag == f"{{{XHTML_NS}}}p" and re.fullmatch(
            r"(?:[^。！？\n]{0,40}(?:lightnovel\.(?:cn|fun|app|life)|sosg\.net|tsdm\d*\.(?:com|net|me|live))[^。！？\n]{0,100}"
            r"|僅供(?:個人學習交流使用|試看學習交流)，禁作商業用途(?:，下載後請在24小時內刪除)?"
            r"|(?:僅供個人學習交流使用，禁作商業用途)?下載後請在24小時[內内][刪删]除，(?:LK(?:與TSDM)?|輕之國度|輕書架|天使動漫與輕書架)不負擔任何責任"
            r"(?:(?:請體諒圖源、錄入、校對的辛勤勞動不可修改文本檔，轉載請務必保留資訊)|(?:請尊重掃圖、錄入、修圖、校對的辛勤勞動，轉載請保留信息本文特[別别]嚴禁轉載至SF輕小說頻道和輕小說文庫))?"
            r"|(?:請尊重翻譯、掃圖、錄入、校對的辛勤勞動(?:，(?:未經允許禁止轉載|轉載請保留(?:資訊|信息)))?|轉載請保留完整的資訊，否則往後一律禁止)"
            r"|[1-6]、(?:如果你喜歡該輕小說，請支援作者正版|該輕小說下載後，請24小時內刪除|該輕小說不得用於商業用途|該小說版權歸原作者及出版文庫，出版社所有|由翻譯組翻譯的輕小說,版權歸翻譯者及原作者所有|繼續閱讀表示同意以上宣告)[;；]?"
            r"|本小說由迷糊輕小說\(www\.yidm\.com\)提供閱讀和下載[;；]?"
            r"|SOSG對使用本站小說文本進行違法活動的後果不負任何法律責任"
            r"|(?:本文特[別别]嚴禁|本小說禁止|禁止)轉載(?:至)?(?:SF輕小說頻道|SF小說頻道|sky-fire小說網)(?:和輕小說文庫)?(?:所錄入的每一本書裡，掃圖者有很大一部分功勞！)?"
            r"|(?:請尊重[^。！？\n]{1,60}，)?轉載(?:時)?請保留(?:以上)?(?:錄入)?信息"
            r"|請尊重翻譯、掃圖、錄入、校對的勞動成果|請不要刪除以上信息"
            r"|[—－]*轉載(?:時請留心注意事項|注意事項)[—－]*|輕小說論壇錄入)", re.sub(r'\s+', '', text), re.IGNORECASE
        ) and not (elem.tail or '').strip() and not any(
            e.get('id') or e.get('href') or etree.QName(e).localname in {'pre','code','samp','kbd','blockquote','q'}
            for e in (*elem.iter(), *elem.iterancestors())
        ):
            elem.getparent().remove(elem)
            continue
        if re.fullmatch(r"推[薦荐]一[個个]小[說说]下[載载]必[備备][網网]址[：:]\s*(?:www\.)?677txt\.com", text, re.IGNORECASE):
            following = elem.getnext()
            if following is not None and re.fullmatch(r"每天更新[,，]喜[歡欢]的去看看[。.]?", "".join(following.itertext()).strip()):
                following.getparent().remove(following)
            if elem.getparent() is not None:
                elem.getparent().remove(elem)
            continue
        if not is_known_source_ad_text(text):
            continue
        parent = elem.getparent()
        if parent is None:
            continue
        previous = elem.getprevious()
        tail = elem.tail
        if tail:
            if previous is not None:
                previous.tail = (previous.tail or "") + tail
            else:
                parent.text = (parent.text or "") + tail
        parent.remove(elem)


def remove_known_inline_source_ads(root: etree._Element) -> None:
    # 使用者參考正文已核實的完整頁尾指紋；只移除段尾導流及其殘留尾碼。
    pitch = '{記住本站網址，，方便下次閱讀，或且百度輸入「52」，就能進入本站}8'
    for paragraph in root.xpath("//*[local-name()='p']"):
        if len(paragraph) or set(paragraph.attrib) - {'class'} or any(
            e.get('id') or e.get('href') or etree.QName(e).localname in {'pre', 'code', 'blockquote', 'q'}
            for e in paragraph.iterancestors()
        ):
            continue
        value = paragraph.text or ''
        if value.endswith(pitch):
            paragraph.text = value[:-len(pitch)]
    # PDF 轉檔可能把已核實的完整導流括號拆成相鄰兩段；只清除這一種完整組合。
    for paragraph in root.xpath("//*[local-name()='p']"):
        following = paragraph.getnext()
        if following is None or not isinstance(following.tag, str) or etree.QName(following).localname != 'p':
            continue
        first = list(paragraph.itertext()); second = list(following.itertext())
        if not first or not re.search(r'(?<![「『“\"])[（(]Free[書书]分$', first[-1]) or ''.join(second).strip() not in ('享更多搜雅书）', '享更多搜雅書）'):
            continue
        for elem in paragraph.iter():
            for field in ('text', 'tail'):
                value = getattr(elem, field)
                if value and re.search(r'[（(]Free[書书]分$', value):
                    setattr(elem, field, re.sub(r'[（(]Free[書书]分$', '', value))
        for elem in following.iter():
            elem.text = None
            if elem is not following:
                elem.tail = None
    def clean(value: Optional[str]) -> Optional[str]:
        if not value:
            return value
        cleaned = value
        for pattern in SOURCE_AD_INLINE_PATTERNS:
            cleaned = pattern.sub("", cleaned)
        return cleaned

    for elem in root.iter():
        elem.text = clean(elem.text)
        elem.tail = clean(elem.tail)


ORPHAN_ESCAPED_TAG_FRAGMENT_PATTERNS = [
    re.compile(
        r'(?<![\w\u3400-\u9fff])(?:[A-Za-z]{0,8})?=?"?[A-Za-z_]*(?:ParaDest|Dest|est|st|t)-\d+"?\s+class="[^"]*"\s+aid="[^"]+"\s*>'
    ),
    re.compile(
        r'(?<![\u3400-\u9fff])(?:[A-Za-z]{0,8})?=?"?(?:footnote|note|ote)-\d+(?:-[A-Za-z]+)?"?\s+class="_idFootnote"\s+role="doc-footnote"\s+epub:type="footnote"\s+aid="[^"]+"\s*>'
    ),
    re.compile(r'(?<![\w\u3400-\u9fff])(?:div|iv|v)\s+aid="[A-Za-z0-9_-]+"\s*>'),
    re.compile(r'(?<![\w\u3400-\u9fff])(?:i)?d="[A-Za-z0-9_-]+"\s*>'),
]


def remove_orphan_escaped_tag_fragments(root: etree._Element) -> None:
    """Remove Calibre/AZW3 conversion leftovers that became visible text."""

    changed_empty_elements: list[etree._Element] = []

    def clean(value: Optional[str], owner: etree._Element | None = None) -> Optional[str]:
        if not value:
            return value
        # 完整跳脫標籤是文字，不把其中屬性當成孤兒殘片。
        chunks = re.split(r"(<[^<>]*>)", value)
        for index in range(0, len(chunks), 2):
            for pattern in ORPHAN_ESCAPED_TAG_FRAGMENT_PATTERNS:
                chunks[index] = pattern.sub("", chunks[index])
        cleaned = "".join(chunks)
        if owner is not None and cleaned != value and not cleaned.strip():
            changed_empty_elements.append(owner)
        return cleaned

    def literal_context(elem: etree._Element | None) -> bool:
        return elem is not None and any(
            isinstance(node.tag, str) and etree.QName(node).localname in {"code", "pre", "kbd", "samp"}
            for node in (elem, *elem.iterancestors())
        )

    for elem in root.iter():
        if not isinstance(elem.tag, str):
            continue
        if not literal_context(elem):
            elem.text = clean(elem.text, elem)
        if not literal_context(elem.getparent()):
            elem.tail = clean(elem.tail)

    for elem in changed_empty_elements:
        parent = elem.getparent()
        if parent is None or len(elem) or "".join(elem.itertext()).strip():
            continue
        if not isinstance(elem.tag, str):
            continue
        local = etree.QName(elem).localname
        if local not in {"p", "div", "span"}:
            continue
        tail = elem.tail
        previous = elem.getprevious()
        if tail:
            if previous is not None:
                previous.tail = (previous.tail or "") + tail
            else:
                parent.text = (parent.text or "") + tail
        parent.remove(elem)


def normalize_empty_definition_list_toc(root: etree._Element) -> None:
    ns = {"x": XHTML_NS}
    for dl in list(root.xpath(".//x:dl", namespaces=ns)):
        children = [child for child in dl if isinstance(child.tag, str)]
        if len(children) < 6:
            continue
        dt_nodes = [child for child in children if etree.QName(child).localname == "dt"]
        dd_nodes = [child for child in children if etree.QName(child).localname == "dd"]
        if len(dt_nodes) < 3 or len(dt_nodes) != len(dd_nodes):
            continue
        if not all(etree.QName(children[index]).localname == ("dt" if index % 2 == 0 else "dd") for index in range(len(children))):
            continue
        if not all(dd.text is None and not len(dd) for dd in dd_nodes):
            continue
        if not all(dt.xpath(".//*[local-name()='a'][@href]") for dt in dt_nodes):
            continue

        ol = etree.Element(f"{{{XHTML_NS}}}ol")
        css_class = dl.get("class")
        if css_class:
            ol.set("class", css_class)
        for dt in dt_nodes:
            li = etree.SubElement(ol, f"{{{XHTML_NS}}}li")
            for attr, value in dt.attrib.items():
                if attr != "class":
                    li.set(attr, value)
            if dt.get("class"):
                li.set("class", dt.get("class", ""))
            li.text = dt.text
            for child in list(dt):
                dt.remove(child)
                li.append(child)
            li.tail = dt.tail
        parent = dl.getparent()
        if parent is not None:
            ol.tail = dl.tail
            parent.replace(dl, ol)


def collect_doc_features(root: etree._Element, book_href: str) -> Tuple[str, List[str], List[str], List[Tuple[str, str, str]]]:
    ns = {"x": XHTML_NS, "epub": EPUB_NS}
    root = ensure_xhtml_document_namespace(root)

    normalize_epubcheck_xhtml(root, book_href)
    remove_known_inline_source_ads(root)
    remove_orphan_escaped_tag_fragments(root)
    remove_known_source_ad_paragraphs(root)
    normalize_empty_definition_list_toc(root)

    # Some EPUB2 HTML TOCs use <dl>/<dt> only, which becomes invalid under
    # EPUB3/HTML5 validation. Normalize those into a simple unordered list.
    for dl in root.xpath(".//x:dl[not(.//x:dd)]", namespaces=ns):
        element_children = [child for child in dl if isinstance(child.tag, str)]
        if not element_children:
            continue
        if not all(etree.QName(child).localname == "dt" for child in element_children):
            continue
        dl.tag = f"{{{XHTML_NS}}}ul"
        for child in element_children:
            child.tag = f"{{{XHTML_NS}}}li"

    for big in root.xpath(".//x:big", namespaces=ns):
        big.tag = f"{{{XHTML_NS}}}span"
        style = big.get("style", "")
        if style:
            style = style.rstrip("; ") + "; font-size: larger"
        else:
            style = "font-size: larger"
        big.set("style", style)

    spine_properties: List[str] = []
    manifest_properties: List[str] = []
    epub_types: List[Tuple[str, str, str]] = []

    for meta in root.xpath(".//x:meta", namespaces=ns):
        name = meta.get("name", "")
        content = meta.get("content", "")
        if name in {"layout", "orientation", "page-spread"} and content:
            value = "%s-%s" % (name, content)
            if value not in spine_properties:
                spine_properties.append(value)
        if "charset" in content.lower() or meta.get("charset") is not None:
            meta.attrib.clear()
            meta.set("charset", "utf-8")
    dedupe_head_charset_metas(root)

    if root.xpath(".//x:svg", namespaces=ns) or root.xpath(".//svg:svg", namespaces={"svg": "http://www.w3.org/2000/svg"}):
        manifest_properties.append("svg")
    if root.xpath(".//x:math", namespaces=ns) or root.xpath(".//m:math", namespaces={"m": "http://www.w3.org/1998/Math/MathML"}):
        manifest_properties.append("mathml")
    if root.xpath(".//epub:switch", namespaces=ns):
        manifest_properties.append("switch")
    if root.xpath(".//x:script", namespaces=ns):
        head = root.find(f".//{{{XHTML_NS}}}head")
        if head is not None and head.xpath(".//x:script", namespaces=ns):
            manifest_properties.append("scripted")

    for elem in root.iter():
        epub_type = elem.get("{%s}type" % EPUB_NS)
        elem_id = elem.get("id")
        title = elem.get("title")
        if epub_type and elem_id and title:
            epub_types.append((book_href + "#" + elem_id, epub_type, title))

    titles = root.findall(f".//{{{XHTML_NS}}}head/{{{XHTML_NS}}}title")
    if titles:
        title = next((node for node in titles if "".join(node.itertext()).strip()), titles[0])
        for extra in titles:
            if extra is not title:
                extra.getparent().remove(extra)
        if not "".join(title.itertext()).strip():
            title.text = posixpath.basename(strip_fragment(book_href)) or "Untitled"

    output = etree.tostring(
        root,
        encoding="utf-8",
        xml_declaration=True,
        doctype="<!DOCTYPE html>",
        pretty_print=False,
    ).decode("utf-8")
    output = re.sub(r"</br\s*>", "<br/>", output, flags=re.IGNORECASE)
    output = re.sub(r"<br([^>/]*?)>", r"<br\1/>", output, flags=re.IGNORECASE)
    return output, manifest_properties, spine_properties, epub_types


def convert_xhtml_file(src_path: Path, book_href: str) -> Tuple[str, List[str], List[str], List[Tuple[str, str, str]]]:
    raw = convert_named_entities(read_text_file(src_path))
    root = parse_xml_recovering(raw)
    return collect_doc_features(root, book_href)


def normalize_all_xhtml_files(root_dir: Path) -> None:
    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".html", ".htm", ".xhtml"}:
            continue
        rel = path.relative_to(root_dir).as_posix()
        try:
            data, _mprops, _sprops, _etypes = convert_xhtml_file(path, rel)
        except Exception:
            continue
        write_text_file(path, data)


def parse_ncx_file(src_path: Path, ncx_href: str) -> Tuple[Optional[str], List[TocNode], List[Tuple[str, str]]]:
    raw = convert_named_entities(read_text_file(src_path))
    root = parse_xml_recovering(raw)
    if root is None:
        return None, [], []
    ns = {"n": NCX_NS}

    for elem in root.iter():
        if not isinstance(elem.tag, str):
            continue
        local = etree.QName(elem).localname
        if local in {"doctitle", "docauthor", "navmap", "navpoint", "navlabel", "pagelist", "pagetarget", "playorder"}:
            pass

    doc_title_el = root.find(".//n:docTitle/n:text", namespaces=ns)
    doctitle = doc_title_el.text if doc_title_el is not None else None
    ncx_dir = posixpath.dirname(ncx_href) or "."

    def ncx_target_to_book_href(value: str) -> str:
        base, frag = split_href(value)
        parts = urlsplit(base)
        if parts.scheme or parts.netloc or not base:
            return value
        first_segment = ncx_href.split("/", 1)[0]
        if first_segment and base.startswith(first_segment + "/"):
            return posixpath.normpath(base) + frag
        return posixpath.normpath(posixpath.join(ncx_dir, base)) + frag

    def parse_navpoint(navpoint: etree._Element) -> TocNode:
        label = navpoint.findtext("n:navLabel/n:text", default="", namespaces=ns) or ""
        content = navpoint.find("n:content", namespaces=ns)
        href = ncx_target_to_book_href(content.get("src", "")) if content is not None else ""
        children = [parse_navpoint(child) for child in navpoint.findall("n:navPoint", namespaces=ns)]
        return TocNode(label=label, href=href, children=children)

    toc_nodes = [parse_navpoint(node) for node in root.findall(".//n:navMap/n:navPoint", namespaces=ns)]

    pagelist: List[Tuple[str, str]] = []
    current_page = None
    for elem in root.iter():
        if not isinstance(elem.tag, str):
            continue
        local = etree.QName(elem).localname
        if local == "pageTarget" and elem.get("value"):
            current_page = elem.get("value")
        elif local == "content" and current_page is not None and elem.get("src"):
            pagelist.append((current_page, ncx_target_to_book_href(elem.get("src"))))
            current_page = None

    uid_meta = root.xpath(".//*[local-name()='meta' and @name='dtb:uid']")
    uid = uid_meta[0].get("content", "") if uid_meta else ""
    write_ncx_file(src_path, ncx_href, doctitle, toc_nodes, uid)
    return doctitle, toc_nodes, pagelist


def write_ncx_file(src_path: Path, ncx_href: str, doctitle: Optional[str], toc_nodes: List[TocNode], uid: str = "") -> None:
    ncx_dir = posixpath.dirname(ncx_href) or "."
    out_root = etree.Element(f"{{{NCX_NS}}}ncx", nsmap={None: NCX_NS}, version="2005-1")
    head = etree.SubElement(out_root, f"{{{NCX_NS}}}head")
    etree.SubElement(head, f"{{{NCX_NS}}}meta", name="dtb:uid", content=uid)
    doc_title = etree.SubElement(out_root, f"{{{NCX_NS}}}docTitle")
    etree.SubElement(doc_title, f"{{{NCX_NS}}}text").text = doctitle or "Untitled"
    nav_map = etree.SubElement(out_root, f"{{{NCX_NS}}}navMap")
    counter = 1
    seen_targets: set[str] = set()

    def add_node(parent: etree._Element, node: TocNode) -> None:
        nonlocal counter
        if node.href in seen_targets:
            for child in node.children:
                add_node(parent, child)
            return
        seen_targets.add(node.href)
        nav_point = etree.SubElement(parent, f"{{{NCX_NS}}}navPoint", id="navPoint-%d" % counter, playOrder=str(counter))
        counter += 1
        nav_label = etree.SubElement(nav_point, f"{{{NCX_NS}}}navLabel")
        etree.SubElement(nav_label, f"{{{NCX_NS}}}text").text = node.label.strip() or posixpath.basename(strip_fragment(node.href)) or "Untitled"
        base, frag = split_href(node.href)
        src = posixpath.relpath(base, start=ncx_dir) if ncx_dir != "." else base
        etree.SubElement(nav_point, f"{{{NCX_NS}}}content", src=src + frag)
        for child in node.children:
            add_node(nav_point, child)

    for node in toc_nodes:
        add_node(nav_map, node)

    write_text_file(src_path, etree.tostring(out_root, encoding="utf-8", xml_declaration=True, pretty_print=True).decode("utf-8"))


def sync_ncx_uid(src_path: Path, uid: str) -> None:
    if not uid or not src_path.exists():
        return
    raw = convert_named_entities(read_text_file(src_path))
    root = parse_xml_recovering(raw)
    ns = {"n": NCX_NS}
    meta = root.find(".//n:meta[@name='dtb:uid']", namespaces=ns)
    if meta is None:
        found = root.xpath(".//*[local-name()='meta' and @name='dtb:uid']")
        meta = found[0] if found else None
    if meta is None:
        head = root.find(".//n:head", namespaces=ns)
        if head is None:
            found_head = root.xpath(".//*[local-name()='head']")
            head = found_head[0] if found_head else None
        if head is None:
            head = etree.Element(f"{{{NCX_NS}}}head")
            root.insert(0, head)
        meta = etree.SubElement(head, f"{{{NCX_NS}}}meta", name="dtb:uid")
    if meta.get("content") == uid:
        return
    meta.set("content", uid)
    write_text_file(
        src_path,
        etree.tostring(root, encoding="utf-8", xml_declaration=True, pretty_print=False).decode("utf-8"),
    )


def opf_unique_identifier_value(src_path: Path) -> str:
    if not src_path.exists():
        return ""
    try:
        root = parse_xml_recovering(read_text_file(src_path))
    except Exception:
        return ""
    unique_id = root.get("unique-identifier", "")
    if not unique_id:
        return ""
    found = root.xpath(".//*[local-name()='identifier' and @id=$id]", id=unique_id)
    if not found:
        return ""
    return (found[0].text or "").strip()


def normalize_ncx_play_order(src_path: Path) -> None:
    if not src_path.exists():
        return
    raw = convert_named_entities(read_text_file(src_path))
    root = parse_xml_recovering(raw)
    if root is None:
        return
    changed = False
    for index, elem in enumerate(root.xpath(".//*[@playOrder]"), start=1):
        value = str(index)
        if elem.get("playOrder") != value:
            elem.set("playOrder", value)
            changed = True
    if changed:
        write_text_file(
            src_path,
            etree.tostring(root, encoding="utf-8", xml_declaration=True, pretty_print=False).decode("utf-8"),
        )


def _css_parser():
    try:
        import tinycss2
    except ModuleNotFoundError as exc:
        if exc.name != "tinycss2":
            raise
        from . import _css as tinycss2
    return tinycss2


def preserve_custom_cc_css(data: str) -> str:
    """替合法 span 補原 cc 型別選擇器的別名，不碰宣告值或外部命名空間。"""
    if not re.search(r"\bcc\b", data, re.I):
        return data
    tinycss2 = _css_parser()
    changed = False

    def selectors(tokens):
        nonlocal changed
        result = []
        significant = [i for i, token in enumerate(tokens) if token.type not in {"whitespace", "comment"}]
        for i, token in enumerate(tokens):
            if token.type == "function" and token.lower_name in {"is", "not", "where", "has"}:
                token.arguments = selectors(token.arguments)
            previous = next((tokens[j] for j in reversed(significant) if j < i), None)
            following = next((tokens[j] for j in significant if j > i), None)
            if token.type == "ident" and token.value.lower() == "cc" and not (
                previous is not None and previous.type == "literal" and previous.value in {".", "|", ":"}
                or following is not None and following.type == "literal" and following.value == "|"
            ):
                result.extend(tinycss2.parse_component_value_list("span.epub223-cc"))
                changed = True
            else:
                result.append(token)
        return result

    def rules(nodes):
        for node in nodes:
            if node.type == "qualified-rule":
                node.prelude = selectors(node.prelude)
            elif node.type == "at-rule" and node.lower_at_keyword in {"media", "supports", "layer", "container"} and node.content is not None:
                nested = tinycss2.parse_rule_list(node.content)
                rules(nested)
                node.content = tinycss2.parse_component_value_list(tinycss2.serialize(nested))

    parsed = tinycss2.parse_stylesheet(data)
    rules(parsed)
    return tinycss2.serialize(parsed) if changed else data


IMMERSIVE_TRANSLATE_ATTRIBUTES = {"imt-state", "imt-translation-dir", "imt-trans-position"}


def preserve_immersive_translation_css(data: str) -> str:
    """只改三種已知外掛屬性的選擇器名稱，保留值與宣告。"""
    if not any(name in data for name in IMMERSIVE_TRANSLATE_ATTRIBUTES):
        return data
    tinycss2 = _css_parser()
    changed = False

    def selectors(tokens):
        nonlocal changed
        for token in tokens:
            if token.type == "[] block":
                parts = [part for part in token.content if part.type not in {"whitespace", "comment"}]
                if parts and parts[0].type == "ident" and parts[0].value in IMMERSIVE_TRANSLATE_ATTRIBUTES and not (
                    len(parts) > 1 and parts[1].type == "literal" and parts[1].value == "|"
                ):
                    parts[0].value = "data-" + parts[0].value
                    changed = True
            elif token.type == "function" and token.lower_name in {"is", "not", "where", "has"}:
                selectors(token.arguments)

    def rules(nodes):
        for node in nodes:
            if node.type == "qualified-rule":
                selectors(node.prelude)
            elif node.type == "at-rule" and node.lower_at_keyword in {"media", "supports", "layer", "container"} and node.content is not None:
                nested = tinycss2.parse_rule_list(node.content)
                rules(nested)
                node.content = tinycss2.parse_component_value_list(tinycss2.serialize(nested))

    parsed = tinycss2.parse_stylesheet(data)
    rules(parsed)
    return tinycss2.serialize(parsed) if changed else data


def sanitize_css(data: str) -> str:
    data = preserve_immersive_translation_css(data)
    data = preserve_custom_cc_css(data)
    data = re.sub(
        r"body\s*:\s*not\(\[shizuku666\]\)\s*,\s*p\s*:\s*not\(\[shizuku666\]\)\s*\{\s*display\s*:\s*none\s*;?\s*\}",
        "", data,
    )
    # 僅清除已知外部／裝置字型規則；包內字型的家族與資源連結必須保留。
    data = re.sub(
        r"@font-face\s*\{[^{}]*\}",
        lambda m: "" if re.search(r"url\(\s*['\"]?(?:file:|res:/|https?://)", m.group(), re.I) else m.group(),
        data,
        flags=re.IGNORECASE,
    )
    data = "".join(ch for ch in data if ch in "\t\r\n" or ord(ch) >= 0x20)
    data = data.replace("％", "%")
    data = data.replace("：", ":")
    data = re.sub(r"(?im)^\s*@namespace\b[^\n]*(?:\n|$)", "", data)
    data = re.sub(r"/\*.*?\*/", "", data, flags=re.DOTALL)
    data = re.sub(r"(?m)^.*(?:/\*|\*/).*$", "", data)
    data = re.sub(r"//[^\n}]*}", "}", data)
    data = re.sub(r"(?m)(?<!:)//.*$", "", data)
    data = re.sub(r"}\s*（[^{}\n;]*）", "}", data)
    data = re.sub(r"\\\s*(?=[;}])", "", data)
    data = re.sub(r":\s*([^;{}]+);\s*!important", r": \1 !important", data, flags=re.IGNORECASE)
    data = re.sub(r";{2,}", ";", data)
    previous = None
    while previous != data:
        previous = data
        data = re.sub(r"(?im)(font-family\s*:\s*[^;\n{}]+);(?=\s*[^:\n{};]+;)", r"\1,", data)
    data = re.sub(r"(?i)(?<=[{;])\s*direction\s*:\s*[^;{}]+;?", "", data)
    data = re.sub(r"(?i)(?<=[{;])\s*duokan-text-indent\s*:\s*[^;{}]+;?", "", data)
    data = re.sub(r"(?i)(?<=[{;])\s*text-spacing-trim\s*:\s*trim-start\s*;?", "", data)
    data = re.sub(r"(?i)(?<=[{;])\s*text-combine-horizontal\s*:\s*all\s*;?", "", data)
    data = re.sub(r"(?i)(?<=[{;])\s*text-combine\s*:\s*horizontal\s*;?", "", data)
    data = re.sub(
        r"(?i)\b(margin|padding|border)\s+(top|right|bottom|left)\s*:",
        lambda match: f"{match.group(1)}-{match.group(2)}:",
        data,
    )
    data = re.sub(r"(?<=[{;])\s*\*([-\w]+\s*:)", r"\1", data)
    data = re.sub(r"(?s)(^|})\s*(?:[-\w]+\s*:\s*[^;{}]+;\s*)+\}\s*", r"\1", data)
    if "{" not in data:
        data = re.sub(r"(?m)^\s*}\s*$", "", data)
    elif data.count("{") > data.count("}"):
        data = data.rstrip() + "\n" + ("}" * (data.count("{") - data.count("}"))) + "\n"
    data = re.sub(r"(?m)^(\s*[-\w]+)\s*=\s*([^;{}]+);", r"\1: \2;", data)
    data = re.sub(r"(?m)([{\s;])([-\w]+)-(#(?:[0-9a-fA-F]{3,8})\s*;)", r"\1\2: \3", data)
    data = re.sub(r"(?m)^\s*[-\w]+\s*:\s*;", "", data)
    data = re.sub(r"(?im)^\s*[-\w]+\s*:\s*url\(\s*(['\"]?)data:[^\n)]*$", "", data)
    data = re.sub(r"url\(\s*(['\"]?)https?://[^)'\"]+\1\s*\)", "none", data, flags=re.IGNORECASE)
    if "{" not in data:
        data = re.sub(r"(?m)^\s*}\s*$", "", data)
    data = re.sub(r"url\(\s*(['\"]?)(?:file:|res:/)[^)]+\)", "none", data, flags=re.IGNORECASE)
    data = re.sub(r"(^|\})\s*([^{}\n]+?)\s+\d+\s*\{", lambda m: "%s\n%s {" % (m.group(1), m.group(2).strip()), data)
    data = re.sub(r"(?m)(;\s*\n)(\s*[.#A-Za-z][^{}\n]+\{)", r"\1}\n\2", data)
    data = re.sub(r"\{([^{}]*)\}", lambda m: "{%s}" % dedupe_css_rule_block(m.group(1)), data)
    balanced: List[str] = []
    depth = 0
    for ch in data:
        if ch == "{":
            depth += 1
            balanced.append(ch)
        elif ch == "}":
            if depth == 0:
                continue
            depth -= 1
            balanced.append(ch)
        else:
            balanced.append(ch)
    data = "".join(balanced)
    if depth > 0:
        data = data.rstrip() + "\n" + ("}" * depth) + "\n"
    return data


def sanitize_all_css_files(root_dir: Path, opf_href: Optional[str] = None) -> None:
    paths = set(root_dir.rglob("*.css"))
    if opf_href:
        opf = root_dir / opf_href
        package = etree.fromstring(opf.read_bytes(), XML_PARSER)
        for item in package.findall(f'{{{OPF_NS}}}manifest/{{{OPF_NS}}}item[@media-type="text/css"]'):
            href = urlsplit(item.get("href", ""))
            if href.scheme or href.netloc or not href.path:
                continue
            path = (opf.parent / unquote(href.path)).resolve()
            if not path.suffix and path.is_relative_to(root_dir.resolve()):
                paths.add(path)
    for path in paths:
        if path.is_file():
            if is_pdf_file(path):
                continue
            original = read_text_file(path)
            updated = sanitize_css(original)
            if updated != original:
                write_text_file(path, updated)


def resource_kind(path: str) -> str:
    suffix = Path(unquote(strip_fragment(path))).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".tif", ".tiff"}:
        return "image"
    if suffix == ".css":
        return "css"
    if suffix == ".js":
        return "script"
    if suffix in {".html", ".htm", ".xhtml"}:
        return "xhtml"
    return suffix.lstrip(".")


def build_resource_candidates(root_dir: Path) -> List[str]:
    return [path.relative_to(root_dir).as_posix() for path in root_dir.rglob("*") if path.is_file()]


def find_replacement_resource(requested: str, candidates: List[str]) -> Optional[str]:
    requested_base = unquote(strip_fragment(requested)).replace("\\", "/")
    requested_name = posixpath.basename(requested_base).lower()
    requested_stem = Path(requested_name).stem.lower()
    requested_suffix = Path(requested_name).suffix.lower()
    requested_kind = resource_kind(requested_base)
    if not requested_name or not requested_stem:
        return None

    ranked: List[Tuple[int, int, str]] = []
    for candidate in candidates:
        candidate_name = posixpath.basename(candidate).lower()
        candidate_stem = Path(candidate_name).stem.lower()
        candidate_suffix = Path(candidate_name).suffix.lower()
        candidate_kind = resource_kind(candidate)
        rank: Optional[int] = None
        if candidate_name == requested_name:
            rank = 0
        elif candidate_stem == requested_stem and candidate_kind == requested_kind:
            rank = 10
        elif requested_stem in {"cover", "cov"} and candidate_stem in {"cover", "cov"} and candidate_kind == requested_kind:
            rank = 30
        if rank is not None:
            ranked.append((rank, len(candidate), candidate))
    if not ranked:
        return None
    ranked.sort()
    return ranked[0][2]


def relative_href(from_doc: str, target: str) -> str:
    doc_dir = posixpath.dirname(from_doc) or "."
    rel = posixpath.relpath(target, start=doc_dir)
    if rel == ".":
        rel = posixpath.basename(target)
    return quote(rel, safe="/%:@!$&'()*+,;=-._~")


def fix_case_mismatched_local_hrefs(root_dir: Path) -> None:
    actual_paths = {
        path.relative_to(root_dir).as_posix().lower(): path.relative_to(root_dir).as_posix()
        for path in root_dir.rglob("*")
        if path.is_file()
    }
    text_suffixes = {".css", ".html", ".htm", ".ncx", ".opf", ".xhtml", ".xml"}

    def rewrite(value: str, doc_rel: str) -> str:
        base, frag = split_href(value)
        parts = urlsplit(base)
        if parts.scheme or parts.netloc or base.startswith("data:") or not base:
            return value
        doc_dir = posixpath.dirname(doc_rel) or "."
        target = posixpath.normpath(posixpath.join(doc_dir, unquote(base)))
        actual = actual_paths.get(target.lower())
        if not actual or actual == target:
            return value
        rel = posixpath.relpath(actual, start=doc_dir)
        if rel == ".":
            rel = posixpath.basename(actual)
        return quote(rel, safe="/%:@!$&'()*+,;=-._~") + frag

    def attr_repl(match: re.Match[str]) -> str:
        attr, value = match.group(1), match.group(2)
        return '%s="%s"' % (attr, html.escape(rewrite(value, current_rel), quote=True))

    def css_repl(match: re.Match[str]) -> str:
        quote_char = match.group(1) or ""
        value = match.group(2)
        return "url(%s%s%s)" % (quote_char, rewrite(value, current_rel), quote_char)

    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in text_suffixes:
            continue
        current_rel = path.relative_to(root_dir).as_posix()
        try:
            data = read_text_file(path)
        except UnicodeDecodeError:
            continue
        updated = re.sub(r'\b(href|src)="([^"]+)"', attr_repl, data)
        updated = re.sub(r"url\(\s*(['\"]?)([^)'\"]+)\1\s*\)", css_repl, updated)
        if updated != data:
            write_text_file(path, updated)


def repair_missing_xhtml_references(root_dir: Path) -> None:
    actual_paths = {
        path.relative_to(root_dir).as_posix().lower(): path.relative_to(root_dir).as_posix()
        for path in root_dir.rglob("*")
        if path.is_file()
    }
    candidates = build_resource_candidates(root_dir)
    id_cache: Dict[str, set[str]] = {}
    heading_cache = {}

    def heading_target(actual, anchor):
        from .chinese import to_traditional
        label = ''.join((to_traditional(''.join(anchor.itertext())) or '').split())
        if not label or not any(
            isinstance(p.tag, str) and etree.QName(p).localname == 'nav'
            and 'toc' in p.get(f'{{{EPUB_NS}}}type', '').split() for p in anchor.iterancestors()
        ):
            return None
        split = re.fullmatch(r'(.+)_split_\d+(\.(?:xhtml|html|htm))', actual, re.I)
        paths = [actual] if split is None else [name for name in actual_paths.values() if re.fullmatch(re.escape(split[1]) + r'_split_\d+' + re.escape(split[2]), name, re.I)]
        matches = []
        for name in paths:
            if name not in heading_cache:
                doc = parse_xml_recovering(read_text_file(root_dir / name))
                headings = [] if doc is None else doc.xpath('//*[local-name()="h1" or local-name()="h2" or local-name()="h3" or local-name()="h4" or local-name()="h5" or local-name()="h6"]')
                heading_cache[name] = [
                    (''.join((to_traditional(''.join(h.itertext()).strip() or h.get('title', '')) or '').split()), h.get('id'))
                    for h in headings if h.get('id') and XML_ID_RE.match(h.get('id'))
                ]
            matches.extend((name, identifier) for text, identifier in heading_cache[name] if text == label)
        return matches[0] if len(matches) == 1 else None

    def target_for(value: str, doc_rel: str) -> Tuple[str, str, Optional[str]]:
        base, frag = split_href(value)
        parts = urlsplit(base)
        if parts.scheme or parts.netloc or base.startswith("data:") or not base:
            return base, frag, None
        doc_dir = posixpath.dirname(doc_rel) or "."
        target = posixpath.normpath(posixpath.join(doc_dir, unquote(base)))
        actual = actual_paths.get(target.lower())
        return target, frag, actual

    def replacement_href(value: str, doc_rel: str) -> Optional[str]:
        base, frag = split_href(value)
        replacement = find_replacement_resource(base, candidates)
        if not replacement:
            return None
        return relative_href(doc_rel, replacement) + frag

    def ids_for(rel: str) -> set[str]:
        if rel in id_cache:
            return id_cache[rel]
        ids: set[str] = set()
        path = root_dir / Path(rel)
        try:
            root = parse_xml_recovering(read_text_file(path))
            if root is None:
                return ids
            for elem in root.iter():
                if isinstance(elem.tag, str) and elem.get("id"):
                    ids.add(elem.get("id"))
        except Exception:
            pass
        id_cache[rel] = ids
        return ids

    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".html", ".htm", ".xhtml"}:
            continue
        doc_rel = path.relative_to(root_dir).as_posix()
        try:
            root = parse_xml_recovering(read_text_file(path))
        except Exception:
            continue
        if root is None:
            continue
        changed = False
        for elem in list(root.iter()):
            if not isinstance(elem.tag, str):
                continue
            qname = etree.QName(elem)
            local = qname.localname
            for attr in ("aria-labelledby", "aria-describedby"):
                refs = elem.get(attr, "").split()
                valid = [ref for ref in refs if ref in ids_for(doc_rel)]
                if refs != valid:
                    if valid:
                        elem.set(attr, " ".join(valid))
                    else:
                        del elem.attrib[attr]
                    changed = True
            image_attr = None
            if qname.namespace == XHTML_NS and local == "img" and elem.get("src"):
                image_attr = "src"
            elif local == "image":
                for attr in elem.attrib:
                    attr_qname = etree.QName(attr) if attr.startswith("{") else None
                    if attr == "href" or (attr_qname is not None and attr_qname.localname == "href"):
                        image_attr = attr
                        break
            if image_attr and elem.get(image_attr):
                _target, _frag, actual = target_for(elem.get(image_attr, ""), doc_rel)
                if actual is None:
                    repl = replacement_href(elem.get(image_attr, ""), doc_rel)
                    if repl:
                        elem.set(image_attr, repl)
                        changed = True
                    else:
                        parent = elem.getparent()
                        if parent is not None:
                            parent.remove(elem)
                            changed = True
            if qname.namespace == XHTML_NS and local in {"link", "script"} and elem.get("href" if local == "link" else "src"):
                attr = "href" if local == "link" else "src"
                _target, _frag, actual = target_for(elem.get(attr, ""), doc_rel)
                if actual is None:
                    repl = replacement_href(elem.get(attr, ""), doc_rel)
                    if repl:
                        elem.set(attr, repl)
                        changed = True
                    else:
                        parent = elem.getparent()
                        if parent is not None:
                            parent.remove(elem)
                            changed = True
            anchor_href_attr = next(
                (
                    attr
                    for attr in elem.attrib
                    if attr == "href" or (attr.startswith("{") and etree.QName(attr).localname == "href")
                ),
                None,
            ) if local == "a" else None
            if anchor_href_attr:
                base, frag = split_href(elem.get(anchor_href_attr, ""))
                html_anchor = qname.namespace == XHTML_NS
                if resource_kind(base) == "image":
                    del elem.attrib[anchor_href_attr]
                    if html_anchor:
                        elem.tag = f"{{{XHTML_NS}}}span"
                    changed = True
                    continue
                if not base and frag:
                    in_landmarks = any(
                        isinstance(parent.tag, str)
                        and etree.QName(parent).localname == "nav"
                        and (
                            parent.get("{%s}type" % EPUB_NS) == "landmarks"
                            or parent.get("epub:type") == "landmarks"
                            or parent.get("id") == "landmarks"
                        )
                        for parent in elem.iterancestors()
                    )
                    if in_landmarks:
                        if frag[1:] in ids_for(doc_rel):
                            elem.set(anchor_href_attr, encode_local_href(posixpath.basename(doc_rel)) + frag)
                        else:
                            del elem.attrib[anchor_href_attr]
                            if html_anchor:
                                elem.tag = f"{{{XHTML_NS}}}span"
                        changed = True
                        continue
                    anchor = frag[1:]
                    if anchor and anchor not in ids_for(doc_rel):
                        del elem.attrib[anchor_href_attr]
                        if html_anchor:
                            elem.tag = f"{{{XHTML_NS}}}span"
                        changed = True
                        continue
                _target, _frag, actual = target_for(elem.get(anchor_href_attr, ""), doc_rel)
                if actual is None and base:
                    repl = replacement_href(elem.get(anchor_href_attr, ""), doc_rel)
                    if repl:
                        elem.set(anchor_href_attr, repl)
                    else:
                        del elem.attrib[anchor_href_attr]
                        if html_anchor:
                            elem.tag = f"{{{XHTML_NS}}}span"
                    changed = True
                elif actual is not None and frag:
                    anchor = frag[1:]
                    if anchor and anchor not in ids_for(actual):
                        match = heading_target(actual, elem)
                        target, identifier = match if match else (actual, None)
                        href = encode_local_href(posixpath.relpath(target, start=posixpath.dirname(doc_rel) or "."))
                        elem.set(anchor_href_attr, href + ('#' + quote(identifier, safe='-._~:') if identifier else ''))
                        changed = True
        if changed:
            write_text_file(
                path,
                etree.tostring(
                    root,
                    encoding="utf-8",
                    xml_declaration=True,
                    doctype="<!DOCTYPE html>",
                    pretty_print=False,
                ).decode("utf-8"),
            )


def repair_missing_css_references(root_dir: Path) -> None:
    candidates = build_resource_candidates(root_dir)
    actual_paths = {
        path.relative_to(root_dir).as_posix().lower(): path.relative_to(root_dir).as_posix()
        for path in root_dir.rglob("*")
        if path.is_file()
    }

    def resolve_css_reference(value: str) -> tuple[str | None, str]:
        base, frag = split_href(value)
        parts = urlsplit(base)
        if parts.scheme or parts.netloc or base.startswith("data:") or not base:
            return None, frag
        doc_dir = posixpath.dirname(current_rel) or "."
        target = posixpath.normpath(posixpath.join(doc_dir, unquote(base)))
        if target.lower() in actual_paths:
            return value, frag
        replacement = find_replacement_resource(base, candidates)
        if not replacement:
            return "", frag
        rel = posixpath.relpath(replacement, start=doc_dir)
        if rel == ".":
            rel = posixpath.basename(replacement)
        return quote(rel, safe="/%:@!$&'()*+,;=-._~") + frag, frag

    def css_import_repl(match: re.Match[str]) -> str:
        quote_char = match.group(1) or match.group(3) or ""
        value = match.group(2) or match.group(4) or match.group(5) or ""
        suffix = match.group(6) or ""
        resolved, _frag = resolve_css_reference(value.strip())
        if resolved is None:
            return match.group(0)
        if resolved == "":
            return ""
        quote_out = quote_char or '"'
        return "@import %s%s%s%s;" % (quote_out, resolved, quote_out, suffix)

    def css_repl(match: re.Match[str]) -> str:
        quote_char = match.group(1) or ""
        value = match.group(2).strip()
        resolved, frag = resolve_css_reference(value)
        if resolved is None:
            return match.group(0)
        if resolved == value:
            return match.group(0)
        if resolved:
            return "url(%s%s%s)" % (quote_char, resolved, quote_char)
        return "none"

    def repair_css(data: str) -> str:
        updated = re.sub(
            r"""@import\s+(?:url\(\s*(['"]?)([^)'"]+)\1\s*\)|(['"])(.*?)\3|([^;\s]+))([^;]*);""",
            css_import_repl,
            data,
        )
        return re.sub(r"url\(\s*(['\"]?)([^)'\"]+)\1\s*\)", css_repl, updated)

    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".css", ".html", ".htm", ".xhtml"}:
            continue
        if is_pdf_file(path):
            continue
        current_rel = path.relative_to(root_dir).as_posix()
        data = read_text_file(path)
        if path.suffix.lower() == ".css":
            updated = repair_css(data)
            if updated != data:
                write_text_file(path, updated)
            continue
        root = parse_xml_recovering(data)
        if root is None:
            continue
        changed = False
        for elem in root.iter():
            if not isinstance(elem.tag, str) or etree.QName(elem).namespace != XHTML_NS:
                continue
            if etree.QName(elem).localname == "style" and elem.text:
                updated = repair_css(elem.text)
                if updated != elem.text:
                    elem.text = updated
                    changed = True
            if elem.get("style"):
                updated = repair_css(elem.get("style"))
                if updated != elem.get("style"):
                    elem.set("style", updated)
                    changed = True
        if changed:
            write_text_file(path, etree.tostring(root, encoding="utf-8", xml_declaration=True,
                doctype="<!DOCTYPE html>", pretty_print=False).decode("utf-8"))


def convert_bmp_images(root_dir: Path) -> None:
    if Image is None:
        return
    replacements: Dict[str, str] = {}
    for path in sorted(root_dir.rglob("*")):
        if not path.is_file():
            continue
        try:
            is_bmp = path.suffix.lower() == ".bmp" or sniff_image_kind(path) == "bmp"
        except Exception:
            is_bmp = path.suffix.lower() == ".bmp"
        if not is_bmp:
            continue
        target = path.with_suffix(".png")
        try:
            with Image.open(path) as image:
                image.save(target, "PNG")
            old_rel = path.relative_to(root_dir).as_posix()
            new_rel = target.relative_to(root_dir).as_posix()
            replacements[old_rel] = new_rel
            replacements[quote(old_rel, safe="/%:@!$&'()*+,;=-._~")] = quote(new_rel, safe="/%:@!$&'()*+,;=-._~")
            replacements[posixpath.basename(old_rel)] = posixpath.basename(new_rel)
            path.unlink()
        except Exception:
            continue
    if not replacements:
        return
    text_suffixes = {".css", ".html", ".htm", ".ncx", ".opf", ".xhtml", ".xml"}
    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in text_suffixes:
            continue
        data = read_text_file(path)
        updated = data
        for old, new in replacements.items():
            updated = updated.replace(old, new)
        if updated != data:
            write_text_file(path, updated)


def normalize_raster_image_extensions(root_dir: Path) -> None:
    """Rename raster images whose filename suffix conflicts with their bytes."""
    suffixes = {"jpeg": ".jpg", "png": ".png", "gif": ".gif", "webp": ".webp", "tiff": ".tiff"}
    replacements: Dict[str, str] = {}
    for path in sorted(root_dir.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        kind = sniff_image_kind(path)
        target_suffix = suffixes.get(kind or "")
        if not target_suffix or suffix == target_suffix or (kind == "jpeg" and suffix == ".jpeg"):
            continue
        target = path.with_suffix(target_suffix)
        if target.exists() and target.read_bytes() != path.read_bytes():
            continue
        old_rel = path.relative_to(root_dir).as_posix()
        new_rel = target.relative_to(root_dir).as_posix()
        if not target.exists():
            path.rename(target)
        else:
            path.unlink()
        replacements[old_rel] = new_rel
        replacements[quote(old_rel, safe="/%:@!$&'()*+,;=-._~")] = quote(new_rel, safe="/%:@!$&'()*+,;=-._~")
        replacements[posixpath.basename(old_rel)] = posixpath.basename(new_rel)
    if not replacements:
        return
    text_suffixes = {".css", ".html", ".htm", ".ncx", ".opf", ".xhtml", ".xml"}
    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in text_suffixes:
            continue
        data = read_text_file(path)
        updated = data
        for old, new in replacements.items():
            updated = updated.replace(old, new)
        if updated != data:
            write_text_file(path, updated)


def add_fixed_layout_viewports(root_dir: Path, opf_href: str) -> None:
    opf_path = root_dir / Path(opf_href)
    if not opf_path.exists():
        return
    opf_dir = posixpath.dirname(opf_href) or "."
    try:
        opf_root = parse_xml_recovering(read_text_file(opf_path))
    except Exception:
        return
    has_global_fixed_layout = any(
        (meta.text or "").strip() == "pre-paginated"
        for meta in opf_root.xpath(".//*[local-name()='meta' and @property='rendition:layout']")
    )
    fixed_items: List[str] = []
    manifest_hrefs_by_id: Dict[str, str] = {}
    spine_ids = {item.get("idref") for item in opf_root.xpath(".//*[local-name()='spine']/*[local-name()='itemref']")}
    for item in opf_root.xpath(".//*[local-name()='manifest']/*[local-name()='item']"):
        href = item.get("href", "")
        if not href or item.get("media-type") != "application/xhtml+xml":
            continue
        item_id = item.get("id", "")
        if item_id:
            manifest_hrefs_by_id[item_id] = href
        properties = item.get("properties", "").split()
        if (has_global_fixed_layout and item_id in spine_ids) or "rendition:layout-pre-paginated" in properties or "layout-pre-paginated" in properties:
            fixed_items.append(posixpath.normpath(posixpath.join(opf_dir, unquote(href))))
    for itemref in opf_root.xpath(".//*[local-name()='spine']/*[local-name()='itemref']"):
        properties = itemref.get("properties", "").split()
        if "rendition:layout-pre-paginated" not in properties and "layout-pre-paginated" not in properties:
            continue
        href = manifest_hrefs_by_id.get(itemref.get("idref", ""))
        if href:
            fixed_items.append(posixpath.normpath(posixpath.join(opf_dir, unquote(href))))

    unresolved_fixed_items: List[str] = []
    for rel in dict.fromkeys(fixed_items):
        page_path = root_dir / Path(rel)
        if not page_path.exists():
            continue
        try:
            page_root = parse_xml_recovering(read_text_file(page_path))
        except Exception:
            continue
        if page_root is None:
            continue
        if page_root.xpath(".//*[local-name()='head']/*[local-name()='meta' and translate(@name, 'VIEWPORT', 'viewport')='viewport']"):
            continue
        head_matches = page_root.xpath(".//*[local-name()='head']")
        if not head_matches:
            unresolved_fixed_items.append(rel)
            continue
        svg_viewport = _infer_svg_viewport(page_root)
        if svg_viewport:
            width, height = svg_viewport
            _insert_viewport_meta(head_matches[0], page_root, page_path, width, height)
            continue
        img_matches = page_root.xpath(".//*[local-name()='img' and @src]")
        if Image is None or not img_matches:
            unresolved_fixed_items.append(rel)
            continue
        img_src = img_matches[0].get("src", "")
        base, _frag = split_href(img_src)
        parts = urlsplit(base)
        if parts.scheme or parts.netloc or not base:
            unresolved_fixed_items.append(rel)
            continue
        page_dir = posixpath.dirname(rel) or "."
        image_rel = posixpath.normpath(posixpath.join(page_dir, unquote(base)))
        image_path = root_dir / Path(image_rel)
        if not image_path.exists():
            unresolved_fixed_items.append(rel)
            continue
        try:
            with Image.open(image_path) as image:
                width, height = image.size
        except Exception:
            unresolved_fixed_items.append(rel)
            continue
        if width <= 0 or height <= 0:
            unresolved_fixed_items.append(rel)
            continue
        _insert_viewport_meta(head_matches[0], page_root, page_path, width, height)
    if unresolved_fixed_items and has_global_fixed_layout:
        changed = False
        for meta in opf_root.xpath(".//*[local-name()='meta' and @property='rendition:layout']"):
            if (meta.text or "").strip() == "pre-paginated":
                parent = meta.getparent()
                if parent is not None:
                    parent.remove(meta)
                    changed = True
        if changed:
            write_text_file(
                opf_path,
                etree.tostring(
                    opf_root,
                    encoding="utf-8",
                    xml_declaration=True,
                    pretty_print=False,
                ).decode("utf-8"),
            )


def _infer_svg_viewport(page_root: etree._Element) -> Optional[Tuple[int, int]]:
    for svg in page_root.xpath(".//*[local-name()='svg']"):
        view_box = svg.get("viewBox") or svg.get("viewbox")
        if view_box:
            parts = re.split(r"[\s,]+", view_box.strip())
            if len(parts) == 4:
                try:
                    width = round(float(parts[2]))
                    height = round(float(parts[3]))
                    if width > 0 and height > 0:
                        return width, height
                except ValueError:
                    pass
        width = _numeric_dimension(svg.get("width"))
        height = _numeric_dimension(svg.get("height"))
        if width and height:
            return width, height
        for image in svg.xpath(".//*[local-name()='image']"):
            width = _numeric_dimension(image.get("width"))
            height = _numeric_dimension(image.get("height"))
            if width and height:
                return width, height
    return None


def _numeric_dimension(value: str | None) -> Optional[int]:
    if not value:
        return None
    match = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)(?:px|pt)?\s*", value)
    if not match:
        return None
    number = round(float(match.group(1)))
    return number if number > 0 else None


def _insert_viewport_meta(head: etree._Element, page_root: etree._Element, page_path: Path, width: int, height: int) -> None:
    meta = etree.Element(f"{{{XHTML_NS}}}meta")
    meta.set("name", "viewport")
    meta.set("content", f"width={width}, height={height}")
    charset_metas = head.xpath("./*[local-name()='meta' and @charset]")
    if charset_metas:
        head.insert(head.index(charset_metas[-1]) + 1, meta)
    else:
        head.insert(0, meta)
    write_text_file(
        page_path,
        etree.tostring(
            page_root,
            encoding="utf-8",
            xml_declaration=True,
            doctype="<!DOCTYPE html>",
            pretty_print=False,
        ).decode("utf-8"),
    )


def strip_links_from_legacy_toc_files(root_dir: Path, opf_href: str) -> None:
    opf_path = root_dir / Path(opf_href)
    if not opf_path.exists():
        return
    opf_dir = posixpath.dirname(opf_href) or "."
    official_nav = ""
    spine_targets = set()
    try:
        opf_root = parse_xml_recovering(read_text_file(opf_path))
        items={item.get('id'):item for item in opf_root.findall(f'.//{{{OPF_NS}}}manifest/{{{OPF_NS}}}item')}
        for ref in opf_root.findall(f'.//{{{OPF_NS}}}spine/{{{OPF_NS}}}itemref'):
            item=items.get(ref.get('idref'))
            if item is not None and item.get('media-type')=='application/xhtml+xml' and 'nav' not in item.get('properties','').split():
                spine_targets.add(posixpath.normpath(posixpath.join(opf_dir,unquote(item.get('href','')))))
        for item in opf_root.findall(f".//{{{OPF_NS}}}item"):
            if "nav" in item.get("properties", "").split() and item.get("href"):
                official_nav = posixpath.normpath(posixpath.join(opf_dir, unquote(item.get("href", ""))))
                break
    except Exception:
        return

    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".html", ".htm", ".xhtml"}:
            continue
        rel = path.relative_to(root_dir).as_posix()
        if rel == official_nav:
            continue
        lower_name = path.name.lower()
        data = read_text_file(path)
        if lower_name not in {"nav.html", "nav.xhtml", "toc.html", "toc.xhtml"} and "<nav" not in data.lower():
            continue
        try:
            root = parse_xml_recovering(data)
        except Exception:
            continue
        changed = False
        for elem in root.iter():
            if isinstance(elem.tag, str) and etree.QName(elem).localname == "a" and elem.get("href"):
                base,fragment=split_href(elem.get('href',''))
                parts=urlsplit(base)
                target=posixpath.normpath(posixpath.join(posixpath.dirname(rel),unquote(base)))
                if base and not parts.scheme and not parts.netloc and target in spine_targets and (root_dir/target).is_file():
                    doc=parse_xml_recovering(read_text_file(root_dir/target))
                    if doc is not None and (not fragment or any(node.get('id')==unquote(fragment[1:]) for node in doc.iter())):
                        continue
                del elem.attrib["href"]
                changed = True
        if changed:
            write_text_file(
                path,
                etree.tostring(
                    root,
                    encoding="utf-8",
                    xml_declaration=True,
                    doctype="<!DOCTYPE html>",
                    pretty_print=False,
                ).decode("utf-8"),
            )


def flatten_pathological_single_chain_nav(root: etree._Element) -> bool:
    changed = False
    for nav in root.xpath(".//*[local-name()='nav']"):
        ol = next(
            (child for child in nav if isinstance(child.tag, str) and etree.QName(child).localname == "ol"),
            None,
        )
        if ol is None:
            continue
        direct_lis = [child for child in ol if isinstance(child.tag, str) and etree.QName(child).localname == "li"]
        if len(direct_lis) != 1:
            continue

        chain: List[etree._Element] = []
        current = direct_lis[0]
        while True:
            anchors = [
                child
                for child in current
                if isinstance(child.tag, str) and etree.QName(child).localname == "a" and child.get("href")
            ]
            child_ols = [
                child
                for child in current
                if isinstance(child.tag, str) and etree.QName(child).localname == "ol"
            ]
            if len(anchors) != 1:
                break
            chain.append(current)
            if len(child_ols) != 1:
                break
            child_lis = [
                child
                for child in child_ols[0]
                if isinstance(child.tag, str) and etree.QName(child).localname == "li"
            ]
            if not child_lis:
                break
            if len(child_lis) > 1:
                chain.extend(child_lis)
                break
            current = child_lis[0]

        anchors = [
            anchor
            for li in chain
            for anchor in li
            if isinstance(anchor.tag, str) and etree.QName(anchor).localname == "a" and anchor.get("href")
        ]
        if len(anchors) < 5:
            continue
        hrefs = [anchor.get("href", "") for anchor in anchors]
        if not all(re.search(r"chapter\d+\.(?:xhtml|html?)$", strip_fragment(href), re.IGNORECASE) for href in hrefs):
            continue

        new_ol = etree.Element(ol.tag, ol.attrib)
        for old_li in chain:
            anchor = next(
                child
                for child in old_li
                if isinstance(child.tag, str) and etree.QName(child).localname == "a" and child.get("href")
            )
            li = etree.SubElement(new_ol, old_li.tag)
            for attr, value in old_li.attrib.items():
                li.set(attr, value)
            old_li.remove(anchor)
            li.append(anchor)
        nav.replace(ol, new_ol)
        changed = True
    return changed


def ensure_official_nav_has_toc(root: etree._Element) -> bool:
    body = next(
        (elem for elem in root.xpath(".//*[local-name()='body']") if isinstance(elem.tag, str)),
        None,
    )
    if body is None:
        return False
    existing_toc = root.xpath(
        ".//*[local-name()='nav' and contains(concat(' ', normalize-space(@epub:type), ' '), ' toc ')]",
        namespaces={"epub": EPUB_NS},
    )
    if existing_toc:
        return False

    body_children = [child for child in body if isinstance(child.tag, str)]
    if not body_children:
        return False

    source_children = body_children
    if len(body_children) == 1 and etree.QName(body_children[0]).localname in {"div", "section"}:
        inner_children = [child for child in body_children[0] if isinstance(child.tag, str)]
        if inner_children:
            source_children = inner_children

    if not any(etree.QName(child).localname in LIST_CONTAINER_ELEMENTS for child in source_children):
        return False

    nav = etree.Element(f"{{{XHTML_NS}}}nav")
    nav.set(f"{{{EPUB_NS}}}type", "toc")
    nav.set("id", "toc")
    for child in source_children:
        parent = child.getparent()
        if parent is not None:
            parent.remove(child)
        nav.append(child)
    for item in nav.xpath(".//*[local-name()='ul' or local-name()='menu']"):
        item.tag = f"{{{XHTML_NS}}}ol"
    for child in list(body):
        body.remove(child)
    body.append(nav)
    return True


def cleanup_nav_leaf_spans(root_dir: Path, opf_href: str) -> None:
    opf_path = root_dir / Path(opf_href)
    if not opf_path.exists():
        return
    opf_dir = posixpath.dirname(opf_href) or "."
    try:
        opf_root = parse_xml_recovering(read_text_file(opf_path))
    except Exception:
        return
    nav_rel = ""
    for item in opf_root.xpath(".//*[local-name()='item']"):
        if "nav" in item.get("properties", "").split() and item.get("href"):
            nav_rel = posixpath.normpath(posixpath.join(opf_dir, unquote(item.get("href", ""))))
            break
    if not nav_rel:
        return
    nav_path = root_dir / Path(nav_rel)
    if not nav_path.exists():
        return
    try:
        root = parse_xml_recovering(read_text_file(nav_path))
    except Exception:
        return
    changed = ensure_official_nav_has_toc(root)
    changed = flatten_pathological_single_chain_nav(root) or changed
    for nav_list in root.xpath(".//*[local-name()='nav']//*[local-name()='ul' or local-name()='menu']"):
        namespace = etree.QName(nav_list).namespace or XHTML_NS
        nav_list.tag = f"{{{namespace}}}ol"
        changed = True
    for heading in root.xpath(".//*[local-name()='nav']//*[local-name()='h1' or local-name()='h2' or local-name()='h3' or local-name()='h4' or local-name()='h5' or local-name()='h6']"):
        if not "".join(heading.itertext()).strip():
            heading.text = "Table of Contents"
            changed = True
    manifest_hrefs: Dict[str, str] = {}
    for item in opf_root.xpath(".//*[local-name()='manifest']/*[local-name()='item']"):
        item_id = item.get("id", "")
        href = item.get("href", "")
        if item_id and href:
            manifest_hrefs[item_id] = posixpath.normpath(posixpath.join(opf_dir, unquote(href)))
    spine_href_list = [
        manifest_hrefs[itemref.get("idref", "")]
        for itemref in opf_root.xpath(".//*[local-name()='spine']/*[local-name()='itemref']")
        if manifest_hrefs.get(itemref.get("idref", ""))
    ]
    spine_hrefs = set(spine_href_list)
    spine_order = {href: index for index, href in enumerate(spine_href_list)}
    nav_dir = posixpath.dirname(nav_rel) or "."
    def nav_target_spine_index(href: str) -> Optional[int]:
        base, _frag = split_href(href)
        parts = urlsplit(base)
        if parts.scheme or parts.netloc or not base:
            return None
        target = posixpath.normpath(posixpath.join(nav_dir, unquote(base)))
        return spine_order.get(target)

    # 全目錄失去連結時，只在所有標題皆有唯一且同閱讀順序的正文標題才重建。
    missing = root.xpath(".//*[local-name()='nav'][@epub:type='toc']//*[local-name()='a']", namespaces={'epub': EPUB_NS})
    if len(missing) >= 2 and all(not a.get('href') for a in missing):
        headings = {}
        documents = {}
        for href in spine_href_list:
            if href == nav_rel:
                continue
            path = root_dir / Path(href)
            if not path.is_file():
                continue
            doc = parse_xml_recovering(read_text_file(path))
            documents[href] = doc
            for index, node in enumerate(doc.xpath("//*[local-name()='h1' or local-name()='h2' or local-name()='h3' or local-name()='h4' or local-name()='h5' or local-name()='h6']")):
                label = ''.join(''.join(node.itertext()).split())
                headings.setdefault(label, []).append((int(etree.QName(node).localname[1]), spine_order[href], index, href, node))
        plan = []
        for anchor in missing:
            matches = headings.get(''.join(''.join(anchor.itertext()).split()), [])
            best = [m for m in matches if m[0] == min(x[0] for x in matches)] if matches else []
            if len(best) != 1:
                break
            plan.append((anchor, best[0]))
        positions = [(m[1], m[2]) for _, m in plan]
        if len(plan) == len(missing) and positions == sorted(set(positions)):
            dirty = set()
            for number, (anchor, (_, _, _, href, heading)) in enumerate(plan, 1):
                if not heading.get('id'):
                    ids = set(documents[href].xpath('//@id'))
                    value = f'recovered-toc-{number}'
                    while value in ids:
                        value += '-x'
                    heading.set('id', value)
                    dirty.add(href)
                anchor.set('href', posixpath.relpath(href, start=nav_dir) + '#' + heading.get('id'))
            for href in dirty:
                write_text_file(root_dir / Path(href), etree.tostring(documents[href], encoding='utf-8', xml_declaration=True).decode('utf-8'))
            changed = True

    if spine_hrefs:
        for anchor in list(root.xpath(".//*[local-name()='nav']//*[local-name()='a'][@href]")):
            base, _frag = split_href(anchor.get("href", ""))
            parts = urlsplit(base)
            if parts.scheme or parts.netloc or not base:
                continue
            target = posixpath.normpath(posixpath.join(nav_dir, unquote(base)))
            if target not in spine_hrefs:
                anchor.attrib.pop("href", None)
                anchor.tag = f"{{{XHTML_NS}}}span"
                changed = True
    if spine_order:
        for li in list(root.xpath(".//*[local-name()='nav']//*[local-name()='li']")):
            child_ols = [
                child
                for child in li
                if isinstance(child.tag, str) and etree.QName(child).localname == "ol"
            ]
            if not child_ols:
                continue
            direct_anchor = next(
                (
                    child
                    for child in li
                    if isinstance(child.tag, str)
                    and etree.QName(child).localname == "a"
                    and child.get("href")
                ),
                None,
            )
            if direct_anchor is None:
                continue
            parent_index = nav_target_spine_index(direct_anchor.get("href", ""))
            if parent_index is None:
                continue
            child_indices = [
                index
                for ol in child_ols
                for anchor in ol.xpath(".//*[local-name()='a'][@href]")
                for index in [nav_target_spine_index(anchor.get("href", ""))]
                if index is not None
            ]
            # 同一 spine 檔案中的不同錨點仍是獨立入口，不能當作重複分組連結。
            duplicate_target = any(
                unquote(anchor.get("href", "")) == unquote(direct_anchor.get("href", ""))
                for ol in child_ols
                for anchor in ol.xpath(".//*[local-name()='a'][@href]")
            )
            if child_indices and parent_index >= min(child_indices) and duplicate_target:
                direct_anchor.attrib.pop("href", None)
                direct_anchor.tag = f"{{{XHTML_NS}}}span"
                changed = True
        # 整章入口與章內片段是不同目標；不能因同檔先出現片段而刪除整章葉節點。
        for nav in root.xpath(".//*[local-name()='nav']"):
            epub_type = " ".join(
                part for part in (nav.get("{%s}type" % EPUB_NS, ""), nav.get("type", "")) if part
            )
            if "toc" not in epub_type.split():
                continue
            for ol in nav.xpath(".//*[local-name()='ol']"):
                li_children = [
                    child for child in ol
                    if isinstance(child.tag, str) and etree.QName(child).localname == "li"
                ]
                if len(li_children) < 2:
                    continue

                def first_spine_index(li: etree._Element) -> int:
                    indices = [
                        index
                        for anchor in li.xpath(".//*[local-name()='a'][@href]")
                        for index in [nav_target_spine_index(anchor.get("href", ""))]
                        if index is not None
                    ]
                    return min(indices) if indices else len(spine_order) + ol.index(li)

                sorted_li = sorted(li_children, key=first_spine_index)
                if sorted_li != li_children:
                    for li in sorted_li:
                        ol.remove(li)
                        ol.append(li)
                    changed = True
    for elem in list(root.xpath(".//*[local-name()='nav']//*[local-name()='span' or local-name()='a' or local-name()='div']")):
        if "".join(elem.itertext()).strip():
            continue
        parent = elem.getparent()
        if parent is not None:
            parent.remove(elem)
            changed = True
    for ol in list(root.xpath(".//*[local-name()='nav']//*[local-name()='ol']")):
        if not any(isinstance(child.tag, str) and etree.QName(child).localname == "li" for child in ol):
            parent = ol.getparent()
            if parent is not None:
                parent.remove(ol)
                changed = True
    for li in list(root.xpath(".//*[local-name()='nav']//*[local-name()='li']")):
        has_child_ol = any(
            isinstance(child.tag, str) and etree.QName(child).localname == "ol"
            and any(isinstance(grandchild.tag, str) and etree.QName(grandchild).localname == "li" for grandchild in child)
            for child in li
        )
        has_href_anchor = any(
            isinstance(desc.tag, str) and etree.QName(desc).localname == "a" and desc.get("href")
            for desc in li.iterdescendants()
        )
        if not has_child_ol and not has_href_anchor:
            parent = li.getparent()
            if parent is not None:
                parent.remove(li)
                changed = True
    for nav in list(root.xpath(".//*[local-name()='nav']")):
        if nav.xpath(".//*[local-name()='li']"):
            continue
        epub_type = " ".join(
            part for part in (nav.get("{%s}type" % EPUB_NS, ""), nav.get("type", "")) if part
        )
        if "toc" not in epub_type.split():
            parent = nav.getparent()
            if parent is not None:
                parent.remove(nav)
                changed = True
            continue
        ol = next(
            (child for child in nav if isinstance(child.tag, str) and etree.QName(child).localname == "ol"),
            None,
        )
        if ol is None:
            ol = etree.SubElement(nav, f"{{{XHTML_NS}}}ol")
        li = etree.SubElement(ol, f"{{{XHTML_NS}}}li")
        first_spine_href = spine_href_list[0] if spine_href_list else ""
        if first_spine_href:
            anchor = etree.SubElement(li, f"{{{XHTML_NS}}}a")
            anchor.set("href", posixpath.relpath(first_spine_href, start=nav_dir))
            anchor.text = posixpath.basename(strip_fragment(first_spine_href)) or "Start"
        else:
            span = etree.SubElement(li, f"{{{XHTML_NS}}}span")
            span.text = "Start"
        changed = True
    if changed:
        write_text_file(
            nav_path,
            etree.tostring(
                root,
                encoding="utf-8",
                xml_declaration=True,
                doctype="<!DOCTYPE html>",
                pretty_print=False,
            ).decode("utf-8"),
        )


def media_type_for_path(path: Path) -> str:
    if is_pdf_file(path):
        return "application/pdf"
    kind = sniff_image_kind(path)
    if kind:
        return {
            "jpeg": "image/jpeg",
            "png": "image/png",
            "gif": "image/gif",
            "webp": "image/webp",
            "tiff": "image/tiff",
            "bmp": "image/bmp",
        }.get(kind, "image/%s" % kind)
    guessed, _encoding = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def extension_media_type(path: str) -> Optional[str]:
    suffix = Path(path).suffix.lower()
    return {
        ".css": "text/css",
        ".gif": "image/gif",
        ".htm": "application/xhtml+xml",
        ".html": "application/xhtml+xml",
        ".jpeg": "image/jpeg",
        ".jpg": "image/jpeg",
        ".js": "application/javascript",
        ".ncx": "application/x-dtbncx+xml",
        ".otf": "application/vnd.ms-opentype",
        ".png": "image/png",
        ".svg": "image/svg+xml",
        ".ttf": "application/vnd.ms-opentype",
        ".webp": "image/webp",
        ".xhtml": "application/xhtml+xml",
    }.get(suffix)


def sniff_image_kind(path: Path) -> Optional[str]:
    try:
        header = path.read_bytes()[:32]
    except OSError:
        return None
    if header.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if header.startswith(b"BM"):
        return "bmp"
    if header.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    return None


def is_pdf_file(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            return stream.read(5) == b"%PDF-"
    except OSError:
        return False


def manifest_media_type_for_path(path: Path, href: str) -> str:
    detected = media_type_for_path(path)
    if detected.startswith("image/") or detected == "application/pdf":
        return detected
    if not path.suffix and detected == "application/octet-stream":
        try:
            root = etree.fromstring(path.read_bytes(), etree.XMLParser(resolve_entities=False, no_network=True))
            if root.tag == f"{{{XHTML_NS}}}html":
                return "application/xhtml+xml"
            if root.tag == "{http://www.daisy.org/z3986/2005/ncx/}ncx":
                return "application/x-dtbncx+xml"
        except (OSError, etree.XMLSyntaxError):
            pass
        try:
            text = path.read_text(encoding="utf-8-sig")
            if "\x00" not in text and re.match(r'\s*@charset\s+["\']utf-8["\']\s*;', text, re.I):
                tinycss2 = _css_parser()
                rules = tinycss2.parse_stylesheet(text, skip_comments=True, skip_whitespace=True)
                if any(rule.type == "qualified-rule" for rule in rules) and not any(rule.type == "error" for rule in rules):
                    return "text/css"
        except (OSError, UnicodeError):
            pass
    return extension_media_type(href) or detected


def required_manifest_properties_for_xhtml(path: Path) -> List[str]:
    """Return EPUB3 manifest properties required by XHTML content."""
    if not path.exists() or path.suffix.lower() not in {".html", ".xhtml", ".htm"}:
        return []
    try:
        root = parse_xml_recovering(read_text_file(path))
    except Exception:
        return []
    if root is None:
        return []
    required: List[str] = []
    if root.xpath(".//*[local-name()='svg' and namespace-uri()='http://www.w3.org/2000/svg']"):
        required.append("svg")
    if root.xpath(".//*[local-name()='math' and namespace-uri()='http://www.w3.org/1998/Math/MathML']"):
        required.append("mathml")
    return required


def is_external_href(href: str) -> bool:
    """Return true for hyperlinks that do not point to a package file."""
    parsed = urlsplit(href)
    return bool(parsed.scheme)


def collect_hyperlinked_xhtml_targets(root_dir: Path, opf_dir: str) -> set[str]:
    """Collect package-relative XHTML targets reached by hyperlinks."""
    targets: set[str] = set()
    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".html", ".xhtml", ".htm"}:
            continue
        try:
            root = parse_xml_recovering(read_text_file(path))
        except Exception:
            continue
        if root is None:
            continue
        base_rel = path.relative_to(root_dir).as_posix()
        base_dir = posixpath.dirname(base_rel) or "."
        for href in root.xpath(".//*[@href]/@href | .//*[@xlink:href]/@xlink:href", namespaces={"xlink": XLINK_NS}):
            if not href or is_external_href(href) or href.startswith("#"):
                continue
            target_path = unquote(urlsplit(href).path)
            if not target_path:
                continue
            package_rel = posixpath.normpath(posixpath.join(base_dir, target_path))
            targets.add(package_rel.lower())
    return targets


def is_calibre_bookmark_path(path: str) -> bool:
    return posixpath.normpath(unquote(path)).replace("\\", "/").lower() in CALIBRE_BOOKMARKS


def is_private_residue_path(path: str) -> bool:
    normalized = posixpath.normpath(unquote(path)).replace("\\", "/").lower()
    return normalized in CALIBRE_BOOKMARKS or posixpath.basename(normalized) in PRIVATE_RESIDUE_FILENAMES


def is_javascript_resource(href: str, media_type: str = "") -> bool:
    return Path(unquote(href)).suffix.lower() == ".js" or media_type.lower() in JAVASCRIPT_MEDIA_TYPES


def is_invalid_svg_resource(path: Path) -> bool:
    if path.suffix.lower() != ".svg":
        return False
    try:
        data = read_text_file(path)
    except Exception:
        return True
    return not data.strip() or "<svg" not in data.lower()


def is_invalid_raster_image_resource(path: Path) -> bool:
    if path.suffix.lower() not in RASTER_IMAGE_SUFFIXES:
        return False
    try:
        if path.stat().st_size == 0:
            return True
    except OSError:
        return True
    return sniff_image_kind(path) is None


PRIVATE_OPF_PROPERTY_TOKENS = {"duokan-page-fitwindow", "duokan-page-fullscreen", "layout-blank"}
PRIVATE_OPF_META_PROPERTIES = {"hdf"}
# EPUB 3.3 保留詞彙前綴不必逐一宣告；calibre 沿用既有相容處理。
KNOWN_OPF_PROPERTY_PREFIXES = {"a11y", "calibre", "dcterms", "marc", "media", "onix", "rendition", "schema", "xsd"}
OPF_META_ALLOWED_ATTRS = {"content", "dir", "id", "name", "property", "refines", "scheme", "xml:lang"}


def clean_opf_property_tokens(value: str) -> List[str]:
    return [
        token
        for token in value.split()
        if token not in PRIVATE_OPF_PROPERTY_TOKENS and OPF_PROPERTY_TOKEN_RE.fullmatch(token)
    ]


def normalize_uuid_identifier(value: str) -> str:
    text = value.strip()
    if not text.lower().startswith("urn:uuid:"):
        return text
    try:
        parsed = uuid.UUID(text.split(":", 2)[2])
    except ValueError:
        parsed = uuid.uuid4()
    return "urn:uuid:%s" % parsed


PUBLICATION_RESOURCE_SUFFIXES = {
    ".css",
    ".gif",
    ".htm",
    ".html",
    ".jpeg",
    ".jpg",
    ".otf",
    ".png",
    ".svg",
    ".ttf",
    ".webp",
    ".xhtml",
}


def is_unmanifested_nested_cover_copy(rel: str, declared_hrefs: set[str], existing_hrefs: set[str], opf_dir: str) -> bool:
    rel_norm = posixpath.normpath(unquote(rel)).replace("\\", "/").lower()
    opf_norm = posixpath.normpath(unquote(opf_dir)).replace("\\", "/").lower()
    if rel_norm in declared_hrefs or opf_norm in {"", "."}:
        return False
    parts = rel_norm.split("/")
    opf_parts = opf_norm.split("/")
    if len(parts) != len(opf_parts) + 2 or parts[: len(opf_parts)] != opf_parts:
        return False
    if parts[len(opf_parts)] != opf_parts[-1]:
        return False
    filename = parts[-1]
    if not filename.startswith("cover.") or Path(filename).suffix.lower() not in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
        return False
    return "/".join(opf_parts + [filename]) in existing_hrefs


def remove_known_image_only_promotions(root_dir: Path, opf_dir: str, manifest: etree._Element, cover_ids: set[str]) -> bool:
    """移除已知宣傳圖的純圖片頁及核准全文指紋頁；保留正文、封面與共用資源。"""
    def local_target(doc: Path, value: str) -> Optional[Path]:
        parts = urlsplit(value)
        if parts.scheme or parts.netloc or not parts.path:
            return None
        target = (doc.parent / unquote(parts.path)).resolve()
        return target if target.is_relative_to(root_dir.resolve()) else None

    protected = {
        (root_dir / opf_dir / unquote(item.get("href", ""))).resolve()
        for item in manifest
        if isinstance(item.tag, str) and (item.get("id") in cover_ids or "cover-image" in (item.get("properties") or "").split())
    }
    known = {
        path.resolve() for path in root_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg"} and path.stat().st_size < 1_000_000
        and hashlib.sha256(path.read_bytes()).hexdigest() in KNOWN_PROMOTIONAL_IMAGE_SHA256
        and path.resolve() not in protected
    }
    documents = {}
    removed = set()
    suffix_changed = False
    for path in sorted(root_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".html", ".htm", ".xhtml"}:
            continue
        try:
            doc = parse_xml_recovering(read_text_file(path))
        except Exception:
            continue
        documents[path.resolve()] = doc
        bodies = doc.xpath("//*[local-name()='body']")
        if not bodies or path.resolve() in protected:
            continue
        body = bodies[0]
        text = ''.join(''.join(body.itertext()).split())
        if hashlib.sha256(text.encode('utf-8')).hexdigest() in {
            'b1eb4ed9b5acc890803f0763e7b3bc6d32840d7369f647fc2b1fe0e7f9b2428b',
            '9051f21d01e54dbecdfa6fedea26b834f219cf0cac6de74bace0700c0b9aab8e',
            '4ee6df92f4a75649e5aca5c1a5df93419469dd67a60529970daab49fddb3fc41',
            'ff8b35fc0cfe67d1f228e6d9c3a37e0564ff60541c255c64423214372d1d0c33',
            '91f0cc19620a3707694c8af443953224b9f0545be604aa38b8d40b5057b38869',
        } and all(
            isinstance(e.tag, str) and etree.QName(e).localname in {'body', 'div', 'h1', 'p', 'br', 'b'} and not e.get('id') for e in body.iter()
        ):
            removed.add(path.resolve())
            continue
        for paragraph in list(body.xpath(".//*[local-name()='p']")):
            if ''.join(paragraph.itertext()).strip() != '更多精彩內容，歡迎上鏡文學官網繼續閱讀。':
                continue
            elems = list(paragraph.iter())
            images = paragraph.xpath(".//*[local-name()='img']")
            links = paragraph.xpath(".//*[local-name()='a']/@href")
            if not images or not all(re.fullmatch(r'https://mirrorfiction\.com/zh-Hant/book/\d+', href) for href in links):
                continue
            if any(not isinstance(e.tag, str) or etree.QName(e).localname not in {'p', 'a', 'span', 'img'} or e.get('id') for e in elems) or (paragraph.tail or '').strip():
                continue
            if any(local_target(path, e.get('src', '')) not in known for e in images):
                continue
            paragraph.getparent().remove(paragraph)
            path.write_bytes(etree.tostring(doc, encoding='utf-8', xml_declaration=True))
            suffix_changed = True
        for first in list(body):
            if not isinstance(first.tag, str):
                continue
            if ''.join(first.itertext()).strip() != '如果你不知道讀什麼書，':
                continue
            suffix = list(body)[list(body).index(first):]
            if any(not isinstance(e.tag, str) for e in suffix):
                continue
            suffix_text = ''.join(''.join(e.itertext()) + (e.tail or '') for e in suffix)
            fingerprint = hashlib.sha256(''.join(suffix_text.split()).encode('utf-8')).hexdigest()
            if fingerprint not in KNOWN_PROMOTIONAL_SUFFIX_TEXT_SHA256:
                continue
            elems = [e for node in suffix for e in node.iter() if isinstance(e.tag, str)]
            if any(etree.QName(e).localname not in {'p', 'span', 'br', 'img'} or e.get('id') for e in elems):
                continue
            images = [e for e in elems if etree.QName(e).localname == 'img']
            if not images or any(local_target(path, e.get('src', '')) not in known for e in images):
                continue
            for node in suffix:
                body.remove(node)
            path.write_bytes(etree.tostring(doc, encoding='utf-8', xml_declaration=True))
            suffix_changed = True
            break
        text = "".join("".join(body.itertext()).split())
        if text and hashlib.sha256(text.encode("utf-8")).hexdigest() not in KNOWN_PROMOTIONAL_DOCUMENT_TEXT_SHA256:
            continue
        allowed = {"body", "div", "h2", "p", "span", "br", "img", "svg", "image"}
        if any(isinstance(e.tag, str) and etree.QName(e).localname not in allowed for e in body.iter()):
            continue
        images = body.xpath(".//*[local-name()='img' or local-name()='image']")
        refs = [local_target(path, e.get("src") or e.get("href") or e.get(f"{{{XLINK_NS}}}href", "")) for e in images]
        if refs and all(ref in known for ref in refs):
            removed.add(path.resolve())
    referenced = set()
    for path, doc in documents.items():
        if path in removed:
            continue
        changed = False
        for elem in doc.iter():
            for attr, value in list(elem.attrib.items()):
                if etree.QName(attr).localname not in {"src", "href"}:
                    continue
                target = local_target(path, value)
                if target in removed:
                    elem.attrib.pop(attr)
                    if etree.QName(elem).localname == "a":
                        elem.tag = f"{{{XHTML_NS}}}span"
                    changed = True
                elif target:
                    referenced.add(target)
        if changed:
            path.write_bytes(etree.tostring(doc, encoding="utf-8", xml_declaration=True))
        styles = doc.xpath("//*[local-name()='style']/text() | //@style")
        for style in styles:
            for value in re.findall(r"url\(\s*['\"]?([^)'\"]+)", str(style), re.I):
                target = local_target(path, value.strip())
                if target:
                    referenced.add(target)
    for path in root_dir.rglob("*.css"):
        for value in re.findall(r"url\(\s*['\"]?([^)'\"]+)", read_text_file(path), re.I):
            target = local_target(path, value.strip())
            if target:
                referenced.add(target)
    removed.update(known - referenced)
    for item in list(manifest):
        if isinstance(item.tag, str) and (root_dir / opf_dir / unquote(item.get("href") or "")).resolve() in removed:
            manifest.remove(item)
    for path in removed:
        path.unlink(missing_ok=True)
    return bool(removed) or suffix_changed


def repair_legacy_cover_references(root, has_resource):
    """Resolve legacy cover metadata from an existing, unambiguous image."""
    items = root.xpath("./*[local-name()='manifest']/*[local-name()='item']")
    images = [item for item in items if item.get("id") and
              item.get("media-type", "").startswith("image/") and has_resource(item.get("href", ""))]
    ids = {item.get("id"): item for item in items}
    marked = [item for item in images if "cover-image" in item.get("properties", "").split()]
    changed = 0
    for meta in root.xpath("./*[local-name()='metadata']/*[local-name()='meta' and translate(@name, 'COVER', 'cover')='cover']"):
        value = meta.get("content", "")
        if ids.get(value) in images:
            continue
        matches = [item for item in images if unquote(item.get("href", "")) == unquote(value)]
        if not matches:
            matches = [item for item in images if posixpath.basename(unquote(item.get("href", ""))) == unquote(value)]
        if len(matches) == 1 and (not marked or matches[0] in marked):
            target = matches[0]
        elif not matches and len(marked) == 1:
            target = marked[0]
        else:
            continue
        meta.set("content", target.get("id"))
        changed += 1
    return changed


def cleanup_opf_manifest(root_dir: Path, opf_href: str) -> None:
    opf_path = root_dir / Path(opf_href)
    if not opf_path.exists():
        return
    for path in root_dir.rglob("*"):
        rel = path.relative_to(root_dir).as_posix()
        if path.is_file() and (path.suffix.lower() in {".js", ".ncx"} or is_private_residue_path(rel)):
            try:
                path.unlink()
            except OSError:
                pass
    opf_dir = posixpath.dirname(opf_href) or "."
    try:
        root = parse_xml_recovering(read_text_file(opf_path))
    except Exception:
        return
    manifest = root.find(f".//{{{OPF_NS}}}manifest")
    spine = root.find(f".//{{{OPF_NS}}}spine")
    metadata = root.find(f".//{{{OPF_NS}}}metadata")
    if manifest is None:
        return
    def manifest_items() -> List[etree._Element]:
        return list(manifest.xpath("./*[local-name()='item']"))

    def spine_itemrefs() -> List[etree._Element]:
        if spine is None:
            return []
        return list(spine.xpath("./*[local-name()='itemref']"))

    def ensure_nav_item() -> bool:
        nav_items = [
            item
            for item in manifest_items()
            if "nav" in item.get("properties", "").split()
            and item.get("media-type") == "application/xhtml+xml"
        ]
        if len(nav_items) == 1:
            return False
        for extra_nav in nav_items[1:]:
            tokens = [token for token in extra_nav.get("properties", "").split() if token != "nav"]
            if tokens:
                extra_nav.set("properties", " ".join(tokens))
            else:
                extra_nav.attrib.pop("properties", None)

        if nav_items:
            return len(nav_items) > 1

        used_ids = {item.get("id", "") for item in manifest_items()}
        nav_id = make_xml_id("nav", used_ids)
        nav_name = "nav.xhtml"
        nav_rel = posixpath.normpath(posixpath.join(opf_dir, nav_name)) if opf_dir != "." else nav_name
        nav_path = root_dir / Path(nav_rel)
        counter = 2
        while nav_path.exists():
            nav_name = f"nav-{counter}.xhtml"
            nav_rel = posixpath.normpath(posixpath.join(opf_dir, nav_name)) if opf_dir != "." else nav_name
            nav_path = root_dir / Path(nav_rel)
            counter += 1

        id_to_href = {
            item.get("id", ""): item.get("href", "")
            for item in manifest_items()
            if item.get("media-type") == "application/xhtml+xml"
        }
        fallback = ""
        for itemref in spine_itemrefs():
            href = id_to_href.get(itemref.get("idref", ""))
            if href:
                fallback = posixpath.normpath(posixpath.join(opf_dir, href)) if opf_dir != "." else href
                break
        if not fallback and id_to_href:
            href = next(iter(id_to_href.values()))
            fallback = posixpath.normpath(posixpath.join(opf_dir, href)) if opf_dir != "." else href

        write_text_file(nav_path, build_nav(nav_rel, None, [], [], [], opf_dir, fallback))
        item = etree.SubElement(manifest, f"{{{OPF_NS}}}item")
        item.set("id", nav_id)
        item.set("href", nav_name)
        item.set("media-type", "application/xhtml+xml")
        item.set("properties", "nav")
        return True

    changed = False
    for misplaced_spine in list(manifest.xpath("./*[local-name()='spine']")):
        manifest.remove(misplaced_spine)
        if spine is None or spine is misplaced_spine:
            spine = misplaced_spine
            root.insert(root.index(manifest) + 1, spine)
        elif not spine_itemrefs():
            for itemref in misplaced_spine.xpath("./*[local-name()='itemref']"):
                spine.append(itemref)
        changed = True
    for guide in root.xpath(".//*[local-name()='guide']"):
        parent = guide.getparent()
        if parent is not None:
            parent.remove(guide)
            changed = True
    removed_ids: set[str] = set()
    removed_files: set[Path] = set()
    id_renames: Dict[str, str] = {}
    changed = bool(repair_legacy_cover_references(
        root, lambda href: bool(href) and (root_dir / posixpath.join(opf_dir, unquote(href))).is_file()
    )) or changed
    cover_meta_ids = set()
    if metadata is not None:
        cover_meta_ids = {
            meta.get("content", "")
            for meta in metadata.xpath(".//*[local-name()='meta' and translate(@name, 'COVER', 'cover')='cover']")
            if meta.get("content")
        }

    changed = remove_known_image_only_promotions(root_dir, opf_dir, manifest, cover_meta_ids) or changed

    def duplicate_manifest_priority(item: etree._Element) -> int:
        score = 0
        if item.get("id", "") in cover_meta_ids:
            score += 4
        if "cover-image" in item.get("properties", "").split():
            score += 2
        if item.get("id", "").lower() == "cover":
            score += 1
        return score

    nav_seen = False
    has_generated_nav = any(
        posixpath.basename(item.get("href", "")) == "nav.xhtml"
        for item in manifest_items()
    )
    used_ids = {item.get("id") for item in manifest_items() if XML_ID_RE.match(item.get("id", ""))}
    seen_ids: set[str] = set()
    for item in manifest_items():
        item_id = item.get("id", "")
        href = item.get("href", "")
        if not item_id or not XML_ID_RE.match(item_id):
            new_id = make_xml_id(item_id or posixpath.basename(href) or "item", used_ids)
            if item_id:
                id_renames[item_id] = new_id
            item.set("id", new_id)
            changed = True
        elif item_id in seen_ids:
            item.set("id", make_xml_id(item_id, used_ids))
            changed = True
        else:
            seen_ids.add(item_id)
            used_ids.add(item_id)

    declared_package_hrefs = {
        posixpath.normpath(posixpath.join(opf_dir, unquote(item.get("href", "")))).lower()
        for item in manifest_items()
        if item.get("href")
    }
    existing_package_hrefs = {
        path.relative_to(root_dir).as_posix().lower()
        for path in root_dir.rglob("*")
        if path.is_file()
    }
    for path in sorted(root_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root_dir).as_posix()
        if is_unmanifested_nested_cover_copy(rel, declared_package_hrefs, existing_package_hrefs, opf_dir):
            try:
                path.unlink()
                existing_package_hrefs.discard(rel.lower())
            except OSError:
                pass
    candidates = build_resource_candidates(root_dir)
    for path in sorted(root_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root_dir).as_posix()
        rel_lower = rel.lower()
        if (
            rel_lower == "mimetype"
            or rel_lower.startswith("meta-inf/")
            or rel_lower == posixpath.normpath(opf_href).lower()
            or is_private_residue_path(rel)
            or path.suffix.lower() not in PUBLICATION_RESOURCE_SUFFIXES
        ):
            continue
        if rel_lower in declared_package_hrefs:
            continue
        href = posixpath.relpath(rel, start=opf_dir)
        if href == ".":
            href = posixpath.basename(rel)
        item = etree.SubElement(manifest, f"{{{OPF_NS}}}item")
        item.set("id", make_xml_id(Path(rel).stem or "item", used_ids))
        item.set("href", quote(href, safe="/%:@!$&'()*+,;=-._~"))
        item.set("media-type", manifest_media_type_for_path(path, href))
        declared_package_hrefs.add(rel_lower)
        changed = True

    seen_hrefs: Dict[str, etree._Element] = {}
    for item in manifest_items():
        for attr in list(item.attrib):
            attr_local = etree.QName(attr).localname if attr.startswith("{") else attr
            if attr_local in PRIVATE_OPF_PROPERTY_TOKENS or attr in {"height", "width"}:
                item.attrib.pop(attr, None)
                changed = True
        item_id = item.get("id", "")
        href = item.get("href", "")
        item_path = posixpath.normpath(posixpath.join(opf_dir, unquote(href))) if href else ""
        if href and (
            is_javascript_resource(href, item.get("media-type", ""))
            or is_private_residue_path(item_path)
            or Path(unquote(href)).suffix.lower() in FOREIGN_IMAGE_SUFFIXES
            or is_invalid_raster_image_resource(root_dir / Path(item_path))
            or is_invalid_svg_resource(root_dir / Path(item_path))
            or Path(unquote(href)).suffix.lower() == ".ncx"
            or item.get("media-type") == "application/x-dtbncx+xml"
        ):
            manifest.remove(item)
            if item_id:
                removed_ids.add(item_id)
            removed_files.add(root_dir / Path(item_path))
            changed = True
            continue
        if not href:
            manifest.remove(item)
            if item_id:
                removed_ids.add(item_id)
            changed = True
            continue
        normalized_href = posixpath.normpath(posixpath.join(opf_dir, unquote(href))).lower()
        previous_item = seen_hrefs.get(normalized_href)
        if previous_item is not None:
            previous_id = previous_item.get("id", "")
            if duplicate_manifest_priority(item) > duplicate_manifest_priority(previous_item):
                manifest.remove(previous_item)
                if previous_id:
                    removed_ids.add(previous_id)
                seen_hrefs[normalized_href] = item
                changed = True
            else:
                manifest.remove(item)
                if item_id:
                    removed_ids.add(item_id)
                changed = True
                continue
        else:
            seen_hrefs[normalized_href] = item
        if href:
            target = root_dir / Path(posixpath.normpath(posixpath.join(opf_dir, unquote(href))))
            if not target.exists():
                replacement = find_replacement_resource(href, candidates)
                if replacement:
                    new_href = posixpath.relpath(replacement, start=opf_dir)
                    if new_href == ".":
                        new_href = posixpath.basename(replacement)
                    href = quote(new_href, safe="/%:@!$&'()*+,;=-._~")
                    item.set("href", href)
                    target = root_dir / Path(replacement)
                    changed = True
                else:
                    manifest.remove(item)
                    if item_id:
                        removed_ids.add(item_id)
                    changed = True
                    continue
            media_type = manifest_media_type_for_path(target, href)
            if not target.suffix and media_type == "application/octet-stream" and item.get("media-type"):
                media_type = item.get("media-type")
            if media_type == "application/xhtml+xml" and target.stat().st_size == 0:
                manifest.remove(item)
                if item_id:
                    removed_ids.add(item_id)
                try:
                    target.unlink()
                except OSError:
                    pass
                changed = True
                continue
            if media_type and item.get("media-type") != media_type:
                item.set("media-type", media_type)
                changed = True
        props = item.get("properties", "")
        tokens = props.split()
        clean_tokens = clean_opf_property_tokens(props)
        if clean_tokens != tokens:
            tokens = clean_tokens
            if tokens:
                item.set("properties", " ".join(tokens))
            else:
                item.attrib.pop("properties", None)
            props = item.get("properties", "")
            tokens = props.split()
            changed = True
        if "scripted" in tokens and (posixpath.basename(href) == "nav.xhtml" or item.get("media-type") != "application/xhtml+xml"):
            tokens = [token for token in tokens if token != "scripted"]
            if tokens:
                item.set("properties", " ".join(tokens))
            else:
                item.attrib.pop("properties", None)
            props = item.get("properties", "")
            tokens = props.split()
            changed = True
        if item.get("media-type") == "application/xhtml+xml":
            xhtml_path = root_dir / Path(posixpath.normpath(posixpath.join(opf_dir, unquote(href))))
            required_tokens = required_manifest_properties_for_xhtml(xhtml_path)
            stale_tokens = [token for token in tokens if token in {"svg", "mathml", "switch", "scripted"} and token not in required_tokens]
            if stale_tokens:
                tokens = [token for token in tokens if token not in stale_tokens]
                if tokens:
                    item.set("properties", " ".join(tokens))
                else:
                    item.attrib.pop("properties", None)
                changed = True
            missing_tokens = [token for token in required_tokens if token not in tokens]
            if missing_tokens:
                tokens = list(dict.fromkeys(tokens + missing_tokens))
                item.set("properties", " ".join(tokens))
                changed = True
        if "nav" in tokens:
            is_generated_nav = posixpath.basename(href) == "nav.xhtml"
            if has_generated_nav and not is_generated_nav:
                tokens = [token for token in tokens if token != "nav"]
                if tokens:
                    item.set("properties", " ".join(tokens))
                else:
                    item.attrib.pop("properties", None)
                changed = True
            elif not nav_seen:
                nav_seen = True
            else:
                tokens = [token for token in tokens if token != "nav"]
                if tokens:
                    item.set("properties", " ".join(tokens))
                else:
                    item.attrib.pop("properties", None)
                changed = True
    current_manifest_ids = {item.get("id", "") for item in manifest_items()}
    for item in manifest_items():
        fallback = item.get("fallback", "")
        if fallback in id_renames:
            item.set("fallback", id_renames[fallback])
            fallback = item.get("fallback", "")
            changed = True
        if fallback and (fallback == item.get("id", "") or fallback not in current_manifest_ids):
            item.attrib.pop("fallback", None)
            changed = True
    if spine is None:
        spine = etree.Element(f"{{{OPF_NS}}}spine")
        root.insert(root.index(manifest) + 1, spine)
        changed = True
    if not spine_itemrefs():
        documents = [item for item in manifest_items() if "nav" not in item.get("properties", "").split()]
        fallback_type = ("application/xhtml+xml" if any(
            item.get("media-type") == "application/xhtml+xml" for item in documents
        ) else "image/svg+xml")
        for item in documents:
            if item.get("media-type") != fallback_type:
                continue
            itemref = etree.SubElement(spine, f"{{{OPF_NS}}}itemref")
            itemref.set("idref", item.get("id", ""))
            changed = True
    manifest_ids = {item.get("id", "") for item in manifest_items()}
    # 僅以完整原目錄救回只剩封面／版權頁的 spine，不猜測正文順序。
    xhtml_items = {
        posixpath.normpath(posixpath.join(opf_dir, unquote(item.get("href", "")))): item
        for item in manifest_items()
        if item.get("media-type") == "application/xhtml+xml"
        and "nav" not in item.get("properties", "").split()
    }
    current_ids = {ref.get("idref", "") for ref in spine_itemrefs()}
    front_ids = {item.get("id", "") for path, item in xhtml_items.items()
                 if posixpath.basename(path).lower() in {"cover.xhtml", "copyright.xhtml", "cover.html", "copyright.html"}}
    if current_ids and current_ids <= front_ids and len(xhtml_items) > len(current_ids):
        for nav_item in manifest_items():
            if "nav" not in nav_item.get("properties", "").split():
                continue
            nav_path = posixpath.normpath(posixpath.join(opf_dir, unquote(nav_item.get("href", ""))))
            try:
                nav_root = parse_xml_recovering(read_text_file(root_dir / nav_path))
            except Exception:
                continue
            ordered = []
            for anchor in nav_root.xpath("//*[local-name()='nav' and @epub:type='toc']//*[local-name()='a'][@href]", namespaces={"epub": "http://www.idpf.org/2007/ops"}):
                href = anchor.get("href", "")
                if urlsplit(href).scheme or urlsplit(href).netloc:
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(nav_path), unquote(split_href(href)[0])))
                if target in xhtml_items and target not in ordered:
                    ordered.append(target)
            if set(ordered) == set(xhtml_items):
                for ref in spine_itemrefs():
                    spine.remove(ref)
                for target in ordered:
                    etree.SubElement(spine, f"{{{OPF_NS}}}itemref", idref=xhtml_items[target].get("id", ""))
                changed = True
                break
    if spine is not None:
        for attr in list(spine.attrib):
            attr_local = etree.QName(attr).localname if attr.startswith("{") else attr
            attr_lower = attr_local.lower()
            if attr_lower in {"toc", "page-map"} or attr_lower.startswith("kmoe-"):
                spine.attrib.pop(attr, None)
                changed = True
        hyperlinked_xhtml_targets = collect_hyperlinked_xhtml_targets(root_dir, opf_dir)
        has_xhtml_spine_item = False
        for itemref in spine_itemrefs():
            idref = id_renames.get(itemref.get("idref", ""), itemref.get("idref", ""))
            manifest_matches = manifest.xpath("./*[local-name()='item' and @id=$idref]", idref=idref)
            if manifest_matches and manifest_matches[0].get("media-type") == "application/xhtml+xml":
                has_xhtml_spine_item = True
                break
        seen_idrefs: set[str] = set()
        for itemref in spine_itemrefs():
            for attr in list(itemref.attrib):
                attr_local = etree.QName(attr).localname if attr.startswith("{") else attr
                attr_lower = attr_local.lower()
                if attr_lower in PRIVATE_OPF_PROPERTY_TOKENS or attr_lower.startswith("kmoe-"):
                    itemref.attrib.pop(attr, None)
                    changed = True
            idref = itemref.get("idref", "")
            if idref in id_renames:
                idref = id_renames[idref]
                itemref.set("idref", idref)
                changed = True
            linear_type = itemref.attrib.pop("linear-type", None)
            if linear_type is not None:
                if linear_type in {"yes", "no"} and "linear" not in itemref.attrib:
                    itemref.set("linear", linear_type)
                changed = True
            if itemref.get("linear") not in {None, "yes", "no"}:
                itemref.attrib.pop("linear", None)
                changed = True
            props = itemref.get("properties", "")
            tokens = props.split()
            clean_tokens = clean_opf_property_tokens(props)
            if clean_tokens != tokens:
                tokens = clean_tokens
                if tokens:
                    itemref.set("properties", " ".join(tokens))
                else:
                    itemref.attrib.pop("properties", None)
                changed = True
            if idref in removed_ids or idref not in manifest_ids or idref in seen_idrefs:
                reason = "duplicate" if idref in seen_idrefs else "invalid"
                print(f"Warning: skipping {reason} spine idref={idref!r}", file=sys.stderr)
                spine.remove(itemref)
                changed = True
                continue
            seen_idrefs.add(idref)
            manifest_matches = manifest.xpath("./*[local-name()='item' and @id=$idref]", idref=idref)
            manifest_item = manifest_matches[0] if manifest_matches else None
            if manifest_item is not None:
                href = manifest_item.get("href", "")
                if has_xhtml_spine_item and manifest_item.get("media-type") not in {"application/xhtml+xml", "image/svg+xml"}:
                    print(f"Warning: skipping non-document spine idref={idref!r}", file=sys.stderr)
                    spine.remove(itemref)
                    changed = True
                    continue
                if (
                    "nav" in manifest_item.get("properties", "").split()
                    and posixpath.normpath(posixpath.join(opf_dir, unquote(href))).lower()
                    not in hyperlinked_xhtml_targets
                ):
                    spine.remove(itemref)
                    changed = True
                    continue
                if Path(unquote(href)).suffix.lower() in {".html", ".htm", ".xhtml"} and manifest_item.get("media-type") != "application/xhtml+xml":
                    manifest_item.set("media-type", "application/xhtml+xml")
                    changed = True
                basename = posixpath.basename(unquote(href)).lower()
                item_id_lower = idref.lower()
                package_href = posixpath.normpath(posixpath.join(opf_dir, unquote(href))).lower()
                if itemref.get("linear") == "no" and (
                    basename in {"cover.html", "cover.xhtml", "cover_page.html", "cover_page.xhtml", "titlepage.html", "titlepage.xhtml"}
                    or item_id_lower in {"cover", "cover_page", "titlepage", "cover.xhtml", "cover_page.xhtml", "titlepage.xhtml"}
                ):
                    itemref.attrib.pop("linear", None)
                    changed = True
                elif (
                    itemref.get("linear") == "no"
                    and manifest_item.get("media-type") == "application/xhtml+xml"
                    and package_href not in hyperlinked_xhtml_targets
                ):
                    itemref.attrib.pop("linear", None)
                    changed = True

    for item in manifest_items():
        properties = item.get("properties", "").split()
        if "cover-image" in properties and not item.get("media-type", "").startswith("image/"):
            # 封面頁不是封面圖；只移除非法旗標，保留文件及其他屬性。
            tokens = [token for token in properties if token != "cover-image"]
            if tokens:
                item.set("properties", " ".join(tokens))
            else:
                item.attrib.pop("properties", None)
            changed = True
    cover_items = [item for item in manifest_items() if "cover-image" in item.get("properties", "").split()]
    declared_covers = [item for item in cover_items if item.get("id") in cover_meta_ids and item.get("media-type", "").startswith("image/")]
    if len(cover_items) > 1 and len(declared_covers) != 1 and all(item.get("media-type", "").startswith("image/") for item in cover_items):
        # 相同圖片位元組無封面內容歧義；只移除多餘標記，不刪圖片或改引用。
        cover_bytes = [
            (root_dir / Path(posixpath.normpath(posixpath.join(opf_dir, unquote(item.get("href", "")))))).read_bytes()
            for item in cover_items
        ]
        if all(data == cover_bytes[0] for data in cover_bytes[1:]):
            declared_covers = [cover_items[0]]
    # Resolve only with one declared image or byte-identical cover candidates.
    if len(cover_items) > 1 and len(declared_covers) == 1:
        for item in cover_items:
            if item is declared_covers[0]:
                continue
            tokens = [token for token in item.get("properties", "").split() if token != "cover-image"]
            if tokens:
                item.set("properties", " ".join(tokens))
            else:
                item.attrib.pop("properties", None)
            changed = True

    if metadata is None:
        metadata = etree.Element(f"{{{OPF_NS}}}metadata", nsmap={"dc": DC_NS})
        root.insert(0, metadata)
        changed = True
    declared_property_prefixes = set(KNOWN_OPF_PROPERTY_PREFIXES)
    declared_property_prefixes.update(
        match.group(1)
        for match in re.finditer(r"([A-Za-z_][\w.-]*):\s+\S+", root.get("prefix", ""))
    )
    for elem in list(metadata):
        if isinstance(elem.tag, str) and etree.QName(elem).namespace == DC_NS and etree.QName(elem).localname not in DC_METADATA_ELEMENTS and etree.QName(elem).localname != "meta":
            metadata.remove(elem)
            changed = True
            continue
        if isinstance(elem.tag, str) and etree.QName(elem).namespace == DC_NS and etree.QName(elem).localname != "meta":
            local = etree.QName(elem).localname
            if local not in {"identifier", "language", "title"} and not (elem.text or "").strip():
                metadata.remove(elem)
                changed = True
                continue
            for attr in list(elem.attrib):
                attr_local = etree.QName(attr).localname if attr.startswith("{") else attr
                if attr_local not in {"dir", "id", "lang"} and attr != "{http://www.w3.org/XML/1998/namespace}lang":
                    elem.attrib.pop(attr, None)
                    changed = True
    for meta in metadata.xpath(".//*[local-name()='meta']"):
        if not isinstance(meta.tag, str):
            continue
        if meta.get("property") == "calibre:author_link_map" or meta.get("name") == "calibre:author_link_map":
            try:
                links = json.loads(meta.get("content") if meta.get("content") is not None else meta.text or "")
            except (TypeError, ValueError):
                links = None
            # 空連結快取沒有可用作者網址；非空或未知 JSON 保留。
            if isinstance(links, dict) and all(value in (None, "") for value in links.values()):
                metadata.remove(meta)
                changed = True
                continue
        if etree.QName(meta).namespace == DC_NS:
            meta.tag = f"{{{OPF_NS}}}meta"
            changed = True
        if etree.QName(meta).namespace == OPF_NS and not meta.attrib and (meta.text or "").strip():
            text = (meta.text or "").strip()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:T[^\\s]+)?Z?", text):
                meta.set("property", "dcterms:modified")
                changed = True
            else:
                metadata.remove(meta)
                changed = True
                continue
        if meta.get("property", "").startswith("ibooks:") and not (meta.text or "").strip():
            metadata.remove(meta)
            changed = True
            continue
        if meta.get("property") in PRIVATE_OPF_META_PROPERTIES:
            metadata.remove(meta)
            changed = True
            continue
        prop = meta.get("property", "")
        if ":" in prop and prop.split(":", 1)[0] not in declared_property_prefixes:
            metadata.remove(meta)
            changed = True
            continue
        if meta.get("property") == "role" and not (meta.text or "").strip():
            metadata.remove(meta)
            changed = True
            continue
        for attr in list(meta.attrib):
            if attr.startswith("{%s}" % OPF_NS):
                meta.set(etree.QName(attr).localname, meta.attrib.pop(attr))
                changed = True
        for attr in list(meta.attrib):
            attr_local = etree.QName(attr).localname if attr.startswith("{") else attr
            if attr_local not in OPF_META_ALLOWED_ATTRS and attr != "{http://www.w3.org/XML/1998/namespace}lang":
                meta.attrib.pop(attr, None)
                changed = True
    used_xml_ids = {item_id for item_id in manifest_ids if item_id}
    metadata_id_renames: Dict[str, str] = {}
    for elem in metadata.xpath(".//*[@id]"):
        if not isinstance(elem.tag, str):
            continue
        elem_id = elem.get("id", "")
        if not elem_id:
            continue
        if elem_id in used_xml_ids or not XML_ID_RE.match(elem_id):
            new_id = make_xml_id("meta-%s" % (elem_id or "id"), used_xml_ids)
            metadata_id_renames[elem_id] = new_id
            elem.set("id", new_id)
            changed = True
        else:
            used_xml_ids.add(elem_id)
    if metadata_id_renames:
        for meta in metadata.xpath(".//*[local-name()='meta' and @refines]"):
            refines = meta.get("refines", "")
            if refines.startswith("#") and refines[1:] in metadata_id_renames:
                meta.set("refines", "#" + metadata_id_renames[refines[1:]])
                changed = True
    metadata_ids = {
        elem.get("id")
        for elem in metadata.xpath(".//*[@id]")
        if isinstance(elem.tag, str) and elem.get("id")
    }
    property_by_id = {
        elem.get("id"): elem.get("property", "")
        for elem in metadata.xpath(".//*[local-name()='meta' and @id]")
        if isinstance(elem.tag, str)
    }
    seen_refines_properties: set[tuple[str, str]] = set()
    for meta in list(metadata.xpath(".//*[local-name()='meta']")):
        if not isinstance(meta.tag, str):
            continue
        prop = meta.get("property", "")
        text = (meta.text or "").strip()
        content = (meta.get("content") or "").strip()
        name = (meta.get("name") or "").strip()
        if prop == "dcterms:modified":
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", text):
                meta.text = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                changed = True
            continue
        if name and not content:
            metadata.remove(meta)
            changed = True
            continue
        if not prop and not name and not content and not text and not meta.get("refines"):
            metadata.remove(meta)
            changed = True
            continue
        refines = meta.get("refines", "")
        if prop and not text and not content:
            metadata.remove(meta)
            changed = True
            continue
        media_item_ref = prop == "media:duration" and any(item.get("id") == refines.lstrip("#") for item in manifest_items())
        if refines.startswith("#") and refines[1:] not in metadata_ids and not media_item_ref:
            metadata.remove(meta)
            changed = True
            continue
        if refines and prop:
            key = (refines, prop)
            if key in seen_refines_properties:
                metadata.remove(meta)
                changed = True
                continue
            seen_refines_properties.add(key)
        if prop == "collection-type" and property_by_id.get(refines.lstrip("#")) != "belongs-to-collection":
            metadata.remove(meta)
            changed = True
            continue
    modified_seen = False
    for meta in list(metadata.xpath(".//*[local-name()='meta' and @property='dcterms:modified']")):
        if modified_seen:
            metadata.remove(meta)
            changed = True
        else:
            modified_seen = True
    if not modified_seen:
        meta = etree.SubElement(metadata, f"{{{OPF_NS}}}meta")
        meta.set("property", "dcterms:modified")
        meta.text = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        changed = True
    titles = list(metadata.findall(f"{{{DC_NS}}}title"))
    if not any((title.text or "").strip() for title in titles):
        title = titles[0] if titles else etree.SubElement(metadata, f"{{{DC_NS}}}title")
        title.text = "Untitled"
        changed = True
    languages = list(metadata.findall(f"{{{DC_NS}}}language"))
    for language in languages:
        original = (language.text or "").strip()
        normalized = normalize_language_tag(original)
        if original != normalized:
            language.text = normalized
            changed = True
    if not any((language.text or "").strip() for language in languages):
        language = languages[0] if languages else etree.SubElement(metadata, f"{{{DC_NS}}}language")
        language.text = "zh-Hant"
        changed = True
    package_lang_attr = "{http://www.w3.org/XML/1998/namespace}lang"
    package_lang = root.get(package_lang_attr)
    if package_lang is not None:
        normalized_package_lang = normalize_language_tag(package_lang)
        metadata_language = next(((language.text or "").strip() for language in languages if (language.text or "").strip()), "")
        if package_lang != normalized_package_lang:
            root.set(package_lang_attr, metadata_language or normalized_package_lang)
            changed = True
    identifiers = list(metadata.findall(f"{{{DC_NS}}}identifier"))
    for ident in list(identifiers):
        if not (ident.text or "").strip():
            metadata.remove(ident)
            identifiers.remove(ident)
            changed = True
            continue
        normalized_identifier = normalize_uuid_identifier(ident.text or "")
        if ident.text != normalized_identifier:
            ident.text = normalized_identifier
            changed = True
    unique_id = root.get("unique-identifier", "")
    if not unique_id or not any(ident.get("id") == unique_id for ident in identifiers):
        replacement = next((ident for ident in identifiers if ident.get("id") and (ident.text or "").strip()), None)
        if replacement is None:
            unique_id = "uid"
            used = {ident.get("id", "") for ident in identifiers}
            unique_id = make_xml_id(unique_id, used)
            replacement = etree.SubElement(metadata, f"{{{DC_NS}}}identifier")
            replacement.set("id", unique_id)
            replacement.text = "urn:uuid:%s" % uuid.uuid4()
            changed = True
        root.set("unique-identifier", replacement.get("id"))
        changed = True
    if ensure_nav_item():
        changed = True
    if changed:
        etree.cleanup_namespaces(root, top_nsmap={None: OPF_NS, "dc": DC_NS})
        for path in removed_files:
            try:
                if path.is_file():
                    path.unlink()
            except OSError:
                pass
        write_text_file(
            opf_path,
            etree.tostring(root, encoding="utf-8", xml_declaration=True, pretty_print=True).decode("utf-8"),
        )


def add_missing_manifest_items(root_dir: Path, opf_href: str) -> None:
    opf_path = root_dir / Path(opf_href)
    if not opf_path.exists():
        return
    actual_paths = {
        path.relative_to(root_dir).as_posix().lower(): path.relative_to(root_dir).as_posix()
        for path in root_dir.rglob("*")
        if path.is_file()
    }
    opf_dir = posixpath.dirname(opf_href) or "."
    try:
        root = parse_xml_recovering(read_text_file(opf_path))
    except Exception:
        return
    manifest = root.find(f".//{{{OPF_NS}}}manifest")
    if manifest is None:
        return

    declared = set()
    used_ids = {item.get("id", "") for item in manifest.findall(f"{{{OPF_NS}}}item")}
    for item in manifest.findall(f"{{{OPF_NS}}}item"):
        href = item.get("href")
        if href:
            declared.add(posixpath.normpath(posixpath.join(opf_dir, unquote(href))).lower())

    refs: set[str] = set()
    text_suffixes = {".css", ".html", ".htm", ".xhtml"}
    attr_re = re.compile(r"""\b(?:href|src|poster|data|xlink:href)\s*=\s*(['"])(.*?)\1""")
    css_re = re.compile(r"url\(\s*(['\"]?)([^)'\"]+)\1\s*\)")
    import_re = re.compile(r"""@import\s+(?:url\(\s*)?(['"])(.*?)\1""")
    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in text_suffixes:
            continue
        if is_pdf_file(path):
            continue
        doc_rel = path.relative_to(root_dir).as_posix()
        doc_dir = posixpath.dirname(doc_rel) or "."
        data = read_text_file(path)
        values = [m.group(2) for m in attr_re.finditer(data)]
        for srcset in re.finditer(r"""\bsrcset\s*=\s*(['"])(.*?)\1""", data):
            values.extend(part.strip().split()[0] for part in srcset.group(2).split(",") if part.strip())
        values.extend(m.group(2) for m in css_re.finditer(data))
        values.extend(m.group(2) for m in import_re.finditer(data))
        for value in values:
            base, _frag = split_href(value)
            parts = urlsplit(base)
            if parts.scheme or parts.netloc or base.startswith("data:") or not base:
                continue
            target = posixpath.normpath(posixpath.join(doc_dir, unquote(base)))
            actual = actual_paths.get(target.lower())
            if actual and actual.lower() not in declared:
                refs.add(actual)

    counter = 1
    changed = False
    for rel in sorted(refs):
        while "auto-%d" % counter in used_ids:
            counter += 1
        item_id = "auto-%d" % counter
        used_ids.add(item_id)
        counter += 1
        href = posixpath.relpath(rel, start=opf_dir)
        if href == ".":
            href = posixpath.basename(rel)
        item = etree.SubElement(manifest, f"{{{OPF_NS}}}item")
        item.set("id", item_id)
        item.set("href", quote(href, safe="/%:@!$&'()*+,;=-._~"))
        item.set("media-type", media_type_for_path(root_dir / Path(rel)))
        declared.add(rel.lower())
        changed = True

    if changed:
        write_text_file(
            opf_path,
            etree.tostring(root, encoding="utf-8", xml_declaration=True, pretty_print=True).decode("utf-8"),
        )


def resolve_href_for_output(nav_href: str, source_href: str, target_href: str) -> str:
    nav_dir = posixpath.dirname(nav_href) or "."
    source_dir = posixpath.dirname(source_href) or "."
    base, frag = split_href(target_href)
    parts = urlsplit(base)
    if parts.scheme or parts.netloc or not base:
        return target_href
    absolute = posixpath.normpath(posixpath.join(source_dir, base))
    rel = posixpath.relpath(absolute, start=nav_dir)
    if rel == ".":
        rel = posixpath.basename(absolute)
    return rel + frag


def build_nav(
    nav_href: str,
    doctitle: Optional[str],
    toc_nodes: List[TocNode],
    pagelist: List[Tuple[str, str]],
    guide_info: List[Tuple[str, str, str]],
    opf_dir: str,
    fallback_href: str = "",
) -> str:
    lines: List[str] = []

    def href_for(target_href: str) -> str:
        return resolve_href_for_output(nav_href, opf_dir + "/placeholder", target_href)

    def flatten_toc(nodes: List[TocNode], level: int = 1) -> List[Tuple[int, str, str]]:
        flat: List[Tuple[int, str, str]] = []
        for node in nodes:
            flat.append((level, node.label, node.href))
            if node.children:
                flat.extend(flatten_toc(node.children, level + 1))
        return flat

    flat_toc = flatten_toc(toc_nodes)

    lines.append('<?xml version="1.0" encoding="utf-8"?>\n')
    lines.append("<!DOCTYPE html>\n")
    lines.append(
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="%s" lang="en" xml:lang="en">\n'
        % EPUB_NS
    )
    lines.append("  <head>\n")
    lines.append("    <meta charset=\"utf-8\" />\n")
    lines.append("    <title>ePub Nav</title>\n")
    lines.append("    <style type=\"text/css\">\n")
    lines.append("      ol { list-style-type: none; }\n")
    lines.append("    </style>\n")
    lines.append("  </head>\n")
    lines.append('  <body epub:type="frontmatter">\n')

    lines.append('    <nav epub:type="toc" id="toc">\n')
    lines.append("      <h1>Table of Contents</h1>\n")
    lines.append("      <ol>\n")
    if not flat_toc:
        fallback = fallback_href or ""
        if fallback:
            lines.append(
                '        <li><a href="%s">%s</a></li>\n'
                % (html.escape(href_for(fallback), quote=True), html.escape(posixpath.basename(strip_fragment(fallback)) or "Start"))
            )
        lines.append("      </ol>\n")
        lines.append("    </nav>\n")
    else:
        curlvl = 1
        initial = True
        for lvl, lbl, bookhref in flat_toc:
            href = href_for(bookhref)
            label = lbl.strip() or posixpath.basename(strip_fragment(bookhref)) or "Untitled"
            if lvl > curlvl:
                while lvl > curlvl:
                    indent = "      " + "  " * curlvl
                    lines.append(indent + "<ol>\n")
                    lines.append(indent + "  <li>\n")
                    lines.append(indent + "    <a href=\"%s\">%s</a>\n" % (html.escape(href, quote=True), html.escape(label)))
                    curlvl += 1
            elif lvl < curlvl:
                while lvl < curlvl:
                    indent = "      " + "  " * (curlvl - 1)
                    lines.append(indent + "  </li>\n")
                    lines.append(indent + "</ol>\n")
                    curlvl -= 1
                indent = "      " + "  " * (lvl - 1)
                lines.append(indent + "  </li>\n")
                lines.append(indent + "  <li>\n")
                lines.append(indent + "    <a href=\"%s\">%s</a>\n" % (html.escape(href, quote=True), html.escape(label)))
            else:
                indent = "      " + "  " * (lvl - 1)
                if not initial:
                    lines.append(indent + "  </li>\n")
                lines.append(indent + "  <li>\n")
                lines.append(indent + "    <a href=\"%s\">%s</a>\n" % (html.escape(href, quote=True), html.escape(label)))
            initial = False
            curlvl = lvl
        while curlvl > 0:
            indent = "      " + "  " * (curlvl - 1)
            lines.append(indent + "  </li>\n")
            lines.append(indent + "</ol>\n")
            curlvl -= 1
        lines.append("    </nav>\n")

    if pagelist:
        lines.append('    <nav epub:type="page-list" id="page-list" hidden="">\n')
        lines.append("      <ol>\n")
        for page_num, href in pagelist:
            lines.append(
                '        <li><a href="%s">%s</a></li>\n'
                % (html.escape(href_for(href), quote=True), html.escape(page_num))
            )
        lines.append("      </ol>\n")
        lines.append("    </nav>\n")

    landmark_lines: List[str] = []
    for gtyp, gtitle, ghref in guide_info:
        etyp = _guide_epubtype_map.get(gtyp, "")
        if not etyp:
            continue
        label = gtitle.strip() or posixpath.basename(strip_fragment(ghref)) or etyp
        landmark_lines.append("        <li>\n")
        landmark_lines.append(
            '          <a epub:type="%s" href="%s">%s</a>\n'
            % (
                html.escape(etyp, quote=True),
                html.escape(href_for(ghref), quote=True),
                html.escape(label),
            )
        )
        landmark_lines.append("        </li>\n")
    if landmark_lines:
        lines.append('    <nav epub:type="landmarks" id="landmarks" hidden="">\n')
        lines.append("      <h2>Guide</h2>\n")
        lines.append("      <ol>\n")
        lines.extend(landmark_lines)
        lines.append("      </ol>\n")
        lines.append("    </nav>\n")

    lines.append("  </body>\n")
    lines.append("</html>\n")
    return "".join(lines)


def filter_toc_to_spine(toc_nodes: List[TocNode], spine_hrefs: Iterable[str]) -> List[TocNode]:
    resolved_spine_hrefs = list(spine_hrefs)

    def resolve(value: str) -> Optional[str]:
        base, frag = split_href(value)
        norm_base = posixpath.normpath(unquote(base))
        spine_map = {posixpath.normpath(unquote(href)).lower(): href for href in resolved_spine_hrefs}
        direct = spine_map.get(norm_base.lower())
        if direct:
            return direct + frag
        replacement = find_replacement_resource(base, resolved_spine_hrefs)
        if replacement and posixpath.normpath(unquote(replacement)).lower() in spine_map:
            return replacement + frag
        return None

    def keep(nodes: List[TocNode]) -> List[TocNode]:
        result: List[TocNode] = []
        for node in nodes:
            children = keep(node.children)
            href = resolve(node.href)
            if href:
                result.append(TocNode(node.label, href, children))
            else:
                result.extend(children)
        return result

    return keep(toc_nodes)


def filter_pagelist_to_spine(pagelist: List[Tuple[str, str]], spine_hrefs: Iterable[str]) -> List[Tuple[str, str]]:
    toc_nodes = [TocNode(page, href, []) for page, href in pagelist]
    return [(node.label, node.href) for node in filter_toc_to_spine(toc_nodes, spine_hrefs)]


def filter_guide_to_spine(guide_info: List[Tuple[str, str, str]], spine_hrefs: Iterable[str]) -> List[Tuple[str, str, str]]:
    filtered: List[Tuple[str, str, str]] = []
    for gtyp, gtitle, ghref in guide_info:
        resolved = filter_toc_to_spine([TocNode(gtitle, ghref, [])], spine_hrefs)
        if resolved:
            filtered.append((gtyp, gtitle, strip_fragment(resolved[0].href)))
    return filtered


def final_spine_hrefs_for_nav(spine_hrefs: Iterable[str]) -> List[str]:
    return [
        href for href in spine_hrefs
        if posixpath.basename(strip_fragment(href)).lower() not in {"nav.xhtml", "nav.html"}
    ]


def remove_nav_spine_itemref(opf_text: str, nav_id: str) -> str:
    return re.sub(
        rf'\n?\s*<itemref\b[^>]*\bidref="{re.escape(nav_id)}"[^>]*/>\s*',
        "\n",
        opf_text,
    )


def sniff_manifest_media_types(book: EpubBookAdapter, manifest_items: List[Tuple[str, str, str]]) -> Dict[str, str]:
    mapping = {
        "jpeg": "image/jpeg",
        "png": "image/png",
        "gif": "image/gif",
        "webp": "image/webp",
        "tiff": "image/tiff",
        "bmp": "image/bmp",
    }
    overrides: Dict[str, str] = {}
    for mid, _href, media_type in manifest_items:
        try:
            path = book.resolve_bookpath(book.id_to_bookpath(mid))
            if is_pdf_file(path):
                if media_type != "application/pdf":
                    overrides[mid] = "application/pdf"
                continue
        except Exception:
            pass
        ext_media_type = extension_media_type(_href)
        if ext_media_type and ext_media_type != media_type:
            overrides[mid] = ext_media_type
            continue
        if not media_type.startswith("image/"):
            continue
        try:
            path = book.resolve_bookpath(book.id_to_bookpath(mid))
            kind = sniff_image_kind(path)
        except Exception:
            continue
        detected = mapping.get(kind or "")
        if detected and detected != media_type:
            overrides[mid] = detected
    return overrides


def validate_source_spine(book: EpubBookAdapter, overrides: Dict[str, str]) -> List[str]:
    """Validate before adding manifest items, renaming IDs or generating nav."""
    valid = {}
    missing = {}
    root = book.root_dir.resolve()
    for mid, href, mime in book.manifest_iter():
        if not mid.strip() or not href.strip():
            continue
        if overrides.get(mid, mime) not in {"application/xhtml+xml", "image/svg+xml", "text/html"}:
            continue
        path = book.resolve_bookpath(book.id_to_bookpath(mid))
        if path.is_relative_to(root) and path.is_file() and path.stat().st_size:
            valid[mid] = href
        else:
            missing[mid] = href

    opf_href = book.get_opfbookpath()
    package = etree.fromstring(convert_named_entities(book.readotherfile(opf_href)).encode("utf-8"), XML_PARSER)
    refs = package.findall("{*}spine/{*}itemref")
    # A declared but missing chapter means data loss, even if another ref works.
    for mid in ([ref.get("idref") for ref in refs] if refs else missing):
        if mid in missing:
            raise ValueError(f"no valid spine document for idref {mid!r}: missing or empty {missing[mid]!r}")
    kept = {}
    for ref in refs:
        mid = ref.get("idref", "")
        if mid in valid and mid not in kept:
            kept[mid] = valid[mid]
            continue
        reason = "duplicate" if mid in kept else "invalid"
        print(f"Warning: skipping {reason} spine idref {mid!r}", file=sys.stderr)
        ref.getparent().remove(ref)
    if not valid or (refs and not kept):
        raise ValueError("no valid spine itemref matches a source document")
    if len(kept) != len(refs):
        book.writeotherfile(opf_href, etree.tostring(package, encoding="unicode"))
        book._load()
    return list(kept.values())


def require_output_spine(book: EpubBookAdapter) -> None:
    book._load()
    if not any(href and book.resolve_bookpath(book.id_to_bookpath(mid)).is_file()
               for mid, _, href in book.spine_iter()):
        raise ValueError("no valid spine document remains after cleanup")


def zip_epub(temp_dir: Path, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w") as zf:
        mimetype = temp_dir / "mimetype"
        if not mimetype.exists():
            raise FileNotFoundError("Converted EPUB is missing mimetype")
        zf.writestr("mimetype", mimetype.read_text(encoding="utf-8"), compress_type=zipfile.ZIP_STORED)
        for file_path in sorted(temp_dir.rglob("*")):
            if not file_path.is_file() or file_path.name == "mimetype":
                continue
            arcname = file_path.relative_to(temp_dir).as_posix()
            zf.write(file_path, arcname, compress_type=zipfile.ZIP_DEFLATED)


def convert_epub2_to_epub3(input_path: Path, output_path: Optional[Path] = None, convert_chinese: Optional[str] = None) -> Path:
    input_path = input_path.resolve()
    if output_path is None:
        if input_path.is_dir():
            output_path = input_path.with_name(input_path.name + "_epub3.epub")
        else:
            output_path = input_path.with_name(input_path.stem + "_epub3.epub")
    output_path = output_path.resolve()

    with EpubBookAdapter.open(input_path) as book:
        prepare_package_paths(book)
        opf_href = book.get_opfbookpath()
        opf_path = book.resolve_bookpath(opf_href)
        opf_dir = book.get_startingdir(opf_href)

        opf_text = book.readotherfile(opf_href)
        manifest_items = list(book.manifest_iter())
        media_type_overrides = sniff_manifest_media_types(book, manifest_items)
        spine_hrefs = validate_source_spine(book, media_type_overrides)

        spine_properties: Dict[str, str] = {}
        manifest_properties: Dict[str, str] = {}
        epub_types: Dict[str, List[Tuple[str, str, str]]] = {}

        for mid, href in book.text_iter():
            xhtml_path = book.resolve_bookpath(book.id_to_bookpath(mid))
            if not xhtml_path.exists():
                continue
            book_href = book.id_to_bookpath(mid)
            print("..converting:", href, "with manifest id:", mid)
            data, mprops, sprops, etypes = convert_xhtml_file(xhtml_path, book_href)
            if sprops:
                spine_properties[mid] = " ".join(dict.fromkeys(sprops))
            if mprops:
                manifest_properties[mid] = " ".join(dict.fromkeys(mprops))
            if etypes:
                epub_types[mid] = etypes
            write_text_file(xhtml_path, data)

        for _mid, href, media_type in manifest_items:
            if media_type_overrides.get(_mid, media_type) == "text/css":
                css_path = book.resolve_bookpath(book.id_to_bookpath(_mid))
                if css_path.exists():
                    write_text_file(css_path, sanitize_css(read_text_file(css_path)))

        convert_bmp_images(book.root_dir)
        normalize_raster_image_extensions(book.root_dir)
        fix_case_mismatched_local_hrefs(book.root_dir)
        opf_text = sanitize_namespace_declarations(book.readotherfile(opf_href))

        ncx_id = None
        try:
            ncx_id = book.gettocid()
        except KeyError:
            ncx_id = None
        ncx_href = book.id_to_bookpath(ncx_id) if ncx_id is not None else "toc.ncx"
        ncx_path = book.resolve_bookpath(ncx_href)
        doctitle = None
        toc_nodes: List[TocNode] = []
        pagelist: List[Tuple[str, str]] = []
        if ncx_path.exists():
            print("..parsing:", ncx_href)
            doctitle, toc_nodes, pagelist = parse_ncx_file(ncx_path, ncx_href)
        final_spine_hrefs = final_spine_hrefs_for_nav(spine_hrefs)
        toc_nodes = filter_toc_to_spine(toc_nodes, final_spine_hrefs)
        pagelist = filter_pagelist_to_spine(pagelist, final_spine_hrefs)
        if ncx_path.exists():
            write_ncx_file(ncx_path, ncx_href, doctitle, toc_nodes, uid="")

        man_ids = [mid for mid, _, _ in manifest_items if mid]
        opfconv = Opf_Converter(opf_text, spine_properties, manifest_properties, {}, man_ids, media_type_overrides)
        lang = opfconv.get_lang()
        uid = opfconv.get_uid()
        if ncx_path.exists():
            sync_ncx_uid(ncx_path, uid)
            normalize_ncx_play_order(ncx_path)
        opf3 = opfconv.get_opf3()
        # In the standalone tool, keep nav.xhtml out of the spine so epubCheck
        # does not treat it as non-linear reachable content.
        opf3 = remove_nav_spine_itemref(opf3, opfconv.nid)
        guide = filter_guide_to_spine(opfconv.get_guide(), final_spine_hrefs)

        opf3_path = opf_path
        write_text_file(opf3_path, opf3)

        nav_href = book.build_bookpath("nav.xhtml", opf_dir)
        nav_path = book.resolve_bookpath(nav_href)
        print("..creating:", nav_href)
        navdata = build_nav(nav_href, doctitle, toc_nodes, pagelist, guide, opf_dir, final_spine_hrefs[0] if final_spine_hrefs else "")
        write_text_file(nav_path, navdata)
        final_uid = opf_unique_identifier_value(opf3_path)
        if ncx_path.exists() and final_uid:
            sync_ncx_uid(ncx_path, final_uid)
        from .repair import repair_epub_contents

        repair_epub_contents(book.root_dir, opf_href)
        convert_chinese_in_package(book.root_dir, convert_chinese)

        mimetype_path = book.root_dir / "mimetype"
        write_text_file(mimetype_path, "application/epub+zip")

        print("..creating: epub3")
        require_output_spine(book)
        zip_epub(book.root_dir, output_path)

    return output_path
