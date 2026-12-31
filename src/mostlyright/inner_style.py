"""The style that the pages around the main page add to that of the main page.

It holds the layouts that `site` writes; `page.document` puts it after the shared style.
"""

from __future__ import annotations

INNER_STYLE = """
/* ================================================================================================
   The pages around the main page: their layouts.  These rules come after the shared style of
   the site and use its colours, typefaces and frames.  Nothing here moves: no transition, no
   animation.
   ================================================================================================ */

/* ---- 1. Shared: the band of an inner page, parts with their heading in the margin ---- */

.inner .band>.wrap{padding-top:1.75rem;padding-bottom:2.5rem}

.guide.inner main{padding-bottom:5rem}

.part{display:grid;grid-template-columns:minmax(0,18.5rem) minmax(0,1fr);column-gap:3.5rem;
  row-gap:1.5rem;padding:2.25rem 0 2.75rem;border-top:2px solid var(--rule)}

.guide main>.part:first-child{border-top:0}

.part-head{grid-column:1;align-self:start;min-width:0}

.guide .part-head h2{font:800 1.625rem/1.15 var(--display);letter-spacing:-.005em;margin:0;
  text-wrap:balance}

.guide .part-head p{font:.9375rem/1.5 var(--sans);color:var(--ink-2);margin:.625rem 0 0;
  text-wrap:pretty}

.part-body{grid-column:2;min-width:0}

.part-wide{grid-column:1 / -1;min-width:0}

.guide .part-body>:first-child,.guide .part-wide>:first-child{margin-top:0}

.guide .part-body>:last-child{margin-bottom:0}

.guide .part-body h3{font:800 1.1875rem/1.3 var(--display);margin:2.25rem 0 .5rem}

.guide .part-body p{margin:0 0 .875rem}
.guide .part-body p a{overflow-wrap:anywhere}

.guide .part-body figure{margin-top:0}

.guide .part-body p.by-type{margin-top:1.75rem}

@media (min-width:62.0625rem){
  /* A heading stays in view beside the text of its part.  Over a wide table that follows
     below the text it would slide, so there it stays in its place. */
  .part:not(:has(>.part-wide))>.part-head{position:sticky;top:1.5rem}
  .has-bar .part:not(:has(>.part-wide))>.part-head{top:4.75rem}
}

@media (max-width:62rem){
  .part{grid-template-columns:minmax(0,1fr);row-gap:1rem;padding:1.75rem 0 2.25rem}
  .part-body,.part-head{grid-column:1}
}

/* The list of the parts of a long page.  It stays at the top of a wide window. */

.onpage{background:var(--surface);border-bottom:1px solid var(--hairline)}

.onpage .wrap{display:flex;flex-wrap:wrap;align-items:baseline;gap:.125rem 1.5rem;
  padding-top:.7rem;padding-bottom:.7rem}

.guide .onpage-label{font:600 .875rem/1.7 var(--sans);color:var(--ink-2);margin:0;max-width:none}

.onpage ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:.125rem 1.5rem;
  font:.9375rem/1.7 var(--sans)}

.guide .onpage li{max-width:none}

.onpage a{text-decoration-color:var(--ink-2);text-underline-offset:.3em}

.onpage a:hover{text-decoration-color:currentColor}

@media (min-width:62.0625rem){
  .onpage{position:sticky;top:0;z-index:4}
  /* The bar can stand in two rows: a heading that a link leads to stays clear of it. */
  .has-bar [id]{scroll-margin-top:5.75rem}
}

/* ---- 2. The page of a subject ---- */

.subject-hero{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,36.5rem);
  gap:2.25rem 3.25rem;align-items:start}

.subject-title{display:flex;align-items:center;justify-content:space-between;gap:1rem;
  margin:0 0 .875rem}

.guide .subject-title h1{margin:0;flex-shrink:1000}

@media (max-width:62rem){
  .subject-hero{grid-template-columns:minmax(0,1fr)}
}

.guide .subject-hero .lead{font-size:1.25rem}

.subject-hero>:only-child{grid-column:1 / -1}

/* The drawing gives way to a long name, and on the narrowest phones there is no room for it. */
.guide .art.hero-art{display:block;flex:0 1 auto;min-width:0;width:7.5rem;height:4rem;margin:0;
  order:0}

@media (max-width:62rem){
  .guide .art.hero-art{width:5.625rem;height:3rem}
}

@media (max-width:21.5rem){
  .guide .art.hero-art{display:none}
}

.guide .subject-hero .topics{margin:0 0 .875rem}

.guide .go{position:relative;max-width:34rem;margin:1.375rem 0 1.375rem;padding:.875rem 1.125rem;
  background:var(--accent);color:var(--accent-ink);border:2px solid var(--rule);
  border-radius:.75rem;font:1.0625rem/1.45 var(--sans)}

.go a{font-weight:700;text-underline-offset:.2em}

.go a::after{content:"";position:absolute;inset:0;border-radius:.625rem}

.go:hover{box-shadow:inset 0 -8rem rgba(27,37,64,.08)}

/* The whole box is the link, so the whole box shows the focus.  A browser that does not know
   :has() keeps the outline of the link itself. */
.go:has(a:focus-visible){outline:2px solid var(--ink);outline-offset:3px}

.go:has(a:focus-visible) a{outline:none}

.board{background:var(--surface);border:2px solid var(--rule);border-radius:1.125rem;
  padding:1.25rem 1.25rem .5rem;min-width:0}

.guide .board h2.card-head{font:800 1.375rem/1.2 var(--display);margin:0 0 .625rem}

.board .card-scroll{margin:0;overflow:visible}

/* The table of one subject, one line for each run */
.guide .card-one{width:100%;min-width:0;border-bottom:0}

.guide .board .card-one{border-top:0}
.guide .board .found-note{margin-bottom:.75rem}
.guide .part-body .found-note{margin-top:.875rem}

.guide .card-one thead{position:absolute;width:1px;height:1px;overflow:hidden;
  clip-path:inset(50%);white-space:nowrap}

.guide .card-one tbody th{font:600 .9375rem/1.3 var(--sans);padding:.6rem 1rem .6rem 0;
  min-width:0;max-width:none;vertical-align:middle;border-bottom:1px solid var(--hairline)}

/* The share of wrong answers stays under the large figure, as the note to the table says;
   the mark stands beside the two, so a run takes two lines and not three. */
.guide .card-one tbody td{position:relative;min-width:0;width:16.5rem;
  padding:.5rem 8.5rem .5rem .75rem;vertical-align:middle;border-left:0;
  border-bottom:1px solid var(--hairline)}

.guide .card-one tbody td.measuring{padding-right:.75rem}

.guide .card-one tbody tr:last-child th,.guide .card-one tbody tr:last-child td{border-bottom:0}

.guide .card-one .score{display:block;font-size:1.0625rem}

.guide .card-one .cell-note{display:block;margin:.1rem 0 0}

.guide .part-body .card-one tbody td{width:19rem}

.guide .card-one .mark{position:absolute;right:.75rem;top:50%;transform:translateY(-50%);
  display:inline-flex;margin:0}

.guide .card-one .bar{display:inline-block;width:5rem;margin:0 .75rem 0 0;vertical-align:middle}

.guide .card-one .cell-state{display:inline}

@media (max-width:40rem){
  .guide .card-one tbody tr{padding:.6rem 0 .55rem;border-bottom:1px solid var(--hairline)}
  .guide .card-one tbody tr:last-child{border-bottom:0}
  .guide .card-one tbody th{padding:0 0 .2rem;border:0}
  .guide .card-one tbody td,.guide .card-one tbody td.idle{display:block;width:auto;
    padding:.3rem 8.5rem .3rem .5rem;border:0}
  .guide .card-one tbody td.idle{padding-left:0}
  .guide .part-body .card-one tbody td{width:auto}
}

/* The notes to the marks of the table, in columns under the band */
.guide .legend.notes{columns:2 24rem;column-gap:3.5rem;max-width:none;margin:1.75rem 0 2.25rem}

.guide .legend.notes li{break-inside:avoid;margin:0 0 .625rem}

/* The table of counts: every outcome of every run */
.guide .tally{width:100%}

.guide .tally tbody th{min-width:12rem}

/* Other subjects: small tiles with the drawing of each subject */
.mini{list-style:none;margin:0;padding:0;display:grid;
  grid-template-columns:repeat(auto-fill,minmax(min(15.5rem,100%),1fr));gap:.875rem}

.mini+.mini{margin-top:.875rem}

.guide .mini li{max-width:none}

.mini a{display:grid;grid-template-columns:4.25rem minmax(0,1fr);align-items:center;
  column-gap:.875rem;height:100%;padding:.75rem 1rem;border:2px solid var(--rule);
  border-radius:.875rem;background:var(--surface);text-decoration:none}

.mini a:hover{background:var(--accent-wash)}

.guide .mini .art{grid-row:1 / span 2;width:4.25rem;height:2.27rem;stroke-width:2.6}

.mini .pick-name{grid-column:2;font:800 1.0625rem/1.25 var(--display)}

.mini .pick-state{grid-column:2;font:.8125rem/1.35 var(--sans);color:var(--ink-2);
  white-space:normal}

/* ---- 3. A question on a sheet: the practice pages and the page of one question ---- */

.band.top{border-bottom:0;background:none}

.guide main.desk{max-width:none;padding:0;background-color:var(--band);
  background-image:linear-gradient(var(--grid) 1px,transparent 1px),
    linear-gradient(90deg,var(--grid) 1px,transparent 1px);
  background-size:1.5rem 1.5rem}

.desk-grid{display:grid;grid-template-columns:minmax(0,20.5rem) minmax(0,1fr);
  column-gap:3.5rem;row-gap:1.5rem;align-items:start;padding-top:2.25rem;padding-bottom:5rem}

.guide .desk-text h1{font-size:clamp(1.875rem,3vw,2.5rem);max-width:none}

.k-question .desk-grid{grid-template-columns:minmax(0,22.5rem) minmax(0,1fr);column-gap:3rem;
  grid-template-rows:auto 1fr}

.guide .desk-text h1.day-title{font-size:clamp(1.75rem,2.5vw,2.0625rem);margin-bottom:0}

.guide .desk-text .lead{font-size:1.125rem;line-height:1.5}

.guide .desk-text .so-far{margin-top:1.25rem}

.pile,.sheet-one{background:var(--surface);border:2px solid var(--rule);border-radius:1.125rem;
  padding:1.375rem 1.875rem 1.5rem;min-width:0}

.guide .pile{max-width:none;margin:0 .75rem .75rem 0;
  box-shadow:.375rem .375rem 0 -2px var(--surface),.375rem .375rem 0 0 var(--rule),
    .75rem .75rem 0 -2px var(--surface),.75rem .75rem 0 0 var(--rule)}

.guide .sheet-one{max-width:none;margin:0;grid-row:1 / span 2;grid-column:2}

.pile .practice-bar{align-items:center;padding:0 0 1rem;margin:0 0 1.25rem}

.guide .pile .practice-position{display:inline-flex;align-items:center;min-height:1.875rem;
  padding:0 .75rem;border-radius:999px;background:var(--accent);color:var(--accent-ink);
  font:700 .9375rem/1.4 var(--sans)}

.guide .pile .practice-position:empty{display:none}

.pile .practice-only{color:var(--ink-2);align-items:center}

.pile .practice-only input{width:1.125rem;height:1.125rem;margin:0;accent-color:var(--ink)}

.guide .pile .practice-item h2{font:800 1.625rem/1.2 var(--display);margin:0 0 .25rem}

.pile .practice-item+.practice-item{border-top:2px solid var(--rule);padding-top:2rem}

.pile.practising .practice-item+.practice-item{border-top:0;padding-top:0}

.pile .exercise,.sheet-one .exercise{background:none;border:0;border-radius:0;padding:.375rem 0;
  margin:-.375rem 0 .75rem;font-size:1.3125rem;line-height:1.7}

.pile .picture,.sheet-one .picture{margin:.25rem 0 1rem}

.pile .try,.sheet-one .try{border-top:1px solid var(--hairline);padding:1.125rem 0 0;
  margin:0 0 1.375rem}

.pile .reveal,.sheet-one .reveal{border-top:1px solid var(--hairline)}

.guide .pile .practice-steps{justify-content:space-between;margin:1.375rem 0 0;max-width:none}

.guide .pile .practice-next{background:var(--accent);border-color:var(--rule);
  color:var(--accent-ink);padding:.5rem 1.625rem}

.guide .pile .practice-next:hover{background:var(--accent);border-color:var(--rule);
  box-shadow:inset 0 -4rem rgba(27,37,64,.08)}

.guide .sheet-one .sheet-head{margin:0 0 1rem;padding:0 0 .875rem;max-width:none;
  border-bottom:1px solid var(--hairline);font-size:.9375rem;color:var(--ink-2);
  display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:.25rem 1.5rem}

.guide .sheet-one .sheet-topic{font:700 1.0625rem/1.3 var(--sans);color:var(--ink)}

.sheet-one .sheet-head .qid{display:inline}

.guide .sheet-one .sheet-marks{margin:0 0 1rem}

.guide .sheet-one .sheet-marks p{margin:0;max-width:none}

.guide .sheet-one .today-try{margin:0 0 1.125rem}

.guide .sheet-one .practice-link{margin:1.375rem 0 0}

/* The pages with all the questions: a list for each type, and the tables that lead there */

.guide .listed-link{font:600 .9375rem/1.5 var(--sans);margin:0 0 1rem}

.listed-go{display:flex;flex-wrap:wrap;gap:.875rem;margin:1.375rem 0 0}

.listed-go a.button{min-height:3rem;font-size:1rem}

.listed{margin:0;padding:0 0 0 2.25rem}

.guide .listed>li{max-width:none;padding:0 0 1.125rem;margin:0 0 1.125rem;
  border-bottom:1px solid var(--hairline)}

.listed>li::marker{font:600 .9375rem/1 var(--sans);color:var(--ink-2)}

.guide .listed>li:last-child{border-bottom:0;margin-bottom:0}

.listed .exercise{background:none;border:0;border-radius:0;padding:.375rem 0;margin:-.375rem 0 0;
  font-size:1.125rem;line-height:1.7}

.guide .listed .practice-note{margin:0 0 .25rem}

.listed .reveal{border:0}

.listed .reveal>summary{font-size:.9375rem;padding:.375rem 0}

.guide .listed .reveal-body{padding:0}

.guide .listed .listed-links{display:flex;flex-wrap:wrap;gap:.25rem 1.25rem;margin:.25rem 0 0;
  font:.9375rem/1.6 var(--sans)}

.guide .types td.text{max-width:none}

.guide .types td.text ul{display:flex;flex-wrap:wrap;gap:.25rem 1.25rem}

.guide .types tbody th{min-width:9rem}

.desk .side{grid-column:1;margin:0}

.desk .side-part:last-child{margin-bottom:0}

@media (max-width:62rem){
  .desk-grid,.k-question .desk-grid{grid-template-columns:minmax(0,1fr);padding-top:1.5rem;
    padding-bottom:3.5rem}
  .guide .sheet-one{grid-row:auto;grid-column:1}
  .desk .side{margin-top:1.5rem;max-width:none}
}

@media (max-width:40rem){
  .pile,.sheet-one{padding:1.125rem 1.125rem 1.25rem;border-radius:1rem}
  .guide .pile{margin:0 .5rem .5rem 0;
    box-shadow:.25rem .25rem 0 -2px var(--surface),.25rem .25rem 0 0 var(--rule),
      .5rem .5rem 0 -2px var(--surface),.5rem .5rem 0 0 var(--rule)}
  .pile .exercise,.sheet-one .exercise{font-size:1.125rem}
  .pile .practice-steps button{flex:1 1 0;padding-left:.5rem;padding-right:.5rem}
  .guide .sheet-one a.button{min-height:3rem;padding:.5rem 1rem;font-size:1rem}
}

/* ---- 4. The lists of past questions: one line for each day ---- */

.diary{list-style:none;margin:0;padding:0}

.guide .diary li{position:relative;display:grid;grid-template-columns:9.5rem minmax(0,1fr);
  column-gap:1.25rem;align-items:baseline;padding:.8rem .75rem;margin:0 -.75rem;
  border-top:1px solid var(--hairline);max-width:none}

.guide .diary li:last-child{border-bottom:1px solid var(--hairline)}

.diary li:hover{background:var(--accent-wash)}

.diary time{font:600 .875rem/1.3 var(--sans);color:var(--ink-2);white-space:nowrap}

.diary .day{font:800 1.75rem/1 var(--display);color:var(--ink);margin-right:.2rem}

.diary a{font:700 1.1875rem/1.3 var(--display);text-decoration:none}

.diary a::after{content:"";position:absolute;inset:0}

.diary li:hover a,.diary a:focus-visible{text-decoration:underline;text-decoration-thickness:2px;
  text-underline-offset:.2em}

.diary .qid{grid-column:2;margin-top:.125rem}

@media (max-width:40rem){
  .guide .diary li{grid-template-columns:minmax(0,1fr);row-gap:.25rem}
  .diary .qid{grid-column:1}
}

/* ---- 5. Pages of text: Method, About, How to use it, Cite, Data ---- */

.guide .band .built{font-size:.9375rem;color:var(--ink-2);max-width:40rem;margin:1rem 0 0}

.rules{margin:0;padding:0;list-style:none}

.guide .rules>li{padding:.75rem 0;border-top:1px solid var(--hairline);max-width:40rem}

.guide .rules>li:first-child{border-top:0;padding-top:0}

.guide .part-body h3.rule-group{font:800 1.1875rem/1.3 var(--display);margin:2.25rem 0 .375rem;
  padding:.625rem 0 0;border-top:1px solid var(--rule);max-width:40rem}

.guide .part-body>h3.rule-group:first-child{margin-top:0;border-top:0;padding-top:0}

.guide .rule-group+.rules>li:first-child{padding-top:.25rem}

/* What changed: the day is written once */
.log{list-style:none;margin:0;padding:0}

.guide .log li{display:grid;grid-template-columns:9.5rem minmax(0,40rem);column-gap:1.25rem;
  padding:.75rem 0;border-top:1px solid var(--hairline);max-width:none}

.guide .log li.same-day{border-top-style:dashed}

.log time{font:600 .875rem/1.75 var(--sans);color:var(--ink-2);white-space:nowrap}

.log li.same-day time{position:absolute;width:1px;height:1px;overflow:hidden;
  clip-path:inset(50%);white-space:nowrap}

.log li>span{grid-column:2}

@media (max-width:40rem){
  .guide .log li{grid-template-columns:minmax(0,1fr)}
  .log li>span{grid-column:1}
}

.guide .versions{width:100%}

/* What comes next */
.next-steps{list-style:none;margin:0 0 1rem;padding:0}

.guide .next-steps li{padding:.7rem 0;border-top:1px solid var(--hairline)}

.guide .next-steps li:last-child{border-bottom:1px solid var(--hairline)}

/* How to use it: one frame for the student, one for the teacher */
.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1.25rem;align-items:start;
  margin:2.5rem 0 3rem}

.reader{border:2px solid var(--rule);border-radius:1rem;padding:1.5rem 1.75rem .75rem;min-width:0}

.guide .reader h2{font:800 1.625rem/1.2 var(--display);margin:0 0 .5rem}

.advice{list-style:none;margin:0;padding:0}

.guide .advice li{max-width:none;padding:.75rem 0;border-top:1px solid var(--hairline)}

.guide .advice li:first-child{border-top:0}

@media (max-width:62rem){.two{grid-template-columns:minmax(0,1fr)}}

@media (max-width:40rem){.reader{padding:1.125rem 1.125rem .5rem}}

.steps{list-style:none;counter-reset:step;margin:0;padding:0}

.guide .steps>li{counter-increment:step;position:relative;padding:.2rem 0 1.5rem 3.5rem;
  max-width:43.5rem;min-height:3.25rem}

.steps>li::before{content:counter(step);position:absolute;left:0;top:0;width:2.375rem;
  height:2.375rem;display:flex;align-items:center;justify-content:center;border-radius:50%;
  background:var(--accent);color:var(--accent-ink);border:2px solid var(--rule);
  font:800 1.1875rem/1 var(--display)}

.guide .part-body pre.prompt-words{margin-top:0}

.guide .steps pre.prompt-words{margin-top:.625rem}

/* Cite: the words to copy stand in a frame */
.guide .quote{border:2px solid var(--rule);border-radius:.875rem;padding:1rem 1.25rem;
  margin:0 0 .75rem;max-width:40rem;font-size:1.0625rem}

.guide .quote+button,.guide .bibtex pre+button{margin:0 0 .75rem}

.guide .part-body .bibtex{max-width:40rem;margin-bottom:0}

/* Data: the files as tiles in the band */
.guide .band h2.files-title{font:800 1.25rem/1.2 var(--display);margin:1.75rem 0 .75rem}

.files-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(14.5rem,100%),1fr));
  gap:1rem;margin:0}

@media (min-width:62.0625rem){
  .files-grid{grid-template-columns:repeat(3,minmax(0,1fr)) minmax(0,1.9fr)}
  /* The fifth tile has the longest text: a row of its own. */
  .files-grid:has(>:nth-child(5)){grid-template-columns:repeat(4,minmax(0,1fr))}
  .files-grid>:nth-child(5){grid-column:1 / -1}
}

.files-grid>div{position:relative;display:flex;flex-direction:column;gap:.375rem;
  padding:1.125rem 1.25rem;border:2px solid var(--rule);border-radius:1rem;
  background:var(--surface)}

.files-grid>div:hover{background:var(--accent-wash)}

.guide .files-grid dt{font:800 1.25rem/1.2 var(--display);padding:0;border:0}

.files-grid dt a{text-decoration:none}

.files-grid dt a::after{content:"";position:absolute;inset:0;border-radius:.875rem}

.files-grid div:hover dt a,.files-grid dt a:focus-visible{text-decoration:underline;
  text-decoration-thickness:2px;text-underline-offset:.2em}

.guide .files-grid dd{margin:0;padding:0;border:0;font:.9375rem/1.45 var(--sans);
  color:var(--ink-2);max-width:none}

.guide .runs-name{font:700 1rem/1.4 var(--sans);margin:2.25rem 0 0;max-width:none}

.guide .runs{width:100%;table-layout:fixed}

.guide .runs th,.guide .runs td{white-space:normal;overflow-wrap:anywhere;padding:.5rem .5rem}

.guide .runs th:first-child,.guide .runs td:first-child{padding-left:0}

.guide .runs tbody th{min-width:0}

.guide .runs td.num{white-space:nowrap}

.guide .runs td.file{min-width:0;font-size:.8125rem}

.runs .c-model{width:17%}

.runs .c-run{width:11%}

.runs .c-settings{width:18%}

.runs .c-num{width:7.75%}

.runs .c-log{width:23%}

.runs.no-settings .c-model{width:20%}

.runs.no-settings .c-run{width:15%}

.runs.no-settings .c-num{width:9%}

.runs.no-settings .c-log{width:29%}

.part-wide>details{margin-top:1.5rem}

@media (max-width:62rem) and (min-width:48.0625rem){
  .guide .runs{table-layout:auto;min-width:60rem}
}

@media (max-width:48rem){
  .guide .runs{table-layout:auto}
  .runs .c-model,.runs .c-run,.runs .c-settings,.runs .c-num,.runs .c-log{width:auto}
  .guide .runs td.num{white-space:normal}
}

/* Tables on a phone.  Last in the file, so that no rule of a single table undoes it:
   the table of counts keeps its first column in view, the tables of runs and of versions
   become a list with the heading of the column before each value. */
@media screen and (max-width:48rem){
  .guide .tally tbody th,.guide .tally thead th:first-child{position:sticky;left:0;z-index:1;
    background:var(--surface);min-width:8.75rem;max-width:8.75rem;
    box-shadow:1px 0 0 var(--hairline)}
  .guide .tally th,.guide .tally td{padding:.45rem .5rem}
  .scroll.stacks{overflow:visible}
  .guide .runs thead,.guide .versions thead{position:absolute;width:1px;
    height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
  .guide .runs,.guide .runs tbody,.guide .runs tr,.guide .runs th,.guide .runs td,
  .guide .versions,.guide .versions tbody,.guide .versions tr,.guide .versions th,
  .guide .versions td{display:block}
  .guide .runs tr,.guide .versions tr{padding:.75rem 0;border-bottom:1px solid var(--hairline)}
  .guide .runs tbody tr:hover,.guide .versions tbody tr:hover{background:none}
  .guide .runs tbody th,.guide .versions tbody th{border:0;padding:0 0 .3rem;min-width:0;
    font-weight:600}
  .guide .runs td,.guide .versions td{display:block;position:relative;border:0;
    padding:.15rem 0 .15rem 6.75rem;min-width:0;max-width:none;width:auto;text-align:left;
    white-space:normal;overflow-wrap:anywhere}
  .guide .runs td::before,.guide .versions td::before{content:attr(data-label);
    position:absolute;left:0;top:.2rem;width:6.25rem;font-size:.8125rem;line-height:1.5;
    color:var(--ink-2)}
  .guide .versions td{padding:.3rem 0 .15rem}
  .guide .versions td::before{position:static;display:block;width:auto}
  .guide .runs td.num{display:inline-block;width:49%;vertical-align:top;padding:.25rem 0;
    white-space:nowrap;overflow-wrap:normal}
  .guide .runs td.num::before{position:static;display:block;width:auto;line-height:1.3}
}

/* On paper: no bar of links, no head that stays in view, and less room between the parts. */
@media print{
  .onpage,.guide .go,.listed-go,.listed-links{display:none}
  .part-head,.guide .tally :is(th,td){position:static}
  .listed>li{break-inside:avoid}
}

@media print and (max-width:50rem){
  .part{padding:1rem 0 1.25rem}
  .desk-grid,.k-question .desk-grid{padding-top:1rem;padding-bottom:0}
  .desk .side{margin-top:1rem}
  .guide .pile,.guide .sheet-one{padding-bottom:.75rem}
  .guide.inner main{padding-bottom:1rem}
  .side-part{margin-bottom:1.25rem}
}
"""  # ruff: ignore[line-too-long]

