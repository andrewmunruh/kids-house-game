# Opening the house with prefers-reduced-motion: reduce must keep the same
# framing as no-preference: the avatar, the Backyard door, and its label in
# view, and both pan arrows on a first living-room open. Also the backyard
# "Back inside" label at 820x1180 under reduce.
import os, shutil, sys, threading, time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DIST = Path(os.environ.get('DIST', str(ROOT / 'notes' / 'dist-tip')))
PORT = int(os.environ.get('PORT', '5341'))
URL = os.environ.get('URL', f'http://127.0.0.1:{PORT}/kids-house-game/')
BROWSERS = [b for b in os.environ.get('BROWSERS', 'chromium,webkit').split(',') if b]
# Skip the built-in server when URL already points at a running build.
SERVE = os.environ.get('SERVE', '1' if 'PORT' in os.environ or 'DIST' in os.environ or 'URL' not in os.environ else '0') != '0'
LIVING_SIZES = [(1180, 820), (820, 1180), (390, 844)]
fails = passes = 0

os.environ.setdefault('GIO_MODULE_DIR', '/workspace/tools/gio-mods')
_ld = '/workspace/.wkdeps/root/usr/lib/x86_64-linux-gnu:/workspace/.wkdeps/root/usr/lib/x86_64-linux-gnu/enchant-2'
if Path('/workspace/.wkdeps/root/usr/lib/x86_64-linux-gnu').is_dir():
    os.environ['LD_LIBRARY_PATH'] = _ld + (':' + os.environ['LD_LIBRARY_PATH'] if os.environ.get('LD_LIBRARY_PATH') else '')

def rec(ok, name, extra=''):
    global fails, passes
    if ok:
        passes += 1
        print('PASS', name, extra, flush=True)
    else:
        fails += 1
        print('FAIL', name, extra, flush=True)

SKIP_WN = (
    "localStorage.setItem('cozy-whatsnew','999');"
    "localStorage.setItem('avatar-intro','1');"
    "localStorage.setItem('cozy-welcome','1');"
)

MEASURE = """() => {
  const stage = document.getElementById('stage');
  if (!stage) return { ok: false, reason: 'no stage' };
  const box = el => {
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { l: r.left, r: r.right, t: r.top, b: r.bottom, w: r.width, h: r.height };
  };
  const stageR = box(stage);
  const overlapW = (a, s) => Math.min(a.r, s.r) - Math.max(a.l, s.l);
  const overlapH = (a, s) => Math.min(a.b, s.b) - Math.max(a.t, s.t);
  const onStage = (b, minW) => !!(b && overlapW(b, stageR) > (minW ?? Math.max(16, b.w * 0.3)) && overlapH(b, stageR) > 8);
  const kid = document.querySelector('#layer .char.avatar.mine') || document.querySelector('#layer .char');
  const door = document.querySelector('.yardDoor');
  const art = door && door.querySelector('.doorArt');
  const hint = door && door.querySelector('.yardHintLabel');
  const hintVis = hint && getComputedStyle(hint).visibility !== 'hidden'
    && getComputedStyle(hint).display !== 'none'
    && (parseFloat(getComputedStyle(hint).opacity) || 1) > 0.05;
  const artB = box(art) || box(door);
  const hintB = box(hint);
  const kidB = box(kid);
  const cx = b => (b.l + b.r) / 2;
  const labelOnDoor = !!(hintVis && hintB && artB
    && Math.abs(cx(hintB) - cx(artB)) <= Math.max(24, artB.w * 0.6)
    && hintB.b <= artB.t + 24 && hintB.b >= artB.t - 80);
  const cam = window.__cam ? window.__cam.get() : null;
  const viewW = parseFloat(stage.style.width) || 1000;
  const maxCam = Math.max(0, 2400 - viewW);
  const doorTx = door && door.style.transform ? door.style.transform : '';
  const m = /translate\\(([-0-9.]+)px/.exec(doorTx);
  const doorTxPx = m ? Math.abs(parseFloat(m[1])) : 0;
  const s = window.__store ? window.__store.get() : null;
  const nl = document.getElementById('nudgeL');
  const nr = document.getElementById('nudgeR');
  return {
    ok: true,
    room: s && s.currentRoom,
    cam, viewW, maxCam, doorTxPx,
    kidOnStage: onStage(kidB, 8),
    doorOnStage: onStage(artB, Math.max(16, (artB && artB.w || 0) * 0.3)),
    labelShown: !!(hintVis && hintB && overlapW(hintB, stageR) > 8 && overlapH(hintB, stageR) > 8),
    labelOnDoor,
    labelText: hint ? (hint.innerText || '').trim() : '',
    labelVis: hint ? getComputedStyle(hint).visibility : null,
    nudgeLOff: !!(nl && nl.classList.contains('off')),
    nudgeROff: !!(nr && nr.classList.contains('off')),
  };
}"""

def make_handler(directory: Path):
    class H(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)
        def log_message(self, *a):
            pass
    return H

def serve(dist: Path, port: int):
    www = Path(f'/tmp/rm-open-www-{port}')
    if www.exists():
        shutil.rmtree(www)
    www.mkdir(parents=True)
    os.symlink(dist.resolve(), www / 'kids-house-game')
    httpd = ThreadingHTTPServer(('127.0.0.1', port), make_handler(www))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd

