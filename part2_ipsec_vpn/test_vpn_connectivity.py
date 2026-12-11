import json
import os
import subprocess
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def check_fortigate_tunnel(host, token, tunnel_name):
    """Queries FortiGate Monitor API to confirm Phase 2 SA is UP."""
    url = f"{host}/api/v2/monitor/vpn/ipsec"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        resp = requests.get(url, headers=headers, verify=False, timeout=10)
        resp.raise_for_status()
        for tun in resp.json().get("results", []):
            if tun.get("name") == tunnel_name:
                if any(p.get("status") == "up" for p in tun.get("proxyid", [])):
                    return True, f"FortiGate tunnel '{tunnel_name}' is UP."
        return False, f"ALERT: FortiGate tunnel '{tunnel_name}' is DOWN or missing."
    except Exception as exc:
        return False, f"ALERT: Failed to query FortiGate API: {exc}"


def check_paloalto_tunnel(host, api_key, tunnel_name):
    """Queries Palo Alto Operational XML API to verify active IPsec SA."""
    url = f"{host}/api/"
    cmd = f"<show><vpn><flow><name>{tunnel_name}</name></flow></vpn></show>"
    try:
        resp = requests.get(url, params={"type": "op", "cmd": cmd, "key": api_key}, verify=False, timeout=10)
        resp.raise_for_status()
        if "active" in resp.text.lower() or "init" in resp.text.lower():
            return True, f"Palo Alto IPsec tunnel '{tunnel_name}' SA is ACTIVE."
        return False, f"ALERT: Palo Alto IPsec tunnel '{tunnel_name}' is NOT active."
    except Exception as exc:
        return False, f"ALERT: Failed to query Palo Alto API: {exc}"


def ping_endpoint(target_ip, count=4):
    """Runs ICMP ping across the tunnel subnet (e.g., 169.255.1.1 -> 169.255.1.2)."""
    result = subprocess.run(
        ["ping", "-c", str(count), "-W", "2", target_ip],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode == 0:
        return True, f"ICMP connectivity to {target_ip} PASSED."
    return False, f"ALERT: ICMP connectivity to {target_ip} FAILED (100% packet loss)."


def send_alert(message, device="Site-to-Site VPN", tunnel="VPN_TO_PALOALTO <-> IPSEC_TO_FGT", tier="VPN_HEALTH_CHECK"):
    """Sends structured JSON alert notification (console + optional Slack/Teams webhook)."""
    payload = {
        "severity": "CRITICAL",
        "service": "site-to-site-ipsec-vpn",
        "device": device,
        "tunnel": tunnel,
        "failed_tier": tier,
        "error_detail": message,
    }
    print(f"\n[CRITICAL ALERT] {json.dumps(payload, indent=2)}")
    webhook_url = os.environ.get("ALERT_WEBHOOK_URL")
    if webhook_url:
        requests.post(webhook_url, json=payload, timeout=5)


if __name__ == "__main__":
    fgt_ok, fgt_msg = check_fortigate_tunnel(
        "https://203.0.113.10",
        os.environ.get("FGT_API_TOKEN", "fgt-api-token"),
        "VPN_TO_PALOALTO",
    )
    print(fgt_msg)
    if not fgt_ok:
        send_alert(
            fgt_msg,
            device="FortiGate (Site A)",
            tunnel="VPN_TO_PALOALTO",
            tier="Tier 2 - FortiGate Control-Plane SA",
        )

    pa_ok, pa_msg = check_paloalto_tunnel(
        "https://198.51.100.20",
        os.environ.get("PA_API_KEY", "pa-api-key"),
        "IPSEC_TO_FGT",
    )
    print(pa_msg)
    if not pa_ok:
        send_alert(
            pa_msg,
            device="Palo Alto (Site B)",
            tunnel="IPSEC_TO_FGT",
            tier="Tier 2 - Palo Alto Control-Plane SA",
        )

    ping_ok, ping_msg = ping_endpoint("169.255.1.2")
    print(ping_msg)
    if not ping_ok:
        send_alert(
            ping_msg,
            device="End-to-End Tunnel (169.255.1.0/30)",
            tunnel="VPN_TO_PALOALTO <-> IPSEC_TO_FGT",
            tier="Tier 3 - Data-Plane ICMP Reachability",
        )
