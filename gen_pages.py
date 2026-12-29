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
                    cat['works'] = [w for w in cat['works'] if w['id'] != o['id']]; byid.pop(o['id'], None)
                elif k == 'edit':
                    w = byid.get(o['id'])
                    if not w: continue
                    for key, val in (o.get('set') or {}).items():
                        if key in ('id', 'code'): continue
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

def main():
    apply_pending()
    cat = json.load(open(path('catalog.json'), encoding='utf-8'))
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

    def title(w):
        if w.get('title'): return w['title']
        m = re.search(r'(\d+)$', w.get('code') or '')
        return '%s %s' % (cats.get(w.get('cat'), 'کار'), fa(int(m.group(1)) if m else 1))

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
    for f in os.listdir(out):
        if f.endswith('.html') and f not in keep:
            os.remove(os.path.join(out, f))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in [BASE, BASE + 'catalog.html'] + urls:
        sm.append('<url><loc>%s</loc><lastmod>%s</lastmod></url>' % (esc(u), today))
    sm.append('</urlset>')
    open(path('sitemap.xml'), 'w', encoding='utf-8').write('\n'.join(sm) + '\n')
    print('pages:', len(keep))

def pic(src, alt, cls='', eager=False, dim=''):
    web = os.path.splitext(src)[0] + '.webp'
    exists = os.path.exists(path(web))
    img = '<img src="../%s" alt="%s" %s %s decoding="async" %s>' % (quote(src), esc(alt), 'class="%s"' % cls if cls else '', dim, '' if eager else 'loading="lazy"')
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
    meta = [('ابعاد', w.get('size')), ('جنس', w.get('material')), ('رنگ', w.get('color')), ('قیمت', w.get('price'))]
    rows = ''.join('<div><span>%s</span><b>%s</b></div>' % (k, esc(v)) for k, v in meta if v)
    wa_txt = '\n'.join(['سلام، درخواست سفارش این کار رو دارم:', '', 'نام: ' + t, 'کد: ' + code, 'دسته: ' + cname] +
                       (['ابعاد: ' + w['size']] if w.get('size') else []) + (['جنس: ' + w['material']] if w.get('material') else []) +
                       (['رنگ: ' + w['color']] if w.get('color') else []) + ['لینک: ' + url, '', 'لطفاً راهنمایی کنید.'])
    gallery = ''.join('<div class="sl">%s</div>' % pic(im['s'], t, eager=(i == 0), dim='width="800" height="1000"') for i, im in enumerate(w['images']))
    peers = [x for x in by_cat.get(w.get('cat'), []) if x.get('code') and x is not w]
    try:
        i = [x.get('code') for x in by_cat.get(w.get('cat'), [])].index(code)
        L = by_cat.get(w.get('cat'), []); peers = [L[(i + k) % len(L)] for k in range(1, min(7, len(L)))]
    except ValueError: peers = peers[:6]
    more = ''.join('<a href="%s.html"><img src="../%s" alt="%s" width="300" height="300" loading="lazy"><span>%s</span></a>' % (quote(p['code']), quote(p['images'][0].get('t') or p['images'][0]['s']), esc(title(p)), esc(p['code'])) for p in peers)
    ld = {'@context': 'https://schema.org', '@type': 'Product', 'name': t, 'sku': code, 'description': desc,
          'image': [BASE + quote(im['s']) for im in w['images'][:6]], 'category': cname, 'brand': {'@type': 'Brand', 'name': BRAND}, 'url': url}
    basalam = '<a class="btn alt" href="%s" target="_blank" rel="noopener noreferrer">خرید قسطی از باسلام</a>' % esc(w['basalam']) if w.get('basalam') else ''
    return '''<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>%(t)s | %(brand)s</title>
<meta name="description" content="%(desc)s">
<link rel="canonical" href="%(url)s">
<meta property="og:type" content="website">
<meta property="og:locale" content="fa_IR">
<meta property="og:site_name" content="%(brand)s">
<meta property="og:title" content="%(t)s | %(brand)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:url" content="%(url)s">
<meta property="og:image" content="%(og)s">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="%(og)s">
<link rel="icon" href="../icon-192.png">
<script type="application/ld+json">%(ld)s</script>
<style>
:root{--paper:#fffdf8;--cream:#f3eadb;--ink:#33241a;--muted:#7a6552;--hi:#8a5a2b;--line:rgba(138,90,43,.28)}
@media(prefers-color-scheme:dark){:root{--paper:#2a211a;--cream:#17120e;--ink:#f1e6d3;--muted:#b4a08c;--hi:#e3b878;--line:rgba(227,184,120,.3)}}
*{box-sizing:border-box}body{margin:0;background:var(--cream);color:var(--ink);font:16px/1.9 system-ui,-apple-system,"Segoe UI",Tahoma,sans-serif}
.wrap{max-width:620px;margin:0 auto;padding:0 0 calc(24px + env(safe-area-inset-bottom))}
header{display:flex;align-items:center;gap:10px;padding:14px 16px}header a{display:flex;align-items:center;gap:10px;color:var(--hi);text-decoration:none;font-weight:800;letter-spacing:.18em}
header img{width:34px;height:34px;border-radius:50%%}
.gal{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;gap:8px;padding:0 16px;-webkit-overflow-scrolling:touch}
.sl{flex:0 0 100%%;scroll-snap-align:center}.sl img{width:100%%;aspect-ratio:4/5;object-fit:cover;border-radius:18px;background:var(--paper);display:block}
.card{margin:14px 16px 0;padding:16px;border-radius:18px;background:var(--paper);border:1px solid var(--line)}
h1{margin:0 0 4px;font-size:22px;color:var(--hi)}.chips{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px}
.chips span{padding:0 12px;border-radius:99px;border:1px solid var(--line);font-size:13px;font-weight:700;color:var(--muted)}.chips .code{direction:ltr;letter-spacing:.06em}
.rows div{display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px dashed var(--line);font-size:15px}.rows span{color:var(--muted)}
p.d{margin:10px 0 0;color:var(--ink)}
.acts{display:grid;gap:10px;margin:14px 16px 0}
.btn{display:flex;align-items:center;justify-content:center;min-height:52px;border-radius:14px;text-decoration:none;font-weight:800;font-size:16px;border:1px solid var(--line);color:var(--hi);background:var(--paper);cursor:pointer;font-family:inherit}
.btn.wa{background:linear-gradient(135deg,#7a4e2c,#3f2514);color:#fff6e6;border-color:rgba(60,35,15,.6)}
.btn.tel{background:linear-gradient(135deg,#f0d9ae,#c9a165);color:#3b2a1e}.btn.alt{background:linear-gradient(135deg,#c48f55,#8a5a2b);color:#fff8ec}
.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}
h2{margin:22px 16px 8px;font-size:16px;color:var(--hi)}.more{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding:0 16px}
.more a{display:block;text-decoration:none;color:var(--muted);font-size:12px;text-align:center;direction:ltr}.more img{width:100%%;aspect-ratio:1;object-fit:cover;border-radius:12px;display:block}
a:focus-visible,button:focus-visible{outline:2px solid var(--hi);outline-offset:2px}
.skip{position:absolute;inset-inline-start:8px;top:-60px;padding:8px 14px;border-radius:10px;background:var(--paper);color:var(--hi);font-weight:800;text-decoration:none;z-index:9}.skip:focus{top:8px}
footer{margin:22px 16px 0;text-align:center;font-size:12px;color:var(--muted)}
</style>
</head>
<body><a class="skip" href="#main">رفتن به محتوا</a><div class="wrap">
<header><a href="../index.html"><img src="../logo.jpg" alt="" width="34" height="34"><span>SHELFKHAS</span></a></header>
<main id="main">
<div class="gal">%(gallery)s</div>
<div class="card"><h1>%(t)s</h1><div class="chips"><span class="code">%(code)s</span><span>%(cname)s</span></div>
<div class="rows">%(rows)s</div>%(descp)s</div>
<div class="acts">
<a class="btn wa" href="https://wa.me/%(wa)s?text=%(watxt)s" target="_blank" rel="noopener">ثبت درخواست سفارش در واتساپ</a>
<div class="two"><a class="btn tel" href="tel:%(tel)s">تماس</a><a class="btn" href="%(catlink)s">دیدن در کاتالوگ</a></div>
%(basalam)s
<button class="btn" id="sh" type="button">اشتراک‌گذاری این کار</button>
</div>
%(moreh)s
</main>
<footer>%(brand)s · طراحی و ساخت سفارشی MDF</footer>
</div>
<script>
document.getElementById('sh').onclick=function(){var d={title:%(tj)s,text:%(tj)s,url:location.href};
if(navigator.share){navigator.share(d).catch(function(){});return}
try{navigator.clipboard.writeText(d.url);this.textContent='لینک کپی شد'}catch(e){prompt('لینک:',d.url)}};
</script>
</body></html>
''' % dict(t=esc(t), brand=BRAND, desc=esc(desc), url=esc(url), og=esc(og_url), ld=json.dumps(ld, ensure_ascii=False).replace('</', '<\\/'),
           gallery=gallery, code=esc(code), cname=esc(cname), rows=rows,
           descp=('<p class="d">%s</p>' % esc(w['desc'])) if w.get('desc') else '',
           wa=PHONE_WA, watxt=quote(wa_txt), tel=PHONE_TEL, catlink=esc(cat_link), basalam=basalam,
           moreh=('<h2>کارهای دیگر این دسته</h2><div class="more">%s</div>' % more) if more else '',
           tj=json.dumps(t + ' | ' + BRAND, ensure_ascii=False))

if __name__ == '__main__':
    main()
