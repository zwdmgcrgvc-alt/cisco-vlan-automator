# Cisco Switch & Multi-Vendor VPN Automation

---

## Part 1: Cisco Switch VLAN & Hostname Automator

### 1. General Description
This project is a Python-based network automation tool featuring a **Flask** web interface and **Netmiko** SSH backend. It enables network engineers to remotely connect to a Cisco IOS switch to configure VLANs, update the device hostname, save the configuration to NVRAM, generate timestamped local configuration backups, and perform automated post-deployment state validation.

### 2. Prerequisites & Installation
#### Prerequisites
* Python 3.8 or higher
* Network reachability (SSH enabled) to a physical or simulated Cisco IOS switch

#### Installation Steps
1. **Clone the repository:**
   ```bash
   git clone https://github.com
   cd cisco-vlan-automator
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

### 3. Local Switch Simulator (Optional Testing Without Hardware)
If you do not have a physical Cisco switch available, start the included Python/Paramiko SSH simulator in a separate terminal before launching the web app:
```bash
python "Simulation/part 1/mock_cisco_switch.py"
```
*(Listens on `127.0.0.1:2222` with credentials `admin` / `cisco`.)*

### 4. Running the Application & Interacting with the Frontend
1. Start the Flask server:
   ```bash
   python app.py
   ```
2. Open a web browser and navigate to:
   ```text
   http://127.0.0.1:5000
   ```
3. **Using the Web Interface:**
   * **Switch Connection Details:** Enter the target switch's IP address, SSH username, SSH password, and Enable secret.
   * **Device Hostname:** Enter the target hostname (pre-populated with `SWITCH_AUTOMATIZADO`).
   * **VLAN Configuration:** Review or edit the pre-loaded VLANs (`10: VLAN_DATOS`, `20: VLAN_VOZ`, `50: VLAN_SEGURIDAD`), or click **+ Add Another VLAN** to add extra entries.
   * **Execute:** Click **Apply, Save, Backup & Validate**. The page displays a step-by-step execution log and raises a red alert banner if any configuration deviation is detected.

### 5. Implementation Notes
* **SSH Port Configuration:** `app.py` is currently configured to connect on TCP port `2222` for local Cisco IOS SSH simulator testing (`127.0.0.1:2222`). For production switches using standard SSH, update `"port": 2222` to `"port": 22` in `app.py`.
* **NVRAM Persistence:** Executes `write memory` after applying VLAN and hostname changes to persist the running configuration to startup-config (NVRAM).
* **Backup Naming Convention:** Backups are saved locally inside the `backups/` directory using the format `<HOSTNAME>_<YYYYMMDD_HHMMSS>.txt`.
* **Validation Logic:** Post-deployment, the script inspects `show running-config` and `show vlan brief` using regular expressions to confirm that the target hostname and every requested VLAN ID/Name pair exist on the device. Any mismatch triggers a clear alert banner on the frontend.

### 6. Part 1 Evidence & Deliverables
#### Functional Frontend
![Frontend Screenshot](screenshots/frontend_ui.png)

#### Switch CLI Verification (`show vlan brief` & Hostname)
![Switch CLI Screenshot](screenshots/switch_cli.png)

#### Validation & Deviation Alerts
![Validation Alert Screenshot](screenshots/validation_alert.png)

#### Configuration Backup File
* Stored directly in this repository under the [`backups/`](./backups/) directory.

---

## Part 2: Multi-Vendor IPsec VPN Automation Plan (FortiGate ↔ Palo Alto)

### 1. Overview & Deliverables
This section covers the architectural automation plan and conceptual scripts for provisioning and validating a route-based Site-to-Site IPsec VPN (`169.255.1.0/30`, IKEv2, AES-256/SHA-256/DH14) between **Fortinet FortiGate** and **Palo Alto Networks NGFW**:

* **Detailed Automation Plan:** [`part2_ipsec_vpn/IPSEC_VPN_AUTOMATION_PLAN.md`](./part2_ipsec_vpn/IPSEC_VPN_AUTOMATION_PLAN.md)
* **Provisioning Script (REST / XML API):** [`part2_ipsec_vpn/deploy_ipsec_vpn.py`](./part2_ipsec_vpn/deploy_ipsec_vpn.py)
* **Tunnel & Connectivity Validation Script:** [`part2_ipsec_vpn/test_vpn_connectivity.py`](./part2_ipsec_vpn/test_vpn_connectivity.py)

### 2. Installation & Running the Part 2 Scripts
*(Optional)* To test locally without live FortiGate or Palo Alto appliances, start the included API simulator in a separate terminal first:
```bash
python "Simulation/part 2/mock_firewalls.py"
```

1. **Install the required `requests` HTTP library (or install all dependencies via `requirements.txt`):**
   ```bash
   pip install requests
   # Or install all project dependencies at once:
   pip install -r requirements.txt
   ```

2. **Execute the provisioning and validation scripts:**
   ```bash
   # Deploy IPsec Phase 1/2, tunnel interfaces, and static routes
   python part2_ipsec_vpn/deploy_ipsec_vpn.py

   # Validate tunnel SA states and cross-tunnel ICMP reachability
   python part2_ipsec_vpn/test_vpn_connectivity.py
   ```

### 3. Part 2 Validation & Alerting Evidence
![IPsec VPN Simulation Output](screenshots/vpn_simulation.png)
