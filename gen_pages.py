#!/usr/bin/env python3
"""shelfkhas catalog: runs automatically on GitHub (see .github/workflows/gen-pages.yml).

For every work in catalog.json it
  1. converts the photos to WebP (the catalog uses them when present, JPG stays as fallback),
  2. writes a standalone page  w/<CODE>.html  (link-preview tags for WhatsApp/Telegram + Google, buttons),
  3. writes sitemap.xml and removes pages of works that were deleted.
Nothing here needs to be run by hand.
"""
import html, json, os, re, sys, datetime
from urllib.parse import quote

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
WEBP = '--no-webp' not in sys.argv
PHONE_TEL = '09128942988'
PHONE_WA = '989128942988'
BRAND = 'شلف‌خاص'

def site_url():
    u = os.environ.get('SITE_URL')
    if not u:
        repo = os.environ.get('GITHUB_REPOSITORY', 'alisalehe0903-svg/shelfkhas-card')
        owner, name = repo.split('/', 1)
        u = 'https://%s.github.io/%s/' % (owner.lower(), name)
    return u if u.endswith('/') else u + '/'

BASE = site_url()
FA = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
def fa(n): return str(n).translate(FA)
def esc(x): return html.escape(str(x), quote=True)
def path(p): return os.path.join(ROOT, p)

def to_webp(p):
    """jpg -> webp next to it; returns True when a webp exists afterwards."""
    if not p or not p.lower().endswith(('.jpg', '.jpeg')): return False
    src = path(p); dst = os.path.splitext(src)[0] + '.webp'
    if not os.path.exists(src): return False
    if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src): return True
    try:
        from PIL import Image
        im = Image.open(src); im.load()
        if im.mode not in ('RGB', 'RGBA'): im = im.convert('RGB')
        big = max(im.size) > 700
        im.save(dst, 'WEBP', quality=80 if big else 78, method=4)
        return True
    except Exception as e:
        print('webp failed', p, e); return False

RELEASED = set()   # image files that a pending op removed from the catalog (deleted from the repo right away)

