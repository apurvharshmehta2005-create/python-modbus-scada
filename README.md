 # Extrusion Plant SCADA Dashboard 🏭

This is a Python-based SCADA interface I built to monitor and control 42 heating zones for a 5-layer extrusion plant. It connects to the factory meters using Modbus TCP and provides a clean, real-time visual dashboard.

## Screenshots

**Live Factory Dashboard:**
![Dashboard](assets/dashboard.png)

**Temperature Control Popup:**
![Popup](assets/popup.png)

## Key Features
* **Zero-Lag UI:** Updates the screen in chunks so the dashboard never freezes or lags while scrolling.
* **Crash-Proof:** If a meter loses power or a cable is unplugged, the app won't crash. It simply marks the unit as `OFFLINE` and reconnects automatically when it's fixed.
* **Auto-Logging:** Saves a snapshot of all 42 meters to a CSV file every hour for easy tracking in Excel.
* **Dark Mode:** High-contrast design makes it easy to read from across the factory floor.

## How to Run It
1. Install the required Python libraries:
   `pip install customtkinter pymodbus`
2. Open `Master_Dashboard.py` and update the IP address to match your Ethernet converter.
3. Run the code:
   `python Master_Dashboard.py`
