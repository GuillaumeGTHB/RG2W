#!/usr/bin/env python3
import os, socket, subprocess, time

MOD_HOST_IP = "127.0.0.1"
MOD_HOST_PORT = 5555

def start_modhost():
    # Same conditions as guitarfx-start.sh (pw-jack + isolated core + LV2_PATH),
    # otherwise a restarted mod-host finds neither PipeWire-JACK nor the plugins
    env = {**os.environ, 'LV2_PATH': '/usr/lib/lv2',
           'XDG_RUNTIME_DIR': os.environ.get('XDG_RUNTIME_DIR', '/run/user/1000')}
    with open('/tmp/mod-host.log', 'a') as log:
        subprocess.Popen(
            ["taskset", "-c", "3", "pw-jack", "mod-host"],
            stdout=log, stderr=subprocess.STDOUT, env=env
        )
    time.sleep(2.5)

def test_connection():
    try:
        socket.create_connection((MOD_HOST_IP, MOD_HOST_PORT), timeout=1.0).close()
        return True
    except OSError:
        return False

def ensure_modhost():
    for _ in range(3):
        if test_connection():
            return True
        print("Restarting mod-host...")
        subprocess.run(["killall", "mod-host"], capture_output=True)
        time.sleep(0.5)
        start_modhost()
    return test_connection()

class ModHostSession:
    def __init__(self):
        self.sock = None

    def connect(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(3.0)
        self.sock.connect((MOD_HOST_IP, MOD_HOST_PORT))

    def cmd(self, command):
        try:
            self.sock.send((command + "\0").encode())
            return self.sock.recv(1024).decode().strip()
        except Exception as e:
            return f"error: {e}"

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None

def send_cmd(cmd):
    try:
        with socket.create_connection((MOD_HOST_IP, MOD_HOST_PORT), timeout=2.0) as s:
            s.send((cmd + "\0").encode())
            return s.recv(1024).decode().strip()
    except Exception as e:
        return f"error: {e}"