def apply_pending():
    """pending-*.json (made by add-work.html) -> merged into catalog.json, then deleted.
    Ops: setcat / delcat / edit / delete / add. Safe to re-run (already-applied ops are skipped)."""
    import glob
    files = sorted(glob.glob(path('pending-*.json')))
    if not files: return
    cp = path('catalog.json')
    cat = json.load(open(cp, encoding='utf-8'))
    cat.setdefault('categories', []); cat.setdefault('works', [])
    def prefix(cid):
        p = re.sub(r'[^A-Za-z]', '', str(cid))[:3].upper()
        return p or 'WRK'
    def next_num(cid):
        mx = 0
        for w in cat['works']:
            m = re.match(r'^' + prefix(cid) + r'(\d+)$', w.get('code') or '')
            if m: mx = max(mx, int(m.group(1)))  # by code prefix, so a work moved to another category keeps a unique code
        return mx + 1
    for f in files:
        try:
            ops = json.load(open(f, encoding='utf-8')).get('ops', [])
            byid = {w['id']: w for w in cat['works']}
            adds = []
            for o in ops:
                k = o.get('op')
                if k == 'setcat':
                    c = next((c for c in cat['categories'] if c['id'] == o['id']), None)
                    if c: c['name'] = o['name']
                    else: cat['categories'].append({'id': o['id'], 'name': o['name']})
                elif k == 'delcat':
                    cat['categories'] = [c for c in cat['categories'] if c['id'] != o['id']]
                elif k == 'delete':
                    for im in (byid.get(o['id']) or {}).get('images', []): RELEASED.update(x for x in (im.get('s'), im.get('t')) if x)
                    cat['works'] = [w for w in cat['works'] if w['id'] != o['id']]; byid.pop(o['id'], None)
                elif k == 'edit':
                    w = byid.get(o['id'])
                    if not w: continue
                    for key, val in (o.get('set') or {}).items():
                        if key in ('id', 'code'): continue
                        if key == 'images':
                            keepn = {(i.get('s'), i.get('t')) for i in (val or [])}
                            for im in w.get('images', []):
                                if (im.get('s'), im.get('t')) not in keepn: RELEASED.update(x for x in (im.get('s'), im.get('t')) if x)
                        if val is None: w.pop(key, None)
                        else: w[key] = val
                    have = {i.get('s') for i in w.get('images', [])}
                    for im in o.get('addImages') or []:
                        if im.get('s') not in have: w.setdefault('images', []).append(im)
                    if not w.get('images'):
                        cat['works'] = [x for x in cat['works'] if x['id'] != w['id']]; byid.pop(w['id'], None)
                elif k == 'add':
                    w = o['work']
                    if w['id'] in byid or any(a['id'] == w['id'] for a in adds): continue
                    adds.append(w)
            # newest on top; first of the file = highest number (same as add-work used to do)
            nums = {}
            for w in reversed(adds):
                cid = w.get('cat')
                if cid not in nums: nums[cid] = next_num(cid)
                w['code'] = '%s%03d' % (prefix(cid), nums[cid]); nums[cid] += 1
                cat['works'].append(w)  # temporarily, so next_num sees it
            for w in adds: cat['works'].remove(w)
            cat['works'] = adds + cat['works']
            print('pending applied:', os.path.basename(f), len(ops), 'ops')
            os.remove(f)
        except Exception as e:
            print('pending FAILED:', f, e)
            os.replace(f, os.path.join(os.path.dirname(f), 'failed-' + os.path.basename(f)))
    json.dump(cat, open(cp, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

def code_prefix(cid):
    return re.sub(r'[^A-Za-z]', '', str(cid))[:3].upper() or 'WRK'

def normalize_codes(cat):
    """A work that moved to another category takes that category's code (prefix + next number). The old code is kept
    in w['alias'] so links shared earlier still open the work (see redirect pages). Returns True when something changed."""
    works = cat['works']; changed = False
    def mx(p):
        m = 0
        for w in works:
            r = re.match(r'^' + p + r'(\d+)$', w.get('code') or '')
            if r: m = max(m, int(r.group(1)))
        return m
    for w in reversed(works):                      # oldest first, so numbers follow age
        p = code_prefix(w.get('cat'))
        if w.get('code') and not re.match(r'^' + p + r'\d+$', w['code']):
            old = w['code']; w['code'] = '%s%03d' % (p, mx(p) + 1)
            w.setdefault('alias', [])
            if old not in w['alias']: w['alias'].append(old)
            print('recode:', old, '->', w['code']); changed = True
    return changed

def repair(cat):
    """Self-healing for photos uploaded to the wrong place: finds a file by its name anywhere in the repo,
    makes a missing thumbnail, and drops photos that do not exist at all (so no page shows a broken picture)."""
    index = {}
    for dp, dn, fn in os.walk(ROOT):
        if '.git' in dp.split(os.sep): continue
        for f in fn: index.setdefault(f, []).append(os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, '/'))
    changed = False
    for w in cat['works']:
        keep = []
        for im in w.get('images', []):
            s = im.get('s')
            if s and not os.path.exists(path(s)):
                alt = [p for p in index.get(os.path.basename(s), [])]
                if alt: print('repair: path', s, '->', alt[0]); im['s'] = alt[0]; changed = True
                else: print('repair: DROPPED missing photo', s, 'from', w.get('code')); changed = True; continue
            t = im.get('t')
            if t and not os.path.exists(path(t)):
                alt = index.get(os.path.basename(t), [])
                if alt: im['t'] = alt[0]; changed = True; print('repair: thumb path', t, '->', alt[0])
                else:
                    tp = os.path.splitext(im['s'])[0] + '-t.jpg'
                    try:
                        from PIL import Image
                        x = Image.open(path(im['s'])); x.load(); x.thumbnail((640, 640)); x.convert('RGB').save(path(tp), 'JPEG', quality=78)
                        im['t'] = tp; changed = True; print('repair: made thumb', tp)
                    except Exception as e:
                        print('repair: thumb failed', t, e); im.pop('t', None); changed = True
            keep.append(im)
        if len(keep) != len(w.get('images', [])): w['images'] = keep; changed = True
    cat['works'] = [w for w in cat['works'] if w.get('images')]
    return changed

GEN_NAME = re.compile(r'^(?:[a-z]+-)?[a-z0-9]{6,10}-\d+(?:-t)?\.(?:jpg|webp)$')
def cleanup_orphans(cat):
    """Delete photos nobody uses any more. Two rules (both only for files made by add-work.html):
       1) a file a pending op just released is deleted at once;
       2) any other unreferenced file is deleted once its last commit is older than ORPHAN_MIN_AGE_H hours
          (so photos uploaded a moment before their pending file are never touched)."""
    import subprocess, time
    if not cat.get('works'): print('cleanup skipped: empty catalog'); return
    used = set()
    for w in cat['works']:
        for im in w.get('images', []):
            for k in ('s', 't'):
                if im.get(k):
                    used.add(im[k]); used.add(os.path.splitext(im[k])[0] + '.webp')
    for f in os.listdir(ROOT):                       # pictures the site pages use directly
        if f.endswith('.html'):
            try: txt = open(path(f), encoding='utf-8', errors='ignore').read()
            except OSError: continue
            for m in re.findall(r'[A-Za-z0-9_./-]+\.(?:jpe?g|webp)', txt): used.add(m.lstrip('./'))
    cand = []
    for dp, dn, fn in os.walk(ROOT):
        rel = os.path.relpath(dp, ROOT).replace(os.sep, '/')
        if rel == '.git' or rel.startswith('.git/') or rel == 'w' or rel.startswith('w/'): continue
        for f in fn:
            p = (f if rel == '.' else rel + '/' + f)
            if p in used or p.lower().endswith('.jpeg'): continue
            if (rel == '.' and GEN_NAME.match(f)) or rel.startswith('images'): cand.append(p)
    rel_rel = {p for p in RELEASED}
    age_h = float(os.environ.get('ORPHAN_MIN_AGE_H', '24')); now = time.time(); gone = 0
    for p in cand:
        base = os.path.splitext(p)[0]
        released = p in rel_rel or (base + '.jpg') in rel_rel
        old = False
        if not released:
            try:
                ct = subprocess.run(['git', '-C', ROOT, 'log', '-1', '--format=%ct', '--', p], capture_output=True, text=True, timeout=20).stdout.strip()
                old = bool(ct) and (now - int(ct)) / 3600 >= age_h
            except Exception: old = False
        if released or old:
            try: os.remove(path(p)); gone += 1
            except OSError: pass
    print('cleanup: removed', gone, 'unused photo files')

def main():
    apply_pending()
    cat = json.load(open(path('catalog.json'), encoding='utf-8'))
    ch = repair(cat)
    ch = normalize_codes(cat) or ch
    if ch:
        json.dump(cat, open(path('catalog.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    if '--no-cleanup' not in sys.argv: cleanup_orphans(cat)
    cats = {c['id']: c['name'] for c in cat.get('categories', [])}
    works = [w for w in cat.get('works', []) if w.get('images')]
    done = skipped = 0
    if WEBP:
        for w in works:
            for im in w['images']:
                for k in ('s', 't'):
                    if im.get(k):
                        if to_webp(im[k]): done += 1
                        else: skipped += 1
        print('webp ready:', done, 'skipped:', skipped)

    # display number = position inside the category (oldest = 1). It follows the list, so after a work is
    # deleted the numbers close up by themselves; the CODE (used in links/orders) never changes.
    rank = {}; seen = {}
    for w in reversed(works):
        seen[w.get('cat')] = seen.get(w.get('cat'), 0) + 1; rank[w['id']] = seen[w.get('cat')]
    def title(w):
        if w.get('title'): return w['title']
        return '%s %s' % (cats.get(w.get('cat'), 'کار'), fa(rank.get(w['id'], 1)))

    out = path('w'); os.makedirs(out, exist_ok=True)
    keep = set(); today = datetime.date.today().isoformat(); urls = []
    by_cat = {}
    for w in works: by_cat.setdefault(w.get('cat'), []).append(w)

    for w in works:
        code = w.get('code')
        if not code: continue
        keep.add(code + '.html')
        open(os.path.join(out, code + '.html'), 'w', encoding='utf-8').write(page(w, title, cats, by_cat))
        urls.append(BASE + 'w/' + code + '.html')
    live_codes = {w.get('code') for w in works}
    for w in works:                                  # old codes keep working: small redirect pages
        for old in w.get('alias', []):
            if old in live_codes or not w.get('code'): continue
            keep.add(old + '.html')
            tgt = quote(w['code']) + '.html'
            open(os.path.join(out, old + '.html'), 'w', encoding='utf-8').write(
                '<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
                '<meta http-equiv="refresh" content="0;url=%s"><link rel="canonical" href="%s">'
                '<title>%s</title><script>location.replace(%s)</script></head><body><a href="%s">%s</a></body></html>' % (
                    tgt, esc(BASE + 'w/' + tgt), esc(title(w)), json.dumps(tgt), tgt, esc(title(w))))
    for f in os.listdir(out):
        if f.endswith('.html') and f not in keep:
            os.remove(os.path.join(out, f))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in [BASE, BASE + 'catalog.html'] + urls:
        sm.append('<url><loc>%s</loc><lastmod>%s</lastmod></url>' % (esc(u), today))
    sm.append('</urlset>')
    open(path('sitemap.xml'), 'w', encoding='utf-8').write('\n'.join(sm) + '\n')
    print('pages:', len(keep))

def pic(src, alt, cls='', eager=False, dim='', prio=False):
    web = os.path.splitext(src)[0] + '.webp'
    exists = os.path.exists(path(web))
    img = '<img src="../%s" alt="%s" %s %s decoding="async" %s%s>' % (quote(src), esc(alt), 'class="%s"' % cls if cls else '', dim, '' if eager else 'loading="lazy"', ' fetchpriority="high"' if prio else '')
    if exists:
        return '<picture><source srcset="../%s" type="image/webp">%s</picture>' % (quote(web), img)
    return img

def page(w, title, cats, by_cat):
    code = w['code']; t = title(w); cname = cats.get(w.get('cat'), '')
    url = BASE + 'w/' + quote(code) + '.html'
    cat_link = '../catalog.html#%s/%s' % (quote(w.get('cat', '')), quote(w.get('id', '')))
    first = w['images'][0]
    og = first['s']
    try:
        if os.path.getsize(path(og)) > 580 * 1024 and first.get('t'): og = first['t']
    except OSError: pass
    og_url = BASE + quote(og)
    desc = w.get('desc') or ('%s سفارشی از جنس MDF؛ کد %s. طراحی و ساخت بر اساس ابعاد و نیاز فضای شما، از کاتالوگ %s.' % (cname, code, BRAND))
    desc = re.sub(r'\s+', ' ', desc).strip()[:200]
    imgs = w['images']
    n = len(imgs)
    ratio = '4/5'
    try:
        from PIL import Image
        iw, ih = Image.open(path(imgs[0]['s'])).size
        r = max(0.75, min(1.5, iw / float(ih))); ratio = '%d/%d' % (round(r * 100), 100)
    except Exception: pass

    # ---- gallery: big slides (never cropped) + thumbnails + counter
    slides = ''.join('<div class="sl" id="s%d" role="group" aria-label="عکس %s از %s">%s</div>' % (
        i, fa(i + 1), fa(n), pic(im['s'], '%s - عکس %s' % (t, fa(i + 1)), eager=True, dim='width="960" height="1200"', prio=(i == 0))) for i, im in enumerate(imgs))
    thumbs = ''
    if n > 1:
        thumbs = '<div class="th" id="th" role="tablist" aria-label="عکس‌های این کار">%s</div>' % ''.join(
            '<button type="button" class="tb%s" data-i="%d" aria-label="نمایش عکس %s"%s><img src="../%s" alt="" width="120" height="120" loading="lazy" decoding="async"></button>' % (
                ' on' if i == 0 else '', i, fa(i + 1), ' aria-current="true"' if i == 0 else '', quote(im.get('t') or im['s'])) for i, im in enumerate(imgs))
    navbtns = ('<button type="button" class="ar pv" id="pv" aria-label="عکس قبلی">&#8250;</button><button type="button" class="ar nx" id="nx" aria-label="عکس بعدی">&#8249;</button>' if n > 1 else '')
    counter = '<div class="cnt" id="cnt" aria-live="polite">%s از %s</div>' % (fa(1), fa(n)) if n > 1 else ''

    # ---- facts
    specs = [('ابعاد', w.get('size')), ('جنس', w.get('material')), ('رنگ', w.get('color'))]
    specs_html = ''.join('<div class="sp"><span>%s</span><b>%s</b></div>' % (k, esc(v)) for k, v in specs if v)
    if specs_html: specs_html = '<div class="specs">%s</div>' % specs_html
    price = '<div class="price"><span>قیمت</span><b>%s</b></div>' % esc(w['price']) if w.get('price') else ''
    descp = ''
    if w.get('desc'):
        d = esc(w['desc'])
        descp = '<section class="desc"><h2>توضیحات</h2><p id="dtx"%s>%s</p>%s</section>' % (
            ' class="clamp"' if len(w['desc']) > 160 else '', d,
            '<button type="button" class="lnk" id="dmore">ادامه توضیحات</button>' if len(w['desc']) > 160 else '')

    wa_txt = '\n'.join(['سلام، درخواست سفارش این کار رو دارم:', '', 'نام: ' + t, 'کد: ' + code, 'دسته: ' + cname] +
                       (['ابعاد: ' + w['size']] if w.get('size') else []) + (['جنس: ' + w['material']] if w.get('material') else []) +
                       (['رنگ: ' + w['color']] if w.get('color') else []) + ['لینک: ' + url, '', 'لطفاً راهنمایی کنید.'])
    basalam = '<a class="btn alt" href="%s" target="_blank" rel="noopener noreferrer">خرید قسطی از باسلام</a>' % esc(w['basalam']) if w.get('basalam') else ''

    # ---- neighbours in the same category (newest first in the list)
    L = by_cat.get(w.get('cat'), [])
    try: i = [x.get('code') for x in L].index(code)
    except ValueError: i = -1
    def ncard(p, label):
        im = p['images'][0]
        return '<a class="nb" href="%s.html"><img src="../%s" alt="" width="120" height="120" loading="lazy"><span><small>%s</small><b>%s</b></span></a>' % (
            quote(p['code']), quote(im.get('t') or im['s']), label, esc(title(p)))
    nav = ''
    if i >= 0 and len(L) > 1:
        newer = L[i - 1] if i > 0 else None
        older = L[i + 1] if i + 1 < len(L) else None
        nav = '<nav class="pn" aria-label="کار قبلی و بعدی">%s%s</nav>' % (ncard(older, 'کار قبلی') if older else '<span></span>', ncard(newer, 'کار بعدی') if newer else '<span></span>')
    peers = [L[(i + k) % len(L)] for k in range(1, min(9, len(L)))] if i >= 0 else []
    more = ''.join('<a href="%s.html"><img src="../%s" alt="%s" width="240" height="240" loading="lazy"><span>%s</span></a>' % (
        quote(p['code']), quote(p['images'][0].get('t') or p['images'][0]['s']), esc(title(p)), esc(title(p))) for p in peers)
    more = '<section class="more"><h2>کارهای دیگر این دسته</h2><div class="strip">%s</div></section>' % more if more else ''

    ld = {'@context': 'https://schema.org', '@type': 'Product', 'name': t, 'sku': code, 'description': desc,
          'image': [BASE + quote(im['s']) for im in imgs[:6]], 'category': cname, 'brand': {'@type': 'Brand', 'name': BRAND}, 'url': url}
    vals = dict(ratio=ratio, t=esc(t), brand=BRAND, desc=esc(desc), url=esc(url), og=esc(og_url), ld=json.dumps(ld, ensure_ascii=False).replace('</', '<\\/'),
                slides=slides, thumbs=thumbs, navbtns=navbtns, counter=counter, code=esc(code), cname=esc(cname), catlink=esc(cat_link),
                specs=specs_html, price=price, descp=descp, basalam=basalam, nav=nav, more=more,
                wa=PHONE_WA, watxt=quote(wa_txt), tel=PHONE_TEL, tj=json.dumps(t + ' | ' + BRAND, ensure_ascii=False), n=str(n))
    out = TEMPLATE
    for k, v in vals.items(): out = out.replace('@@' + k + '@@', v)
    return out

TEMPLATE = r"""<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f3eadb">
<title>@@t@@ | @@brand@@</title>
<meta name="description" content="@@desc@@">
<link rel="canonical" href="@@url@@">
<meta property="og:type" content="website">
<meta property="og:locale" content="fa_IR">
<meta property="og:site_name" content="@@brand@@">
<meta property="og:title" content="@@t@@ | @@brand@@">
<meta property="og:description" content="@@desc@@">
<meta property="og:url" content="@@url@@">
<meta property="og:image" content="@@og@@">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="@@og@@">
<link rel="icon" href="../icon-192.png">
<script type="application/ld+json">@@ld@@</script>
<style>
@font-face{font-family:"BTitr";src:url("../btitr.woff") format("woff");font-weight:100 900;font-style:normal;font-display:swap}

:root{--paper:#fffdf8;--cream:#f3eadb;--ink:#33241a;--muted:#7a6552;--hi:#8a5a2b;--brass:#b5794a;--line:rgba(138,90,43,.28);--shadow:0 6px 18px rgba(80,50,20,.14)}
@media(prefers-color-scheme:dark){:root{--paper:#2a211a;--cream:#17120e;--ink:#f1e6d3;--muted:#b4a08c;--hi:#e3b878;--brass:#d29a62;--line:rgba(227,184,120,.3);--shadow:0 6px 18px rgba(0,0,0,.4)}}
*{box-sizing:border-box}
html{scroll-behavior:smooth;touch-action:manipulation;-webkit-text-size-adjust:100%}
body{margin:0;background:var(--cream);color:var(--ink);font:16px/1.85 "BTitr",system-ui,-apple-system,"Segoe UI",Tahoma,sans-serif;padding-bottom:calc(86px + env(safe-area-inset-bottom))}
a{color:inherit}
a:focus-visible,button:focus-visible{outline:2px solid var(--hi);outline-offset:2px}
.skip{position:absolute;inset-inline-start:8px;top:-60px;padding:8px 14px;border-radius:10px;background:var(--paper);color:var(--hi);font-weight:800;text-decoration:none;z-index:99}.skip:focus{top:8px}
.top{display:flex;align-items:center;justify-content:space-between;gap:10px;max-width:1080px;margin:0 auto;padding:10px 14px}
.top a.back{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0 14px;border-radius:99px;border:1px solid var(--line);background:var(--paper);text-decoration:none;font-weight:800;font-size:14px;color:var(--hi)}
.top .brand{display:flex;align-items:center;gap:8px;text-decoration:none;color:var(--hi);font-weight:800;letter-spacing:.16em;font-size:13px}.top .brand img{width:32px;height:32px;border-radius:50%}
.layout{max-width:1080px;margin:0 auto;padding:0 14px}.layout>*{min-width:0}
.stage{position:relative}
.gal{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;-webkit-overflow-scrolling:touch;border-radius:20px;background:var(--paper);border:1px solid var(--line);overscroll-behavior-x:contain;scrollbar-width:none}
.gal::-webkit-scrollbar{display:none}
.sl{flex:0 0 100%;scroll-snap-align:center;aspect-ratio:@@ratio@@;max-height:74vh;width:100%;display:flex;align-items:center;justify-content:center;cursor:zoom-in}
.sl picture,.sl img{display:block;width:100%;height:100%}
.sl img{object-fit:contain}
.cnt{position:absolute;inset-inline-start:12px;bottom:12px;padding:2px 12px;border-radius:99px;background:rgba(30,18,8,.62);color:#fff;font-weight:800;font-size:13px;pointer-events:none;backdrop-filter:blur(6px)}
.zoomhint{position:absolute;inset-inline-end:12px;bottom:12px;width:40px;height:40px;border-radius:50%;border:0;background:rgba(30,18,8,.62);color:#fff;display:grid;place-items:center;cursor:pointer}
.zoomhint svg{width:20px;height:20px;stroke:#fff;fill:none;stroke-width:2;stroke-linecap:round}
.ar{position:absolute;top:50%;transform:translateY(-50%);width:44px;height:44px;border-radius:50%;border:1px solid var(--line);background:rgba(255,253,248,.88);color:#3b2a1e;font-size:26px;line-height:1;cursor:pointer;display:none;place-items:center;box-shadow:var(--shadow)}
.ar.pv{inset-inline-end:10px}.ar.nx{inset-inline-start:10px}
@media(hover:hover) and (pointer:fine){.ar{display:grid}}
.th{display:flex;gap:8px;overflow-x:auto;padding:10px 2px 4px;scrollbar-width:none}.th::-webkit-scrollbar{display:none}
.tb{flex:0 0 auto;width:68px;height:68px;padding:0;border-radius:12px;border:2px solid transparent;background:var(--paper);cursor:pointer;overflow:hidden;opacity:.72}
.tb img{width:100%;height:100%;object-fit:cover;display:block}
.tb.on{border-color:var(--brass);opacity:1}
.info{padding-top:14px}
.crumb{display:inline-flex;align-items:center;min-height:36px;padding:0 14px;border-radius:99px;border:1px solid var(--line);background:var(--paper);font-size:13px;font-weight:800;color:var(--hi);text-decoration:none}
h1{margin:10px 0 2px;font-size:24px;line-height:1.5;color:var(--hi)}
.ids{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:0 0 6px}
.code{direction:ltr;padding:0 12px;border-radius:99px;border:1px solid var(--line);font-weight:800;font-size:13px;letter-spacing:.06em;color:var(--muted)}
.price{display:flex;align-items:baseline;gap:8px;margin:8px 0 0}.price span{color:var(--muted);font-size:13px}.price b{font-size:20px;color:var(--ink)}
.specs{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;margin:14px 0 0}
.sp{padding:10px 14px;border-radius:14px;background:var(--paper);border:1px solid var(--line)}.sp span{display:block;font-size:12px;color:var(--muted);line-height:1.5}.sp b{font-size:15px}
h2{margin:0 0 6px;font-size:16px;color:var(--hi)}
.desc{margin-top:16px}.desc p{margin:0;color:var(--ink)}.desc p.clamp{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.lnk{margin-top:4px;min-height:44px;padding:0;border:0;background:none;color:var(--hi);font:inherit;font-weight:800;cursor:pointer}
.btn{display:flex;align-items:center;justify-content:center;min-height:52px;margin-top:14px;border-radius:14px;text-decoration:none;font-weight:800;font-size:16px;border:1px solid var(--line);color:var(--hi);background:var(--paper)}
.btn.alt{background:linear-gradient(135deg,#c48f55,#8a5a2b);color:#fff8ec;border:0}
.pn{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px;margin-top:22px}
.nb{display:flex;align-items:center;gap:10px;padding:8px;border-radius:14px;border:1px solid var(--line);background:var(--paper);text-decoration:none;min-height:64px}.nb img{width:48px;height:48px;border-radius:10px;object-fit:cover;flex:none}
.nb{min-width:0}.nb span{display:block;min-width:0}.nb small{display:block;font-size:11.5px;color:var(--muted);line-height:1.5}.nb b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;font-size:13.5px;line-height:1.5;overflow:hidden}
.more{margin-top:24px}
.strip{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x proximity;padding:4px 0 8px;margin:0 -14px;padding-inline:14px;scrollbar-width:none}.strip::-webkit-scrollbar{display:none}
.strip a{flex:0 0 132px;scroll-snap-align:start;text-decoration:none;font-size:12.5px;color:var(--muted);text-align:center;line-height:1.5}
.strip img{width:132px;height:132px;object-fit:cover;border-radius:14px;display:block;margin-bottom:4px;border:1px solid var(--line)}
footer{margin:26px 14px 0;text-align:center;font-size:12px;color:var(--muted)}
.bar{position:fixed;z-index:20;left:0;right:0;bottom:0;padding:10px 14px calc(10px + env(safe-area-inset-bottom));background:color-mix(in srgb,var(--paper) 90%,transparent);border-top:1px solid var(--line);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px)}
.bar .in{display:grid;grid-template-columns:1fr auto auto;gap:8px;max-width:640px;margin:0 auto}
.crumb,.brand{min-height:44px;display:inline-flex;align-items:center}
.zoomhint{width:44px;height:44px}
.bar a,.bar button{display:flex;align-items:center;justify-content:center;gap:8px;min-height:52px;padding:0 18px;border-radius:14px;font:inherit;font-weight:800;text-decoration:none;border:1px solid var(--line);color:var(--hi);background:var(--paper);cursor:pointer}
.bar .wa{background:linear-gradient(135deg,#7a4e2c,#3f2514);color:#fff6e6;border-color:rgba(60,35,15,.6);font-size:16px}
.bar .tel{background:linear-gradient(135deg,#f0d9ae,#c9a165);color:#3b2a1e;border:0}
.bar svg{width:20px;height:20px;stroke:currentColor;fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.lb{position:fixed;inset:0;z-index:50;background:rgba(18,10,4,.96);display:none;flex-direction:column}
.lb.open{display:flex}
.lb .bar2{display:flex;align-items:center;justify-content:space-between;padding:10px 14px;color:#fff;font-weight:800}
.lb .x{width:44px;height:44px;border-radius:50%;border:0;background:rgba(255,255,255,.16);color:#fff;font-size:20px;cursor:pointer}
.lb .rail{flex:1;display:flex;overflow-x:auto;scroll-snap-type:x mandatory;min-height:0;overscroll-behavior:contain}
.lb .rail div{flex:0 0 100%;scroll-snap-align:center;display:flex;align-items:center;justify-content:center;padding:0 8px 18px;touch-action:pan-x pinch-zoom}
.lb .rail img{max-width:100%;max-height:100%;object-fit:contain}
@media(min-width:880px){
  body{padding-bottom:calc(92px + env(safe-area-inset-bottom))}
  .layout{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:32px;align-items:start}
  .stage,.th{position:relative}.gal-col{position:sticky;top:14px}
  .info{padding-top:0}.pn,.more{grid-column:1 / -1}
  h1{font-size:28px}
}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
</style>
</head>
<body>
<a class="skip" href="#main">رفتن به محتوا</a>
<header class="top">
  <a class="back" href="@@catlink@@"><span aria-hidden="true">&#8250;</span> کاتالوگ</a>
  <a class="brand" href="../index.html"><span>SHELFKHAS</span><img src="../logo.jpg" alt="" width="32" height="32"></a>
</header>
<main id="main" class="layout">
  <div class="gal-col">
    <div class="stage">
      <div class="gal" id="gal" tabindex="0" aria-label="گالری عکس‌ها؛ برای دیدن بقیه بکشید">@@slides@@</div>
      @@counter@@@@navbtns@@
      <button type="button" class="zoomhint" id="zoom" aria-label="نمایش تمام‌صفحه"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2M11 8v6M8 11h6"/></svg></button>
    </div>
    @@thumbs@@
  </div>
  <div class="info">
    <a class="crumb" href="@@catlink@@">@@cname@@</a>
    <h1>@@t@@</h1>
    <div class="ids"><span class="code">@@code@@</span></div>
    @@price@@
    @@specs@@
    @@descp@@
    @@basalam@@
  </div>
  @@nav@@
  @@more@@
</main>
<footer>@@brand@@ · طراحی و ساخت سفارشی MDF</footer>

<div class="bar" role="region" aria-label="سفارش و تماس"><div class="in">
  <a class="wa" href="https://wa.me/@@wa@@?text=@@watxt@@" target="_blank" rel="noopener">سفارش در واتساپ</a>
  <a class="tel" href="tel:@@tel@@" aria-label="تماس تلفنی"><svg viewBox="0 0 24 24"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2z"/></svg></a>
  <button type="button" id="sh" aria-label="اشتراک‌گذاری این کار"><svg viewBox="0 0 24 24"><path d="M4 12v7a1 1 0 001 1h14a1 1 0 001-1v-7M12 15V3M8 7l4-4 4 4"/></svg></button>
</div></div>

<div class="lb" id="lb" role="dialog" aria-modal="true" aria-label="عکس تمام‌صفحه">
  <div class="bar2"><button type="button" class="x" id="lbx" aria-label="بستن">&#10005;</button><span id="lbc"></span></div>
  <div class="rail" id="rail"></div>
</div>

<script>
(function(){
var N=@@n@@,gal=document.getElementById('gal'),sl=gal.children,cur=0;
var tbs=document.querySelectorAll('.tb'),cnt=document.getElementById('cnt');
var FA='۰۱۲۳۴۵۶۷۸۹';function fa(x){return String(x).replace(/\d/g,function(d){return FA[d]})}
function mark(i){cur=i;for(var k=0;k<tbs.length;k++){var on=k===i;tbs[k].classList.toggle('on',on);if(on){tbs[k].setAttribute('aria-current','true');var p=tbs[k].parentNode;try{p.scrollTo({left:tbs[k].offsetLeft-p.clientWidth/2+tbs[k].clientWidth/2,behavior:'smooth'})}catch(e){}}else tbs[k].removeAttribute('aria-current')}
 if(cnt)cnt.textContent=fa(i+1)+' از '+fa(N)}
function go(i){i=(i+N)%N;sl[i].scrollIntoView({behavior:'smooth',inline:'center',block:'nearest'});mark(i)}
if('IntersectionObserver' in window&&N>1){var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting&&e.intersectionRatio>.6)mark(Array.prototype.indexOf.call(sl,e.target))})},{root:gal,threshold:[.6]});for(var i=0;i<sl.length;i++)io.observe(sl[i])}
for(var k=0;k<tbs.length;k++)(function(k){tbs[k].onclick=function(){go(k)}})(k);
var pv=document.getElementById('pv'),nx=document.getElementById('nx');if(pv)pv.onclick=function(){go(cur+1)};if(nx)nx.onclick=function(){go(cur-1)};
gal.addEventListener('keydown',function(e){if(e.key==='ArrowLeft')go(cur+1);else if(e.key==='ArrowRight')go(cur-1)});
/* fullscreen */
var lb=document.getElementById('lb'),rail=document.getElementById('rail'),lbc=document.getElementById('lbc'),built=false;
function build(){if(built)return;built=true;var imgs=gal.querySelectorAll('img');for(var i=0;i<imgs.length;i++){var d=document.createElement('div'),m=document.createElement('img');m.src=imgs[i].currentSrc||imgs[i].src;m.alt=imgs[i].alt;d.appendChild(m);rail.appendChild(d)}}
function openLb(i){build();lb.classList.add('open');document.body.style.overflow='hidden';rail.children[i].scrollIntoView({inline:'center',block:'nearest'});lbc.textContent=fa(i+1)+' از '+fa(N);document.getElementById('lbx').focus()}
function closeLb(){lb.classList.remove('open');document.body.style.overflow=''}
rail.addEventListener('scroll',function(){var w=rail.clientWidth||1,i=Math.round(Math.abs(rail.scrollLeft)/w);lbc.textContent=fa(Math.min(N,i+1))+' از '+fa(N)});
document.getElementById('lbx').onclick=closeLb;document.addEventListener('keydown',function(e){if(e.key==='Escape')closeLb()});
document.getElementById('zoom').onclick=function(){openLb(cur)};
for(var j=0;j<sl.length;j++)(function(j){sl[j].onclick=function(){openLb(j)}})(j);
var dm=document.getElementById('dmore');if(dm)dm.onclick=function(){var p=document.getElementById('dtx');var o=p.classList.toggle('clamp');dm.textContent=o?'ادامه توضیحات':'کمتر'};
document.getElementById('sh').onclick=function(){var d={title:@@tj@@,text:@@tj@@,url:location.href};
if(navigator.share){navigator.share(d).catch(function(){});return}
var b=this;try{navigator.clipboard.writeText(d.url).then(function(){b.setAttribute('aria-label','لینک کپی شد')})}catch(e){prompt('لینک:',d.url)}};
})();
</script>
</body></html>
"""

if __name__ == '__main__':
    main()
