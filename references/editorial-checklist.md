# Editorial, Open-Art-Direction, Fact-Checking & Print QA Checklist (V2)

## 1. Dual Narrative Modes & Voice Firewall (`双模式与声音边界铁律`)

Choose the narrative mode that matches the source video, and preserve a razor-sharp
boundary between the speaker's words and the editor's voice:

| Mode | Best For | Speaker Voice (`主讲人声音`) | Editor Voice (`编者声音`) |
| :--- | :--- | :--- | :--- |
| **Mode A: First-Person Lecture Edition** (`第一人称讲堂体 / 木心文学回忆录体`, **Default for Courses & Lectures**) | University public lectures, academic seminars, dense solo talks | Keep authentic `"我 / 你们 / 大家"` classroom voice, rhetorical questions, full logical unfolding, syllabus context, and real sign-off. Apply **V3 Airy Editing**: active short paragraphs (60–110 chars, 2–4 lines), explicit `.talk-points` layering for spoken 1/2/3 or parallel contrasts (keeping speaker's exact words), and restrained deep-brand signpost bolding (1–2 core concepts per 1–2 paragraphs). **Never** compress reasoning into cold AI summaries, never inject ornate archaic idioms, and never put editorial examples into the speaker's mouth. | Concise chapter lead-ins (`编者导引`), chalkboard/stage cues (`课堂板书`), timestamped pull-quotes (`讲堂警句`), and **wide single-column readable archive cards (`8.8pt` body, generous `5.8mm+` vertical breathing, dedicated `.note-ref` footer)** (`思想史脉络` / `时代背景` / `概念考辨` / `哲学笺注`) written in lucid, beginner-friendly Chinese—including any extra concrete illustrations or literary/historical examples. |
| **Mode B: Thematic Magazine Essays** (`书面杂志体`) | Chaotic multi-caller livestreams (`连麦直播`), meandering Q&A | Preserve authentic spoken voice inside standalone `<BVID>_讲演实录整编稿.md` and complete `<blockquote>` quotes (no choppy 5-char stubs or heavy ellipses). Strictly distinguish host thesis vs caller anecdotes (`连麦者自述`). | Synthesize multi-speaker dialogue into 3–5 thematic third-person essays in supple, non-translationese magazine prose, paired with neutral marginalia cards. |

---

## 2. Unrestricted Theme-Driven Image Generation (`放开生图，主题驱动，用户拍板`)

- **No Preset Artistic Straitjacket**: Never restrict the image model to a single
  movement, style, or palette (do NOT hardcode "Constructivist lithograph" or fixed
  colors unless the user asks for them). Give the model the episode's subject,
  conceptual tension, historical era, and emotional atmosphere, and let it propose
  **2–3 genuinely distinct artistic directions** for the user to choose from.
- **Functional Print Hygiene Only**:
  - Covers: `2:3` vertical aspect ratio for full-bleed A4 printing, clean visual
    breathing room for CSS title/subtitle typography, **zero accidental garbled
    text, letters, signatures, or watermarks** baked into cover art.
  - Moderation safety: Describe visual composition, texture, architecture, lighting,
    and medium directly; avoid political-propaganda trigger terms or names that
    cause false-positive HTTP 400 blocks.
- **High-Precision Visual Plates Over ASCII**:
  - Replace crude monospace `<pre>` chalkboard/diagram boxes with generated
    high-precision visual plates (e.g., realistic chalk-on-slate boards preserving
    exact verified text, circles, arrows, and erasures) or clean inline SVGs.
  - **Mandatory Plate Inspection**: Open every generated image to
    verify 100% spelling accuracy on commissioned chalkboard text and zero unwanted
    text on purely ornamental friezes/covers before embedding.
- **Palette Harmonization**: After the user picks a cover, derive the interior
  `:root` color tokens (`--brand`, `--brand-mid`, `--accent`, `--paper`, `--muted`)
  from that cover so the entire issue reads as one coherent publication.

---

## 3. Dual-Channel Audio + Visual Fact-Checking (`原声与板书双重校勘`)

1. **Burned-In Subtitle Skepticism**: Never assume Bilibili burned-in captions are
   accurate. Always cross-check suspicious foreign terms, names, or concepts
   against the raw audio (use `qwen_retranscribe.py` when configured), later
   restatements by the speaker, and extracted blackboard/slide frames
   (`extract_key_frames.py`).
2. **Predicate-Matched Web Verification**: Match both phonetic sound AND the
   speaker's concrete context/predicates when identifying people, works, and
   events. Never assume the most famous namesake without verifying context.
3. **Transparent Handling of Ambiguous Homophones**: When an oral term genuinely
   admits two grounded writings, preserve both transparently
   and explain the linguistic/contextual basis in a `■ 概念考辨 / 名号考辨` card.
4. **Neutral Framing**: Use objective categories (`■ 思想史脉络`, `■ 时代背景`,
   `■ 概念考辨`, `■ 哲学笺注`, `■ 名号考辨`, `■ 人物考辨`, `■ 文献出处`,
   `■ 语境边界`). Never insert prejudicial labels (`话术解构`, `切割策略`,
   `逻辑盲区`, `不可证伪`, `二阶警报`, `二阶译码`).

---

## 4. Anti-Sublimation & Anti-Transference Closing (`去升华与反移情收尾`)

- Write in a calm, intellectually respectful, non-worshipful register.
- Never end chapters or issues with inflated heroic/cosmic lyricism (`"硬核余响"`,
  `"全晚最有力量的收束"`, `"[终章点睛]"`, `"传奇大师"`).
- Close naturally on the speaker's real ending (syllabus transition, next-lecture
  preview, reading suggestions, or factual sign-off).

