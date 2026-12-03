#!/usr/bin/env python3
import json, os, socket, subprocess, sys, threading, time
sys.path.insert(0, '/usr/local/bin')
from guitarfx_preset import ensure_modhost, ModHostSession, send_cmd
from guitarfx_lv2 import load_cache

STATE_FILE   = "/usr/local/share/guitarfx/current_chain.json"
INPUT_SOURCE = "alsa_input.usb-IK_Multimedia_iRig_UA-00.analog-stereo:capture_FL"
OUTPUT_L     = "alsa_output.platform-soc_sound.stereo-fallback:playback_FL"
OUTPUT_R     = "alsa_output.platform-soc_sound.stereo-fallback:playback_FR"
_cache = None
_state = None
_state_lock = threading.Lock()

def jack_connect_ports(connections):
    os.environ.setdefault('XDG_RUNTIME_DIR', f"/run/user/{os.getuid()}")
    ok = True
    for src, dst in connections:
        success = False
        for attempt in range(20):
            r = subprocess.run(['pw-link', src, dst], capture_output=True, text=True)
            if r.returncode == 0 or 'exists' in r.stderr:
                success = True
                break
            time.sleep(0.1)
        print(f"  {src} -> {dst}: {'OK' if success else f'err={r.returncode} ' + r.stderr.strip()}")
        if not success:
            ok = False
    return ok

def _wait_modhost_free(timeout=20):
    """Wait for mod-host to be free"""
    for _ in range(timeout * 10):
        try:
            with socket.create_connection(('localhost', 5555), timeout=1) as s:
                s.send(('param_get 0 foo' + chr(0)).encode())
                s.recv(64)
            return True
        except OSError:
            pass
        time.sleep(0.1)
    return False

def get_cache():
    global _cache
    if _cache is None:
        _cache = load_cache()
    return _cache

def get_state():
    global _state
    with _state_lock:
        if _state is None:
            if os.path.exists(STATE_FILE):
                with open(STATE_FILE) as f:
                    _state = json.load(f)
            else:
                _state = {"chain": [], "preset_name": "Custom"}
        else:
            try:
                mtime = os.path.getmtime(STATE_FILE)
                if not hasattr(get_state, '_mtime') or mtime != get_state._mtime:
                    with open(STATE_FILE) as f:
                        _state = json.load(f)
                    get_state._mtime = mtime
            except (OSError, ValueError):
                pass
        return _state

def save_state():
    tmp = STATE_FILE + '.tmp'
    with _state_lock:
        with open(tmp, 'w') as f:
            json.dump(_state, f, indent=2)
        os.replace(tmp, STATE_FILE)

def _disconnect_audio_links():
    """Remove every PipeWire link touching the iRig input or an effect_ plugin."""
    irig_name = INPUT_SOURCE.split(':')[0]
    r2 = subprocess.run(['pw-link', '-l', '-I'], capture_output=True, text=True)
    current_src_id = None
    current_src_name = None
    for line in r2.stdout.split('\n'):
        if '|->' in line:
            # Destination line: " ID   |->   DST_ID dst_name"
            if current_src_id is None:
                continue
            tokens = line.split()
            try:
                arrow_idx = tokens.index('|->')
                dst_id = tokens[arrow_idx + 1]
                dst_name = tokens[arrow_idx + 2] if arrow_idx + 2 < len(tokens) else ''
            except (ValueError, IndexError):
                continue
            if ('effect_' in current_src_name or 'effect_' in dst_name
                    or irig_name in current_src_name):
                subprocess.run(['pw-link', '-d', current_src_id, dst_id], capture_output=True)
        elif '|<-' not in line:
            # Source line: "  ID name:port"
            tokens = line.split()
            if len(tokens) >= 2 and tokens[0].isdigit():
                current_src_id = tokens[0]
                current_src_name = tokens[1]


