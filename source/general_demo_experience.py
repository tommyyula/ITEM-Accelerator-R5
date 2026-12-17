"""General-only visual and navigation enhancements, applied after the legacy build."""
import json
import re
from pathlib import Path
from bs4 import BeautifulSoup

SOURCE = Path(__file__).resolve().parent


def enhance_general(document):
    # Change only this generated deck's shell, never source/shell.html or workshop assets.
    document = document.replace("prefix='iss-r5-detailed-'", "prefix='item-general-v1-'")
    document = document.replace(
        "function offset(){return innerWidth<=700?document.querySelector('.chapter-rail').getBoundingClientRect().bottom+9:document.querySelector('.topbar').getBoundingClientRect().bottom+20}",
        "function offset(){return document.querySelector('.topbar').getBoundingClientRect().bottom+8}",
    )
    document = document.replace(
        "behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'", "behavior:'instant'"
    )
    document = document.replace(
        "renderDirectory();updateProgress()}\nfunction applyTheme()", "renderDirectory();if(window.ISS_MEETING)goTo(current);else updateProgress()}\nfunction applyTheme()"
    )
    document = document.replace("store.set('theme',theme);applyTheme()", "store.set('theme',theme);applyTheme();goTo(current)")
    document = document.replace(
        "document.getElementById('next').disabled=pos>=v.length-1}",
        "document.getElementById('next').disabled=pos>=v.length-1;document.dispatchEvent(new CustomEvent('general:page',{detail:current}))}",
    )
    # General notes stay separate; the existing JSON import remains explicit.
    document = document.replace("NOTE_KEY = 'iss-r5.discussion.notes'", "NOTE_KEY = 'item-general.discussion.notes'")
    document = document.replace("let tick=false;function onScroll()", "let generalAnchor=null;const releaseAnchor=()=>{generalAnchor=null};window.addEventListener('wheel',releaseAnchor,{passive:true});window.addEventListener('touchstart',releaseAnchor,{passive:true});window.addEventListener('pointerdown',e=>{if(e.target===root)releaseAnchor()});document.addEventListener('keydown',e=>{if(['ArrowUp','ArrowDown',' ','Home','End','PageUp','PageDown'].includes(e.key))releaseAnchor()});let tick=false;function onScroll()")
    document = document.replace("current=i;scenes[i].classList", "generalAnchor=i;current=i;scenes[i].classList")
    document = document.replace("tick=false;const v=visible();let found", "tick=false;if(generalAnchor!==null){current=generalAnchor;updateProgress();return}const v=visible();let found")
    document = document.replace("function applyVisibility(){scenes.forEach", "function applyVisibility(){generalAnchor=null;scenes.forEach")
    document = document.replace("goTo,setDay,visible,openReader}", "goTo,setDay,visible,openReader,realign(){if(generalAnchor!==null)goTo(generalAnchor)}}")
    soup = BeautifulSoup(document, "html.parser")
    soup.html['data-general'] = 'true'
    soup.html['data-focus'] = 'true'  # an unobstructed stage; chapters remain one click away
    for legacy_style in soup.select('style'):
        if legacy_style.string:
            legacy_style.string = re.sub(r'#(?:007f86|2c5f6b)\b', 'var(--accent)', legacy_style.string, flags=re.I)
    style = soup.new_tag('style', id='general-demo-style')
    style.string = (SOURCE / 'general_demo.css').read_text()
    soup.head.append(style)
    cover = soup.select_one('#r4_cover .page-inner')
    hero = BeautifulSoup((SOURCE / 'general_demo_hero.svg').read_text(), 'html.parser').svg
    cover.find("p").insert_after(hero)
    # Derive real chapter openings instead of inventing IDs or new narrative copy.
    pages = json.loads(soup.select_one('#page-data').string)['pages']
    routes = [next(p['id'] for p in pages if p['chapter'] == chapter) for chapter in [1, 2, 3, 4, 5]]
    for cell, target in zip(soup.select('#r4_day1_agenda tbody th'), routes):
        link = soup.new_tag('a', href='#'+target, attrs={'class':'general-route', 'data-general-route':''})
        for node in list(cell.contents):
            link.append(node.extract())
        cell.append(link)
    for table in soup.select('.scene table'):
        if table.find_parent(id='r4_day1_agenda'):
            continue
        wrapper = soup.new_tag('div', attrs={'class':'general-table-scroll', 'tabindex':'0', 'role':'region', 'aria-label':'表格，可横向滚动 / Table, scroll horizontally'})
        table.wrap(wrapper)
    controls = soup.select_one('.controls')
    focus = BeautifulSoup('<button class="ctrl" id="focus-mode" data-general-ui aria-expanded="false" aria-controls="general-chapters"><span class="zh">章节</span><span class="en">Chapters</span></button>', 'html.parser').button
    controls.insert(0, focus)
    soup.select_one('.chapter-rail')['id'] = 'general-chapters'
    footer = soup.select_one('.bottom-bar')
    footer.append(BeautifulSoup('<label class="page-jump" data-general-ui><span class="zh">跳至页</span><span class="en">Go to</span><input id="page-number" type="number" min="1" max="82" value="1" aria-label="跳至原页码 / Go to original page number"></label><button class="ctrl" id="cases-home" data-general-ui><span class="zh">案例总览 ↗</span><span class="en">All cases ↗</span></button>', 'html.parser'))
    script = soup.new_tag('script', id='general-demo-interactions')
    script.string = (SOURCE / 'general_demo.js').read_text()
    soup.body.append(script)
    return str(soup)
