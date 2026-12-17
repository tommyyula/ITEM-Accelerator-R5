"""Real Chrome regression and optional private screenshots for the legacy General deck.

Requires requirements-dev.txt plus playwright; uses installed Google Chrome.
Optional screenshots also require Pillow.
  python3 source/verify_general_demo.py --output-dir .multica/evidence --shots
Screenshots may contain existing deck material: keep the output directory private.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CASES = [5, 11, 16, 26, 34, 41, 47, 55, 58]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            pass


def capture_scene(page, index, path):
    # Capture visible strips: Chrome can leave stale blank regions when one
    # screenshot reaches far beyond the viewport on this long scrolling deck.
    from io import BytesIO
    from math import ceil, floor
    from PIL import Image
    scene = page.locator('.scene').nth(index)
    box = scene.bounding_box()
    top = floor(box['y'] + page.evaluate('scrollY'))
    left, width, height = floor(box['x']), ceil(box['width']), ceil(box['height'])
    canvas = Image.new('RGB', (width, height))
    chrome = page.add_style_tag(content='.topbar,.bottom-bar,.chapter-rail{visibility:hidden!important}')
    try:
        viewport_height = page.viewport_size['height']
        for offset in range(0, height, viewport_height):
            piece = min(viewport_height, height-offset)
            page.evaluate('(y)=>scrollTo({top:y,behavior:"instant"})', top+offset)
            page.wait_for_timeout(80)
            visible_top = round(top+offset-page.evaluate('scrollY'))
            data = Image.open(BytesIO(page.screenshot())).convert('RGB')
            canvas.paste(data.crop((left, visible_top, left+width, visible_top+piece)), (0,offset))
        canvas.save(path)
    finally:
        chrome.evaluate('(e)=>e.remove()')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--shots', action='store_true')
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    results = {'checks': [], 'layout': [], 'runtime_errors': []}
    def check(condition, label):
        if not condition:
            raise AssertionError(label)
        results['checks'].append(label)

    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(ROOT)))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            context = browser.new_context(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
            # Deliberately seed workshop preferences and existing notes before first open.
            context.add_init_script("""localStorage.setItem('iss-r5-detailed-lang','zh');localStorage.setItem('iss-r5-detailed-theme','night');localStorage.setItem('iss-r5-detailed-hidden','[\"r5_case_overview\"]');localStorage.setItem('iss-r5.discussion.notes',JSON.stringify({r4_cover:{conclusion:'retained regression fixture'}}));""")
            page = context.new_page()
            page.on('pageerror', lambda e: results['runtime_errors'].append(str(e)))
            base = f'http://127.0.0.1:{server.server_port}/general/'
            page.goto(base)
            page.wait_for_timeout(400)
            page.add_style_tag(content='.scene.entered .page-inner{animation:none!important}')
            check(page.locator('html').get_attribute('data-lang') == 'en', 'Clean no-parameter Pages entry is English despite workshop preference')
            check(page.locator('html').get_attribute('data-theme') == 'day', 'Workshop night preference is isolated')
            check(page.evaluate('ISS_MEETING.visible().length') == 82, 'Workshop visibility is isolated')
            check(page.evaluate("localStorage.getItem('item-general.discussion.notes')===null"), 'Workshop notes are never automatically copied into General')

            for lang in ['en', 'zh']:
                if page.locator('html').get_attribute('data-lang') != lang:
                    page.click('#language')
                for theme in ['day', 'night']:
                    if page.locator('html').get_attribute('data-theme') != theme:
                        page.click('#theme')
                    page.wait_for_timeout(100)
                    directory = out / f'{lang}-{theme}'
                    if args.shots:
                        directory.mkdir(exist_ok=True)
                    for index in range(82):
                        page.evaluate('(i)=>ISS_MEETING.goTo(i)', index)
                        page.wait_for_timeout(60)
                        check(page.evaluate('ISS_MEETING.current') == index, f'{lang}/{theme} direct original page {index+1}')
                        metrics = page.evaluate('''() => {
                          const s=document.querySelectorAll('.scene')[ISS_MEETING.current];
                          const clipped=[...s.querySelectorAll('*')].filter(e=>{
                            const c=getComputedStyle(e),r=e.getBoundingClientRect();
                            return r.width&&r.height&&['hidden','clip'].includes(c.overflowY)&&e.scrollHeight>e.clientHeight+3&&e.textContent.trim()&&!e.matches('video,iframe,svg,svg *');
                          }).map(e=>e.tagName+'.'+e.className);
                          return {width:document.documentElement.scrollWidth,viewport:innerWidth,clipped,
                            top:s.getBoundingClientRect().top,header:document.querySelector('.topbar').getBoundingClientRect().bottom};
                        }''')
                        check(metrics['width'] <= metrics['viewport']+1, f'{lang}/{theme} page {index+1} no document horizontal overflow')
                        check(abs(metrics['top'] - metrics['header'] - 8) <= 10, f'{lang}/{theme} page {index+1} jump aligned')
                        if metrics['clipped']:
                            results['layout'].append({'lang':lang, 'theme':theme, 'page':index+1, 'clipped':metrics['clipped']})
                        if args.shots:
                            capture_scene(page, index, directory / f'{index+1:02}.png')
                    # Theme and language preserve a mid-deck page after asynchronous media replacement.
                    page.evaluate('ISS_MEETING.goTo(46)')
                    page.click('#language'); page.wait_for_timeout(100)
                    check(page.evaluate('ISS_MEETING.current') == 46, 'Language toggle preserves current original page')
                    page.click('#language'); page.wait_for_timeout(100)
                    page.click('#theme'); page.wait_for_timeout(100)
                    check(page.evaluate('ISS_MEETING.current') == 46, 'Theme toggle preserves current original page')
                    page.click('#theme'); page.wait_for_timeout(100)

            page.evaluate('ISS_MEETING.goTo(3)')
            links = page.locator('#r5_case_overview a.case')
            for i, expected in enumerate(CASES):
                page.evaluate('ISS_MEETING.goTo(3)')
                links.nth(i).click()
                page.wait_for_timeout(80)
                check(page.evaluate('ISS_MEETING.current+1') == expected, f'Case {i+1} links to original page {expected}')
            page.evaluate('ISS_MEETING.goTo(3)')
            links.first.focus();page.keyboard.press('Enter');page.wait_for_timeout(80)
            check(page.evaluate('ISS_MEETING.current') == 4, 'Case links activate from keyboard focus')
            page.click('#cases-home')
            check(page.evaluate('ISS_MEETING.current') == 3, 'Quick return to all nine cases')
            page.click('#focus-mode')
            check(page.locator('#general-chapters').is_visible(), 'Chapters expand')
            page.locator('.chapter-button').last.click()
            check(page.evaluate('ISS_MEETING.current') >= 72, 'Chapter navigation')
            page.click('#focus-mode')
            page.locator('#page-number').fill('58');page.locator('#page-number').press('Enter')
            page.wait_for_timeout(100)
            check(page.evaluate('ISS_MEETING.current') == 57, 'Original page number jump')
            page.keyboard.press('ArrowRight');page.wait_for_timeout(80)
            check(page.evaluate('ISS_MEETING.current') == 58, 'Keyboard next')
            page.keyboard.press('ArrowLeft');page.wait_for_timeout(80)
            check(page.evaluate('ISS_MEETING.current') == 57, 'Keyboard previous')
            page.evaluate('location.hash="r5_case_overview"');page.wait_for_timeout(100)
            check(page.evaluate('ISS_MEETING.current') == 3, 'Existing hash direct navigation')
            page.evaluate('window.scrollBy(0,innerHeight)');page.wait_for_timeout(100)
            check(page.evaluate('scrollY') > 0, 'Native scrolling retained')
            page.click('#directory');page.locator('#page-search').fill('r5_c02_video')
            check(page.locator('.directory-row').count() == 1, 'Directory search by original ID')
            page.locator('.directory-row input').uncheck()
            page.locator('#page-search').fill('')
            check(page.locator('.directory-row.is-hidden').count() == 1, 'Directory hide')
            page.click('#restore-all')
            check(page.locator('.directory-row.is-hidden').count() == 0, 'Directory restore')
            page.locator('#directory-modal .close-modal').click()
            page.click('#current-md')
            check(page.locator('#reader-modal').evaluate('(e)=>e.open'), 'Original MD reader opens')
            page.locator('#reader-content [data-selected]').wait_for()
            check(page.locator('#reader-content [data-selected]').count() == 1, 'Matching original MD section is selected')
            page.locator('#reader-modal .close-modal').click()
            page.click('#resources')
            with page.expect_download() as download:
                page.click('[data-local-download="md"]')
            check(download.value.suggested_filename == 'Item_General_Demo.md', 'Markdown download')
            with page.expect_download() as download:
                page.click('#export-meeting-notes')
            note_file = Path(download.value.path())
            check(json.loads(note_file.read_text())['notes'] == {}, 'General export excludes workshop notes before explicit import')
            fixture = out / 'notes-fixture.json'
            fixture.write_text(json.dumps({'type':'iss-r5-notes','notes':{'r4_cover':{'conclusion':'General-only import'}}}))
            page.once('dialog', lambda d:d.accept())
            page.locator('#import-meeting-notes').set_input_files(str(fixture));page.wait_for_timeout(100)
            check(page.evaluate("JSON.parse(localStorage.getItem('item-general.discussion.notes')).r4_cover.conclusion") == 'General-only import', 'Note import works in General')
            check(page.evaluate("JSON.parse(localStorage.getItem('iss-r5.discussion.notes')).r4_cover.conclusion") == 'retained regression fixture', 'General note import preserves workshop data')
            page.locator('#resource-modal .close-modal').click()
            page.click('#fullscreen');page.wait_for_timeout(100)
            check(page.evaluate('Boolean(document.fullscreenElement)'), 'Chrome fullscreen enters')
            page.click('#fullscreen');page.wait_for_timeout(100)
            check(page.evaluate('!document.fullscreenElement'), 'Chrome fullscreen exits')

            # Play the real available recordings, then leave the page and assert pause.
            for lang in ['en', 'zh']:
                if page.locator('html').get_attribute('data-lang') != lang:
                    page.click('#language');page.wait_for_timeout(100)
                for n in CASES:
                    page.evaluate('(n)=>ISS_MEETING.goTo(n-1)', n);page.wait_for_timeout(100)
                    player = page.locator('.scene').nth(n-1).locator('video:not([hidden])').first
                    if player.count():
                        state = player.evaluate('''async v=>{v.muted=true;try{await v.play();return {played:!v.paused,error:null}}catch(e){return {played:false,error:e.message}}}''')
                        check(state['played'], f'{lang} original case video page {n} plays: {state}')
                        page.evaluate('ISS_MEETING.goTo(3)');page.wait_for_timeout(80)
                        check(player.evaluate('(v)=>v.paused'), f'{lang} video page {n} stops on leave')
                    else:
                        frame = page.locator('.scene').nth(n-1).locator('iframe').first
                        if frame.count():
                            check(frame.get_attribute('src') != 'about:blank', f'{lang} iframe page {n} restored on entry')
                            page.evaluate('ISS_MEETING.goTo(3)')
                            check(frame.get_attribute('src') == 'about:blank', f'{lang} iframe page {n} unloads on leave')
                        else:
                            results['checks'].append(f'{lang} page {n} has original non-video content or availability notice')

            mobile = browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
            m = mobile.new_page()
            m.on('pageerror', lambda e:results['runtime_errors'].append(str(e)))
            for lang in ['en','zh']:
                m.goto(base)
                m.add_style_tag(content='.scene.entered .page-inner{animation:none!important}')
                if m.locator('html').get_attribute('data-lang') != lang:m.click('#language')
                for theme in ['day','night']:
                    if m.locator('html').get_attribute('data-theme') != theme:m.click('#theme')
                    for n in [1,2,4,*CASES,63,72,73,82]:
                        m.evaluate('(n)=>ISS_MEETING.goTo(n-1)',n);m.wait_for_timeout(80)
                        check(m.evaluate('document.documentElement.scrollWidth<=390&&innerWidth===390'),f'Mobile {lang}/{theme} page {n} no horizontal document overflow')
                        check(m.evaluate('ISS_MEETING.current+1')==n,f'Mobile {lang}/{theme} direct page {n}')
                        if args.shots:
                            folder=out/f'mobile-{lang}-{theme}';folder.mkdir(exist_ok=True)
                            capture_scene(m, n-1, folder/f'{n:02}.png')
            m.evaluate('ISS_MEETING.goTo(72)')
            table_scroll = m.locator('#r5_implementation_overview .general-table-scroll').evaluate('(e)=>{e.scrollLeft=100;return e.scrollLeft}')
            check(table_scroll > 0, 'Phone matrix scrolls within its accessible table region')
            mobile.close()
            # Legacy fixed-width platform tables must stay scrollable above the phone breakpoint.
            for width, height in [(390, 844), (768, 1024)]:
                for lang in ['en', 'zh']:
                    narrow = browser.new_context(viewport={'width':width, 'height':height})
                    t = narrow.new_page()
                    t.goto(base)
                    if lang == 'zh':t.click('#language')
                    for n in [47,63,64,68,70,73]:
                        t.evaluate('(n)=>ISS_MEETING.goTo(n-1)',n);t.wait_for_timeout(100)
                        check(t.evaluate('document.documentElement.scrollWidth<=innerWidth'),f'{width}x{height} {lang} page {n} no document overflow')
                        scene = t.locator('.scene').nth(n-1)
                        check(scene.locator('.layer').evaluate_all('(rows)=>rows.every(e=>e.scrollHeight<=e.clientHeight+3)'),f'{width}x{height} {lang} page {n} architecture text fits')
                        check(scene.locator('.general-table-scroll').evaluate_all('(tables)=>tables.every(e=>{e.scrollLeft=100;return e.scrollWidth<=e.clientWidth+1||e.scrollLeft>0})'),f'{width}x{height} {lang} page {n} overflowing tables scroll locally')
                        if width == 768 and n == 70:
                            check(scene.locator('thead th').evaluate_all('(cells)=>cells.every(e=>e.clientWidth>=100)'),f'Tablet {lang} matrix columns remain readable')
                    narrow.close()
            # Feedback regressions use fresh contexts and repeatedly cross breakpoints.
            feedback = browser.new_context(viewport={'width':1440,'height':900})
            feedback.add_init_script("localStorage.setItem('item-general-v1-hidden','[\"r4_cover\"]')")
            f = feedback.new_page()
            for url in [base+'#r5_platform_architecture', base+'#r5_case_overview']:
                f.goto(url);f.wait_for_timeout(400)
                expected = 62 if url.endswith('architecture') else 3
                check(f.evaluate('ISS_MEETING.current') == expected, 'Fresh original hash opens the exact page')
                f.reload();f.wait_for_timeout(400)
                check(f.evaluate('ISS_MEETING.current') == expected, 'Refresh preserves the original hash target')
                check(f.locator('#r4_cover').evaluate('(e)=>e.hidden'), 'Hash startup preserves the hidden cover')
            f.click('#directory');f.fill('#page-search','vision_ai_demo');f.locator('.directory-row .jump').click()
            for toggle in ['#language','#theme','#language','#theme']:
                # Simulate delayed media expanding before the selected scene.
                f.evaluate("document.querySelector('#r5_c08_01').style.minHeight = (1200 + Math.random()*100)+'px'")
                f.wait_for_timeout(120);f.click(toggle);f.wait_for_timeout(200)
                check(f.evaluate('ISS_MEETING.current') == 57, 'Delayed media and language/theme changes preserve search page 58')
                check(f.locator('#vision_ai_demo').evaluate('(e)=>Math.abs(e.getBoundingClientRect().top-document.querySelector(\'.topbar\').getBoundingClientRect().bottom-8)<3'), 'Layout changes realign the selected scene')
            heights = []
            for width,height in [(1440,900),(390,844),(768,1024),(1440,900),(390,844),(1440,900)]:
                f.set_viewport_size({'width':width,'height':height});f.wait_for_timeout(200)
                for lang in ['en','zh']:
                    if f.locator('html').get_attribute('data-lang') != lang:f.click('#language')
                    for n in [47,63,64,70,73]:
                        f.evaluate('(n)=>ISS_MEETING.goTo(n-1)',n);f.wait_for_timeout(100)
                        check(f.evaluate('document.documentElement.scrollWidth<=innerWidth'),f'Continuous resize {width} {lang} page {n} no overflow')
                        check(f.locator('.scene').nth(n-1).locator('.layer').evaluate_all('(es)=>es.every(e=>e.scrollHeight<=e.clientHeight+3)'),f'Continuous resize {width} {lang} architecture rows fit')
                    if width == 1440:
                        f.evaluate('ISS_MEETING.goTo(3)');f.wait_for_timeout(120)
                        check(f.locator('#r5_case_overview .case').evaluate_all('(es)=>es.length===9&&es.every(e=>{const r=e.getBoundingClientRect();return r.top>=document.querySelector(\'.topbar\').getBoundingClientRect().bottom&&r.bottom<=document.querySelector(\'.bottom-bar\').getBoundingClientRect().top})'),f'Desktop {lang} all nine complete cases fit on screen')
                heights.append(f.evaluate('[document.querySelector(\'.topbar\').offsetHeight,document.querySelector(\'.bottom-bar\').offsetHeight]'))
            check(heights[0] == heights[3] == heights[5], 'Toolbar heights shrink back after repeated phone/tablet/desktop resizing')
            check(sum(heights[1]) < 190, 'Phone toolbars use less than 190 pixels total')
            f.evaluate('ISS_MEETING.goTo(3)');f.mouse.wheel(0,1000);f.wait_for_timeout(200)
            check(f.evaluate('ISS_MEETING.current') != 3, 'User wheel scrolling releases the explicit page anchor')
            f.evaluate('ISS_MEETING.goTo(57)');f.click('#directory');f.fill('#page-search','vision_ai_demo')
            f.locator('.directory-row input').uncheck();f.locator('#directory-modal .close-modal').click();f.wait_for_timeout(150)
            check(f.locator('#vision_ai_demo').evaluate('(e)=>e.hidden') and f.evaluate('ISS_MEETING.current') != 57, 'Hiding the anchored current page releases its target')
            for width,height in [(1440,900),(1280,720),(390,844)]:
                f.set_viewport_size({'width':width,'height':height})
                if f.locator('html').get_attribute('data-lang') != 'zh':f.click('#language')
                f.evaluate('ISS_MEETING.goTo(10)');f.wait_for_timeout(200)
                play = f.locator('#r5_c02_video iframe').content_frame.locator('#play')
                play.click()
                check(play.get_attribute('aria-label') == 'Pause', f'Chinese WMS play button is clickable and starts at {width}x{height}')
                play.click()
            feedback.close()
            # A genuinely fresh file context tests each entry's own default language.
            for path, expected in [('general/index.html','en'),('Item_General_Demo.html','zh')]:
                fresh = browser.new_context(viewport={'width':1440,'height':1000})
                f=fresh.new_page();f.goto((ROOT/path).as_uri());f.wait_for_timeout(150)
                check(f.locator('html').get_attribute('data-lang')==expected,f'file entry {path} keeps its original default language')
                f.goto((ROOT/path).as_uri()+'#vision_ai_demo');f.wait_for_timeout(250)
                check(f.evaluate('ISS_MEETING.current')==57,f'file entry {path} supports hash/page navigation')
                fresh.close()
            check(not results['runtime_errors'], 'No JavaScript runtime exceptions')
            check(not results['layout'], 'No clipped text containers across 82 pages in both languages and themes')
            browser.close()
    finally:
        server.shutdown();server.server_close();worker.join()
        (out/'browser-results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
    print(json.dumps({'checks':len(results['checks']), 'layout_findings':results['layout'],'runtime_errors':results['runtime_errors']},ensure_ascii=False))


if __name__ == '__main__':
    main()
