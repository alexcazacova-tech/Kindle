# Coloring-book publishing: research (KDP, fully local)

Note: Instagram reel not readable from here. Research is general. Paste reel caption/claims if specific ones need checking.

## Verdict
Viable but crowded. Generic books lose. Winners = micro-niche + series + quality + volume + non-Amazon channels. Income claims online are mostly affiliate/tool-vendor marketing: treat as unverified.

## Economics (KDP paperback, Amazon.com)
- Royalty 60% at >= $9.99, 50% below, minus print cost.
- 8.5x11 example: ~$3.15 net at $9.99; ~$0.66 at $6.99 (thin). Price >= $9.99 (median price is $9.99).
- Realistic: 10-15 focused books -> ~$150-600/mo; 30+ books in 2-3 niches -> four figures. Single-title $500-5k/mo claims = outliers.
- Ads on low-margin coloring books often don't pay -> organic niche SEO + series + off-Amazon traffic.

## Niches reported working (verify with BSR)
- Bold & Easy (seniors, $8.99-12.99), seasonal (Christmas/advent/Halloween), kids animals/dinos/vehicles, fantasy, adult-humor/swear, hobby/profession-themed, therapy/mindfulness, cultural/regional, "for [specific person]" gift books.
- Avoid: generic mandalas, generic animals (avg BSR ~287k).
- Method: search KDP autocomplete -> check top 10 results: BSR <100k, few reviews (<100), weak covers/duplicates = open niche.

## Rules / risks (verify at kdp.amazon.com content guidelines)
- AI-generated images/text MUST be disclosed in upload dashboard (private, not shown to buyers). AI-assisted (you made it, AI refined) does not.
- Non-AI algorithmic content (puzzle generators) generally not "AI-generated".
- Rejection risk: duplicate/near-identical content, too few pages, low quality. Mass-produced samey books = main ban risk.
- Reported title cap (~2/week per format, unconfirmed): check.
- Never use trademarked characters/brands/celebrity names in titles/keywords/art.
- Account strikes can kill whole catalog: don't spam.

## Local pipeline (free)
1. Niche + prompt list: local LLM (Ollama/qwen3) generates 40-60 distinct page ideas per book, no repeats.
2. Image: ComfyUI + FLUX.1-dev/SDXL + coloring-book LoRA (Civitai/HF "Coloring Book Flux", trigger "coloring book page", strength 0.7-0.9). Own LoRA trained on 30-100 curated pages = unique style = differentiation.
3. Line cleanup: threshold to pure B/W, remove grey fills/shading, thicken lines (OpenCV), delete stray dots; reject pages with closed/black blobs or tiny cells.
4. Upscale to 300 DPI (8.5x11 + bleed): Real-ESRGAN / UltimateSD upscale; optional vectorize (potrace / vtracer) for crisp lines.
5. QA: automated (white ratio, line thickness, edge margin) + human skim. Anatomy/hands errors = bad reviews.
6. Layout: Python (reportlab/Pillow) -> interior PDF: single-sided pages, black back page to stop bleed-through, "this book belongs to" page, 8.5x11, margins, page count 50-100.
7. Cover: local gen + title/typography; KDP cover calculator for spine; 2-3 cover variants.
8. Listing: title+subtitle keywords, 7 keyword slots, 5-6 bullets, category x2, price $9.99+. Local LLM drafts, human edits.
9. Upload manually; disclose AI.

## Beat-competition levers
- Fewer, better pages (consistent line weight, no errors) vs bulk junk.
- Series with brand (Vol 1-10) -> cross-sell, "also bought".
- Large-print/bold variants of every theme (same art, new SKU: different book, check duplicate rule: change content, not just trim).
- Bundles (Vol 1-3 box set), spiral/hardcover where margin allows.
- Seasonal calendar: publish Christmas by early Sep, Halloween by Aug.
- Custom/personalized gift niches.

## Workarounds / extra channels (same assets, more income)
- Etsy: printable PDF coloring pages (~100% margin, no print cost).
- Gumroad/Payhip printable bundles; Pinterest + TikTok/IG time-lapse coloring clips -> traffic.
- Other POD: Lulu, IngramSpark, Barnes&Noble Press, Draft2Digital print (wide distribution, no Amazon lock-in).
- Lead magnet: free sample pages -> email list -> launch buyers (reviews fast).
- Activity books (mazes, dot-to-dot from local scripts: deterministic, not AI) mixed with coloring.
- Same art -> stickers, wall art, kids apps, digital planners.

## Licensing check
- FLUX.1-dev: weights non-commercial license; outputs generally commercial-OK per BFL terms, but read current license. FLUX.1-schnell (Apache-2.0) / SDXL (OpenRAIL++) safest. Check each LoRA's license on Civitai/HF.

## Launch plan
- Wk1: pick 3 niches (data), build pipeline, test 1 book.
- Wk2-3: 3 books (one per niche), 2 cover variants.
- Wk4+: watch BSR/sales; double down on best niche; 1 book/week series; Etsy mirror.
- Kill rule: niche <1 sale/day after 60 days -> stop.

## Sources
- https://book-business-kdp-amazon.com/en/blog/are-coloring-books-profitable-on-kdp/
- https://www.midastools.co/blog/kdp-coloring-book-royalties-2026
- https://inkchamps.com/blog/best-niches-for-coloring-books-amazon-kdp-2026/
- https://kdpbuilder.com/blog/kdp-ai-disclosure-rules
- https://www.inkfluenceai.com/blog/low-content-books-kdp-2026
- https://huggingface.co/renderartist/coloringbookflux
- https://huggingface.co/prithivMLmods/Coloring-Book-Flux-LoRA
