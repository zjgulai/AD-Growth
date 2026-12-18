"""Repeatable Chrome navigation/SSE regression. Run against an isolated local app."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

GEOMETRY = """b => {
 const r=b.getBoundingClientRect(), hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
 return {text:b.textContent.trim(),x:r.x,y:r.y,width:r.width,height:r.height,
 visible:b.checkVisibility(),withinX:r.x>=-.5&&r.right<=innerWidth+.5,
 withinY:r.y>=0&&r.bottom<=innerHeight,centerHit:!!hit&&b.contains(hit)};
}"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8125')
    parser.add_argument('--output', default='tmp/outputs/browser-acceptance')
    parser.add_argument('--channel', default='chrome')
    args = parser.parse_args()
    url = urlsplit(args.url)
    assert url.scheme in {'http', 'https'} and url.hostname
    assert not url.username and not url.password
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    report: dict = {'origin': args.url, 'status': 'RUNNING', 'checks': [], 'errors': [], 'screenshots': []}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=args.channel, headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 900})
        page.on('pageerror', lambda error: report['errors'].append(str(error)))
        streams: list[str] = []
        page.on('request', lambda request: streams.append(urlsplit(request.url).path) if '/category-blitz/stream' in request.url else None)
        try:
            page.goto(args.url, wait_until='networkidle')
            if urlsplit(page.url).path == '/login':
                password = os.environ.get('ADG_BROWSER_PASSWORD')
                assert password, 'Login needs ADG_BROWSER_PASSWORD; never store it in the script'
                page.locator('#username').fill(os.environ.get('ADG_BROWSER_USER', 'admin'))
                page.locator('input.login-input:not([autofocus])').fill(password)
                page.locator('#login-submit').click()
                page.wait_for_url(args.url.rstrip('/') + '/')
                page.wait_for_load_state('networkidle')
            page.locator('[data-slot="sandbox"]').click()
            for width, height in ((1280, 800), (1440, 900), (390, 844)):
                page.set_viewport_size({'width': width, 'height': height})
                for theme in ('light', 'dark'):
                    page.locator('#account-menu-btn').click()
                    page.locator('#theme-' + theme).click()
                    page.keyboard.press('Escape')
                    for index, view in enumerate(('brief', 'tickets', 'category', 'planner', 'config'), 1):
                        page.locator('#nav-' + view).click()
                        page.evaluate("scrollTo({top:0,behavior:'instant'})")
                        page.wait_for_function('scrollY === 0')
                        primary = [button.evaluate(GEOMETRY) for button in page.locator('.nav-link').all()]
                        assert len(primary) == 5 and all(b['visible'] and b['withinX'] and b['centerHit'] for b in primary), primary
                        if width >= 1280:
                            assert len({round(b['y']) for b in primary}) == 1, primary
                        secondary = []
                        container = page.locator(f'#sub-0{index}-seg')
                        container.evaluate("b=>{b.scrollLeft=0;const r=b.getBoundingClientRect();scrollTo({top:scrollY+r.top-document.querySelector('.top-nav').offsetHeight-12,behavior:'instant'})}")
                        bounds = container.evaluate("b=>{const r=b.getBoundingClientRect();return {left:r.left,right:r.right,overflow:b.scrollWidth>b.clientWidth+1}}")
                        assert not bounds['overflow'], (width, theme, view, bounds)
                        buttons = page.locator(f'#sub-0{index}-seg button.seg-item')
                        assert buttons.count() == (3, 7, 7, 6, 3)[index - 1]
                        # Measure every button simultaneously, before Playwright may scroll one into view.
                        for button in buttons.all():
                            geometry = button.evaluate(GEOMETRY)
                            assert all(geometry[k] for k in ('visible', 'withinX', 'withinY', 'centerHit')), geometry
                            assert geometry['x'] >= bounds['left'] and geometry['x'] + geometry['width'] <= bounds['right'] + .5
                            secondary.append(geometry)
                        for button in buttons.all():
                            button.click()
                        overflow = page.evaluate('document.documentElement.scrollWidth > innerWidth + 1')
                        assert not overflow, (width, theme, view)
                        report['checks'].append({'width': width, 'height': height, 'theme': theme, 'view': view, 'primary': primary, 'secondary': secondary})
                    page.evaluate("scrollTo({top:0,behavior:'instant'})")
                    page.locator('#account-menu-btn').click()
                    menu = page.locator('#account-menu').evaluate(GEOMETRY)
                    assert all(menu[k] for k in ('visible', 'withinX', 'withinY', 'centerHit')), menu
                    shot = output / f'nav-{width}-{theme}.png'
                    page.screenshot(path=shot)
                    report['screenshots'].append(str(shot))
                    page.keyboard.press('Escape')
            assert not streams, 'Navigation must not auto-start collection'
            page.set_viewport_size({'width': 1440, 'height': 900})
            page.locator('#nav-category').click()
            page.locator('#sub-03-seg button').first.click()
            page.locator('#blitz-start').click()
            page.wait_for_function("document.querySelector('#blitz-status').textContent.includes('完成')")
            total = page.locator('#blitz-tele-ad').inner_text()
            assert '640' in total and '32' in total
            assert page.locator('#blitz-list tbody tr').count() == 50
            assert page.locator('#blitz-facets .blitz-facet-row').count() == 6
            assert page.locator('#blitz-heatmap .blitz-cell').count() == 160
            first = page.locator('#blitz-list tbody tr').first.inner_text()
            page.get_by_role('button', name='下一页', exact=True).click()
            assert page.locator('#blitz-list tbody tr').first.inner_text() != first
            page.locator('#blitz-only-mismatch').click()
            assert all('缺少对应信息' in text for text in page.locator('.blitz-lp-row.delivered').all_text_contents())
            page.locator('#blitz-list tbody button').first.click()
            page.wait_for_function("document.querySelector('#drawer-body').textContent.includes('库存')")
            page.keyboard.press('Tab')
            assert page.evaluate("document.querySelector('#drawer-bg').contains(document.activeElement)")
            page.keyboard.press('Escape')
            assert not page.locator('#drawer-bg').evaluate("b=>b.classList.contains('open')")
            page.locator('#blitz-start').click()
            page.locator('#blitz-cancel').click()
            assert '取消' in page.locator('#blitz-status').inner_text()
            page.locator('[data-slot="eu_main"]').click()
            assert page.locator('#blitz-tele-ad').inner_text().startswith('0 条')
            page.locator('[data-slot="sandbox"]').click()
            assert not report['errors'], report['errors']
            report['status'] = 'PASS'
            report['stream_requests'] = len(streams)
            report['synthetic_result'] = total
        except Exception as error:
            report['status'] = 'FAIL'
            report['failure'] = str(error)
            page.screenshot(path=output / 'failure.png')
            raise
        finally:
            (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
            browser.close()
    print(json.dumps({'status':report['status'], 'checks':len(report['checks']), 'output':str(output)}))


if __name__ == '__main__':
    main()
