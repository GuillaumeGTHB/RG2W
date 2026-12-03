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
    print('IGNORÉ : le module Python « playwright » n\'est pas installé (pip install playwright && playwright install chromium)')
    print('CHECKS 0 0')
    sys.exit(0)

import webfixture                 # noqa: E402
from werkzeug.serving import make_server      # noqa: E402

web, TMP = webfixture.web, webfixture.TMP
SECRET_WIFI = 'unmotdepasse-secret'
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
    c.eq(b.errors, [], 'aucune erreur JavaScript au chargement')
    c.eq(b.bad, [], 'aucune réponse 5xx du serveur')
    hosts = {u.split('/')[2] for _, u, _ in b.requests if u.startswith('http')}
    c.eq(len(hosts), 1, 'aucune requête vers un autre site : %s' % sorted(hosts))
    c.eq(b.page.title() != '', True, 'la page a un titre')
    tabs = b.page.locator('.tab').all_inner_texts()
    c.eq([t.strip() for t in tabs], ['Effects', 'Presets', 'Recordings', 'Tuner', 'Settings', 'Terminal', 'Stats'], 'sept onglets')

    b.page.click('#tab-presets')
    b.page.wait_for_timeout(500)
    text = b.page.locator('#pane-presets').inner_text()
    for name in ('Clean', 'Chorus', 'Lead', 'Metal', 'Crunch'):
        c.contains(text, name, 'preset « %s » affiché' % name)
    web.CALLS = webfixture.CALLS
    n = len(webfixture.CALLS['loaded'])
    b.page.locator('#pane-presets').get_by_text('Metal', exact=True).first.click()
    b.page.wait_for_timeout(600)
    c.check(len(webfixture.CALLS['loaded']) > n or any('4_metal' in x for x in webfixture.CALLS['loaded']),
            'un clic sur un preset le charge (%d chargement)' % (len(webfixture.CALLS['loaded']) - n))
    c.eq(b.errors, [], 'aucune erreur JavaScript après navigation')

    ov = b.page.evaluate('document.documentElement.scrollWidth - window.innerWidth')
    c.check(ov <= 1, 'pas de défilement horizontal sur téléphone (dépassement : %spx)' % ov)


def t_language(c, b):
    b.open()
    set_language(b, 'Français')
    options = b.page.locator('#langSelect option').all_inner_texts()
    c.check('Français' in options, 'la langue Français est proposée (%s)' % options)
    c.eq(b.page.locator('#tab-settings').inner_text().strip(), 'Réglages', 'les onglets passent en français')
    c.eq(b.errors, [], 'sans erreur JavaScript')
    set_language(b, '')
    c.eq(b.page.locator('#tab-settings').inner_text().strip(), 'Settings', 'retour à l\'anglais')