def _active_connections(active):
    """PipeWire links for a chain of active plugins: iRig -> plugins -> outputs L and R."""
    first = active[0]
    last = active[-1]
    connections = [(INPUT_SOURCE, f"effect_{first['instance']}:{first['audio_in']}")]
    for cur, nxt in zip(active, active[1:]):
        connections.append((f"effect_{cur['instance']}:{cur['audio_out_l']}",
                            f"effect_{nxt['instance']}:{nxt['audio_in']}"))
    connections.append((f"effect_{last['instance']}:{last['audio_out_l']}", OUTPUT_L))
    connections.append((f"effect_{last['instance']}:{last['audio_out_l']}", OUTPUT_R))
    return connections


def _enabled(chain):
    return [p for p in chain if p.get('enabled', True) is not False]


def reconnect_io_only():
    # Reconnects only the guitar input and the speaker outputs
    # to the plugins already loaded in mod-host, without reloading anything.
    # Useful after a wireplumber restart, which recreates the hardware
    # ports (and so invalidates the links to them) without ever touching
    # mod-host or its plugins already in memory.
    state = get_state()
    chain = state['chain']
    active = _enabled(chain)
    if not active:
        return True
    first = active[0]
    last = active[-1]
    in_port = 'effect_' + str(first['instance']) + ':' + first['audio_in']
    out_port = 'effect_' + str(last['instance']) + ':' + last['audio_out_l']
    hw_out_name = OUTPUT_L.split(':')[0]
    # Actively wait for wireplumber to finish recreating the hardware
    # output port (up to 8 s), instead of a fixed delay that may be
    # too short depending on the system load
    for _ in range(40):
        r = subprocess.run(['pw-link', '-o'], capture_output=True, text=True)
        if hw_out_name in r.stdout:
            break
        time.sleep(0.2)
    connections = [
        (INPUT_SOURCE, in_port),
        (out_port, OUTPUT_L),
        (out_port, OUTPUT_R),
    ]
    jack_connect_ports(connections)
    # Re-apply the hardware volume: wireplumber recreating the ALSA device
    # sometimes sets the "Headphone" mixer back to zero/muted, regardless
    # of our software links (already correct at this point) -> without this, the sound
    # stays muted until the user touches the encoder themselves.
    try:
        with open('/usr/local/share/guitarfx/current_volume.txt') as f:
            vol = int(f.read().strip())
        subprocess.run(['amixer', '-c', 'wm8960soundcard', 'sset', 'Headphone', str(vol)],
                        capture_output=True, timeout=5)
    except Exception as _e:
        print("reconnect_io_only volume reapply ERR:", _e)
    return True

def apply_chain():
    """Reload the whole chain: empty mod-host, reload the active plugins, reconnect.
    An empty chain (or one without an active plugin) leaves no sound: no old plugin stays loaded."""
    state = get_state()
    chain = state["chain"]
    if not ensure_modhost():
        return False
    # Wait for mod-host to be free
    _wait_modhost_free(timeout=20)

    _disconnect_audio_links()

    # Remove the old plugins
    sess = ModHostSession()
    sess.connect()
    for i in range(20):
        sess.cmd(f"remove {i}")
    sess.close()

    # Wait for PipeWire to remove the old ports (max 3 s)
    for _ in range(30):
        r = subprocess.run(['pw-link', '-l'], capture_output=True, text=True)
        if 'effect_' not in r.stdout:
            break
        time.sleep(0.1)
    time.sleep(0.3)

    # Load only the active plugins into mod-host
    active = _enabled(chain)

    sess2 = ModHostSession()
    sess2.connect()
    for plugin in active:
        inst = plugin["instance"]
        sess2.cmd(f"add {plugin['uri']} {inst}")
        time.sleep(0.05)
        for sym, val in plugin.get("param_values", {}).items():
            sess2.cmd(f"param_set {inst} {sym} {val}")
        time.sleep(0.01)
    sess2.close()
    time.sleep(1.0)

    # No active plugin -> no connection, no sound
    if not active:
        return True
    jack_connect_ports(_active_connections(active))
    return True

def _reconnect_active(chain):
    """Recompute only the PipeWire connections according to the active plugins."""
    _disconnect_audio_links()
    time.sleep(0.3)
    active = _enabled(chain)
    if not active:
        return True
    jack_connect_ports(_active_connections(active))
    return True

