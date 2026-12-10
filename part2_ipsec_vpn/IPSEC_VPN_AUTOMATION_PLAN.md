# Automation Plan: Site-to-Site IPsec VPN (FortiGate ↔ Palo Alto)

## 1. Executive Summary & Topology Overview
This document outlines an end-to-end automation strategy for provisioning, validating, and monitoring a route-based Site-to-Site IPsec VPN tunnel between a **Fortinet FortiGate** firewall (Site A) and a **Palo Alto Networks NGFW** (Site B). Using a single source of truth (YAML/JSON inventory) and programmatic APIs eliminates asymmetric parameter mismatches—the primary cause of multi-vendor VPN failures.

```text
[Site A Local LAN: 10.10.0.0/16]
              │
      [FortiGate Firewall]
        WAN: 203.0.113.10
        Tunnel (VPN_TO_PALOALTO): 169.255.1.1/30
              ║
              ║  IPsec Route-Based VPN (IKEv2 / AES-256 / SHA-256 / DH14)
              ║
        Tunnel (tunnel.1): 169.255.1.2/30
        WAN: 198.51.100.20
     [Palo Alto Firewall]
              │
[Site B Local LAN: 10.20.0.0/16]
```

---

## 2. Definition of VPN Parameters
All parameters are centralized in a single configuration dictionary (`vpn_vars.yml`) so both firewalls receive identical cryptographic and routing values.

### Network & Addressing Parameters

| Parameter | Site A (FortiGate) | Site B (Palo Alto) |
| :--- | :--- | :--- |
| **WAN Interface & Public IP** | `port1` — `203.0.113.10/24` | `ethernet1/1` — `198.51.100.20/24` |
| **Local Protected Subnet** | `10.10.0.0/16` | `10.20.0.0/16` |
| **Remote Protected Subnet** | `10.20.0.0/16` | `10.10.0.0/16` |
| **Tunnel Interface Name** | `VPN_TO_PALOALTO` (Virtual IPsec IF) | `tunnel.1` (Layer 3 Tunnel IF) |
| **Tunnel Point-to-Point IP (`169.255.1.0/30`)** | `169.255.1.1/30` (Remote IP: `169.255.1.2`) | `169.255.1.2/30` |
| **Authentication Method** | Pre-Shared Key (injected via Vault/Env Var) | Pre-Shared Key (injected via Vault/Env Var) |

### Compatible Cryptographic Proposals (Phase 1 & Phase 2)

| Attribute | Phase 1 (IKE Gateway) | Phase 2 (IPsec Tunnel) |
| :--- | :--- | :--- |
| **IKE Version / Mode** | IKEv2 (Main/Standard) | ESP (Encapsulating Security Payload) |
| **Encryption Algorithm** | AES-256-CBC | AES-256-GCM (or AES-256-CBC) |
| **Authentication / Integrity** | SHA-256 | SHA-256 |
| **Diffie-Hellman (DH) Group** | Group 14 (2048-bit MODP) | Group 14 (PFS Enabled) |
| **Key Lifetime** | `28800` seconds (8 hours) | `3600` seconds (1 hour) |
| **Dead Peer Detection (DPD)** | Enabled (`on-idle`, 10s interval, 3 retries) | Enabled |
| **NAT Traversal (NAT-T)** | Enabled | Enabled |

---

## 3. Identification of Automation Tools & APIs
To interact reliably with both vendors, a hybrid API-first approach is recommended:

### FortiGate (FortiOS)
* **Primary — FortiOS REST API (`/api/v2/cmdb/` & `/api/v2/monitor/`):** Uses HTTPS (`requests` or `pyFGT`) with Bearer API Token authentication. Changes under `/api/v2/cmdb/` apply immediately without requiring a separate commit step.
* **Fallback — SSH / CLI Automation (`Netmiko` with `device_type="fortinet"`):** Useful when REST API access is restricted.
* **Centralized Management:** **FortiManager JSON-RPC API** for multi-firewall deployments.

### Palo Alto Networks (PAN-OS)
* **Primary — PAN-OS XML API & REST API (`/restapi/v11.0/`):** Uses `pan-os-python` (`pandevice`) SDK or Python `requests` with `X-PAN-KEY` authentication, supporting explicit configuration validation and commit jobs.
* **Fallback — SSH Automation (`Netmiko` with `device_type="paloalto_panos"`):** Configures via `set network ike ...` commands followed by `commit`.
* **Centralized Management:** **Panorama API** to push templates and device groups across multiple firewalls.

### Orchestration & Secrets
* **Orchestrator:** Python 3 (`requests`, `pan-os-python`, `PyYAML`) or **Ansible** (`fortinet.fortios` and `paloaltonetworks.panos`).
* **Secrets Management:** HashiCorp Vault or environment variables (`os.environ`) so Pre-Shared Keys and API tokens are never hardcoded in Git.