#: The list of the questions that readers sent in, on its page alone: a question has its
#: number in place of the day, its text and the marks of its answers.
READERS_STYLE = """
.diary .no{font:600 .875rem/1.3 var(--sans);color:var(--ink-2);white-space:nowrap}

.diary .no .day{margin:0 0 0 .3rem}

.diary .words{grid-column:2;margin-top:.25rem;font-size:1rem}

.diary .marks{grid-column:2;margin-top:.625rem}

@media (max-width:40rem){.diary .words,.diary .marks{grid-column:1}}
"""

#: The page of a withdrawn question: the reason is written by hand and can hold a long address.
WITHDRAWN_STYLE = """
.guide .withdrawn{overflow-wrap:anywhere}
"""

#: The batches of those questions on the Data page: the long name of a log breaks on a phone.
BATCH_STYLE = """
.guide .batch code{overflow-wrap:anywhere}
"""


#: One of several choices, as a row of pills: on the pages "Check an answer" and "Prepare
#: your exercises".
PILLS_STYLE = """
.verify-choice{display:flex;flex-wrap:wrap;gap:.5rem}
.verify-choice label{position:relative;display:inline-flex;align-items:center;
  min-height:2.75rem;padding:.375rem 1rem;border:2px solid var(--rule);border-radius:999px;
  font:600 .9375rem/1.2 var(--sans);cursor:pointer;background:var(--surface)}
.verify-choice input{position:absolute;opacity:0;width:1px;height:1px;margin:0}
.verify-choice label:hover{background:var(--accent-wash)}
.verify-choice label:has(input:checked){background:var(--accent);color:var(--accent-ink)}
.verify-choice label:has(input:focus-visible){outline:2px solid var(--ink);outline-offset:3px}
@media (forced-colors:active){
  .verify-choice label:has(input:checked){forced-color-adjust:none}
}
"""

