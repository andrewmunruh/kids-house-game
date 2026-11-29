#!/usr/bin/env python3
"""Runtime check: always-on CSS twinkle on the holiday tree and light string,
respects prefers-reduced-motion, and does not introduce a powerable `on` flag."""
import os, shutil, sys, threading, time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DIST = Path(os.environ.get('DIST', str(ROOT / 'notes' / 'dist-b2')))
PORT = int(os.environ.get('PORT', '5340'))
URL = f'http://127.0.0.1:{PORT}/kids-house-game/'
KINDS = ('pack:wc-holiday-tree', 'pack:wc-twinkle-string')
fails = []

def check(name, ok, extra=''):
    print(('PASS ' if ok else 'FAIL ') + name + ((' ' + extra) if extra else ''), flush=True)
    if not ok:
        fails.append(name)

def make_handler(directory: Path):
    class H(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)
        def log_message(self, *a):
            pass
    return H

def serve(dist: Path, port: int):
    www = Path(f'/tmp/b2-www-{port}')
    if www.exists():
        shutil.rmtree(www)
    www.mkdir(parents=True)
    os.symlink(dist.resolve(), www / 'kids-house-game')
    httpd = ThreadingHTTPServer(('127.0.0.1', port), make_handler(www))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd

def boot(page, url):
    page.goto(url, wait_until='domcontentloaded')
    page.evaluate("localStorage.setItem('cozy-whatsnew','999')")
    page.reload(wait_until='domcontentloaded')
    page.wait_for_function('() => window.__store && window.__store.get', timeout=20000)
    page.evaluate("""() => {
      if (window.__store.get().currentRoom !== 'living')
        window.__store.dispatch({ type: 'room/switch', room: 'living' });
      window.__store.dispatch({ type: 'item/add', room: 'living',
        item: { id: 'tw-tree', kind: 'pack:wc-holiday-tree', x: 1000, y: 540, flip: false, z: 20, scale: 1 } });
      window.__store.dispatch({ type: 'item/add', room: 'living',
        item: { id: 'tw-str', kind: 'pack:wc-twinkle-string', x: 1000, y: 180, flip: false, z: 21, scale: 1 } });
    }""")
    page.wait_for_function(
        """() => KINDS.every(k => document.querySelector(`.item[data-kind="${k}"]`))""".replace('KINDS', str(list(KINDS))),
        timeout=20000,
    )
    page.wait_for_timeout(300)

def overlay_style(page, kind, reduced):
    return page.evaluate(
        """({kind}) => {
          const el = document.querySelector(`.item[data-kind="${kind}"]`);
          if (!el) return null;
          const item = {
            hasClass: el.classList.contains('is-twinkle'),
            on: el.dataset.on || (window.__store.get().rooms.living.items.find(i => i.kind === kind) || {}).on || null,
          };
          const cs = getComputedStyle(el.querySelector('.inner'), '::after');
          return {
            ...item,
            content: cs.content,
            animation: cs.animationName,
            duration: cs.animationDuration,
            playState: cs.animationPlayState,
            opacity: cs.opacity,
          };
        }""",
        {'kind': kind},
    )

def main():
    if not (DIST / 'index.html').exists():
        print('FAIL dist missing at', DIST, file=sys.stderr)
        return 2
    httpd = serve(DIST, PORT)
    time.sleep(0.2)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={'width': 1180, 'height': 820}).new_page()
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        boot(page, URL)
        for kind in KINDS:
            st = overlay_style(page, kind, False)
            check(f'{kind} has is-twinkle', st and st['hasClass'])
            check(f'{kind} has no on flag', st and not st['on'])
            check(f'{kind} overlay is painted', st and st['content'] not in ('none', 'normal', ''))
            anim = (st or {}).get('animation') or 'none'
            check(f'{kind} animates twinkle', 'holidayTwinkle' in anim or (anim != 'none' and anim != ''))
        check('no page errors (motion on)', not errs, '; '.join(errs))

        page2 = browser.new_context(
            viewport={'width': 1180, 'height': 820},
            reduced_motion='reduce',
        ).new_page()
        errs2 = []
        page2.on('pageerror', lambda e: errs2.append(str(e)))
        boot(page2, URL)
        for kind in KINDS:
            st = overlay_style(page2, kind, True)
            check(f'{kind} keeps is-twinkle under reduced motion', st and st['hasClass'])
            check(f'{kind} keeps a static overlay under reduced motion', st and st['content'] not in ('none', 'normal', '') and float(st['opacity'] or 0) > 0.2)
            anim = (st or {}).get('animation') or 'none'
            check(f'{kind} animation disabled under reduced motion', anim in ('none', ''))
        check('no page errors (reduced motion)', not errs2, '; '.join(errs2))
        browser.close()
    httpd.shutdown()
    print('done', 'fails', len(fails))
    return 0 if not fails else 1

if __name__ == '__main__':
    raise SystemExit(main())
