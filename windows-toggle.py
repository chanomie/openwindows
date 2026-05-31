import argparse
import json
import os
import sys
import requests
import time

# Constants
CONFIG_PATH = os.path.expanduser("~/.windows-toggle.json")
NETATMO_AUTH_URL = "https://api.netatmo.com/oauth2/token"
NETATMO_STATIONS_URL = "https://api.netatmo.com/api/getstationsdata"
PROWL_API_URL = "https://api.prowlapp.com/publicapi/add"

class NetAtmo:
    def __init__(self, config):
        self.client_id = config['netatmo']['client_id']
        self.client_secret = config['netatmo']['client_secret']
        self.access_token = config['netatmo'].get('access_token')
        self.refresh_token = config['netatmo'].get('refresh_token')

    def refresh_access_token(self):
        payload = {
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
            "client_id": self.client_id,
            "client_secret": self.client_secret
        }
        response = requests.post(NETATMO_AUTH_URL, data=payload)
        if response.status_code == 200:
            data = response.json()
            self.access_token = data['access_token']
            self.refresh_token = data['refresh_token']
            return data
        else:
            print(f"Error refreshing NetAtmo token: {response.text}")
            return None

    def get_temperatures(self):
        headers = {"Authorization": f"Bearer {self.access_token}"}
        response = requests.get(NETATMO_STATIONS_URL, headers=headers)
        
        if response.status_code == 401:  # Unauthorized, try refresh
            if self.refresh_access_token():
                headers = {"Authorization": f"Bearer {self.access_token}"}
                response = requests.get(NETATMO_STATIONS_URL, headers=headers)
            else:
                return None, None

        if response.status_code == 200:
            data = response.json()
            # Simplistic assumption: first station is the main one
            # and it has an outdoor module.
            station = data['body']['devices'][0]
            indoor_temp = station['dashboard_data']['Temperature']
            
            outdoor_temp = None
            for module in station['modules']:
                if module['type'] == 'NAModule1':  # Outdoor module type
                    outdoor_temp = module['dashboard_data']['Temperature']
                    break
            
            return indoor_temp, outdoor_temp
        else:
            print(f"Error fetching NetAtmo data: {response.text}")
            return None, None

class Prowl:
    def __init__(self, api_key):
        self.api_key = api_key

    def notify(self, application, event, description, priority=0):
        payload = {
            "apikey": self.api_key,
            "application": application,
            "event": event,
            "description": description,
            "priority": priority
        }
        response = requests.post(PROWL_API_URL, data=payload)
        return response.status_code == 200

def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, 'r') as f:
            return json.load(f)
    return {}

def save_config(config):
    with open(CONFIG_PATH, 'w') as f:
        json.dump(config, f, indent=4)
    os.chmod(CONFIG_PATH, 0o600)  # Ensure file is only readable by the user

def c_to_f(celsius):
    return round((celsius * 9/5) + 32, 1)

def format_temp(temp, units="Fahrenheit"):
    if units == "Fahrenheit":
        return f"{c_to_f(temp)}°F"
    return f"{temp}°C"

from datetime import datetime

def setup():
    print("--- Windows.Toggle Setup ---")
    print("To get your NetAtmo credentials:")
    print("1. Go to https://dev.netatmo.com/ and log in.")
    print("2. Click 'My apps' -> 'Create an app'.")
    print("3. Set the 'Redirect URI' to: https://localhost (it won't actually be used but is required).")
    print("4. Your 'Client id' and 'Client secret' will be displayed there.\n")
    
    client_id = input("NetAtmo Client ID: ")
    client_secret = input("NetAtmo Client Secret: ")
    
    print("\nTo get your Prowl API key, go to https://www.prowlapp.com/api_keys.php\n")
    prowl_api_key = input("Prowl API Key: ")
    
    units = input("Preferred temperature units (Celsius/Fahrenheit) [Default: Fahrenheit]: ").strip() or "Fahrenheit"
    if units.lower().startswith("c"):
        units = "Celsius"
    else:
        units = "Fahrenheit"
    
    # Construct Authorization URL
    auth_url = (
        f"https://api.netatmo.com/oauth2/authorize?"
        f"client_id={client_id}&"
        f"redirect_uri=https://localhost&"
        f"scope=read_station&"
        f"state=random_string"
    )
    
    print("\n--- NetAtmo Authorization ---")
    print("1. Open the following URL in your browser:")
    print(f"\n{auth_url}\n")
    print("2. Log in and Authorize the application.")
    print("3. You will be redirected to a 'localhost' URL (which might fail to load).")
    print("4. Copy the 'code' parameter from the URL in your browser's address bar.")
    
    auth_code = input("\nEnter the Authorization Code: ")
    
    # Exchange code for tokens
    payload = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "client_secret": client_secret,
        "code": auth_code,
        "redirect_uri": "https://localhost",
        "scope": "read_station"
    }
    
    response = requests.post(NETATMO_AUTH_URL, data=payload)
    if response.status_code != 200:
        print(f"Failed to exchange code for tokens: {response.text}")
        return

    tokens = response.json()
    
    config = {
        "netatmo": {
            "client_id": client_id,
            "client_secret": client_secret,
            "access_token": tokens['access_token'],
            "refresh_token": tokens['refresh_token']
        },
        "prowl": {
            "api_key": prowl_api_key
        },
        "units": units,
        "state": "Closed"  # Default state
    }
    
    save_config(config)
    print(f"\nConfiguration saved to {CONFIG_PATH}")

