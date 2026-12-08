import os
import re
from datetime import datetime
from flask import Flask, render_template, request
from netmiko import ConnectHandler, NetmikoTimeoutException, NetmikoAuthenticationException

app = Flask(__name__)

# Ensure backup directory exists
BACKUP_DIR = "backups"
os.makedirs(BACKUP_DIR, exist_ok=True)


def automate_switch(device_info, hostname, vlans):
    """Connects to the Cisco switch, applies config, saves, backs up, and validates."""
    logs = []
    alerts = []

    try:
        logs.append(f"Connecting to {device_info['host']}...")
        with ConnectHandler(**device_info) as net_connect:
            net_connect.enable()

            # 1. Build Configuration Commands
            config_commands = [f"hostname {hostname}"]
            for vlan in vlans:
                config_commands.append(f"vlan {vlan['id']}")
                config_commands.append(f"name {vlan['name']}")
            config_commands.append("exit")

            # 2. Apply Configuration
            logs.append("Applying Hostname and VLAN configurations...")
            net_connect.send_config_set(config_commands)

            # 3. Save Configuration to NVRAM
            logs.append("Saving configuration to NVRAM...")
            save_output = net_connect.save_config()
            logs.append(f"Save status: {save_output.strip().splitlines()[-1]}")

            # 4. Configuration Backup
            logs.append("Backing up running configuration...")
            running_config = net_connect.send_command("show running-config")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_filename = os.path.join(BACKUP_DIR, f"{hostname}_{timestamp}.txt")

            with open(backup_filename, "w", encoding="utf-8") as f:
                f.write(running_config)
            logs.append(f"Backup saved locally to: {backup_filename}")

            # 5. Configuration Validation
            logs.append("Validating applied configuration...")
            
            # Validate Hostname
            expected_hostname_cmd = f"hostname {hostname}"
            if expected_hostname_cmd not in running_config:
                alerts.append(
                    f"DEVIATION DETECTED: Expected '{expected_hostname_cmd}', "
                    f"but it was not found in the running configuration."
                )

            # Validate VLANs using 'show vlan brief'
            vlan_output = net_connect.send_command("show vlan brief")
            for vlan in vlans:
                # Regex checks for exact VLAN ID and Name on the same line
                pattern = rf"^{vlan['id']}\s+{re.escape(vlan['name'])}\s+"
                if not re.search(pattern, vlan_output, re.MULTILINE):
                    alerts.append(
                        f"DEVIATION DETECTED: VLAN {vlan['id']} ({vlan['name']}) "
                        f"is missing or misconfigured on the switch."
                    )

            if not alerts:
                logs.append("VALIDATION PASSED: Switch state matches desired configuration.")

    except NetmikoTimeoutException:
        alerts.append(f"CONNECTION ERROR: Timed out trying to reach {device_info['host']}.")
    except NetmikoAuthenticationException:
        alerts.append("AUTHENTICATION ERROR: Invalid username, password, or enable secret.")
    except Exception as e:
        alerts.append(f"UNEXPECTED ERROR: {str(e)}")

    return logs, alerts


@app.route("/", methods=["GET", "POST"])
def index():
    logs = []
    alerts = []

    if request.method == "POST":
        # Device credentials
        device_info = {
            "device_type": "cisco_ios",
            "host": request.form.get("ip_address").strip(),
            "username": request.form.get("username").strip(),
            "password": request.form.get("password"),
            "secret": request.form.get("secret"),
        }

        hostname = request.form.get("hostname").strip()

        # Collect VLAN inputs
        vlan_ids = request.form.getlist("vlan_id")
        vlan_names = request.form.getlist("vlan_name")

        vlans = []
        for v_id, v_name in zip(vlan_ids, vlan_names):
            if v_id.strip() and v_name.strip():
                vlans.append({"id": v_id.strip(), "name": v_name.strip()})

        logs, alerts = automate_switch(device_info, hostname, vlans)

    return render_template("index.html", logs=logs, alerts=alerts)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
