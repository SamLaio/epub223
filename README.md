# epub223

將 EPUB2 轉成 EPUB3，或修復既有 EPUB 的命令列工具。支援單本、資料夾與遞迴批次，整理 OPF、XHTML、導覽目錄及資源引用，輸出獨立的工作檔。

適合已有 EPUB、需要轉換格式或修正結構的使用者。TXT 建書請用 ezPub；CSS 專項檢查可接續使用 epubCssFixer。

目前版本：**1.14**。版本異動見 [CHANGELOG](CHANGELOG.md)。

## 安裝與快速開始

使用Python 3.10以上，在專案根目錄準備 `lxml`：

```powershell
python -m pip install lxml
python -m epub3itizer ".\input.epub" -o ".\output.epub"
```

不需要開啟 Sigil。`python convert_epub3.py` 是相容舊入口；以下統一使用模組入口。

BMP轉PNG及固定版面圖片尺寸修復另需選用套件 `Pillow`：`python -m pip install Pillow`。簡轉正與引號整理需zhTranslate 0.1.11以上；Kindle入口另需 `tinycss2`，安裝方式見[進階使用](docs/usage.md)。

已有 EPUB3，只想修復結構：

```powershell
python -m epub3itizer --repair-only ".\input.epub" -o ".\repaired.epub"
```

請讓輸入與輸出使用不同路徑。保留原檔，在驗證輸出後再決定是否替換。

一般單檔入口會覆寫指定的既有輸出，不需 `--overwrite`；該選項只控制資料夾批次的覆寫行為。請自行準備備份，不要把輸出指向原檔。

## 選擇處理模式

| 需求 | 指令／選項 |
| --- | --- |
| EPUB2 → EPUB3 | `python -m epub3itizer input.epub -o output.epub` |
| 只套用結構修復 | 加上 `--repair-only` |
| 簡體轉臺灣正體 | 明確加上 `--convert-chinese s2tw` |
| 只補引號，不改字詞與語言標記 | 加上 `--normalize-quotes`，不可同時指定簡轉正 |
| 整個資料夾 | 輸入改為資料夾，使用 `--output-dir` |
| 包含子資料夾 | 加上 `--recursive` |
| Kindle 相容副本 | 使用獨立入口，見 [進階使用](docs/usage.md) |

一般轉換不會自動簡轉正，也不會自動套用 Kindle 專用版面轉換。

簡轉正除了依副檔名辨識文字，也會讀取 OPF manifest 的 media-type，涵蓋無副檔名或非標準檔名的 XHTML／NCX；包外路徑與非文字資源不會因此納入轉換。

翻譯外掛的 `imt-state`、`imt-translation-dir`、`imt-trans-position` 屬性會轉存合法的 `data-` 屬性，並同步調整 CSS 選擇器，保留中英對照文字及樣式條件。未知屬性、CSS 字串與宣告值不猜改；若原屬性與既有 `data-` 屬性值衝突，停止處理並回報。

## 資料夾批次

```powershell
python -m epub3itizer ".\books" --recursive --output-dir ".\books_epub3"
python -m epub3itizer --repair-only ".\books" --recursive --output-dir ".\books_repaired"
```

保留來源的子資料夾結構。單檔輸出用 `-o`，批次輸出用 `--output-dir`。預設輸出命名、覆蓋選項與結束碼見 [進階使用](docs/usage.md)。

## 驗證輸出

工具成功輸出不等於 EPUB 規範或閱讀器驗收通過。建議依序檢查 CSS、執行外部 EPUBCheck，再回讀目錄、註腳、圖片及正文。

修復保留包內嵌入字型的 `@font-face` 與內文／標題的字型連結；最終驗證仍須確認 CSS 指向實際存在的字型資源，詳見[修復範圍](docs/repair.md)。

容器修復只清理可確認的私有檔案索引與缺少實際簽章值的外殼；保留完整簽章、未知結構及加密宣告，不解密資源，詳見[修復範圍](docs/repair.md)。

EPUB3 也會補齊可安全對應的目錄／註腳 ARIA 角色；既有角色保留。無障礙能力 metadata 與摘要須逐書核實，不為清除提示而自動宣稱合規。

原已列在閱讀順序、且被包內連結引用的正式目錄頁會保留在 spine，避免遺失有效的目錄地標或返回目錄連結。