def t_terminal(c, b):
    for f in (web.TERMINAL_PW_FILE,):
        if os.path.exists(f):
            os.remove(f)
    b.open()
    b.page.click('#tab-terminal')
    b.page.wait_for_timeout(400)
    c.eq(b.page.locator('#termOff').is_visible(), True, 'terminal désactivé : l\'explication est affichée')
    c.contains(b.page.locator('#termOff').inner_text(), 'tools/deploy.py --random-terminal-password', 'avec la commande pour l\'activer')
    c.eq(b.page.locator('#termPwd').is_visible(), False, 'pas de champ mot de passe')
    c.eq(b.page.locator('#termCmd').is_disabled(), True, 'champ de commande bloqué')

    write(web.TERMINAL_PW_FILE, TERM_PW + '\n')
    b.open()
    b.page.click('#tab-terminal')
    b.page.wait_for_timeout(400)
    c.eq(b.page.locator('#termOff').is_visible(), False, 'terminal activé : plus d\'avertissement')
    c.eq(b.page.locator('#termPwd').is_visible(), True, 'champ mot de passe affiché')
    c.eq(b.page.locator('#termCmd').is_disabled(), False, 'champ de commande actif')

    b.page.fill('#termCmd', 'echo bonjour')
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_timeout(300)
    c.check(any('terminal password first' in d for d in b.dialogs), 'sans mot de passe : la page le demande')

    b.page.fill('#termPwd', 'faux-mot-de-passe')
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_function("document.getElementById('termOutput').innerText.includes('Access denied')", timeout=5000)
    c.eq(b.page.locator('#termOutput .term-out').last.evaluate('e => getComputedStyle(e).color'), 'rgb(255, 85, 85)',
         'mot de passe refusé : message en rouge')
    c.eq(b.page.locator('#termCmd').input_value(), 'echo bonjour', 'la commande reste dans le champ')

    b.page.fill('#termPwd', TERM_PW)
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_function("document.getElementById('termCmd').value === ''", timeout=5000)
    c.check(True, 'commande exécutée : le champ est vidé')
    c.eq(b.page.locator('#termOutput .term-out').last.inner_text(), 'bonjour\n', 'sortie de la commande affichée')

    # en français
    set_language(b, 'Français', back='#tab-terminal')
    b.page.fill('#termCmd', 'echo x')
    b.page.fill('#termPwd', 'encore-faux')
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_function("document.getElementById('termOutput').innerText.includes('Accès refusé')", timeout=5000)
    c.check(True, 'message d\'erreur traduit : « Accès refusé »')
    c.eq(b.page.locator('#termPwd').get_attribute('placeholder'), 'Mot de passe du terminal', 'champ traduit')
    set_language(b, '', back='#tab-terminal')

    # le mot de passe est retiré pendant que la page est ouverte : elle le découvre à la commande suivante
    os.remove(web.TERMINAL_PW_FILE)
    b.page.fill('#termCmd', 'echo y')
    b.page.fill('#termPwd', TERM_PW)
    b.page.click('#pane-terminal button:has-text("OK")')
    b.page.wait_for_function("document.getElementById('termOff').style.display === 'block'", timeout=5000)
    c.check(True, 'terminal désactivé pendant l\'utilisation : la page affiche l\'avertissement')
    c.eq(b.errors, [], 'sans erreur JavaScript')