def dismiss(page):
    page.wait_for_selector('#stage', timeout=20000)
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      document.querySelector('#phoneOk')?.click();
      document.querySelector('#wnGo')?.click();
      document.querySelector('.whatsNew .wnGo')?.click();
    }""")

def wait_art(page, timeout=15000):
    page.wait_for_function("() => !!document.querySelector('#stage.sceneArtOn, .sceneArtOn')", timeout=timeout)
    page.wait_for_function(
        """() => {
          const imgs = [...document.querySelectorAll('.item img.artimg')];
          if (!imgs.length) return true;
          return imgs.every(im => im.complete && im.naturalWidth > 0 && !im.classList.contains('imgwait'));
        }""",
        timeout=timeout,
    )
    page.wait_for_timeout(400)

def open_house(page, url):
    page.goto(url, wait_until='domcontentloaded', timeout=60000)
    dismiss(page)
    page.wait_for_function('() => window.__store && window.__cam', timeout=20000)
    page.evaluate("""() => {
      if (window.__store.get().currentRoom !== 'living')
        window.__store.dispatch({ type: 'room/switch', room: 'living' });
    }""")
    wait_art(page)
    # One more frame so fit() / placeYardHints settle after art.
    page.wait_for_timeout(300)

def go_backyard(page):
    page.evaluate("() => window.__store.dispatch({ type: 'room/switch', room: 'backyard' })")
    page.wait_for_function("() => window.__store.get().currentRoom === 'backyard'", timeout=8000)
    wait_art(page)
    page.wait_for_timeout(300)

def cam_ok(m):
    if m.get('cam') is None or m.get('maxCam') is None:
        return False
    # Not parked at either end of the 2400-wide room.
    return m['cam'] > 20 and m['cam'] < m['maxCam'] - 20

def living_ok(m):
    return (
        m.get('ok') and m.get('room') == 'living'
        and cam_ok(m)
        and m.get('kidOnStage') and m.get('doorOnStage')
        and m.get('labelShown') and m.get('labelOnDoor')
        and m.get('labelText') == 'Backyard'
        and m.get('doorTxPx', 9999) < 400
        and not m.get('nudgeLOff') and not m.get('nudgeROff')
    )

def run_size(browser, bname, w, h, url):
    tag = f'{bname} {w}x{h}'
    phone = min(w, h) < 500
    # no-preference first, then reduce, and compare framing
    cams = {}
    for rm in ('no-preference', 'reduce'):
        ctx = browser.new_context(
            viewport={'width': w, 'height': h},
            has_touch=True,
            is_mobile=phone,
            service_workers='block',
            reduced_motion=rm,
        )
        ctx.add_init_script(SKIP_WN)
        page = ctx.new_page()
        try:
            open_house(page, url)
            m = page.evaluate(MEASURE)
            cams[rm] = m.get('cam')
            rec(living_ok(m), f'{tag} {rm} living opening has avatar, door, label, both arrows', m)
        except Exception as e:
            rec(False, f'{tag} {rm} living opening', f'{type(e).__name__}: {e}')
        finally:
            ctx.close()
    if cams.get('no-preference') is not None and cams.get('reduce') is not None:
        rec(abs(cams['reduce'] - cams['no-preference']) < 80,
            f'{tag} reduce cam matches no-preference framing',
            f"nopref={cams['no-preference']} reduce={cams['reduce']}")

def run_backyard(browser, bname, url):
    tag = f'{bname} 820x1180'
    ctx = browser.new_context(
        viewport={'width': 820, 'height': 1180},
        has_touch=True,
        is_mobile=False,
        service_workers='block',
        reduced_motion='reduce',
    )
    ctx.add_init_script(SKIP_WN)
    page = ctx.new_page()
    try:
        open_house(page, url)
        go_backyard(page)
        m = page.evaluate(MEASURE)
        ok = (
            m.get('ok') and m.get('room') == 'backyard'
            and m.get('doorOnStage')
            and m.get('labelShown') and m.get('labelOnDoor')
            and m.get('labelText') == 'Back inside'
            and m.get('doorTxPx', 9999) < 400
        )
        rec(ok, f'{tag} reduce Back inside label visible on the door', m)
    except Exception as e:
        rec(False, f'{tag} reduce Back inside label', f'{type(e).__name__}: {e}')
    finally:
        ctx.close()

def main():
    httpd = None
    url = URL
    if SERVE:
        if not (DIST / 'index.html').exists():
            print('FAIL dist missing at', DIST, file=sys.stderr)
            return 2
        httpd = serve(DIST, PORT)
        time.sleep(0.25)
        url = f'http://127.0.0.1:{PORT}/kids-house-game/'
    with sync_playwright() as p:
        for bname in BROWSERS:
            browser = getattr(p, bname).launch()
            try:
                for w, h in LIVING_SIZES:
                    run_size(browser, bname, w, h, url)
                run_backyard(browser, bname, url)
            finally:
                browser.close()
    if httpd:
        httpd.shutdown()
    print(f'RESULT {passes} pass {fails} fail', flush=True)
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())
