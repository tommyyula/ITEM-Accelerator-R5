"""Preserve General's source contract against the approved 82-page baseline.

Run: python3 -m unittest discover -s source -p test_general_demo.py -v
Requires requirements-dev.txt and the baseline Git object (2bfb6ff).
"""
from collections import Counter
import json
from pathlib import Path
import subprocess
import unittest

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
BASELINE = '2bfb6ff'


def original(path):
    return BeautifulSoup(subprocess.check_output(['git', 'show', f'{BASELINE}:{path}'], cwd=ROOT), 'html.parser')


def assets(scene):
    return Counter((node.name, attr, node[attr]) for node in scene.select('a, img, video, audio, source, iframe, track')
                   for attr in ('href', 'src', 'poster', 'type', 'data-video-id', 'data-case-id') if node.has_attr(attr))


class GeneralPreservationTests(unittest.TestCase):
    def test_all_pages_keep_copy_order_metadata_links_and_media(self):
        for path in ('general/index.html', 'Item_General_Demo.html'):
            with self.subTest(entry=path):
                before = original(path)
                after = BeautifulSoup((ROOT / path).read_text(), 'html.parser')
                old_pages, new_pages = before.select('.scene'), after.select('.scene')
                self.assertEqual(len(new_pages), 82)
                self.assertEqual([p['id'] for p in old_pages], [p['id'] for p in new_pages])
                for old, new in zip(old_pages, new_pages):
                    with self.subTest(page=old['id']):
                        self.assertEqual(list(old.stripped_strings), list(new.stripped_strings))
                        for attr in ('data-md', 'data-chapter', 'data-day', 'data-index'):
                            self.assertEqual(old.get(attr), new.get(attr))
                        added = assets(new) - assets(old)
                        removed = assets(old) - assets(new)
                        self.assertFalse(removed)
                        if old['id'] == 'r4_day1_agenda':
                            self.assertEqual(sum(added.values()), 5)
                            self.assertTrue(all(tag == 'a' and attr == 'href' and value.startswith('#') for tag, attr, value in added))
                            for link in new.select('a[data-general-route]'):
                                self.assertIsNotNone(after.find(id=link['href'][1:]))
                        else:
                            self.assertFalse(added)
                for selector in ('#page-data', '#md-source', '#general-demo-media'):
                    self.assertEqual(json.loads(before.select_one(selector).string), json.loads(after.select_one(selector).string))
                self.assertEqual(before.select_one('#reader-content').get_text(), after.select_one('#reader-content').get_text())
                self.assertEqual([a.get('href') for a in before.select('#resource-modal a')], [a.get('href') for a in after.select('#resource-modal a')])
                self.assertEqual([a['href'] for a in before.select('#r5_case_overview a.case')], [a['href'] for a in after.select('#r5_case_overview a.case')])

    def test_entries_share_the_same_enhancement_and_keep_default_languages(self):
        root = BeautifulSoup((ROOT / 'Item_General_Demo.html').read_text(), 'html.parser')
        pages = BeautifulSoup((ROOT / 'general/index.html').read_text(), 'html.parser')
        for selector in ('#general-demo-style', '#general-demo-interactions'):
            self.assertEqual(root.select_one(selector).string, pages.select_one(selector).string)
        self.assertIn("get('lang','zh')", str(root))
        self.assertIn("get('lang','en')", str(pages))
        for deck in (root, pages):
            self.assertIn("prefix='item-general-v1-'", str(deck))
            self.assertIn("NOTE_KEY = 'item-general.discussion.notes'", str(deck))
            self.assertNotIn("localStorage.getItem('iss-r5.discussion.notes')", str(deck))


if __name__ == '__main__':
    unittest.main()
