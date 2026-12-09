import os
import time
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

VPN_CONFIG = {
    "psk": os.environ.get("VPN_PSK", "CHANGE_ME_STRONG_PSK_2026!"),
    "ike_version": 2,
    "encryption": "aes256",
    "hash": "sha256",
    "dh_group": 14,
    "p1_lifetime": 28800,
    "p2_lifetime": 3600,
    "fortigate": {
        "host": "http://127.0.0.1:8081",
        "token": os.environ.get("FGT_API_TOKEN", "fgt-api-token"),
        "wan_if": "port1",
        "peer_ip": "198.51.100.20",
        "tunnel_name": "VPN_TO_PALOALTO",
        "tunnel_ip": "169.255.1.1",
        "remote_tunnel_ip": "169.255.1.2",
        "local_subnet": "10.10.0.0/16",
        "remote_subnet": "10.20.0.0/16",
    },
    "paloalto": {
        "host": "http://127.0.0.1:8082",
        "api_key": os.environ.get("PA_API_KEY", "pa-api-key"),
        "wan_if": "ethernet1/1",
        "peer_ip": "203.0.113.10",
        "tunnel_if": "tunnel.1",
        "tunnel_cidr": "169.255.1.2/30",
        "next_hop_ip": "169.255.1.1",
        "local_subnet": "10.20.0.0/16",
        "remote_subnet": "10.10.0.0/16",
    },
}


def configure_fortigate(cfg, shared):
    """Provisions Phase 1, Phase 2, Tunnel IP, and Static Route via FortiOS REST API."""
    base_url = f"{cfg['host']}/api/v2/cmdb"
    headers = {"Authorization": f"Bearer {cfg['token']}", "Content-Type": "application/json"}

    p1_payload = {
        "name": cfg["tunnel_name"],
        "interface": cfg["wan_if"],
        "ike-version": shared["ike_version"],
        "peertype": "any",
        "proposal": f"{shared['encryption']}-{shared['hash']}",
        "dhgrp": str(shared["dh_group"]),
        "remote-gw": cfg["peer_ip"],
        "psksecret": shared["psk"],
        "keylife": shared["p1_lifetime"],
    }
    requests.post(f"{base_url}/vpn.ipsec/phase1-interface", json=p1_payload, headers=headers, verify=False, timeout=10).raise_for_status()

    p2_payload = {
        "name": f"{cfg['tunnel_name']}_P2",
        "phase1name": cfg["tunnel_name"],
        "proposal": f"{shared['encryption']}-{shared['hash']}",
        "dhgrp": str(shared["dh_group"]),
        "keylifeseconds": shared["p2_lifetime"],
    }
    requests.post(f"{base_url}/vpn.ipsec/phase2-interface", json=p2_payload, headers=headers, verify=False, timeout=10).raise_for_status()

    if_payload = {
        "ip": f"{cfg['tunnel_ip']} 255.255.255.252",
        "remote-ip": f"{cfg['remote_tunnel_ip']} 255.255.255.252",
        "allowaccess": "ping",
    }
    requests.put(f"{base_url}/system/interface/{cfg['tunnel_name']}", json=if_payload, headers=headers, verify=False, timeout=10).raise_for_status()

    route_payload = {"dst": cfg["remote_subnet"], "device": cfg["tunnel_name"]}
    requests.post(f"{base_url}/router/static", json=route_payload, headers=headers, verify=False, timeout=10).raise_for_status()
    print("[FortiGate] IPsec VPN configuration applied successfully.")


def configure_paloalto(cfg, shared):
    """Provisions IKE/IPsec Crypto, Tunnel IF, Gateway, Tunnel, and Commits via PAN-OS XML API."""
    api_url = f"{cfg['host']}/api/"
    params = {"key": cfg["api_key"], "type": "config", "action": "set"}

    tunnel_xpath = "/config/devices/entry[@name='localhost.localdomain']/network/interface/tunnel/units/entry[@name='tunnel.1']"
    tunnel_xml = f"<ip><entry name='{cfg['tunnel_cidr']}'/></ip>"
    requests.post(api_url, params={**params, "xpath": tunnel_xpath, "element": tunnel_xml}, verify=False, timeout=10).raise_for_status()

    ike_xpath = "/config/devices/entry[@name='localhost.localdomain']/network/ike/gateway/entry[@name='IKE_GW_FGT']"
    ike_xml = (
        f"<authentication><pre-shared-key><key>{shared['psk']}</key></pre-shared-key></authentication>"
        f"<protocol><ikev2><dpd><enable>yes</enable></dpd></ikev2><version>ikev2</version></protocol>"
        f"<local-address><interface>{cfg['wan_if']}</interface></local-address>"
        f"<peer-address><ip>{cfg['peer_ip']}</ip></peer-address>"
    )
    requests.post(api_url, params={**params, "xpath": ike_xpath, "element": ike_xml}, verify=False, timeout=10).raise_for_status()

    ipsec_xpath = "/config/devices/entry[@name='localhost.localdomain']/network/tunnel/ipsec/entry[@name='IPSEC_TO_FGT']"
    ipsec_xml = (
        f"<auto-key><ike-gateway><entry name='IKE_GW_FGT'/></ike-gateway></auto-key>"
        f"<tunnel-interface>{cfg['tunnel_if']}</tunnel-interface>"
    )
    requests.post(api_url, params={**params, "xpath": ipsec_xpath, "element": ipsec_xml}, verify=False, timeout=10).raise_for_status()

    requests.post(
        api_url,
        params={"key": cfg["api_key"], "type": "commit", "cmd": "<commit></commit>"},
        verify=False,
        timeout=15,
    ).raise_for_status()
    print("[Palo Alto] Configuration staged and commit job triggered.")


if __name__ == "__main__":
    print("Starting Multi-Vendor IPsec VPN Provisioning...")
    configure_fortigate(VPN_CONFIG["fortigate"], VPN_CONFIG)
    time.sleep(2)
    configure_paloalto(VPN_CONFIG["paloalto"], VPN_CONFIG)
