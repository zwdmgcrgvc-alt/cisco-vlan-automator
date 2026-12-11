import re
import socket
import threading
import paramiko

HOST_KEY = paramiko.RSAKey.generate(2048)

class CiscoSwitchState:
    def __init__(self):
        self.hostname = "Switch"
        self.vlans = {
            "1": "default",
            "1002": "fddi-default",
            "1003": "token-ring-default",
        }
        self.in_config_mode = False
        self.current_vlan = None

    def handle_command(self, cmd):
        cmd = cmd.strip()
        if not cmd:
            return ""
        print(f"[Switch CLI] Executed: {cmd}")

        if cmd == "enable" or cmd.startswith("terminal"):
            return ""
        elif cmd.startswith("conf"):
            self.in_config_mode = True
            return "Enter configuration commands, one per line.  End with CNTL/Z.\r\n"
        elif cmd == "end":
            self.in_config_mode = False
            self.current_vlan = None
            return ""
        elif cmd == "exit":
            if self.current_vlan:
                self.current_vlan = None
            else:
                self.in_config_mode = False
            return ""
        elif self.in_config_mode:
            if cmd.startswith("hostname "):
                candidate = cmd.split(" ", 1)[1].strip()
                if re.fullmatch(r"[A-Za-z0-9-]+", candidate):
                    self.hostname = candidate
                else:
                    return "% Invalid input detected at '^' marker." 
            elif cmd.startswith("vlan "):
                self.current_vlan = cmd.split(" ", 1)[1].strip()
                if self.current_vlan not in self.vlans:
                    self.vlans[self.current_vlan] = f"VLAN{self.current_vlan.zfill(4)}"
            elif cmd.startswith("name ") and self.current_vlan:
                self.vlans[self.current_vlan] = cmd.split(" ", 1)[1].strip()
            elif cmd.startswith("no vlan "):
                v_id = cmd.split(" ", 2)[2].strip()
                self.vlans.pop(v_id, None)
            return ""
        elif cmd in ("write memory", "wr", "copy running-config startup-config"):
            return "Building configuration...\r\n[OK]\r\n"
        elif cmd == "show running-config":
            lines = [
                "Building configuration...",
                "Current configuration : 1024 bytes",
                "!",
                f"hostname {self.hostname}",
                "!",
            ]
            for vid, vname in sorted(self.vlans.items(), key=lambda x: int(x[0])):
                if vid not in ("1", "1002", "1003"):
                    lines.append(f"vlan {vid}")
                    lines.append(f" name {vname}")
            lines.append("!\r\nend")
            return "\r\n".join(lines) + "\r\n"
        elif cmd == "show vlan brief":
            header = (
                "\r\nVLAN Name                             Status    Ports\r\n"
                "---- -------------------------------- --------- -------------------------------\r\n"
            )
            rows = [f"{vid:<4} {vname:<32} active    Gi0/1, Gi0/2" for vid, vname in sorted(self.vlans.items(), key=lambda x: int(x[0]))]
            return header + "\r\n".join(rows) + "\r\n"
        else:
            return ""

    def prompt(self):
        if self.current_vlan:
            return f"{self.hostname}(config-vlan)#"
        elif self.in_config_mode:
            return f"{self.hostname}(config)#"
        return f"{self.hostname}#"


class MockSSHServer(paramiko.ServerInterface):
    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_auth_password(self, username, password):
        return paramiko.AUTH_SUCCESSFUL

    def check_channel_shell_request(self, channel):
        return True

    def check_channel_pty_request(self, channel, term, width, height, pixelwidth, pixelheight, modes):
        return True


def handle_client(client, state):
    transport = paramiko.Transport(client)
    transport.add_server_key(HOST_KEY)
    transport.start_server(server=MockSSHServer())
    chan = transport.accept(20)
    if chan is None:
        return
    chan.send(f"\r\n{state.prompt()}")
    buf = ""
    while True:
        data = chan.recv(1024)
        if not data:
            break
        for ch in data.decode("utf-8", errors="ignore"):
            if ch in ("\r", "\n"):
                if buf.strip() == "quit":
                    chan.close()
                    return
                chan.send("\r\n")
                out = state.handle_command(buf)
                if out:
                    chan.send(out)
                buf = ""
                chan.send(state.prompt())
            else:
                buf += ch
                chan.send(ch)


if __name__ == "__main__":
    shared_state = CiscoSwitchState()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 2222))
    sock.listen(5)
    print("Mock Cisco IOS Switch listening on 127.0.0.1:2222...")
    while True:
        client, _ = sock.accept()
        threading.Thread(target=handle_client, args=(client, shared_state), daemon=True).start()