---

## 4. Logical Automation Execution Steps
An automation script must execute tasks in strict dependency order on both firewalls:

### Phase A: FortiGate Provisioning
1. **Create Address Objects:** Define `LOCAL_LAN_10_10` (`10.10.0.0/16`) and `REMOTE_LAN_10_20` (`10.20.0.0/16`) via `POST /api/v2/cmdb/firewall/address`.
2. **Configure Phase 1 Interface (`vpn ipsec phase1-interface`):** Create `VPN_TO_PALOALTO` bound to `port1`, pointing to remote gateway `198.51.100.20` with IKEv2, `aes256-sha256`, DH Group 14, and the PSK.
3. **Configure Phase 2 Interface (`vpn ipsec phase2-interface`):** Attach Phase 2 selector (`0.0.0.0/0` <-> `0.0.0.0/0` for route-based VPN) with `aes256-sha256` and PFS Group 14.
4. **Assign Tunnel Interface IP:** Configure `169.255.1.1/30` (and remote IP `169.255.1.2`) on `VPN_TO_PALOALTO` via `PUT /api/v2/cmdb/system/interface/VPN_TO_PALOALTO`.
5. **Configure Static Route:** Add a static route for `10.20.0.0/16` pointing to device `VPN_TO_PALOALTO` via `POST /api/v2/cmdb/router/static`.
6. **Create Firewall Security Policies:** Add bidirectional policies (`internal` -> `VPN_TO_PALOALTO` and `VPN_TO_PALOALTO` -> `internal`) permitting traffic between `10.10.0.0/16` and `10.20.0.0/16` with NAT disabled.

### Phase B: Palo Alto Provisioning
1. **Create Address Objects & Zones:** Ensure zones `Trust` and `VPN-Zone` exist, and create address objects `NET_10_10` and `NET_10_20`.
2. **Define Crypto Profiles:** Create **IKE Crypto Profile** (`IKE-AES256-SHA256-DH14`) and **IPsec Crypto Profile** (`IPSEC-AES256-SHA256-DH14`).
3. **Configure Tunnel Interface (`tunnel.1`):** Assign IP `169.255.1.2/30`, attach to `default` Virtual Router, and assign to security zone `VPN-Zone`.
4. **Configure IKE Gateway:** Bind to `ethernet1/1` (`198.51.100.20`), set peer IP `203.0.113.10`, IKEv2, PSK, and attach the IKE Crypto Profile.
5. **Configure IPsec Tunnel:** Bind `tunnel.1` to the IKE Gateway, attach the IPsec Crypto Profile, and define universal Proxy IDs (`0.0.0.0/0`).
6. **Configure Virtual Router Static Route:** Add static route for `10.10.0.0/16` with interface `tunnel.1` and next-hop `169.255.1.1`.
7. **Create Security Policies & Commit:** Add rules allowing `Trust` <-> `VPN-Zone` traffic between `10.10.0.0/16` and `10.20.0.0/16`, then trigger a `commit` job and poll until completion.

---

## 5. Multi-Vendor Specific Considerations & Challenges
1. **Commit Model Differences:** FortiGate applies REST API changes immediately, whereas Palo Alto stages changes in a *Candidate Configuration* that requires polling an explicit `commit` job until `status == FIN`.
2. **Route-Based VPN & Proxy ID Behavior:** FortiGate route-based tunnels default to wildcard selectors (`0.0.0.0/0`), while Palo Alto requires explicit matching Proxy IDs (`0.0.0.0/0`) when peering with third-party firewalls.
3. **Tunnel Interface Addressing:** FortiGate requires both a local IP (`169.255.1.1`) and `remote-ip` (`169.255.1.2`), while Palo Alto uses a standard CIDR subnet (`169.255.1.2/30`) on `tunnel.1` and routes to next-hop `169.255.1.1`.
4. **NAT Exemption:** Both firewalls apply outbound SNAT on WAN interfaces by default; policies traversing the VPN must explicitly disable NAT.
5. **Pre-Change Snapshots & Rollback:** Always export backups (`GET /api/v2/monitor/system/config/backup` on FortiGate and `export configuration` on Palo Alto) before pushing changes to enable automated rollback on failure.

---