def toggle_plugin(index, enabled):
    """Enable or disable a plugin without reloading the whole chain."""
    state = get_state()
    chain = state['chain']
    if not (0 <= index < len(chain)):
        return False
    plugin = chain[index]
    plugin['enabled'] = enabled
    save_state()

    inst = plugin['instance']
    if enabled:
        # Add the plugin back into mod-host with its parameters
        send_cmd(f"add {plugin['uri']} {inst}")
        time.sleep(0.3)
        for sym, val in plugin.get('param_values', {}).items():
            send_cmd(f"param_set {inst} {sym} {val}")
        time.sleep(0.1)
    else:
        # Remove the plugin from mod-host
        send_cmd(f"remove {inst}")
        time.sleep(0.3)

    # Recompute only the PipeWire connections
    _reconnect_active(chain)
    return True

def make_plugin_entry(uri, instance, param_values=None):
    cache = get_cache()
    info = cache['plugins'].get(uri, {
        'name': uri.split('/')[-1], 'audio_in': 'in_l',
        'audio_out_l': 'out_l', 'audio_out_r': 'out_r', 'params': []
    })
    defaults = {p['symbol']: p['default'] for p in info.get('params', [])}
    if param_values:
        defaults.update(param_values)
    return {
        "instance": instance, "uri": uri, "name": info['name'],
        "audio_in": info['audio_in'], "audio_out_l": info['audio_out_l'],
        "audio_out_r": info['audio_out_r'],
        "params": info.get('params', []), "param_values": defaults
    }

def add_plugin(uri):
    state = get_state()
    used = {p['instance'] for p in state['chain']}
    inst = next(i for i in range(20) if i not in used)
    state['chain'].append(make_plugin_entry(uri, inst))
    state['preset_name'] = state.get('preset_name', 'Custom')
    save_state()
    return apply_chain()

def remove_plugin(index):
    state = get_state()
    if 0 <= index < len(state['chain']):
        state['chain'].pop(index)
        state['preset_name'] = state.get('preset_name', 'Custom')
        save_state()
        return apply_chain()
    return False

def move_plugin(index, direction):
    state = get_state()
    chain = state['chain']
    if direction == 'up' and index > 0:
        chain[index], chain[index-1] = chain[index-1], chain[index]
    elif direction == 'down' and index < len(chain)-1:
        chain[index], chain[index+1] = chain[index+1], chain[index]
    else:
        return False
    state['preset_name'] = state.get('preset_name', 'Custom')
    save_state()
    return apply_chain()

def set_param(index, symbol, value):
    if symbol in ('bypass', 'BYPASS', 'Bypass'):
        value = 1.0 if float(value) >= 0.5 else 0.0
    state = get_state()
    if 0 <= index < len(state['chain']):
        plugin = state['chain'][index]
        plugin['param_values'][symbol] = value
        save_state()
        return send_cmd(f"param_set {plugin['instance']} {symbol} {value}")
    return "error"

def load_preset_to_chain(filepath):
    with open(filepath) as f:
        preset = json.load(f)
    state = get_state()
    chain = []
    for plug in preset.get('plugins', []):
        pv = plug.get('param_values') or plug.get('params') or {}
        entry = make_plugin_entry(plug['uri'], plug['instance'], pv)
        if 'audio_in' in plug:
            entry['audio_in'] = plug['audio_in']
        if 'audio_out_l' in plug:
            entry['audio_out_l'] = plug['audio_out_l']
        if 'audio_out_r' in plug:
            entry['audio_out_r'] = plug.get('audio_out_r', plug['audio_out_l'])
        entry['enabled'] = plug.get('enabled', True)
        chain.append(entry)
    state['chain'] = chain
    state['preset_name'] = preset.get('name', 'Custom')
    save_state()
    quantum = preset.get('quantum', 512)
    try:
        subprocess.run(['pw-metadata', '-n', 'settings', '0', 'clock.force-quantum', str(quantum)],
                       capture_output=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        pass
    return apply_chain()
