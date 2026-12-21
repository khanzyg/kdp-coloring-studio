"""Orca City independent browser regression; only loopback GETs reach production."""
from datetime import datetime, timedelta
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

from test_office_orca_ui import mini, ROOT




DEST = ROOT / 'output/orca5/qa'
UPSTREAM = 'http://127.0.0.1:8765'
NAMES = {'codex': '코덱스', 'claude': '클로드', 'gemini': '제미나이', 'grok': '그록'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fixture(state):
    return dict(ok=state != 'offline', synced_at=datetime.now().astimezone().isoformat(),
                agents=[dict(id=i, name=n, installed=True, sessions=['running'] if state == 'running' and i == 'codex' else []) for i,n in NAMES.items()],
                runs=[], tasks=[], coordination=dict(commander='말랑이', watcher='뭉치', status='active', leases=[]),
                executions=[dict(task_id='fixture_task', agent='codex', state=state, request_id='fixture_req', dispatch_id='fixture_dispatch', task_status=state, worker_status=state)],
                dispatch=dict(enabled=False, reason='human_required'),
                **({'error':'orca_unavailable'} if state == 'offline' else {}))


def main():
    from playwright.sync_api import sync_playwright, expect
    parser = argparse.ArgumentParser()
    parser.add_argument('--external', action='store_true')
    args = parser.parse_args()
    upstream = 'https://yg-zephrus.tail55ce92.ts.net' if args.external else UPSTREAM
    dest = DEST / ('external' if args.external else 'local')
    dest.mkdir(parents=True, exist_ok=True)
    token = (ROOT / '.office_bridge.token').read_text(encoding='utf-8').strip()
    fixed = ROOT / '.office_bridge.secret'
    if fixed.exists():
        assert fixed.read_text(encoding='utf-8').strip() == token, 'Active credential differs from fixed credential'
    assert token
    opener = build_opener(NoRedirect(), ProxyHandler({}))
    requests = []

    def safe_open(req, *args, **kwargs):
        if req.full_url not in {upstream + '/api/orca', upstream + '/api/approvals'} or req.get_method() != 'GET':
            raise OSError('Blocked upstream')
        requests.append(urlsplit(req.full_url).path)
        return opener.open(req, *args, **kwargs)

    evidence = []
    with TemporaryDirectory(dir=dest) as temporary, patch('urllib.request.urlopen', safe_open), mini(Path(temporary), upstream, token) as base, sync_playwright() as pw:
        executable = os.environ.get('QA_CHROMIUM') or str(Path(os.environ['LOCALAPPDATA']) / 'ms-playwright/chromium-1254/chrome-win64/chrome.exe')
        browser = pw.chromium.launch(executable_path=executable, headless=True)
        try:
            for width in (320,375):
                page = browser.new_page(viewport={'width':width,'height':840}, locale='ko-KR', service_workers='block', is_mobile=True, has_touch=True)
                errors = []
                page.on('pageerror', lambda err: errors.append(str(err)))
                scenario = {'state':None}
                def restrict(route):
                    parsed = urlsplit(route.request.url)
                    if parsed.netloc != urlsplit(base).netloc or route.request.method not in {'GET','HEAD'} and parsed.path != '/api/settings':
                        route.abort()
                    elif scenario['state'] and parsed.path == '/api/orca':
                        route.fulfill(json=fixture(scenario['state']))
                    elif scenario['state'] and parsed.path == '/api/approvals':
                        route.fulfill(json=dict(ok=True,synced_at=datetime.now().astimezone().isoformat(),events=[],items=[dict(id='fixture_req',status='pending',target='codex',expires_at=(datetime.now().astimezone()+timedelta(minutes=3)).isoformat())] if scenario['state']=='approval_required' else []))
                    else:
                        route.continue_()
                page.route('**/*',restrict)
                page.goto(base, wait_until='domcontentloaded')
                page.wait_for_load_state('networkidle')
                if page.locator('#orcaView').is_visible():
                    page.locator('#orcaBack').click()
                button = page.locator('#orcaModeBtn')
                expect(button).to_be_visible()
                with page.expect_response(lambda r: urlsplit(r.url).path == '/api/orca') as response:
                    button.click()
                live = response.value.json()
                assert live.get('ok') is True and not live.get('error'), 'Live Orca GET failed'
                assert {row['id'] for row in live['agents']} == set(NAMES)
                live_approval = page.request.get(base + '/api/approvals').json()
                assert live_approval.get('ok') is True

                expect(page.locator('#orcaConnection')).to_have_text('오르카 연결됨')
                city = page.locator('#orcaCity')
                expect(city).to_be_visible()
                for name in (*NAMES.values(), '말랑이', '뭉치'):
                    expect(city).to_contain_text(name)
                def capture(label):
                    assert page.locator('#orcaView').evaluate('el => el.scrollWidth <= el.clientWidth + 1')
                    assert city.evaluate('el => el.scrollWidth <= el.clientWidth + 1')
                    city.scroll_into_view_if_needed()
                    page.screenshot(path=dest / f'{label}-{width}.png')
                    return city.inner_text()
                expect(city.locator('.oc-building')).to_have_count(6)
                city.locator('[data-place="codex"]').click()
                expect(city.locator('.oc-detail')).to_contain_text('코덱스 상세')
                expected_live = page.evaluate('([snapshot, approval]) => window.orcaCityModel(snapshot, approval, true)', [live, live_approval])
                assert expected_live['fresh'] is True
                for row in expected_live['companies']:
                    building = city.locator(f'[data-place="{row["id"]}"]')
                    building.click()
                    expect(city.locator('.oc-detail dd')).to_have_text([str(row[name]) if row[name] is not None else '미확인' for name in ('active','staff','waiting','moving')])
                for row in expected_live['commanders']:
                    building = city.locator(f'[data-place="{row["id"]}"]')
                    expect(building.locator('.oc-status')).to_have_text('미확인' if row['active'] is None else '지휘 중' if row['active'] else '대기 중')
                city.locator('[data-place="codex"]').click()

                expect(city.locator('.oc-leader')).to_have_count(6)
                observation = {'width':width,'live':capture('live')}
                page.locator('#orcaListBtn').click()
                expect(city).to_be_hidden()
                expect(page.locator('#orcaExecutions')).to_be_visible()
                page.locator('#orcaCityBtn').click()
                expect(city).to_be_visible()
                for state in ('approval_required','running','offline','cancelled'):
                    scenario['state'] = state
                    expect(page.locator('#orcaRefresh')).to_be_enabled()
                    with page.expect_response(lambda r: urlsplit(r.url).path == '/api/orca'):
                        page.locator('#orcaRefresh').click()
                    expect(page.locator('#orcaConnection')).to_have_text('오르카 미응답' if state == 'offline' else '오르카 연결됨')
                    if state != 'offline':
                        expected = {'approval_required':['0','0','1','0'],'running':['1','1','0','1'],'cancelled':['0','0','0','0']}[state]
                        expect(city.locator('.oc-detail dd')).to_have_text(expected)
                        expect(city.locator('.oc-car-moving')).to_have_count(int(state=='running'))
                        expect(city.locator('.oc-car-stopped')).to_have_count(int(state=='approval_required'))
                        expect(city.locator('[data-place-signal="codex"] .oc-signal-red')).to_have_count(int(state=='approval_required'))
                        expect(city.locator('[data-place-signal="codex"] .oc-signal-green')).to_have_count(int(state=='running'))
                    observation[state] = capture(state)
                    if state == 'offline':
                        expect(city.locator('.oc-status').filter(has_text='미확인')).to_have_count(2)
                        expect(city.locator('.oc-car-moving, .oc-car-stopped, .oc-worker, .oc-typing, .oc-signal-red, .oc-signal-green')).to_have_count(0)
                # Independently exercise the published renderer contract with exact values.
                model = {'fresh':True, 'companies':[dict(id=i,name=n,active=2 if i=='codex' else 0,
                          staff=3 if i=='codex' else 0,waiting=1 if i=='claude' else 0,
                          moving=1 if i=='codex' else 0) for i,n in NAMES.items()],
                         'commanders':[dict(id='mallang',name='말랑이',active=True),dict(id='mungchi',name='뭉치',active=False)]}
                page.evaluate('m => window.renderOrcaCity(document.querySelector("#orcaCity"),m)',model)
                expect(city.locator('.oc-car-moving')).to_have_count(1)
                expect(city.locator('.oc-car-stopped')).to_have_count(1)
                expect(city.locator('[data-place="codex"] .oc-status')).to_contain_text('실행 2')
                city.locator('[data-place="codex"]').press('Enter')
                expect(city.locator('.oc-detail dd')).to_have_text(['2','3','0','1'])
                capture('renderer-active')
                model['fresh'] = False
                page.evaluate('m => window.renderOrcaCity(document.querySelector("#orcaCity"),m)',model)
                expect(city.locator('.oc-detail dd')).to_have_text(['미확인']*4)
                expect(city.locator('.oc-car-moving, .oc-car-stopped, .oc-worker, .oc-typing, .oc-signal-red, .oc-signal-green')).to_have_count(0)
                capture('renderer-stale')
                page.locator('#orcaBack').click()
                expect(button).to_be_visible()
                expect(city).to_be_hidden()
                button.click()
                expect(city).to_be_visible()
                assert not errors, errors
                evidence.append(observation)
                page.close()
                print(f'PASS {width}px city live and fixture transition',flush=True)
        finally:
            browser.close()
    assert requests and set(requests) <= {'/api/orca','/api/approvals'}
    data = json.dumps({'observations':evidence,'upstream_gets':requests},ensure_ascii=False,indent=2)
    assert token not in data
    (dest / 'observations.json').write_text(data,encoding='utf-8')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        import traceback
        frame = traceback.extract_tb(error.__traceback__)[-1]
        print(f"FAIL {type(error).__name__}: {frame.name}:{frame.lineno}", flush=True)
        raise SystemExit(1)