## 6. Configuration Validation & Alerting Strategy
* **Tier 1 (Config & Commit Check):** Confirm FortiGate CMDB values match YAML intent and Palo Alto commit job succeeds with zero errors.
* **Tier 2 (Control-Plane Tunnel State):** Query FortiGate `GET /api/v2/monitor/vpn/ipsec` (`status == "up"`) and Palo Alto operational API `<show><vpn><flow><name>IPSEC_TO_FGT</name></flow></vpn></show>` (`state == "active"`).
* **Tier 3 (Data-Plane Ping & Alerting):** Run source-bound ICMP pings across `169.255.1.1` ↔ `169.255.1.2` and `10.10.0.1` ↔ `10.20.0.1`. Any SA timeout or packet loss dispatches a JSON webhook alert to **Slack/Teams** and logs a ticket via **PagerDuty/ServiceNow**.

---

## 8. Execution & Validation Evidence
The screenshot below demonstrates the automated pre-deployment alerting (detecting down tunnels), REST/XML API provisioning on both FortiGate and Palo Alto, and post-deployment tunnel SA & ICMP reachability verification:

![IPsec VPN Automation & Validation Output](../screenshots/vpn_simulation.png)

---

## 9. Equivalent Native Firewall CLI Configurations (Reference)
To ensure clarity across network engineering teams, the REST/XML API payloads in `deploy_ipsec_vpn.py` correspond directly to the following vendor-native CLI configurations:

### FortiGate (FortiOS CLI)
```text
config vpn ipsec phase1-interface
    edit "VPN_TO_PALOALTO"
        set interface "port1"
        set ike-version 2
        set peertype any
        set net-device disable
        set proposal aes256-sha256
        set dpd on-idle
        set dhgrp 14
        set remote-gw 198.51.100.20
        set psksecret <SECRET_PSK>
        set keylife 28800
    next
end

config vpn ipsec phase2-interface
    edit "VPN_TO_PALOALTO_P2"
        set phase1name "VPN_TO_PALOALTO"
        set proposal aes256-sha256
        set dhgrp 14
        set keylifeseconds 3600
    next
end

config system interface
    edit "VPN_TO_PALOALTO"
        set ip 169.255.1.1 255.255.255.255
        set remote-ip 169.255.1.2 255.255.255.252
        set allowaccess ping
    next
end

config router static
    edit 0
        set dst 10.20.0.0 255.255.0.0
        set device "VPN_TO_PALOALTO"
    next
end
```

### Palo Alto Networks (PAN-OS Set CLI)
```text
set network ike crypto-profiles ike-crypto-profiles IKE-AES256-SHA256-DH14 encryption aes-256-cbc hash sha256 dh-group group14 lifetime hours 8
set network ike crypto-profiles ipsec-crypto-profiles IPSEC-AES256-SHA256-DH14 esp encryption aes-256-cbc authentication sha256 dh-group group14 lifetime hours 1

set network interface tunnel units tunnel.1 ip 169.255.1.2/30
set zone VPN-Zone network layer3 tunnel.1
set network virtual-router default interface tunnel.1

set network ike gateway IKE_GW_FGT protocol ikev2 dpd enable yes ike-crypto-profile IKE-AES256-SHA256-DH14
set network ike gateway IKE_GW_FGT local-address interface ethernet1/1 ip 198.51.100.20/24
set network ike gateway IKE_GW_FGT peer-address ip 203.0.113.10
set network ike gateway IKE_GW_FGT authentication pre-shared-key key <SECRET_PSK>

set network tunnel ipsec IPSEC_TO_FGT auto-key ike-gateway IKE_GW_FGT ipsec-crypto-profile IPSEC-AES256-SHA256-DH14
set network tunnel ipsec IPSEC_TO_FGT tunnel-interface tunnel.1
set network virtual-router default routing-table ip static-route TO-FGT-LAN destination 10.10.0.0/16 interface tunnel.1 nexthop ip-address 169.255.1.1
commit
```

---

## 10. Alerting Escalation Matrix & Rollback Strategy
When `test_vpn_connectivity.py` detects a failure, it classifies the root cause before firing a structured alert:

| Validation Check Failed | Likely Root Cause | Automated Remediation / Alert Action |
| :--- | :--- | :--- |
| **Palo Alto Commit Job Failed** | Syntax error, duplicate object, or locked candidate config | Trigger `revert config` API call; send Sev-2 alert to NetOps webhook. |
| **Phase 1 IKE SA Down** | PSK mismatch, IKEv1/v2 mismatch, or UDP 500/4500 blocked | Log peer IP & proposal hash; alert Security Engineering to audit firewall ACLs. |
| **Phase 2 IPsec SA Down** | PFS DH group mismatch or asymmetric Proxy IDs (`0.0.0.0/0`) | Automatically trigger rollback to pre-change configuration snapshot. |
| **SA Up, but ICMP Ping Fails** | Missing static route, missing Security Policy, or accidental SNAT | Flag policy/routing drift in alert payload with diagnostic CLI output attached. |