def get_season():
    month = datetime.now().month
    # Simplistic: May to October is Summer, others Winter
    if 5 <= month <= 10:
        return "Summer"
    return "Winter"

def run_logic(config, test_mode=False):
    netatmo = NetAtmo(config)
    prowl = Prowl(config['prowl']['api_key'])
    units = config.get("units", "Fahrenheit")
    
    indoor_temp, outdoor_temp = netatmo.get_temperatures()
    
    # Update config with potentially refreshed tokens
    config['netatmo']['access_token'] = netatmo.access_token
    config['netatmo']['refresh_token'] = netatmo.refresh_token
    save_config(config)

    if indoor_temp is None or outdoor_temp is None:
        print("Failed to retrieve temperatures.")
        return

    season = get_season()
    current_state = config.get('state', 'Closed')
    new_state = current_state
    message = None

    # Formatting for display
    indoor_display = format_temp(indoor_temp, units)
    outdoor_display = format_temp(outdoor_temp, units)

    if season == "Summer":
        if outdoor_temp < indoor_temp and current_state == "Closed":
            message = f"It's cooler outside ({outdoor_display}) than inside ({indoor_display}). Open the windows!"
            new_state = "Open"
        elif outdoor_temp > indoor_temp and current_state == "Open":
            message = f"It's warmer outside ({outdoor_display}) than inside ({indoor_display}). Close the windows!"
            new_state = "Closed"
    else:  # Winter
        if outdoor_temp > indoor_temp and current_state == "Closed":
            message = f"It's warmer outside ({outdoor_display}) than inside ({indoor_display}). Open the windows!"
            new_state = "Open"
        elif outdoor_temp < indoor_temp and current_state == "Open":
            message = f"It's cooler outside ({outdoor_display}) than inside ({indoor_display}). Close the windows!"
            new_state = "Closed"

    if message:
        print(f"[{season}] {message}")
        if not test_mode:
            if prowl.notify("Windows.Toggle", season, message):
                config['state'] = new_state
                save_config(config)
                print(f"Notification sent. State updated to {new_state}.")
            else:
                print("Failed to send Prowl notification.")
        else:
            print(f"[TEST] Notification would be sent. New state would be {new_state}.")
    else:
        print(f"[{season}] No action needed. Inside: {indoor_display}, Outside: {outdoor_display}, State: {current_state}")

def main():
    parser = argparse.ArgumentParser(description="Windows.Toggle v2 - Optimize HVAC via NetAtmo and Prowl")
    parser.add_argument("--setup", action="store_true", help="Run the initial setup to configure API credentials")
    parser.add_argument("--status", action="store_true", help="Show current temperatures and window state")
    parser.add_argument("--set-state", choices=["open", "closed"], help="Manually override the window state")
    parser.add_argument("--test", action="store_true", help="Run logic without sending real notifications (dry run)")
    parser.add_argument("--cron", action="store_true", help="Run in non-interactive mode for launchd")

    args = parser.parse_args()

    if args.setup:
        setup()
        return

    config = load_config()
    if not config:
        print("Configuration not found. Please run with --setup first.")
        sys.exit(1)

    if args.set_state:
        config["state"] = args.set_state.capitalize()
        save_config(config)
        print(f"Window state updated to: {config['state']}")
        return

    if args.status:
        netatmo = NetAtmo(config)
        units = config.get("units", "Fahrenheit")
        indoor_c, outdoor_c = netatmo.get_temperatures()
        print(f"Indoor:  {format_temp(indoor_c, units)}")
        print(f"Outdoor: {format_temp(outdoor_c, units)}")
        print(f"State:   {config.get('state', 'Unknown')}")
        print(f"Season:  {get_season()}")
        print(f"Units:   {units}")
        return

    if args.cron or args.test:
        run_logic(config, test_mode=args.test)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