#: The style of the page "Check an answer": a sheet with the exercise, and under it what
#: the check found.
VERIFY_STYLE = """
.verify-sheet{background:var(--surface);border:2px solid var(--rule);border-radius:1.125rem;
  padding:1.75rem 2rem 2rem;max-width:52rem;margin:2.5rem 0 3rem}
.verify-kinds{border:0;margin:0 0 1.75rem;padding:0;min-width:0}
.verify-kinds legend{font:600 .9375rem/1.4 var(--sans);padding:0;margin:0 0 .625rem}
.guide .verify-ask{font:800 1.625rem/1.2 var(--display);margin:0 0 1.25rem;max-width:none}
.verify-fields{display:grid;grid-template-columns:minmax(0,9rem) minmax(0,1fr);
  gap:1.125rem 1.25rem}
.verify-field{min-width:0}
.verify-wide,.verify-fields .verify-ask{grid-column:1 / -1}
.verify-field label{display:block;font:600 .9375rem/1.4 var(--sans);margin:0 0 .375rem}
.verify-field input{box-sizing:border-box;width:100%;min-height:3rem;margin:0;color:var(--ink);
  background:var(--surface);
  font:1.0625rem/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  border:2px solid var(--rule);border-radius:.625rem;padding:.5rem .875rem}
.guide .verify-as{font:.8125rem/1.45 var(--sans);color:var(--ink-2);margin:.375rem 0 0;
  max-width:none}
.guide .verify-sheet code,.guide .verify-notes code{
  font:.9375em/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.verify-actions{display:flex;flex-wrap:wrap;gap:.625rem;margin:1.5rem 0 0}
.guide .verify-actions button[type=submit]{background:var(--ink);border-color:var(--ink);
  color:var(--surface);padding:.5rem 1.75rem}
.guide .verify-actions button[type=submit]:hover{background:var(--ink-2);
  border-color:var(--ink-2)}
.verify-result{margin:1.5rem 0 0;padding:1.125rem 1.25rem 1.25rem;border-radius:.875rem;
  border:2px solid var(--rule)}
.verify-result:empty{display:none}
.guide .verify-result p{font:1rem/1.5 var(--sans);margin:.5rem 0 0;max-width:none;
  overflow-wrap:anywhere}
.guide .verify-result .verify-head{font:800 1.375rem/1.25 var(--display);margin:0}
.verify-right{background:var(--good-wash)}
.verify-right .verify-head{color:var(--good)}
.verify-wrong{background:var(--critical-wash)}
.verify-wrong .verify-head{color:var(--critical-ink)}
.verify-unsure{background:var(--accent-wash)}
.verify-plain{background:var(--wash)}
.verify-read{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:.375rem 1rem;
  margin:1rem 0 0;padding:.875rem 0 0;border-top:1px solid var(--axis)}
.verify-read dt{font:.8125rem/1.7 var(--sans);color:var(--ink-2)}
.verify-read dd{margin:0;min-width:0;overflow-wrap:anywhere}
.guide .verify-private,.guide .verify-off{font:.8125rem/1.45 var(--sans);color:var(--ink-2);
  margin:1.25rem 0 0;max-width:none}
.guide .verify-off{font-size:1rem;color:var(--ink);margin:0}
.guide .verify-notes{list-style:none;margin:0;padding:0}
.guide .verify-notes>li{padding:.75rem 0;border-top:1px solid var(--hairline);max-width:40rem}
.guide .verify-notes>li:first-child{border-top:0;padding-top:0}
@media (max-width:40rem){
  .verify-sheet{padding:1.25rem 1.125rem 1.5rem;margin:1.5rem 0 2rem}
  .guide .verify-ask{font-size:1.375rem}
  .verify-fields{grid-template-columns:minmax(0,1fr)}
  .verify-narrow input{max-width:9rem}
  .verify-read{grid-template-columns:minmax(0,1fr);gap:0}
  .verify-read dd{margin:0 0 .5rem}
  .verify-actions button{flex:1 1 auto}
}
"""