---

## 5. Zero Meta-Discourse Leakage (`零制作元话语泄露红线`)

Visible PDF text must read strictly like a finished publication, never an internal
typesetting prompt. Keep all banned terms out of visible copy:

| Banned Leakage Pattern | Native Publication Replacement |
| :--- | :--- |
| `61%`, `35%`, `左栏`, `右栏`, `炭黑`, `信号红`, `普鲁士钢蓝`, `宋体`, `楷体`, `黑体`, `四级字体` | Thematic subtitles, `讲录`, `编者档案`, `随文图解`, `编校说明` |
| `教辅`, `TUTOR`, `CONSTRUCTIVIST`, `就近穿插`, `微型图钉`, `微型结构钉` | Clean topic-driven subtitles and natural editorial phrasing |
| `ASR 校注`, `听写校注`, `完整版补录`, `话术解构`, `二阶译码` | `概念考辨`, `编校说明`, silent integration of uncut audio |
| Raw auto-upload room names in `@top-right` | Dignified course/issue header (e.g., `课程名称 · 主讲人`) |

---

## 6. Mandatory 12-Point PDF Visual & Print QA Checklist

After running `render_magazine_pdf.py --strict-audit` (two-pass page synced),
open **every** `page_*.png` and verify:

1. **Full-Bleed Edge-to-Edge Cover**: Page 1 (`page: cover; margin: 0;`) has zero
   white borders, sharp cover art, and crisp contrast behind CSS typography.
2. **Page 2 Editorial Balance & High-Precision Overview**: Concise Foreword, exact
   TOC matching `[PYPDF]` page numbers (NFKC-verified), and a visual overview
   plate (never an ASCII `<pre>` box).
3. **Zero 20%+ Empty Bottom Voids**: Continuous flowing prose (`p.prose` with
   `orphans: 3; widows: 3;`) without `break-inside: avoid` wrappers around
   multi-paragraph blocks; every normal content page achieves ~85%–95% visual fill.
4. **Zero Merged Callout Blocks**: Pull-quotes (`> **金句拉出**`) and chalkboard
   strips (`> **板书**`) split cleanly on every blank line and never bleed into
   each other.
5. **Zero 1-Character Widow Lines**: Check chapter mastheads (`.mast h2`), inline
   diagram captions (`<figcaption>`), pull-quotes, and colophon items for single-char
   orphans hanging on a new line.
6. **Harmonious Inline Diagrams (`.fig-c3b`)**: Diagrams sit seamlessly in flow
   with slim theme-colored header bars and clean white drafting areas—no jarring
   dark-slab disconnects or SVG text collisions.
7. **Crisp High-Precision Visual Plates**: Embedded chalkboards and optional
   chapter friezes have clean borders, exact spelling, zero clipping, and balanced
   proportions.
8. **Airy Typography & Wide Readable Archive Cards (V3 Standard)**: Confirm
   `10pt` body at `~36–38` chars/line (`140mm`), active short paragraphs with
   signpost bolding and `.talk-points` layering where appropriate, and single-column
   `8.8pt` archive cards with generous (`5.8mm+`) vertical margins and crisp
   `.note-ref` footers—zero cramped twin-column `7.4pt` micro-text.
9. **Print-Clean Hyperlinks**: No harsh browser underlines on TOC or index links;
   subtle dotted underline only where helpful (e.g., clickable timestamp & source
   citations).
10. **Anti-Sublimation Ending**: Final prose closes faithfully on the speaker's
    real concluding words.
11. **Synced Appendix & No Trailing Blank Page**: Concept Index page refs match
    final PDF pages 100%; Colophon settles cleanly with zero trailing blank sheet.
12. **Zero Meta-Discourse Leakage**: `[AUDIT] Redline hits: []` verified on final
    pass (with NFKC normalization).