def t_wifi(c, b):
    write(web.WIFI_FILE, 'SSID=Maison\nPASSWORD=%s\nHIDDEN=1\n' % SECRET_WIFI)
    b.dialogs.clear()
    b.requests.clear()
    b.bodies.clear()
    b.open()
    b.page.click('#tab-settings')
    b.page.wait_for_timeout(300)
    b.page.click('[onclick="toggleAcc(\'acc-reseau\')"]')
    b.page.wait_for_timeout(400)
    c.eq(b.page.locator('#wifiSsid').input_value(), 'Maison', 'SSID affiché')
    c.eq(b.page.locator('#wifiPass').input_value(), '', 'champ mot de passe vide')
    c.eq(b.page.locator('#wifiPass').get_attribute('type'), 'password', 'champ de type « mot de passe » (caractères masqués)')
    c.eq(b.page.locator('#wifiPass').get_attribute('placeholder'), 'Unchanged (leave empty to keep)', 'indique qu\'un mot de passe existe')
    c.contains(b.page.locator('#wifiCurrent').inner_text(), 'SSID: Maison', 'réseau actuel')
    c.lacks(b.page.content(), SECRET_WIFI, 'le mot de passe n\'est nulle part dans la page')
    c.check(all(SECRET_WIFI not in body for _, body in b.bodies), 'ni dans les réponses du serveur')

    b.dialog_answers = {'WiFi saved. Apply now': False}
    b.requests.clear()
    b.page.click('#pane-settings button[onclick="saveWifi()"]')
    b.page.wait_for_timeout(700)
    saves = [json.loads(d) for m, u, d in b.requests if u.endswith('/api/wifi/save') and d]
    c.eq(saves, [{'ssid': 'Maison'}], 'enregistrer sans rien changer : le mot de passe n\'est pas renvoyé')
    c.contains(read(web.WIFI_FILE), 'PASSWORD=' + SECRET_WIFI, 'et wifi.txt garde son mot de passe')
    c.contains(read(web.WIFI_FILE), 'HIDDEN=1', 'et ses autres réglages')

    # autre réseau sans mot de passe : réseau ouvert, la page demande confirmation (refusée ici)
    b.dialogs.clear()
    b.dialog_answers = {'No password': False}
    b.requests.clear()
    b.page.fill('#wifiSsid', 'Cafe')
    b.page.click('#pane-settings button[onclick="saveWifi()"]')
    b.page.wait_for_timeout(600)
    c.check(any('open network' in d for d in b.dialogs), 'réseau sans mot de passe : confirmation « réseau ouvert »')
    c.eq([u for m, u, d in b.requests if u.endswith('/api/wifi/save')], [], 'refusée : rien n\'est envoyé')

    # autre réseau avec mot de passe
    b.dialog_answers = {'WiFi saved. Apply now': False}
    b.requests.clear()
    b.page.fill('#wifiSsid', 'Cafe')
    b.page.fill('#wifiPass', 'nouveaumdp123')
    b.page.click('#pane-settings button[onclick="saveWifi()"]')
    b.page.wait_for_timeout(800)
    saves = [json.loads(d) for m, u, d in b.requests if u.endswith('/api/wifi/save') and d]
    c.eq(saves, [{'ssid': 'Cafe', 'password': 'nouveaumdp123'}], 'nouveau réseau : SSID et mot de passe envoyés')
    c.contains(read(web.WIFI_FILE), 'SSID=Cafe\nPASSWORD=nouveaumdp123\n', 'wifi.txt mis à jour')
    c.eq(b.page.locator('#wifiPass').input_value(), '', 'le champ est vidé après l\'enregistrement')
    c.check(not any(u.endswith('/api/wifi/apply') for _, u, _ in b.requests), 'et le réseau n\'est pas appliqué sans accord')
    c.eq(b.errors, [], 'sans erreur JavaScript')


def t_procedure(c, b):
    b.open()
    b.page.click('#tab-settings')
    b.page.wait_for_timeout(300)
    b.page.evaluate('toggleProcedure()')
    b.page.wait_for_function("document.getElementById('procedurePanel').innerText.includes('ETAPE 1')", timeout=5000)
    text = b.page.locator('#procedurePanel').inner_text()
    c.contains(text, 'git clone https://github.com/GuillaumeGTHB/RG2W.git', 'la procédure intégrée cite le dépôt')
    cmds = b.page.locator('#procedurePanel div[onclick^="termSendCmd"]')
    c.check(cmds.count() >= 15, 'les commandes sont cliquables (%d)' % cmds.count())
    c.check(b.page.locator('#procedurePanel div[onclick^="termSendCmd"]:has-text("git clone https://github.com/GuillaumeGTHB")').count() >= 1,
            'y compris « git clone »')
    c.lacks(text.lower(), 'psk=', 'aucun profil WiFi avec mot de passe dans la procédure')
    c.eq(b.errors, [], 'sans erreur JavaScript')


def main():
    c = Checker('ui')
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    server = make_server('127.0.0.1', 0, web.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:%d' % server.server_port
    try:
        pw_ctx = sync_playwright().start()
    except Exception as e:                          # noqa: BLE001
        print('IGNORÉ : Playwright ne démarre pas (%s)' % e)
        print('CHECKS 0 0')
        return 0
    try:
        for fn in (t_load_and_presets, t_language, t_terminal, t_wifi, t_procedure):
            print('-', fn.__name__, flush=True)
            try:
                b = Browser(pw_ctx, base)
            except Exception as e:                  # noqa: BLE001
                print('IGNORÉ : Chromium ne démarre pas (%s)' % str(e).splitlines()[0])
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
