import threading
from flask import Flask, request, jsonify

# Shared state tracking whether both sides have been configured
vpn_state = {
    "fortigate_p1": False,
    "fortigate_p2": False,
    "fortigate_ip": None,
    "paloalto_ike": False,
    "paloalto_ipsec": False,
    "paloalto_committed": False,
    "tunnel_up": False,
}


def update_tunnel_status():
    if (
        vpn_state["fortigate_p1"]
        and vpn_state["fortigate_p2"]
        and vpn_state["paloalto_ike"]
        and vpn_state["paloalto_ipsec"]
        and vpn_state["paloalto_committed"]
    ):
        vpn_state["tunnel_up"] = True


# --- Simulated FortiGate REST API (Port 8081) ---
fgt_app = Flask("FortiGateMock")


@fgt_app.route("/api/v2/cmdb/vpn.ipsec/phase1-interface", methods=["POST"])
def fgt_p1():
    data = request.json or {}
    print(f"[FortiGate API] Configured Phase 1: {data.get('name')} -> Peer {data.get('remote-gw')}")
    vpn_state["fortigate_p1"] = True
    update_tunnel_status()
    return jsonify({"status": "success", "http_status": 200})


@fgt_app.route("/api/v2/cmdb/vpn.ipsec/phase2-interface", methods=["POST"])
def fgt_p2():
    data = request.json or {}
    print(f"[FortiGate API] Configured Phase 2: {data.get('name')} (Proposal: {data.get('proposal')})")
    vpn_state["fortigate_p2"] = True
    update_tunnel_status()
    return jsonify({"status": "success", "http_status": 200})


@fgt_app.route("/api/v2/cmdb/system/interface/<if_name>", methods=["PUT"])
def fgt_if(if_name):
    data = request.json or {}
    vpn_state["fortigate_ip"] = data.get("ip")
    print(f"[FortiGate API] Assigned Tunnel IP on {if_name}: {data.get('ip')}")
    return jsonify({"status": "success", "http_status": 200})


@fgt_app.route("/api/v2/cmdb/router/static", methods=["POST"])
def fgt_route():
    data = request.json or {}
    print(f"[FortiGate API] Added Static Route: {data.get('dst')} via {data.get('device')}")
    return jsonify({"status": "success", "http_status": 200})


@fgt_app.route("/api/v2/monitor/vpn/ipsec", methods=["GET"])
def fgt_monitor():
    status = "up" if vpn_state["tunnel_up"] else "down"
    return jsonify({
        "results": [
            {
                "name": "VPN_TO_PALOALTO",
                "proxyid": [{"p2name": "VPN_TO_PALOALTO_P2", "status": status}],
            }
        ]
    })


# --- Simulated Palo Alto XML API (Port 8082) ---
pa_app = Flask("PaloAltoMock")


@pa_app.route("/api/", methods=["GET", "POST"])
def pa_api():
    req_type = request.args.get("type")
    xpath = request.args.get("xpath", "")
    cmd = request.args.get("cmd", "")

    if req_type == "config":
        if "tunnel" in xpath and "units" in xpath:
            print("[Palo Alto API] Configured Tunnel Interface tunnel.1 (169.255.1.2/30)")
        elif "ike/gateway" in xpath:
            print("[Palo Alto API] Configured IKE Gateway IKE_GW_FGT -> Peer 203.0.113.10")
            vpn_state["paloalto_ike"] = True
        elif "tunnel/ipsec" in xpath:
            print("[Palo Alto API] Configured IPsec Tunnel IPSEC_TO_FGT")
            vpn_state["paloalto_ipsec"] = True
        return "<response status='success'><msg>command succeeded</msg></response>", 200

    elif req_type == "commit":
        print("[Palo Alto API] Candidate configuration committed successfully.")
        vpn_state["paloalto_committed"] = True
        update_tunnel_status()
        return "<response status='success'><result><job>101</job></result></response>", 200

    elif req_type == "op" and "vpn" in cmd:
        state_str = "active" if vpn_state["tunnel_up"] else "down"
        return f"<response status='success'><result><entry><name>IPSEC_TO_FGT</name><state>{state_str}</state></entry></result></response>", 200

    return "<response status='error'/>", 400


if __name__ == "__main__":
    t1 = threading.Thread(target=lambda: fgt_app.run(host="127.0.0.1", port=8081, use_reloader=False), daemon=True)
    t2 = threading.Thread(target=lambda: pa_app.run(host="127.0.0.1", port=8082, use_reloader=False), daemon=True)
    t1.start()
    t2.start()
    print("Mock FortiGate API running on http://127.0.0.1:8081")
    print("Mock Palo Alto API running on http://127.0.0.1:8082")
    t1.join()