#: The page In brief: the table of what the guide has measured, and the whole page on paper,
#: where it takes about two sheets.
BRIEF_STYLE = """
.k-brief .part-body a{overflow-wrap:anywhere}

.guide .measured .asks{display:block;font-weight:400;color:var(--ink-2)}

.guide .measured tbody th{min-width:13rem}

.guide .measured td.text{min-width:0;max-width:none}

@media screen and (max-width:48rem){
  .guide .measured .asks{margin-top:.125rem}
  .guide .measured td.num{display:inline-block;width:49%;vertical-align:top;padding:.25rem 0}
}

@page{margin:10mm 12mm}

@media print{
  :root{font-size:8.75pt}
  .guide.k-brief{--ink:#000;--ink-2:#444;--hairline:#bbb;--axis:#777;--rule:#000;font-size:1.03rem;
    line-height:1.3}
  .k-brief .masthead .top{padding:0 0 .5rem}
  .k-brief .wrap,.guide.k-brief main{max-width:none;padding:0}
  .k-brief .band{background:none;border:0}
  .k-brief.inner .band>.wrap{padding:.75rem 0 .5rem}
  .guide.k-brief h1{font-size:1.875rem;margin:0 0 .25rem}
  .guide.k-brief .lead{font-size:1.125rem;max-width:none;margin:0 0 .25rem}
  .guide.k-brief p,.guide.k-brief li,.guide.k-brief .rules>li{max-width:none}
  .k-brief .part{grid-template-columns:8rem minmax(0,1fr);column-gap:1rem;row-gap:.375rem;
    padding:.375rem 0;border-top:1px solid var(--rule)}
  .k-brief .part-body{grid-column:2}
  .k-brief .part-head{grid-column:1;position:static}
  .guide.k-brief .part-head h2{font-size:1.1rem;line-height:1.2}
  .guide.k-brief .part-body p{margin:0 0 .3rem}
  .guide.k-brief .rules>li{padding:0 0 .3rem;border:0;break-inside:avoid}
  .guide.k-brief .rules>li:last-child{padding-bottom:0}
  .guide.k-brief .rules+p{margin-top:.3rem}
  .k-brief .scroll{overflow:visible;margin:0}
  .guide.k-brief table{font-size:.94rem;line-height:1.3}
  .guide.k-brief th,.guide.k-brief td{padding:.15rem .75rem .15rem 0}
  .guide.k-brief .measured td.text{padding-right:0}
  .guide.k-brief .measured tr{break-inside:avoid}
  .guide.k-brief .measured .asks{display:inline}
  .guide.k-brief .measured .asks::before{content:": "}
  .k-brief .foot{display:none}
}
"""

