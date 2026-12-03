#!/usr/bin/env python3
"""Tests of the web page in a real browser (Chromium through Playwright) against the real server code.

Checked: no JavaScript error and no request leaving the machine, presets and French translation, terminal
(disabled notice, password prompt, wrong / right password), WiFi form (the password is never sent to the page and an
unchanged password is not re-sent), built-in installation procedure, no horizontal scroll on a phone.

Skipped (exit 0) when Playwright or Chromium is not installed.
"""
import json
import logging
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)

from harness import Checker       # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print('SKIPPED: the Python module "playwright" is not installed (pip install playwright && playwright install chromium)')
    print('CHECKS 0 0')
    sys.exit(0)

import webfixture                 # noqa: E402
from werkzeug.serving import make_server      # noqa: E402

web, TMP = webfixture.web, webfixture.TMP
SECRET_WIFI = 'secret-wifi-password'
TERM_PW = 'terminal-pass-1'


def write(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


class Browser:
    def __init__(self, pw, base, viewport=None):
        self.browser = pw.chromium.launch()
        self.base = base
        self.ctx = self.browser.new_context(viewport=viewport or {'width': 480, 'height': 900}, locale='en-US')
        self.page = self.ctx.new_page()
        self.errors, self.requests, self.dialogs, self.bodies, self.bad = [], [], [], [], []
        self.dialog_answers = {}                    # start of message -> True/False (default: accept)
        self.page.on('pageerror', lambda e: self.errors.append('pageerror: %s' % e))
        self.page.on('console', lambda m: self.errors.append('console: %s' % m.text) if m.type == 'error' else None)
        self.page.on('request', lambda r: self.requests.append((r.method, r.url, r.post_data)))
        self.page.on('response', self._on_response)
        self.page.on('dialog', self._on_dialog)

    def _on_response(self, resp):
        if resp.status >= 500:
            self.bad.append('%d %s' % (resp.status, resp.url))
        if '/api/wifi/' in resp.url or resp.url.endswith('/'):
            try:
                self.bodies.append((resp.url, resp.text()))
            except Exception:                       # noqa: BLE001  (redirects, closed pages)
                pass

    def _on_dialog(self, dialog):
        self.dialogs.append(dialog.message)
        for start, answer in self.dialog_answers.items():
            if dialog.message.startswith(start):
                dialog.accept() if answer else dialog.dismiss()
                return
        dialog.accept()

    def open(self, path='/'):
        self.page.goto(self.base + path, wait_until='networkidle')
        self.page.wait_for_timeout(300)

    def close(self):
        self.browser.close()


def set_language(b, value, back=None):
    """Settings > General > Language, then back to the tab the test was using."""
    b.page.click('#tab-settings')
    b.page.wait_for_timeout(200)
    if not b.page.locator('#acc-general').evaluate("e => e.classList.contains('open')"):
        b.page.click('[onclick="toggleAcc(\'acc-general\')"]')
        b.page.wait_for_timeout(300)
    b.page.select_option('#langSelect', value)
    b.page.wait_for_timeout(500)
    if back:
        b.page.click(back)
        b.page.wait_for_timeout(200)


def t_load_and_presets(c, b):
    b.open()
    c.eq(b.errors, [], 'no JavaScript error on load')
    c.eq(b.bad, [], 'no 5xx response from the server')
    hosts = {u.split('/')[2] for _, u, _ in b.requests if u.startswith('http')}
    c.eq(len(hosts), 1, 'no request to another site: %s' % sorted(hosts))
    c.eq(b.page.title() != '', True, 'the page has a title')
    tabs = b.page.locator('.tab').all_inner_texts()
    c.eq([t.strip() for t in tabs], ['Effects', 'Presets', 'Recordings', 'Tuner', 'Settings', 'Terminal', 'Stats'], 'seven tabs')

    b.page.click('#tab-presets')
    b.page.wait_for_timeout(500)
    text = b.page.locator('#pane-presets').inner_text()
    for name in ('Clean', 'Chorus', 'Lead', 'Metal', 'Crunch'):
        c.contains(text, name, 'preset "%s" shown' % name)
    web.CALLS = webfixture.CALLS
    n = len(webfixture.CALLS['loaded'])
    b.page.locator('#pane-presets').get_by_text('Metal', exact=True).first.click()
    b.page.wait_for_timeout(600)
    c.check(len(webfixture.CALLS['loaded']) > n or any('4_metal' in x for x in webfixture.CALLS['loaded']),
            'clicking a preset loads it (%d load)' % (len(webfixture.CALLS['loaded']) - n))
    c.eq(b.errors, [], 'no JavaScript error after navigating')

    ov = b.page.evaluate('document.documentElement.scrollWidth - window.innerWidth')
    c.check(ov <= 1, 'no horizontal scrolling on a phone (overflow: %spx)' % ov)


def t_language(c, b):
    b.open()
    set_language(b, 'Français')
    options = b.page.locator('#langSelect option').all_inner_texts()
    c.check('Français' in options, 'the French language is offered (%s)' % options)
    c.eq(b.page.locator('#tab-settings').inner_text().strip(), 'R\u00e9glages', 'the tabs switch to French')
    c.eq(b.errors, [], 'no JavaScript error')
    set_language(b, '')
    c.eq(b.page.locator('#tab-settings').inner_text().strip(), 'Settings', 'back to English')


def t_terminal(c, b):
    for f in (web.TERMINAL_PW_FILE,):
        if os.path.exists(f):
            os.remove(f)
    b.open()
    b.page.click('#tab-terminal')
    b.page.wait_for_timeout(400)
    c.eq(b.page.locator('#termOff').is_visible(), True, 'terminal disabled: the explanation is shown')
    c.contains(b.page.locator('#termOff').inner_text(), 'tools/deploy.py --random-terminal-password', 'with the command to enable it')
    c.eq(b.page.locator('#termPwd').is_visible(), False, 'no password field')
    c.eq(b.page.locator('#termCmd').is_disabled(), True, 'command field locked')

    write(web.TERMINAL_PW_FILE, TERM_PW + '\n')
    b.open()
    b.page.click('#tab-terminal')
    b.page.wait_for_timeout(400)
    c.eq(b.page.locator('#termOff').is_visible(), False, 'terminal enabled: no more warning')
    c.eq(b.page.locator('#termPwd').is_visible(), True, 'password field shown')
    c.eq(b.page.locator('#termCmd').is_disabled(), False, 'command field enabled')

    b.page.fill('#termCmd', 'echo hello')
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_timeout(300)
    c.check(any('terminal password first' in d for d in b.dialogs), 'without a password: the page asks for it')

    b.page.fill('#termPwd', 'wrong-password')
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_function("document.getElementById('termOutput').innerText.includes('Access denied')", timeout=5000)
    c.eq(b.page.locator('#termOutput .term-out').last.evaluate('e => getComputedStyle(e).color'), 'rgb(255, 85, 85)',
         'password refused: message in red')
    c.eq(b.page.locator('#termCmd').input_value(), 'echo hello', 'the command stays in the field')

    b.page.fill('#termPwd', TERM_PW)
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_function("document.getElementById('termCmd').value === ''", timeout=5000)
    c.check(True, 'command executed: the field is cleared')
    c.eq(b.page.locator('#termOutput .term-out').last.inner_text(), 'hello\n', 'command output shown')

    # in French
    set_language(b, 'Français', back='#tab-terminal')
    b.page.fill('#termCmd', 'echo x')
    b.page.fill('#termPwd', 'wrong-again')
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_function("document.getElementById('termOutput').innerText.includes('Acc\u00e8s refus\u00e9')", timeout=5000)
    c.check(True, 'translated error message: "Acc\u00e8s refus\u00e9"')
    c.eq(b.page.locator('#termPwd').get_attribute('placeholder'), 'Mot de passe du terminal', 'translated field')
    set_language(b, '', back='#tab-terminal')

    # the password is removed while the page is open: it finds out at the next command
    os.remove(web.TERMINAL_PW_FILE)
    b.page.fill('#termCmd', 'echo y')
    b.page.fill('#termPwd', TERM_PW)
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_function("document.getElementById('termOff').style.display === 'block'", timeout=5000)
    c.check(True, 'terminal disabled during use: the page shows the warning')
    c.eq(b.errors, [], 'no JavaScript error')


def t_wifi(c, b):
    write(web.WIFI_FILE, 'SSID=Home\nPASSWORD=%s\nHIDDEN=1\n' % SECRET_WIFI)
    b.dialogs.clear()
    b.requests.clear()
    b.bodies.clear()
    b.open()
    b.page.click('#tab-settings')
    b.page.wait_for_timeout(300)
    b.page.click('[onclick="toggleAcc(\'acc-network\')"]')
    b.page.wait_for_timeout(400)
    c.eq(b.page.locator('#wifiSsid').input_value(), 'Home', 'SSID shown')
    c.eq(b.page.locator('#wifiPass').input_value(), '', 'empty password field')
    c.eq(b.page.locator('#wifiPass').get_attribute('type'), 'password', 'field of type "password" (characters hidden)')
    c.eq(b.page.locator('#wifiPass').get_attribute('placeholder'), 'Unchanged (leave empty to keep)', 'shows that a password exists')
    c.contains(b.page.locator('#wifiCurrent').inner_text(), 'SSID: Home', 'current network')
    c.lacks(b.page.content(), SECRET_WIFI, 'the password is nowhere in the page')
    c.check(all(SECRET_WIFI not in body for _, body in b.bodies), 'nor in the server responses')

    b.dialog_answers = {'WiFi saved. Apply now': False}
    b.requests.clear()
    b.page.click('#pane-settings button[onclick="saveWifi()"]')
    b.page.wait_for_timeout(700)
    saves = [json.loads(d) for m, u, d in b.requests if u.endswith('/api/wifi/save') and d]
    c.eq(saves, [{'ssid': 'Home'}], 'saving without changing anything: the password is not sent back')
    c.contains(read(web.WIFI_FILE), 'PASSWORD=' + SECRET_WIFI, 'and wifi.txt keeps its password')
    c.contains(read(web.WIFI_FILE), 'HIDDEN=1', 'and its other settings')

    # other network without a password: open network, the page asks for confirmation (refused here)
    b.dialogs.clear()
    b.dialog_answers = {'No password': False}
    b.requests.clear()
    b.page.fill('#wifiSsid', 'Cafe')
    b.page.click('#pane-settings button[onclick="saveWifi()"]')
    b.page.wait_for_timeout(600)
    c.check(any('open network' in d for d in b.dialogs), 'network without a password: "open network" confirmation')
    c.eq([u for m, u, d in b.requests if u.endswith('/api/wifi/save')], [], 'refused: nothing is sent')

    # other network with a password
    b.dialog_answers = {'WiFi saved. Apply now': False}
    b.requests.clear()
    b.page.fill('#wifiSsid', 'Cafe')
    b.page.fill('#wifiPass', 'newpassword123')
    b.page.click('#pane-settings button[onclick="saveWifi()"]')
    b.page.wait_for_timeout(800)
    saves = [json.loads(d) for m, u, d in b.requests if u.endswith('/api/wifi/save') and d]
    c.eq(saves, [{'ssid': 'Cafe', 'password': 'newpassword123'}], 'new network: SSID and password sent')
    c.contains(read(web.WIFI_FILE), 'SSID=Cafe\nPASSWORD=newpassword123\n', 'wifi.txt updated')
    c.eq(b.page.locator('#wifiPass').input_value(), '', 'the field is cleared after saving')
    c.check(not any(u.endswith('/api/wifi/apply') for _, u, _ in b.requests), 'and the network is not applied without consent')
    c.eq(b.errors, [], 'no JavaScript error')


def t_procedure(c, b):
    b.open()
    b.page.click('#tab-settings')
    b.page.wait_for_timeout(300)
    b.page.evaluate('toggleProcedure()')
    b.page.wait_for_function("document.getElementById('procedurePanel').innerText.includes('STEP 1')", timeout=5000)
    text = b.page.locator('#procedurePanel').inner_text()
    c.contains(text, 'git clone https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar.git RG2W', 'the built-in procedure cites the repository')
    cmds = b.page.locator('#procedurePanel div[onclick^="termSendCmd"]')
    c.check(cmds.count() >= 15, 'the commands are clickable (%d)' % cmds.count())
    c.check(b.page.locator('#procedurePanel div[onclick^="termSendCmd"]:has-text("git clone https://github.com/GuillaumeGTHB")').count() >= 1,
            'including "git clone"')
    c.lacks(text.lower(), 'psk=', 'no WiFi profile with a password in the procedure')
    c.eq(b.errors, [], 'no JavaScript error')


def main():
    c = Checker('ui')
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    server = make_server('127.0.0.1', 0, web.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:%d' % server.server_port
    try:
        pw_ctx = sync_playwright().start()
    except Exception as e:                          # noqa: BLE001
        print('SKIPPED: Playwright does not start (%s)' % e)
        print('CHECKS 0 0')
        return 0
    try:
        for fn in (t_load_and_presets, t_language, t_terminal, t_wifi, t_procedure):
            print('-', fn.__name__, flush=True)
            try:
                b = Browser(pw_ctx, base)
            except Exception as e:                  # noqa: BLE001
                print('SKIPPED: Chromium does not start (%s)' % str(e).splitlines()[0])
                print('CHECKS 0 0')
                return 0
            try:
                c.run(lambda ck, fn=fn, b=b: fn(ck, b))
            finally:
                b.close()
    finally:
        pw_ctx.stop()
        server.shutdown()
    c.done()


if __name__ == '__main__':
    sys.exit(main())
