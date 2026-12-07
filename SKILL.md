---
name: bilibili-vod-dossier
description: >-
  Use this skill whenever the user asks to transcribe, fact-check, summarize, or
  produce a publication-grade electronic magazine or first-person lecture journal
  PDF dossier for a Bilibili video, university public lecture, multi-part course
  series, or long livestream VOD (especially dense humanities, philosophy,
  political, or academic talks without official subtitles, including uncut mirror
  recordings). Supports dual-channel audio + chalkboard/slide verification,
  unrestricted theme-driven AI cover & illustration generation for user selection,
  Mukin-style first-person lecture editions with intellectual-history and
  historical-era archive dossiers, adaptive flowing C3-B print layout, and
  two-gate quality control.
---

# Bilibili VOD Editorial Magazine & Lecture Journal Workflow (V2)

End-to-end runbook for acting as **Chief Editor & Book Designer** turning long
Bilibili university lectures, course series, or dense livestream VODs into
publication-grade electronic magazine / lecture journal PDFs (`电子讲录志`):
combining local GPU audio verification, chalkboard/slide frame extraction,
**unrestricted theme-driven visual art generation (chosen by the user)**,
authentic speaker-voice preservation, rich intellectual-history & era-background
archive dossiers for non-specialist readers, and zero-void adaptive print layout.

## Prerequisites & Local Environment Assumptions

- The supplied scripts and print templates target Windows with Python 3.12+.
  Install the packages with `pip install -r requirements.txt`
  and see the [setup guide](./README.md) for browser, font, and Qwen setup.
- Use `faster-whisper` for full-episode transcription (prefer NVIDIA CUDA with
  `nvidia-cublas-cu12` + `nvidia-cudnn-cu12`, or pass `--device cpu`).
- Selective local retranscription uses a separately installed `audio.cpp` CUDA
  runtime passed via `--runtime` (with Qwen3-ASR-1.7B and Qwen3-ForcedAligner-0.6B).
  If unavailable, verify unclear passages by listening and mark unresolved terms.
