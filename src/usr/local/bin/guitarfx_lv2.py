#!/usr/bin/env python3
import subprocess, json, os, re

CACHE_FILE = "/usr/local/share/guitarfx/plugins_cache.json"

PLUGIN_CATEGORIES = {
    "Gain/Boost": [
        "urn:zamaudio:ZamAutoSat",
    ],
    "Dynamics": [
        "http://calf.sourceforge.net/plugins/Compressor",
        "http://calf.sourceforge.net/plugins/Gate",
        "http://calf.sourceforge.net/plugins/Limiter",
        "urn:zamaudio:ZamComp",
        "urn:zamaudio:ZamGate",
    ],
    "Distortion/Overdrive": [
        "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim",
        "http://guitarix.sourceforge.net/plugins/gx_mxrdist_#_mxrdist_",
        "http://guitarix.sourceforge.net/plugins/gx_mbdistortion_#_mbdistortion_",
        "http://guitarix.sourceforge.net/plugins/gx_bossds1_#_bossds1_",
        "http://guitarix.sourceforge.net/plugins/gx_bmp_#_bmp_",
        "http://guitarix.sourceforge.net/plugins/gx_scream_#_scream_",
        "http://guitarix.sourceforge.net/plugins/gxbooster#booster",
        "http://guitarix.sourceforge.net/plugins/gx_aclipper_#_aclipper_",
        "http://guitarix.sourceforge.net/plugins/gx_cstb_#_cstb_",
        "http://drobilla.net/plugins/mda/Overdrive",
        "http://calf.sourceforge.net/plugins/Saturator",
    ],
    "Fuzz": [
        "http://guitarix.sourceforge.net/plugins/gx_fuzz_#fuzz_",
        "http://guitarix.sourceforge.net/plugins/gx_fuzzface_#_fuzzface_",
        "http://guitarix.sourceforge.net/plugins/gx_fuzzfacefm_#_fuzzfacefm_",
        "http://guitarix.sourceforge.net/plugins/gx_muff_#_muff_",
    ],
    "Amp/Guitarix": [
        "http://guitarix.sourceforge.net/plugins/gxmetal_head#metal_head",
        "http://guitarix.sourceforge.net/plugins/gxmetal_amp#metal_amp",
        "http://guitarix.sourceforge.net/plugins/gx_amp#GUITARIX",
        "http://guitarix.sourceforge.net/plugins/gx_jcm800pre_#_jcm800pre_",
        "http://guitarix.sourceforge.net/plugins/gx_alembic#alembic",
        "http://guitarix.sourceforge.net/plugins/gx_studiopre#studiopre",
        "http://guitarix.sourceforge.net/plugins/gx_redeye#bigchump",
        "http://guitarix.sourceforge.net/plugins/gx_redeye#chump",
        "http://guitarix.sourceforge.net/plugins/gx_w20#w20",
        "http://guitarix.sourceforge.net/plugins/gx_hogsfoot_#_hogsfoot_",
        "http://guitarix.sourceforge.net/plugins/gx_hornet_#_hornet_",
        "http://guitarix.sourceforge.net/plugins/gx_cabinet#CABINET",
    ],
    "Wah/Filter/Guitarix": [
        "http://guitarix.sourceforge.net/plugins/gxautowah#autowah",
        "http://guitarix.sourceforge.net/plugins/gxautowah#wah",
        "http://guitarix.sourceforge.net/plugins/gx_colwah_#_colwah_",
        "http://guitarix.sourceforge.net/plugins/gx_gcb_95_#_gcb_95_",
        "http://guitarix.sourceforge.net/plugins/gxtilttone#tilttone",
        "http://guitarix.sourceforge.net/plugins/gx_hfb_#_hfb_",
        "http://guitarix.sourceforge.net/plugins/gx_graphiceq_#_graphiceq_",
        "http://guitarix.sourceforge.net/plugins/gx_barkgraphiceq_#_barkgraphiceq_",
    ],
    "Modulation/Guitarix": [
        "http://guitarix.sourceforge.net/plugins/gx_flanger#_flanger",
        "http://guitarix.sourceforge.net/plugins/gx_phaser#_phaser",
        "http://guitarix.sourceforge.net/plugins/gx_chorus_stereo#_chorus_stereo",
        "http://guitarix.sourceforge.net/plugins/gx_tremolo#_tremolo",
        "http://guitarix.sourceforge.net/plugins/gx_switched_tremolo_#_switched_tremolo_",
        "http://guitarix.sourceforge.net/plugins/gxtubetremelo#tubetremelo",
        "http://guitarix.sourceforge.net/plugins/gxtubevibrato#tubevibrato",
        "http://guitarix.sourceforge.net/plugins/gx_detune_#_detune_",
        "http://guitarix.sourceforge.net/plugins/gx_oc_2_#_oc_2_",
        "http://guitarix.sourceforge.net/plugins/gx_rangem_#_rangem_",
        "http://guitarix.sourceforge.net/plugins/gxechocat#echocat",
        "http://guitarix.sourceforge.net/plugins/gx_redeye#vibrochump",
    ],
    "Reverb/Delay/Guitarix": [
        "http://guitarix.sourceforge.net/plugins/gxtubedelay#tubedelay",
        "http://guitarix.sourceforge.net/plugins/gx_digital_delay_#_digital_delay_",
        "http://guitarix.sourceforge.net/plugins/gx_delay_stereo#_delay_stereo",
        "http://guitarix.sourceforge.net/plugins/gx_duck_delay_#_duck_delay_",
        "http://guitarix.sourceforge.net/plugins/gx_echo_stereo#_echo_stereo",
        "http://guitarix.sourceforge.net/plugins/gx_mbdelay_#_mbdelay_",
        "http://guitarix.sourceforge.net/plugins/gx_mbecho_#_mbecho_",
        "http://guitarix.sourceforge.net/plugins/gx_reverb_stereo#_reverb_stereo",
        "http://guitarix.sourceforge.net/plugins/gx_mbreverb_#_mbreverb_",
        "http://guitarix.sourceforge.net/plugins/gx_room_simulator_#_room_simulator_",
        "http://guitarix.sourceforge.net/plugins/gx_shimmizita_#_shimmizita_",
        "http://guitarix.sourceforge.net/plugins/gx_zita_rev1_stereo#_zita_rev1_stereo",
        "http://guitarix.sourceforge.net/plugins/gxtape#tape",
    ],
    "Dynamics/Guitarix": [
        "http://guitarix.sourceforge.net/plugins/gx_compressor#_compressor",
        "http://guitarix.sourceforge.net/plugins/gx_mbcompressor_#_mbcompressor_",
        "http://guitarix.sourceforge.net/plugins/gx_expander#_expander",
        "http://guitarix.sourceforge.net/plugins/gx_susta_#_susta_",
        "http://guitarix.sourceforge.net/plugins/gx_fumaster_#_fumaster_",
        "http://guitarix.sourceforge.net/plugins/gx_mole_#_mole_",
    ],
    "Modulation": [
        "http://calf.sourceforge.net/plugins/Flanger",
        "http://calf.sourceforge.net/plugins/Phaser",
        "http://calf.sourceforge.net/plugins/MultiChorus",
        "http://calf.sourceforge.net/plugins/Pulsator",
        "http://calf.sourceforge.net/plugins/RotarySpeaker",
    ],
    "Reverb/Delay": [
        "http://calf.sourceforge.net/plugins/Reverb",
        "http://calf.sourceforge.net/plugins/VintageDelay",
        "urn:zamaudio:ZamDelay",
        "http://drobilla.net/plugins/mda/Delay",
    ],
    "EQ/Filter": [
        "http://calf.sourceforge.net/plugins/Equalizer5Band",
        "http://calf.sourceforge.net/plugins/Equalizer8Band",
        "urn:zamaudio:ZamEQ2",
        "http://calf.sourceforge.net/plugins/Filter",
    ],
    "Amp/Simulation": [
        "http://two-play.com/plugins/toob-noise-gate",
        "http://two-play.com/plugins/toob-tone-stack",
        "http://two-play.com/plugins/toob-power-stage-2",
        "http://two-play.com/plugins/toob-cab-sim",
    ],
    "Effects/ToobAmp": [
        "http://two-play.com/plugins/toob-chorus",
        "http://two-play.com/plugins/toob-delay",
        "http://two-play.com/plugins/toob-freeverb",
        "http://two-play.com/plugins/toob-parametric-eq",
        "http://two-play.com/plugins/toob-flanger",
    ],
}

