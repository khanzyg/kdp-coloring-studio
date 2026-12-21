"""Read-only local production Orca city/ledger observation; never store credentials or API bodies."""
from collections import Counter
import json
import os
import argparse
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/orca6/ui'
BASE = 'http://127.0.0.1:8765'
COMPANIES = ('codex','claude','gemini','grok')


def rows(name, sql, args=()):
    path = ROOT / f'.office_bridge_state.{name}.sqlite3'
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        return db.execute(sql,args).fetchall()


def ledger():
    return {
        'coordination': rows('orca','SELECT commander,status FROM command_slot'),
        'leases': rows('orca','SELECT state,count(*) FROM leases GROUP BY state'),
        'executions': rows('orca','SELECT agent,state,worker_status,terminal_state,task_status FROM orca_dispatch'),
        'live_pending': rows('approvals','SELECT target,count(*) FROM approval_requests WHERE status=? AND expires_at>? GROUP BY target',('pending',time.time())),
        'event_count': rows('approvals','SELECT count(*) FROM approval_events')[0][0],
    }


def main():
    from playwright.sync_api import sync_playwright, expect
    OUT.mkdir(parents=True, exist_ok=True)
    before = ledger()
    # GET reconciles nonterminal executions, so exercise production only if all entries are already terminal
    # and no pending approval-dispatch confirmation may be written incidentally.
    assert all(r[1] in {'cancelled','completed','failed'} for r in before['executions']), 'Nonterminal dispatch; stop production query'
    assert not rows('orca','SELECT 1 FROM orca_dispatch WHERE request_id IS NOT NULL AND dispatch_id IS NOT NULL'), 'Potential dispatch confirmation; stop production query'
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=os.environ.get("QA_CHROMIUM"))
        page = browser.new_page(viewport={'width':1440,'height':900}, service_workers='block')
        responses = {}
        paths = []
        def restrict(route):
            url = urlsplit(route.request.url)
            if url.netloc != '127.0.0.1:8765' or route.request.method != 'GET' or url.path not in {'/','/api/orca','/api/approvals','/health'} or url.query:
                route.abort()
            else:
                paths.append(url.path)
                route.continue_()
        def observed(response):
            path = urlsplit(response.url).path
            if path in ('/api/orca','/api/approvals') and response.ok:
                responses[path] = response.json()
        page.route('**/*', restrict)
        page.on('response', observed)
        page.goto(BASE+'/#orca-city',wait_until='domcontentloaded')
        page.wait_for_load_state('networkidle')
        city = page.locator('#orcaCity')
        expect(city).to_be_visible(timeout=30000)
        expect(page.locator('#orca-feed')).to_have_attribute('data-fresh','true',timeout=45000)
        assert set(responses) == {'/api/orca','/api/approvals'}
        snap, approvals = responses['/api/orca'], responses['/api/approvals']
        api_rows = [(x.get('agent'),x.get('state'),x.get('worker_status'),x.get('terminal_state'),x.get('task_status')) for x in snap['executions']]
        coord = snap['coordination']
        assert Counter(api_rows)==Counter(before['executions'])
        assert [(coord['commander'],coord['status'])] == before['coordination']
        assert Counter(x['state'] for x in coord['leases']) == dict(before['leases'])
        assert sum(x['status']=='pending' for x in approvals['items']) == sum(x[1] for x in before['live_pending'])
        expected = ['0']*4
        assert not before['live_pending']
        details = {}
        for company in COMPANIES:
            city.locator(f'[data-place="{company}"]').click()
            expect(city.locator('.oc-detail dd')).to_have_text(expected)
            details[company] = city.locator('.oc-detail dd').all_text_contents()
        for hq,label in [('mallang','말랑이'),('mungchi','뭉치')]:
            city.locator(f'[data-place="{hq}"]').click()
            target = '지휘 중' if coord['commander']==label else '대기 중'
            expect(city.locator('.oc-detail dd')).to_have_text(target)
            details[hq] = target
        expect(city.locator('.oc-car-moving,.oc-car-stopped,.oc-signal-red,.oc-signal-green')).to_have_count(0)
        city.locator('[data-place="codex"]').click()
        page.locator('#orca-map').evaluate('el => el.scrollTop = 0')
        page.locator('#orca-map').screenshot(path=OUT/'production-city.png')
        city.locator('.oc-detail').screenshot(path=OUT/'production-detail.png')
        browser.close()
    after = ledger()
    assert before == after, 'Ledger summary changed during observation'
    summary = {'source':'production 8765, GET only','ledger':before,'api':{'orca_ok':snap['ok'],'approvals_ok':approvals['ok'],'executions':len(api_rows),'approval_items':len(approvals['items'])},'details':details,'requests':dict(Counter(paths)),'ledger_summary_unchanged':True}
    (OUT/'production-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))


def phone():
    from playwright.sync_api import sync_playwright, expect
    from test_office_orca_ui import mini
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,*args):
            return None
    opener = build_opener(NoRedirect(), ProxyHandler({}))
    before = ledger()
    assert all(r[1] in {'cancelled','completed','failed'} for r in before['executions'])
    assert not rows('orca','SELECT 1 FROM orca_dispatch WHERE request_id IS NOT NULL AND dispatch_id IS NOT NULL')
    assert not rows('orca','SELECT 1 FROM orca_dispatch WHERE operation IS NOT NULL')
    assert not before['live_pending']
    token = (ROOT/'.office_bridge.token').read_text(encoding='utf-8').strip()
    calls = []
    def safe_open(req,*args,**kwargs):
        if req.get_method() != 'GET' or req.full_url not in (BASE+'/api/orca',BASE+'/api/approvals'):
            raise OSError('Blocked production request')
        calls.append(urlsplit(req.full_url).path)
        return opener.open(req,*args,**kwargs)
    report = []
    with TemporaryDirectory(dir=OUT) as tmp, patch('urllib.request.urlopen',safe_open), mini(Path(tmp),BASE,token) as local, sync_playwright() as p:
        browser = p.chromium.launch(headless=True,executable_path=os.environ.get('QA_CHROMIUM'))
        for width in (320,375):
            page = browser.new_page(viewport={'width':width,'height':900},locale='ko-KR',service_workers='block',is_mobile=True,has_touch=True)
            responses = {}
            def restrict(route):
                url = urlsplit(route.request.url)
                if url.netloc != urlsplit(local).netloc or (route.request.method != 'GET' and url.path != '/api/settings'):
                    route.abort()
                else:
                    route.continue_()
            def observed(response):
                path = urlsplit(response.url).path
                if path in ('/api/orca','/api/approvals') and response.ok:
                    responses[path] = response.json()
            page.route('**/*',restrict)
            page.on('response',observed)
            page.goto(local, wait_until='domcontentloaded')
            page.wait_for_load_state('networkidle')
            if not page.locator('#orcaView').is_visible():
                page.locator('#orcaModeBtn').click()
            expect(page.locator('#orcaConnection')).to_have_text('오르카 연결됨',timeout=45000)
            city = page.locator('#orcaCity')
            expect(city).to_be_visible()
            expect(city.locator('.oc-building')).to_have_count(6)
            snap, approvals = responses['/api/orca'], responses['/api/approvals']
            assert snap['ok'] and approvals['ok']
            assert Counter((x.get('agent'),x.get('state'),x.get('worker_status'),x.get('terminal_state'),x.get('task_status')) for x in snap['executions'])==Counter(before['executions'])
            assert [(snap['coordination']['commander'],snap['coordination']['status'])] == before['coordination']
            assert not [x for x in approvals['items'] if x['status']=='pending']
            for name in COMPANIES:
                city.locator(f'[data-place="{name}"]').click()
                expect(city.locator('.oc-detail dd')).to_have_text(['0']*4)
            for hq,label in [('mallang','말랑이'),('mungchi','뭉치')]:
                city.locator(f'[data-place="{hq}"]').click()
                expect(city.locator('.oc-detail dd')).to_have_text('지휘 중' if snap['coordination']['commander']==label else '대기 중')
            expect(city.locator('.oc-car-moving,.oc-car-stopped,.oc-signal-red,.oc-signal-green')).to_have_count(0)
            city.locator('[data-place="codex"]').click()
            city.locator('.oc-map').screenshot(path=OUT/f'phone-city-{width}.png')
            city.locator('.oc-detail').screenshot(path=OUT/f'phone-detail-{width}.png')
            assert page.locator('#orcaView').evaluate('el => el.scrollWidth <= el.clientWidth + 1')
            report.append({'width':width,'executions':len(snap['executions']),'approvals':len(approvals['items']),'all_company_details':[0]*4,'mallang':'지휘 중','mungchi':'대기 중'})
            page.context.close()
        browser.close()
    assert before==ledger()
    result = {'source':'current isolated mini UI, actual production GET response','observations':report,'requests':dict(Counter(calls)),'ledger_summary_unchanged':True}
    (OUT/'phone-summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


def panel(candidate):
    from playwright.sync_api import sync_playwright, expect
    from build_office_ui import build
    before = ledger()
    assert all(r[1] in {'cancelled','completed','failed'} for r in before['executions']), 'Nonterminal dispatch'
    assert not rows('orca','SELECT 1 FROM orca_dispatch WHERE operation IS NOT NULL'), 'Pending operation'
    assert not rows('orca','SELECT 1 FROM orca_dispatch WHERE request_id IS NOT NULL AND dispatch_id IS NOT NULL'), 'Possible confirmation write'
    dest = OUT/('candidate' if candidate else 'live')
    dest.mkdir(parents=True,exist_ok=True)
    html = None
    if candidate:
        with build_opener(ProxyHandler({})).open(BASE+'/',timeout=15) as res:
            cfg = re.search(r'<script>window\.OFFICE_CONFIG = .*?;</script>',res.read().decode('utf-8'))
        assert cfg
        html = build().replace('<!--OFFICE_CONFIG-->',cfg.group(0))
    names = dict(zip(COMPANIES,('코덱스','클로드','제미나이','그록')))
    paths = []
    evidence = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True,executable_path=os.environ.get('QA_CHROMIUM'))
        for width in (320,375,1280):
            page = browser.new_page(viewport={'width':width,'height':840},locale='ko-KR',service_workers='block')
            responses = {}
            errors = []
            page.on('pageerror',lambda err:errors.append(type(err).__name__))
            def restrict(route):
                url = urlsplit(route.request.url)
                if url.netloc != '127.0.0.1:8765' or route.request.method != 'GET' or url.path not in {'/','/api/orca','/api/approvals','/health'} or url.query:
                    route.abort()
                elif url.path == '/' and html is not None:
                    route.fulfill(status=200,content_type='text/html;charset=utf-8',body=html)
                else:
                    paths.append(url.path)
                    route.continue_()
            def observed(response):
                path = urlsplit(response.url).path
                if path in ('/api/orca','/api/approvals') and response.ok:
                    responses[path] = response.json()
            page.route('**/*',restrict)
            page.on('response',observed)
            # Ensure no command is pending before each fresh production request.
            assert ledger()==before
            page.goto(BASE+'/#orca-city',wait_until='domcontentloaded')
            expect(page.locator('#orca-feed')).to_have_attribute('data-fresh','true',timeout=45000)
            dialog=page.locator('#orca-map')
            city=page.locator('#orcaCity')
            snap, approvals = responses['/api/orca'], responses['/api/approvals']
            assert snap['ok'] and approvals['ok']
            assert Counter((x.get('agent'),x.get('state'),x.get('worker_status'),x.get('terminal_state'),x.get('task_status')) for x in snap['executions'])==Counter(before['executions'])
            coord=snap['coordination']
            assert [(coord['commander'],coord['status'])]==before['coordination']
            assert Counter(x['state'] for x in coord['leases'])==dict(before['leases'])
            assert not before['live_pending']
            assert not [x for x in approvals['items'] if x['status']=='pending']
            assert {x['id'] for x in snap['agents']}==set(COMPANIES)
            latest=snap['executions'][0]
            # Check newest execution against the newest ledger row independently of display code.
            record=rows('orca','SELECT agent,state,result,terminal_state FROM orca_dispatch ORDER BY rowid DESC LIMIT 1')[0]
            assert (latest['agent'],latest['state'],latest.get('result'),latest.get('terminal_state'))==record
            expected={
                'installed':f"{sum(x['installed'] is True for x in snap['agents'])}/4사 확인",
                'sessions':' · '.join(f"{names[i]} {len(next(x for x in snap['agents'] if x['id']==i)['sessions'])}개" for i in COMPANIES),
                'commander':coord['commander'],
                'lease':'활성 실행권 없음',
                'latest-company':names[latest['agent']],
                'latest-state':{'completed':'완료','failed':'실패','cancelled':'취소'}[latest['state']],
                'latest-result':'ORCA_READ_OK' if latest.get('result')=='ORCA_READ_OK' else '공개된 응답 없음' if latest.get('result') is None else '미확인',
                'latest-release':'해제 확인' if latest.get('terminal_state') in ('released','closed','stopped') and any(x['state']=='released' and x['task_id']==latest['task_id'] and x['execution_id']==latest['run_id'] for x in coord['leases']) else '미확인'
            }
            for name in COMPANIES:
                city.locator(f'[data-place="{name}"]').click()
                expect(city.locator('.oc-detail dd')).to_have_text(['0']*4)
            for hq,label in [('mallang','말랑이'),('mungchi','뭉치')]:
                city.locator(f'[data-place="{hq}"]').click()
                expect(city.locator('.oc-detail dd')).to_have_text('지휘 중' if coord['commander']==label else '대기 중')
            expect(city.locator('.oc-car-moving,.oc-car-stopped,.oc-signal-red,.oc-signal-green')).to_have_count(0)
            dialog.evaluate('el=>el.scrollTop=0')
            dialog.screenshot(path=dest/f'city-{width}.png')
            panel=page.locator('#orca-records')
            expect(panel).to_be_visible()
            panel.locator('summary').click()
            for name,value in expected.items():
                expect(panel.locator('#orca-'+name)).to_have_text(value)
            assert dialog.evaluate('el=>el.scrollWidth <= el.clientWidth+1')
            panel.screenshot(path=dest/f'panel-{width}.png')
            assert not errors, errors
            evidence.append({'width':width,'panel':expected,'executions':len(snap['executions']),'approval_items':len(approvals['items'])})
            page.close()
            print(f'PASS {width}px panel/records/city',flush=True)
        browser.close()
    assert before==ledger()
    result={'source':'assembled in-memory candidate with production API' if candidate else 'production UI and API','observations':evidence,'requests':dict(Counter(paths)),'ledger_summary_unchanged':True}
    (dest/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--phone',action='store_true')
    parser.add_argument('--candidate',action='store_true')
    parser.add_argument('--live',action='store_true')
    args=parser.parse_args()
    if args.candidate or args.live:
        panel(args.candidate)
    elif args.phone:
        phone()
    else:
        main()