- Local Chrome or Edge (or Playwright's bundled Chromium fallback) plus static
  font instances in `resources/fonts/` (automatically generated from local
  `NotoSansSC-VF.ttf`, `NotoSerifSC-VF.ttf`, and `bahnschrift.ttf` via
  [build_static_fonts.py](./scripts/build_static_fonts.py) on first PDF render
  so Chromium embeds compact Type0 subsets instead of bloated Type3 glyph paths),
  alongside `simfang.ttf` and `georgia.ttf`.
- Work in a dedicated output directory for the current issue using the active
  agent's file, image, and web search tools.

## Workflow Steps

### 1. Inspect Video Metadata, Source Type & Visual Material

- Query `https://api.bilibili.com/x/web-interface/view?bvid=<BVID>` with a browser
  `User-Agent` and `Referer: https://www.bilibili.com/` to confirm title, speaker
  (auto-upload archive accounts often do not name the speaker—verify from audio),
  duration, `pages`, and subtitle availability.
- If the user provides an uncut external mirror (e.g., GitHub Release MP4), treat
  the uncut file as the canonical source without adding intrusive `[补录]` labels.
- **Select Narrative Mode by Source Genre (Hard Branching Rule)**:
  - **Hard Gate on Multi-Caller / Danmaku Livestreams**: Whenever the video
    consists primarily of multi-caller Q&A (`连麦`) or spontaneous danmaku
    responses rather than a structured single-speaker lecture, **do NOT default to
    Mode A**. Before drafting the full manuscript, confirm with the user to use
    **Mode B** and agree on the denoising threshold (which low-density chatter to
    drop).
  - **Mode A — First-Person Lecture Edition (`第一人称讲堂体 / 木心文学回忆录体`)**
    *(Default for university courses, lectures, seminars, and structured monologues)*:
    Preserve the speaker's warm, conversational classroom voice (`“我” / “你们” /
    “大家”`, rhetorical questions, syllabus intros, real sign-off) while the editor
    adds concise chapter lead-ins, chalkboard cues, pull-quotes, and beginner-friendly
    **思想史脉络 / 时代背景 / 概念考辨** archive strips. Never compress away
    the speaker's logical steps in Mode A.
  - **Mode B — Thematic Magazine Essays (`书面杂志专栏体`)**
    *(Mandatory default for multi-caller livestreams / 连麦直播 & sprawling chats)*:
    Discard chronological turn-by-turn `**连麦者** / **主讲人**` transcripts.
    Reorganize scattered, cross-timestamp discussions into 5–7 self-contained
    third-person thematic essays with high-density direct quotes, clickable
    timestamps, and neutral attribution.

### 2. Local GPU Transcription & Chalkboard/Slide Frame Extraction

1. **Full-Episode GPU Transcription**:
   Run [bili_transcribe.py](./scripts/bili_transcribe.py):
   ```powershell
   python "<skill_dir>\scripts\bili_transcribe.py" `
     --url "<Bilibili URL or BV ID>" `
     --part 1 `
     --out-dir "<work_dir>" `
     --prompt "以下是<主讲人>的中文公开课/直播录播，内容涉及<核心领域关键词>，请使用简体中文并加上标点符号。"
   ```
   Verify `Last end ts` covers nearly the full duration.
2. **Chalkboard / Slide / Formula Frame Extraction** *(whenever the video has
   blackboards, slides, charts, or visual demonstrations)*:
   Run [extract_key_frames.py](./scripts/extract_key_frames.py):
   ```powershell
   python "<skill_dir>\scripts\extract_key_frames.py" `
     --url "<Bilibili URL or BV ID>" `
     --part 1 `
     --out-dir "<work_dir>" `
     --interval 20
   ```
   Inspect the sampled frames (`<work_dir>\frames\`) in an image viewer (or crop
   blackboard regions with PIL/Pillow for zoom inspection) to reconstruct exact
   handwriting, circles, brackets, arrows, erasures, and evolution timestamps.

### 3. 100% Uncut Read & Audio-First Fact-Checking

- **100% Uncut Read**: Split `transcript_<BVID>_p<N>_merged.txt` into chunks of
  **<= 35,000 UTF-8 bytes** and read every line from start to finish.
  Preserve the full reasoning chain in Mode A. In Mode B, use the complete
  read to identify threads and verify quotes before thematic editing.
- **Audio-First Verification (`原声优先，警惕字幕与脑补`)**:
  - Treat burned-in subtitles as hints. Compare uncertain wording with the
    speaker's audio, later explanations, and any matching visual material.
  - Whenever proper names, foreign terms, book titles, or dense arguments are
    unclear or mis-transcribed, run [qwen_retranscribe.py](./scripts/qwen_retranscribe.py)
    on that exact interval after faster-whisper exits. Process clips
    sequentially on GPUs with limited VRAM:
    ```powershell
    python "<skill_dir>\scripts\qwen_retranscribe.py" `
      --source "<work_dir>\<BVID>_p1_16k.wav" `
      --start "00:01:00" --end "00:01:10" `
      --runtime "<qwen_runtime_dir>" `
      --output "<work_dir>\qwen_clip.json"
    ```
  - Use web search with **predicate-matched verification** (matching both the
    phonetic name AND the speaker's actual context/predicates). For genuinely
    ambiguous homophones, preserve the ambiguity transparently in a
    `■ 概念考辨 / 名号考辨` card rather than silently inventing a single spelling.

### 4. Gate 1 — Unrestricted Theme-Driven Cover Art & Visual Direction (`放开生图，用户拍板`)

**Core Rule on Image Generation**: Do **NOT** lock covers, chapter illustrations,
or visual aesthetics to any preset art movement (never force "Constructivist /
lithograph / specific fixed colors" unless the user explicitly asks for them).
Let the image generation model draw freely from the lecture's **subject matter,
intellectual tension, historical era, and emotional atmosphere**!

1. **Generate 2–3 Genuinely Distinct Cover Directions**:
   - Brief the image model (e.g., Codex `image_gen` or `image-generator`) with
     the video's core topic, mood, and conceptual imagery—explicitly encouraging
     **diverse artistic languages** across the candidates (e.g., architectural
     etching, painterly editorial illustration, minimalist archival photography/collage,
     woodcut, geometric modernism, ink wash, scientific blueprint, risograph, etc.).
   - Keep constraints **strictly functional, never stylistic**:
     - `2:3` portrait aspect ratio for full-bleed A4 cover;
     - Leave visual breathing room where CSS masthead/title can remain legible;
     - **Zero unintended garbled text, random letters, signatures, or watermarks**
       baked into cover art;
     - Avoid political-propaganda keywords or controversial artist names that
       trigger false-positive moderation HTTP 400 blocks.
2. **Present Cover Options & Minimal 3-Page Visual Sample**:
   - Inspect every generated image before showing it to the user.
   - Present the distinct cover options (and, for a brand-new project/series, 2–3
     minimal 3-page layout samples showcasing Cover + Interior Reading Spread +
     Diagram/Archive Integration) so the user selects their preferred visual
     direction.
   - **Harmonize Interior Palette to the Chosen Cover**: Once the user picks a
     cover, extract its natural primary/accent/paper tones into `:root` variables
     in [lecture-journal-c3b.html](./resources/lecture-journal-c3b.html) so the
     cover and interior read as one unified book object.
3. **High-Precision Visual Plates Over Crude ASCII**:
   - Never render chalkboards, slides, or conceptual figures as ugly `<pre>`
     monospace ASCII boxes.
   - Whenever a lecture relies on blackboards or recurring visual motifs, let the
     image model generate **high-precision visual plates** (e.g., realistic
     handwritten chalk-on-slate boards preserving exact verified words, circles,
     arrows, and eraser smudges; optional text-free chapter ornament friezes
     harmonized with the chosen cover).
   - **Mandatory Visual Inspection**: Inspect every generated plate
     to verify 100% spelling accuracy (for chalkboards) or zero
     unwanted text (for ornamental friezes) before embedding.

### 5. Gate 2 — Full Manuscript Drafting & Review (`强制正文核对门禁`)

Before assembling the final multi-page PDF, draft and deliver the full text
manuscript (following [manuscript-review-template.md](./references/manuscript-review-template.md)
and [editorial-checklist.md](./references/editorial-checklist.md)) and **STOP for
user confirmation**:

- **Mode A Deliverable (`第一人称讲堂体`，公开课默认 — V3 舒朗阅读标准)**:
  Deliver `<BVID>_讲堂杂志定稿.md` containing:
  1. Concise Foreword (`卷首语`) + Thematic Chapter Plan;
  2. Full first-person lecture text organized into thematic chapters & numbered
     subsections (`01.1`, `01.2` with video time ranges), preserving the speaker's
     natural spoken voice, classroom dialogue, and full reasoning chain (no lazy
     AI compression!) while applying **V3 Airy Readability Editing**:
     - **Active Short Paragraphing**: Target **60–110 CJK chars (2–4 lines)** per
       paragraph (strictly avoid 150+ char wall-of-text slabs); break paragraphs
       whenever the speaker pivots, asks a rhetorical question, shifts perspective,
       or introduces an example.
     - **Explicit Spoken Hierarchy (`保留原话分层`)**: Whenever the speaker states
       explicit parallel or sequential structures (`两大路径 / 第一、第二、第三 /
       一方面……另一方面 / 两个视角`), preserve the speaker's exact first-person
       words inside lightweight labeled sub-items (`- **标签** 正文…` rendered as
       `.talk-points`) so the logical skeleton pops out at a glance.
     - **Signpost Bolding (`路标式加粗`)**: Bold 1–2 core concepts or pivotal
       propositions per 1–2 paragraphs (in deep brand-colored bold, never whole-sentence
       blackout) so the eye scans effortlessly without visual fatigue.
  3. Brief **Editor Lead-Ins (`编者导引`)** per chapter, **Chalkboard/Stage Cues
     (`> **板书**`)**, and **Timestamped Pull-Quotes (`> **金句拉出**`)**;
  4. Rich, beginner-friendly **Wide Single-Column Archive Cards (`> **■ 思想史脉络 /
     时代背景 / 概念考辨 / 哲学笺注**`)** unpacking thinkers, historical crises,
     classical works, and concrete examples cleanly for readers without formal
     training *(keep all editorial examples strictly inside archive cards—never put
     editor illustrations into the speaker's first-person mouth)*;
  5. Anchor placeholders for generated chalkboard plates and inline SVG mechanism
     diagrams, plus Concept Index and Colophon.
- **Mode B Deliverable (`书面杂志专栏体`，多方连麦适用)**:
  Deliver `<BVID>_杂志专栏定稿.md` (standalone third-person magazine essays +
  authentic direct quotes + clickable timestamps + neutral marginalia/archive cards):
  1. **No Turn-by-Turn Script Dumping**: Never emit `**连麦者**（时间）… /
     **主讲人**（时间）…` chronological dialogue logs; weave questions and
     responses into cohesive editorial prose.
  2. **Cross-Timestamp Synthesis**: Actively pull related threads from different
     parts of the broadcast into the same thematic essay rather than following raw
     recording order.
  3. **Aggressive Denoising (Isolated from Mode A)**: Cut low-information chatter
     (mic checks, dead air, trivial small talk, off-topic personal banter) cleanly
     instead of forcing every minute into the issue.
  4. **Strict Attribution for Unverified Claims**: Frame live allegations about
     third parties or closed meetings with explicit attribution (`“按其在直播中的单方面表述……”`)
     and document the verification boundary in an archive note.
- **Anti-Sublimation Closing**: End neutrally on the speaker's actual final words
  (course logistics, next-lecture transition, sign-off). Never invent heroic or
  cosmic closing rhetoric.

### 6. Assemble Adaptive Flowing HTML (`C3-B` Architecture) & Two-Pass PDF Sync

Once Gate 2 is approved:

1. **Use the Adaptive C3-B V3 Airy Flowing Layout** ([lecture-journal-c3b.html](./resources/lecture-journal-c3b.html)):
   - **Golden Reading Rhythm (V3 Airy Standard)**: `@page { margin: 18.5mm 24mm 18.5mm 18mm; }`,
     `28mm` left architectural rail → **`140mm` body column (~36–38 CJK chars/line)**
     at **`10pt` / `1.86` line-height**, **`3.6mm` paragraph spacing**, and
     **`7.2mm` space above subsection headings**; all elements align cleanly along
     the right edge.
   - **Wide Single-Column Readable Archive Cards (`.archive-card`)**: Never squeeze
     long explanations into tiny `7.4pt` twin columns. Use full-width single-column
     cards at **`8.8pt` / `1.72` line-height** (`9.2pt` title), generous internal
     padding (`3.6mm 4.6mm`), generous vertical separation (`5.8mm` top / `6.4mm`
     bottom), left-rail `NOTE XX` badge, and a dedicated dotted-top `.note-ref`
     footer line for primary-source links.
   - **Zero Bottom-of-Page Voids**: Keep lecture paragraphs as continuous flowing
     `<p class="prose">` (`orphans: 3; widows: 3;`)—**never** wrap multi-paragraph
     prose blocks or multi-card `.archive-group` containers inside `break-inside: avoid`
     (only individual `.archive-card` items carry `break-inside: avoid`).
   - **Clean Markdown Block Parsing**: Split distinct blockquote blocks on every
     truly empty line (and whenever a new callout header like `> **■`,
     `> **板书**`, `> **金句拉出**`, `> **编者导引**` begins) so pull-quotes and
     chalkboard strips never merge together.
   - **Harmonious Inline Diagrams (`.fig-c3b`)**: Embed SVG mechanism diagrams
     directly inside the relevant section flow with a slim theme-colored header
     bar, crisp white drafting area, and concise single-line `<figcaption>`—no
     forced empty half-pages or jarring solid-color slabs.
   - **Zero Meta-Discourse Leakage**: Keep all internal craft/layout/color/font
     terms completely out of visible text.
2. **Two-Pass Render, Image Optimization & Automatic TOC / Index Page Sync**:
   - Use the template's discrete static weights (`400`, `700`, and `800` for SerifSC)
     so Chromium can embed compact Type0 subsets for these fonts.
   - Before printing, `render_magazine_pdf.py` tries converting large opaque
     local raster images (`>= 350 KB`) to progressive JPEG (`quality=88`,
     max edge `2400px`) in a temporary render copy. It uses the JPEG when smaller.
     Source images are preserved. Use `--no-optimize-images` to skip conversion.
   - Pass 1: Render via [render_magazine_pdf.py](./scripts/render_magazine_pdf.py)
     with `--strict-audit`.
   - Extract real printed page numbers using `pypdf` with
     `unicodedata.normalize("NFKC", text)` to normalize compatibility characters
     such as Kangxi radicals before matching text.
   - Pass 2: Inject the exact detected page numbers into Page 2 TOC and closing
     Concept Index, then re-run `render_magazine_pdf.py --strict-audit`:
     ```powershell
     python "<skill_dir>\scripts\render_magazine_pdf.py" `
       --html "<out_dir>\<BVID>_dossier.html" `
       --pdf "<out_dir>\<BVID>_dossier.pdf" `
       --preview-dir "<out_dir>\preview_pages" `
       --strict-audit
     ```
3. **Mandatory Full-Issue Visual QA**:
   - Open **every single `page_*.png`** and check against the
     12-point visual checklist in [editorial-checklist.md](./references/editorial-checklist.md)
     (zero white cover borders, zero 1-character title/caption widows, zero merged
     pull-quote/board blocks, zero SVG text overlap, zero 20%+ bottom voids,
     exact page-number sync, and `Redline hits: []`). Fix any micro-flaw and
     re-verify touched pages before final delivery.

### 7. Multi-Episode Series Mode (`整套课程分单元连续装帧工作流`)

When producing a multi-part course series across several units:
- **Lock Interior Reading Grid Across the Entire Series**: Keep the approved V3
  Airy C3-B reading grid (`10pt` prose, `140mm` / 36–38 chars/line, `1.86`
  line-height, `.talk-points` spoken layering, signpost bolding, `8.8pt`
  wide single-column archive cards) **100% consistent** across every volume so
  readers never pay a typography switching cost.
- **Unit-Level Visual Continuity × Sub-Theme Motif Evolution (`大单元定风格宇宙，子主题换元素组合`)**:
  - **When entering a new major topic or unit**, run
    **Gate 1** with zero stylistic restrictions—let the image model freely propose
    3 distinct artistic universes and let the user choose one to anchor that unit
    (plus its matching `:root` brand/accent palette).
  - **Within the same multi-part topic**, maintain **strict visual continuity**—same artistic
    medium, camera/lighting language, and sister palette—while evolving the
    composition progressively across parts (e.g., spatial progression, time-of-day
    light shift, or narrative motif transformation) so adjacent volumes read like
    a curated multi-panel series.
  - **Across sub-topics inside one unit**, keep the **same
    overarching artistic style/medium** so the thinker's volumes cohere on the
    shelf, while **switching the core visual motifs/elements** to fit each
    sub-topic and giving each sub-topic its own internal visual progression.
- **Always Fresh Content Visuals**: Every episode still gets its own verified
  high-precision chalkboard plates and bespoke inline SVG mechanism diagrams.

### 8. Final Delivery Formatting

- Link the finished issue and manuscript using links supported by the current
  workspace. Include representative PNG previews and identify the actual PDF
  filename if the renderer used a fallback version number.
