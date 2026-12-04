# tests/

The automated tests of the repository. **You do not need them to build or use the guitar**: they are for whoever changes the
code and wants to know that nothing broke. They use fake hardware, a fake file system and a fake NetworkManager, and none of
them touches the network or the system of the computer that runs them.

```bash
sudo apt install python3-flask python3-pip     # or: pip install flask
pip install playwright && playwright install chromium   # only for the browser tests
bash tests/run_all.sh            # everything (about 1 minute)
bash tests/run_all.sh --quick    # without the real-time GPIO and browser tests (a few seconds)
```

| File | What it checks |
|---|---|
| `test_deploy.py` | the installation script (`tools/deploy.py`) on a fake file system |
| `test_web.py` | the web server (`guitarfx-web.py`), route by route |
| `test_wifi.py` | the WiFi supervisor (`guitarfx-wifi.py`) against a fake NetworkManager |
| `test_gpio.py` | the physical controls (`guitarfx-gpio.py`) with a fake button, encoder and pot |
| `test_ui.py` | the web page in a real browser (Chromium, through Playwright) |
| `test_content.py` | the repository itself: presets, scripts, services, translations, links and pictures of the guides, absence of personal data |
| `harness.py`, `webfixture.py` | what the tests share: a tiny test framework, and a fake environment to run the real web server on a PC |
| `run_all.sh` | runs everything and prints a summary |

The tests prove the logic of the code, **not** the electrical or audio behaviour of the guitar. More about running and reading
them: [09 · Maintenance](../docs/09-maintenance.md).