#: The pages whose questions can be copied: the button that copies one looks like a link,
#: beside the links of the question or in a line of its own.
COPY_STYLE = """
.guide .copy-line{font:.9375rem/1.6 var(--sans);margin:.75rem 0 0}

.guide button.copy-question{min-height:0;padding:0;border:0;border-radius:0;background:none;
  color:inherit;font:inherit;text-decoration:underline}

.guide button.copy-question:hover{background:none}

.guide .copy-line+.reply,.guide .listed-links+.reply{margin:.75rem 0 0}

@media print{.guide .copy-line{display:none}}
"""

#: The page of a course that was sent in: the line on the second asking of an exercise, and
#: texts written by hand, which can hold a long address or a long formula.
COURSE_STYLE = """
.guide .listed .second-asking{color:var(--ink-2);font-size:.9375rem}

.guide .listed .withdrawn,.guide .rules code{overflow-wrap:anywhere}
"""

#: The style of the page "Prepare your exercises": the exercises one under another, and in
#: the open one the boxes on the left and, on the squared paper of the guide, what it reads
#: on the right.
PREPARE_STYLE = """
.prepare{margin:2.5rem 0 1rem}
.prepare-top{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;
  gap:1rem 2rem;margin:0 0 1.25rem}
.prepare-top .prepare-box{flex:1 1 20rem;max-width:32rem}
.prepare-box{min-width:0}
.prepare-box>label,.guide .prepare-title,.prepare-kinds legend{display:block;padding:0;
  font:600 .9375rem/1.4 var(--sans);margin:0 0 .375rem}
.guide .prepare-as{font:.875rem/1.5 var(--sans);color:var(--ink-2);margin:0 0 .5rem;
  max-width:none}
.prepare-free{font-weight:400;color:var(--ink-2);margin-left:.25rem}
.guide .prepare code{font:.9375em/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  overflow-wrap:anywhere}
.prepare-box input,.prepare-box textarea,.prepare-box select{box-sizing:border-box;display:block;
  width:100%;min-height:3rem;margin:0;color:var(--ink);background:var(--surface);
  font:1.0625rem/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  border:2px solid var(--rule);border-radius:.625rem;padding:.5rem .875rem}
.prepare-box textarea{min-height:7.5rem;resize:vertical;field-sizing:content}
.prepare-box select,.prepare-top .prepare-box input{font-family:var(--sans)}
.prepare-box [aria-invalid]{border-color:var(--critical-ink)}
.prepare-files label{display:inline-flex;align-items:center;min-height:3rem;box-sizing:border-box;
  padding:.5rem 1.25rem;border:2px solid var(--rule);border-radius:.625rem;cursor:pointer;
  font:700 1rem/1.2 var(--sans)}
.prepare-files label:hover{background:var(--accent-wash)}
.prepare-files input:focus-visible+label{outline:2px solid var(--ink);outline-offset:2px}
.guide .prepare-start{margin:0 0 1.25rem}
.guide .prepare-start button,.guide button.prepare-link{min-height:0;padding:0;border:0;
  border-radius:0;background:none;font:inherit;text-decoration:underline;
  text-underline-offset:.2em}
.prepare-note{display:flex;flex-wrap:wrap;align-items:center;gap:.625rem 1.25rem;
  margin:0 0 1.25rem;padding:.75rem 1.125rem;border-radius:.75rem;background:var(--accent-wash)}
.guide .prepare-note p{margin:0;max-width:44rem}
.guide .prepare-note button,.guide .prepare-fixes button{min-height:2.5rem;padding:.375rem .875rem;
  font-size:.9375rem}

.prepare-list{list-style:none;margin:0;padding:0;border:2px solid var(--rule);
  border-radius:1.125rem;background:var(--surface)}
.guide .prepare-one{max-width:none;margin:0}
.prepare-one+.prepare-one{border-top:1px solid var(--axis)}
.guide button.prepare-head{display:grid;grid-template-columns:6.5rem minmax(0,1fr) max-content;
  align-items:baseline;gap:1rem;width:100%;min-height:3.5rem;padding:.75rem 1.5rem;border:0;
  border-radius:1rem;background:none;text-align:left;font:1rem/1.6 var(--sans)}
.guide button.prepare-head:hover{background:var(--wash)}
.guide button.prepare-head:focus-visible{outline-offset:-4px}
.prepare-number{font:800 1.0625rem/1.5 var(--display)}
.prepare-words{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.is-open .prepare-words{visibility:hidden}
.prepare-none{color:var(--ink-2)}
.prepare-mark{font-weight:600;font-size:.9375rem}
.prepare-mark.is-new,.prepare-mark.is-wait{color:var(--ink-2);font-weight:400}
.prepare-mark.is-ready{color:var(--good)}
.prepare-mark.is-ready::before{content:"";display:inline-block;width:.32rem;height:.64rem;
  margin:0 .5rem .1rem 0;border:solid;border-width:0 .15rem .15rem 0;transform:rotate(40deg)}

.prepare-form{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);
  gap:1.75rem 2.5rem;padding:.5rem 1.5rem 1.75rem}
.prepare-kinds,.prepare-more,.prepare-again,.prepare-outcome{grid-column:1 / -1}
.prepare-form>.prepare-box{grid-column:1}
.prepare-beside{grid-column:2;min-width:0;display:flex;flex-direction:column}
.guide .prepare-away{grid-column:1 / -1;margin:-.75rem 0 0}
.prepare-kinds{border:0;margin:0;padding:0;min-width:0}
.prepare-paper{flex:1 0 auto;border-radius:.75rem;padding:1rem 1.25rem;box-sizing:border-box;
  background-color:var(--band);background-size:1.5rem 1.5rem;
  background-image:linear-gradient(var(--grid) 1px,transparent 1px),
    linear-gradient(90deg,var(--grid) 1px,transparent 1px);
  font-size:1.125rem;line-height:1.6;overflow-x:auto;overflow-wrap:anywhere}
.prepare-paper .prepare-none{font-size:1rem}
.guide .prepare-paper p{margin:0;font:1rem/1.6 var(--sans);max-width:none}
.guide .prepare-paper .prepare-formula{font-size:1.25rem}
.prepare-formula span{white-space:nowrap}
.prepare-wrong,.prepare-hint{margin:.5rem 0 0;padding:.625rem .875rem;border-radius:.625rem}
.prepare-wrong{background:var(--critical-wash);color:var(--critical-ink)}
.prepare-hint{background:var(--accent-wash)}
.guide .prepare-wrong p,.guide .prepare-hint p{font:.9375rem/1.5 var(--sans);margin:0;
  max-width:none;overflow-wrap:anywhere}
.guide .prepare-said .prepare-fixes{display:flex;flex-wrap:wrap;gap:.5rem;margin:.5rem 0 0}
.prepare-more summary{font:600 .9375rem/1.4 var(--sans);cursor:pointer;width:max-content}
.prepare-more[open]{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);
  gap:1rem 2.5rem}
.prepare-more .prepare-box{margin-top:1rem}
.prepare-again label{display:flex;gap:.625rem;align-items:baseline;font:1rem/1.5 var(--sans)}
.prepare-again input{accent-color:var(--ink);width:1.125rem;height:1.125rem;margin:0;
  position:relative;top:.1875rem}
.guide .prepare-again .prepare-as{margin:.25rem 0 0 1.75rem}
.prepare-outcome{padding:1rem 1.25rem;border-radius:.75rem;background:var(--wash)}
.prepare-outcome.is-ready{background:var(--good-wash)}
.guide .prepare-outcome p,.guide .prepare-outcome li{margin:0;max-width:none;
  font:1rem/1.55 var(--sans)}
.guide .prepare-outcome .prepare-state{font:800 1.1875rem/1.4 var(--display)}
.is-ready .prepare-state{color:var(--good)}
.prepare-outcome ul,.prepare-undone{margin:.25rem 0 0;padding:0 0 0 1.25rem}
.guide .prepare-add{margin:1.25rem 0 0}

.prepare-end{margin:3.5rem 0 0;padding:2.25rem 0 2.75rem;border-top:2px solid var(--rule)}
.guide .prepare-end h2{font-size:1.625rem;margin:0 0 1rem}
.prepare-file{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.35fr);gap:1.5rem 2.5rem}
.guide .prepare-count{font:600 1.0625rem/1.5 var(--sans);margin:0 0 .5rem}
.guide .prepare-undone li{font:1rem/1.6 var(--sans);max-width:none}
.guide .prepare-take{display:flex;flex-wrap:wrap;gap:.625rem;margin:1.25rem 0}
.guide .prepare-take button:first-child{background:var(--ink);border-color:var(--ink);
  color:var(--surface)}
.guide .prepare-take button:first-child:hover{background:var(--ink-2);border-color:var(--ink-2)}
.guide .prepare-long{font:1rem/1.55 var(--sans)}
.guide .prepare-file pre{margin:0;max-width:none;max-height:26rem;overflow:auto;
  overflow-wrap:anywhere}
.guide .prepare-off{margin:2.5rem 0}
@media (max-width:62rem){
  .prepare-file{grid-template-columns:minmax(0,1fr)}
}
@media (max-width:48rem){
  .prepare-form{grid-template-columns:minmax(0,1fr);gap:1.25rem;padding:.5rem 1rem 1.25rem}
  .prepare-beside,.prepare-form>.prepare-box{grid-column:1}
  .guide button.prepare-head{grid-template-columns:minmax(0,1fr) max-content;gap:.125rem 1rem;
    padding:.75rem 1rem}
  .prepare-words{grid-column:1 / -1;grid-row:2}
  .is-open .prepare-words{display:none}
  .prepare-more[open]{grid-template-columns:minmax(0,1fr);gap:0}
}
@media print{.prepare{display:none}}
"""