nav 的失效章內錨點會先核對同檔或同一 Calibre 分檔群組內的唯一同名章標；有可確定的既有ID才改指章標，不跨其他章節猜測，也不覆蓋有效原錨點。

只有單一入口但缺章節清單的nav，可由人工核對後呼叫 `epub3itizer.verified_toc.append_verified_heading_toc`，提供逐檔的既有h1–h6章標、ID與完整文字；API驗證spine順序後補入，保留原入口及正文，不自動猜測章節。

載入 OPF 時可補齊檔尾 spine 唯一缺失的結束標籤；僅接受補入後能嚴格解析且閱讀順序結構明確的情形，其他 XML 破損仍停止，避免一般容錯解析丟失書目或章節。

```powershell
java -jar "C:\path\to\epubcheck.jar" ".\output.epub"
```

EPUBCheck 與可執行它的 Java 環境只用於外部驗證，不是轉換必要依賴；Java 版本請依所用 EPUBCheck 版本準備。Send-to-Kindle 是否接受仍需實際傳送確認。

## 詳細說明

來源宣傳清理涵蓋輕書架的已核實下載責任宣告及轉載尾句，僅在同頁有已知論壇網域時套用；論壇來源包含 `tsdm.me`。作者後記、譯者署名、正文引用與有效錨點保留。

已核對的整理者打賞頁須同時符合完整文字及QR圖片指紋才移除，額外正文或未知圖片會保留；清理會同步更新引用，保護封面及正文共用圖片。

- [參數、簡轉正與 Kindle 模式](docs/usage.md)
- [修復範圍、安全界線與參考來源](docs/repair.md)
- [版本紀錄](CHANGELOG.md)

## 開發與授權

CLI 位於 `epub3itizer/cli.py`，主要轉換在 `epub3itizer/conversion.py`，測試在 `tests/`。測試指令：`python -m pytest -q`。