def get_plugin_info(uri):
    try:
        env = os.environ.copy()
        env['LV2_PATH'] = '/usr/lib/lv2'
        result = subprocess.run(
            ['lv2info', uri],
            env=env,
            capture_output=True, text=True, timeout=10
        )
        output = result.stdout

        name_match = re.search(r'^\s+Name:\s+(.+)$', output, re.M)
        name = name_match.group(1).strip() if name_match else uri.split('/')[-1]

        port_blocks = re.split(r'\n[ \t]+Port \d+:', output)
        params = []
        audio_in = []
        audio_out = []

        for block in port_blocks[1:]:
            sym = re.search(r'\bSymbol:\s+(\S+)', block)
            if not sym:
                continue
            symbol = sym.group(1).strip()

            if 'lv2core#AudioPort' in block:
                if 'lv2core#InputPort' in block:
                    audio_in.append(symbol)
                elif 'lv2core#OutputPort' in block:
                    audio_out.append(symbol)
                continue

            if 'lv2core#ControlPort' not in block:
                continue
            if 'lv2core#InputPort' not in block:
                continue

            pname = re.search(r'\bName:\s+(.+)', block)
            pmin  = re.search(r'\bMinimum:\s+([\d\.\-eE+]+)', block)
            pmax  = re.search(r'\bMaximum:\s+([\d\.\-eE+]+)', block)
            pdef  = re.search(r'\bDefault:\s+([\d\.\-eE+]+)', block)

            if pname and pmin and pmax:
                try:
                    params.append({
                        'symbol':  symbol,
                        'name':    pname.group(1).strip(),
                        'min':     float(pmin.group(1)),
                        'max':     float(pmax.group(1)),
                        'default': float(pdef.group(1)) if pdef else 0.0,
                    })
                except ValueError:
                    pass

        return {
            'uri':        uri,
            'name':       name,
            'params':     params,
            'audio_in':   audio_in[0] if audio_in else 'in_l',
            'audio_out_l': audio_out[0] if audio_out else 'out_l',
            'audio_out_r': audio_out[1] if len(audio_out) > 1 else (audio_out[0] if audio_out else 'out_r'),
        }
    except Exception as e:
        return {
            'uri': uri, 'name': uri.split('/')[-1],
            'params': [], 'audio_in': 'in_l',
            'audio_out_l': 'out_l', 'audio_out_r': 'out_r'
        }

def build_cache():
    print("Construction du cache...")
    cache = {'categories': {}, 'plugins': {}}
    seen = set()
    for cat, uris in PLUGIN_CATEGORIES.items():
        cache['categories'][cat] = []
        for uri in uris:
            info = get_plugin_info(uri)
            cache['plugins'][uri] = info
            cache['categories'][cat].append(uri)
            if uri not in seen:
                print(f"  [{cat}] {info['name']} - in:{info['audio_in']} out:{info['audio_out_l']} ({len(info['params'])} params)")
                seen.add(uri)
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, 'w') as f:
        json.dump(cache, f, indent=2)
    print(f"Cache OK: {CACHE_FILE}")
    return cache

def load_cache():
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE) as f:
            return json.load(f)
    return build_cache()

if __name__ == '__main__':
    build_cache()
