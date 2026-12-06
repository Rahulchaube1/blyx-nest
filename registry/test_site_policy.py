import importlib.util
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nest_public_site', ROOT/'registry/site.py')
site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site)


class SitePolicyTest(unittest.TestCase):
    def test_publish_html_and_api_preserve_old_files_but_recommend_available_versions(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('web','entries/linearfit','archives/linearfit','entries/moments','archives/moments'):
                shutil.copytree(ROOT/name, root/name)
            (root/'registry').mkdir()
            for name in ('tools.json','approved-project-moves.json'):
                shutil.copyfile(ROOT/'registry'/name, root/'registry'/name)
            slugs = ['linearfit','moments']
            versions = {slug: sorted((p.stem for p in (root/'entries'/slug).glob('*.json')),
                                     key=lambda v: tuple(map(int,v.split('.'))), reverse=True) for slug in slugs}
            self.assertGreaterEqual(len(versions['linearfit']),2)
            reason = 'Moved <see note>'
            policy = {'linearfit':{'yanked':{versions['linearfit'][0]:reason}},
                      'moments':{'deprecated':reason, 'yanked':dict.fromkeys(versions['moments'],reason)}}
            (root/'registry/release-policy.json').write_text(json.dumps(policy))
            out = root/'public'
            with patch.object(site,'ROOT',root), patch.object(site,'OUT',out), patch.object(site,'read_catalog_artwork',return_value={}):
                site.build()
                site.docs_pages('0.2.0')
            api = lambda p: json.loads((out/p).read_bytes())
            html = lambda p: (out/p).read_text(encoding='utf-8')
            current = versions['linearfit'][1]
            self.assertEqual(api('api/v1/packages/linearfit.json')['latest'],current)
            self.assertIn('nest add linearfit@'+current,html('packages/linearfit.html'))
            self.assertFalse(api('api/v1/packages/moments.json')['latest'])
            self.assertEqual(api('api/v1/packages/moments.json')['deprecated'],reason)
            self.assertNotIn('nest add moments@',html('packages/moments.html'))
            self.assertNotIn('nest demo moments@',html('packages/moments.html'))
            for slug,items in versions.items():
                for version in items:
                    record=api(f'api/v1/packages/{slug}.json')
                    row=next(v for v in record['versions'] if v['version']==version)
                    self.assertEqual((out/row['archive']).read_bytes(),(root/'archives'/slug/(version+'.zip')).read_bytes())
                    if row.get('yanked'):
                        self.assertIn('Moved &lt;see note&gt;',html(f'releases/{slug}/{version}.html'))
            self.assertIn('Blyx.lock',html('install.html'))
            self.assertIn('nest publish --dry-run',html('publish.html'))


if __name__ == '__main__':
    unittest.main()