此專案源自 [kevinhendricks/ePub3-itizer](https://github.com/kevinhendricks/ePub3-itizer) 與 [Sigil](https://github.com/Sigil-Ebook/Sigil) 的轉換核心，現為獨立 CLI，由 [SamLaio](https://github.com/SamLaio) 維護。授權 GNU GPL v3，見 [LICENSE](LICENSE)。

來源導流清理只套用已核實的文字與上下文。眾籌翻譯群的入群宣傳須群名及完整群號同頁才清理；翻譯署名、正文、引文與錨點保留。

## 第三方來源與致謝

### 上游程式碼與作者

- [Kevin B. Hendricks／ePub3-itizer](https://github.com/kevinhendricks/ePub3-itizer)：本專案沿用並調整的 EPUB2→3 轉換核心；`src/plugin.py` 保留 Copyright 2015–2020 Kevin B. Hendricks 與 LGPL 2.1／LGPL 3 授權聲明。`src/opf_converter.py`、`src/html_namedentities.py` 與 plugin 設定亦保留於來源目錄；個別檔案以其原始聲明及上游內容為準。
- [Sigil／Sigil-Ebook 團隊](https://github.com/Sigil-Ebook/Sigil)：原 plugin 執行環境及相關開發脈絡；CLI 不需要啟動 Sigil。
- [Alberto Pettarin](https://www.albertopettarin.it/)：上游 ePub3-itizer 明列的 Media Overlay metadata 處理貢獻者；保留這項上游致謝，不將相關處理概括為本專案原創。
- Doug Massay：`src/plugin_utils_light.py` 保留 Copyright (c) 2025 Doug Massay、BSD-2-Clause 條款與免責聲明；此檔為保留的 plugin 輔助程式，非一般 CLI 的必要介面。

本專案根目錄 `LICENSE` 為 GPL v3；這不會移除上述上游檔案原有的署名、授權條件或免責聲明。

### 實際使用與外部工具

| 專案 | 使用範圍 | 上游授權 |
| --- | --- | --- |
| [lxml](https://github.com/lxml/lxml) | EPUB XML／HTML 解析 | BSD-3-Clause；底層元件另依各自授權 |
| [tinycss2／CourtBouillon](https://github.com/Kozea/tinycss2) | 選用 Kindle 模式的 CSS 解析 | BSD-3-Clause |
| [zhTranslate](https://github.com/SamLaio/zhTranslate) | 選用簡轉正的共用文字層 | GPL-3.0-or-later |
| [OpenCC](https://github.com/BYVoid/OpenCC)／[Python 實作](https://github.com/yichen0831/opencc-python) | 經 zhTranslate 使用轉換設定與字典 | Apache-2.0 |
| [EPUBCheck／W3C](https://github.com/w3c/epubcheck) | 外部格式驗證，不是轉換執行依賴 | BSD-3-Clause |

### 修復思路與規範參考

- [W3C EPUB Accessibility Techniques 1.1](https://www.w3.org/TR/epub-a11y-tech-11/) 與 [Digital Publishing WAI-ARIA](https://www.w3.org/TR/dpub-aria-1.1/)：導覽／註腳語意與角色對應的規範參考。依規範獨立實作；不推定無障礙能力，也不複製第三方檢查器程式碼。

下列項目是既有文件記錄的修復思路、錯誤分類或測試設計參考；列出參考不表示複製其程式碼、整合全部功能或以其授權重新授權本專案。具體範圍見 [修復手冊](docs/repair.md)。

- [calibre](https://github.com/kovidgoyal/calibre)：參考 Editor 的 Check book / auto-fix 思路。
- [Sigil](https://github.com/Sigil-Ebook/Sigil)：參考 Mend / Mend and Prettify / Mend On Open 思路。
- [rsking/epub-fixer](https://github.com/rsking/epub-fixer)
- [innocenat/kindle-epub-fix](https://github.com/innocenat/kindle-epub-fix)：參考 UTF-8 宣告與 body ID 目錄連結修復。
- [imanubdesigner/epub-kindle-fix](https://github.com/imanubdesigner/epub-kindle-fix)：另參考資源、MIME、XML 與連結檢查。
- [dliedke/Kindle-EPUB-Fix](https://github.com/dliedke/Kindle-EPUB-Fix)：參考本機瀏覽器診斷、結構與資源檢查及 JSON 報告設計；列為參考，不代表已整合其全部修復。
- [w3c/epubcheck](https://github.com/w3c/epubcheck)：作為轉換後的外部 EPUB 規範驗證工具；不是轉換必要依賴，也不能單獨判定 Kindle 轉換一定成功。
- [amanvirparhar/gempress](https://github.com/amanvirparhar/gempress)
- [Mimoja/MyBookLibrary](https://github.com/Mimoja/MyBookLibrary)
- [dankatri/epub-fixer](https://github.com/dankatri/epub-fixer)
- [chodzkos/epubforge](https://github.com/chodzkos/epubforge)
- [crdjm/epub-accessibility-fixer](https://github.com/crdjm/epub-accessibility-fixer)
- [OpenBookPublishers/obp-epub-fixup](https://github.com/OpenBookPublishers/obp-epub-fixup)
- [Hopkins1/TradSimpChinese](https://github.com/Hopkins1/TradSimpChinese)：參考簡繁轉換中的引號格式轉換方式。
- [madeindjs/epub-code-block-fixer](https://github.com/madeindjs/epub-code-block-fixer)：參考程式碼區塊、`pre` / `code` 與 XHTML 輸出清理。
- [veripublica/epubsana](https://github.com/veripublica/epubsana)：參考 EPUBCheck 類錯誤到安全修復 proposal 的分類方式。
- [RajaaKahel/epubfix](https://github.com/RajaaKahel/epubfix)：參考 Kobo / RMSDK 對現代 CSS 不相容時的 fallback 思路。
- [NRGunby/clean_epub](https://github.com/NRGunby/clean_epub)：參考掃描書常見頁首、頁碼與段落斷行污染清理。
- [cerasnix/epub-ruby-fix-for-apple-books](https://github.com/cerasnix/epub-ruby-fix-for-apple-books)：參考 ruby / rt / rp 在 Apple Books 顯示與選取相容性問題。
- [JoeCotellese/bookery](https://github.com/JoeCotellese/bookery)：參考 metadata-first 與非破壞式 EPUB metadata workflow。
- [chayprabs/epub-validate-repair](https://github.com/chayprabs/epub-validate-repair)：參考 manifest、spine、TOC、metadata 與批次驗證修復流程。

EPUB 修復會檢查舊式 `meta name="cover"` 的目標。若能從現有的封面圖片或唯一檔案對應確認目標，便改用資源清單內的圖片 ID。
