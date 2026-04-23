import time
import threading
import csv
import os
from datetime import datetime
import customtkinter as ctk  
from tkinter import messagebox
from pymodbus.client import ModbusTcpClient

# Set up the modern theme
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue") 

# =========================================================================
# 🌐 ETHERNET / TCP IP CONFIGURATION
# =========================================================================
MODBUS_TCP_IP = '192.168.1.100'  
MODBUS_TCP_PORT = 20108          
# =========================================================================

# =========================================================================
# 💾 DATA LOGGING CONFIGURATION (EDIT FOR TESTING) 💾
# =========================================================================
# How often should the software save the data to the CSV file?
# 3600 = 1 Hour  |  60 = 1 Minute  |  5 = 5 Seconds (Use this for testing!)
LOG_INTERVAL_SECONDS = 3600      
# =========================================================================

# =========================================================================
# 🎨 HIGH-VISIBILITY COLOR PALETTE (Original Configuration)
# =========================================================================
COLOR_METER_NAME_DIMMED = "#5A5956" 
COLOR_DATA_LABELS_DIMMED = "#5A5956" 

COLOR_OFFLINE_TEXT = "#EF5350" 
COLOR_OFFLINE_BORDER = "#330000" 
COLOR_OP_INDICATOR_OFF = "#FF0000" 

COLOR_ONLINE_PV_TEXT = "#2ECC71" 
COLOR_ONLINE_SP_TEXT = "#FFA726" 
COLOR_OP_INDICATOR_ON = "#00FD00" 

COLOR_MAIN_TITLE = "#FFD700" 
COLOR_COLUMN_HEADERS = "#29B6F6" 
COLOR_DIE_TITLE = "#FFD700" 
# =========================================================================

METER_NAMES = [
    'AZone-1', 'AZone-2', 'AZone-3', 'AZone-4', 'AZone-5', 'S.C 6', 'A.D 7',
    'BZone-1', 'BZone-2', 'BZone-3', 'BZone-4', 'S.C 12', 'A.D 13',
    'CZone-1', 'CZone-2', 'CZone-3', 'CZone-4', 'S.C 18', 'A.D 19',
    'DZone-1', 'DZone-2', 'DZone-3', 'DZone-4', 'S.C 24', 'A.D 25',
    'EZone-1', 'EZone-2', 'EZone-3', 'EZone-4', 'EZone-5', 'S.C 31', 'A.D 32',
    'ID-33', 'ID-34', 'ID-35', 'ID-36', 'ID-37',
    'DIE TOP 38', 'OUTER LIP 39', 'INNER LAND 40', 'MANDREL 41', 'MANDREL BOTTOM 42'
]
METER_IDS = list(range(1, 43)) 

REGISTER_ACTUAL_DATA = 2    
REGISTER_PRESET_DATA = 65   
REGISTER_OP1_STATUS = 6     
REGISTER_OP2_STATUS = 7     

CSV_FILENAME = 'Live_Factory_Master_Data.csv'

client = ModbusTcpClient(host=MODBUS_TCP_IP, port=MODBUS_TCP_PORT, timeout=0.3)
modbus_lock = threading.Lock()

factory_live_data = {name: {"sp": "--", "pv": "OFF", "trend": "-", "op1": False, "op2": False, "status": "offline"} for name in METER_NAMES}

def get_section_name(meter_id):
    if meter_id <= 7: return "EXTRUDER A"
    elif meter_id <= 13: return "EXTRUDER B"
    elif meter_id <= 19: return "EXTRUDER C"
    elif meter_id <= 25: return "EXTRUDER D"
    elif meter_id <= 32: return "EXTRUDER E"
    else: return "DIE AREA"

# --- 1. THE CRASH-PROOF NETWORK & LOGGING ENGINE ---
def modbus_polling_loop():
    if not os.path.exists(CSV_FILENAME):
        with open(CSV_FILENAME, mode='w', newline='') as file:
            writer = csv.writer(file)
            writer.writerow(['Date', 'Time', 'Machine_Section', 'Meter_ID', 'Zone_Name', 'Setpoint_SP', 'Actual_PV', 'OP1_Status', 'OP2_Status', 'Connection_Status'])

    last_log_time = 0

    while True: # Master Auto-Reconnect Loop
        if not client.connect():
            time.sleep(2) 
            continue

        try:
            while True: # Live Polling Loop
                for meter_id in METER_IDS:
                    meter_name = METER_NAMES[meter_id - 1] 
                    is_online = False 
                    
                    try:
                        # 🌟 Strict network lock to prevent crashes
                        with modbus_lock:
                            pv_res = client.read_holding_registers(address=REGISTER_ACTUAL_DATA, count=1, device_id=meter_id)
                            time.sleep(0.04) 
                            sp_res = client.read_holding_registers(address=REGISTER_PRESET_DATA, count=1, device_id=meter_id)
                            time.sleep(0.04)
                            op_res = client.read_holding_registers(address=REGISTER_OP1_STATUS, count=2, device_id=meter_id)
                            time.sleep(0.04)

                        if not pv_res.isError() and not sp_res.isError():
                            pv_val = pv_res.registers[0] / 10.0
                            sp_val = sp_res.registers[0]
                            is_online = True
                            
                            op1_status = False
                            op2_status = False
                            if not op_res.isError():
                                op1_status = (op_res.registers[0] == 1)
                                op2_status = (op_res.registers[1] == 1)
                            
                            with modbus_lock: # 🌟 Strict data write lock
                                old_data = factory_live_data[meter_name]
                                trend = "-"
                                if old_data["pv"] != "OFF" and isinstance(old_data["pv"], (int, float)):
                                    if pv_val > old_data["pv"]: trend = "↑"
                                    elif pv_val < old_data["pv"]: trend = "↓"
                                    else: trend = old_data["trend"] 
                                    
                                factory_live_data[meter_name] = {
                                    "sp": sp_val, "pv": pv_val, "trend": trend, 
                                    "op1": op1_status, "op2": op2_status, "status": "online"
                                }
                    except Exception:
                        pass # Isolated failure, move safely to the next meter
                    
                    if not is_online:
                        with modbus_lock: # 🌟 Strict offline data write lock
                            factory_live_data[meter_name]["status"] = "offline"
                            factory_live_data[meter_name]["op1"] = False
                            factory_live_data[meter_name]["op2"] = False

                # 2. Smart CSV Logging scheduled on a timer
                current_unix_time = time.time()
                if current_unix_time - last_log_time >= LOG_INTERVAL_SECONDS:
                    now = datetime.now()
                    c_date = now.strftime('%Y-%m-%d')
                    c_time = now.strftime('%H:%M:%S')

                    with open(CSV_FILENAME, mode='a', newline='') as file:
                        writer = csv.writer(file)
                        with modbus_lock: # 🌟 Lock data just long enough to copy it for saving
                            data_snapshot = {name: dict(data) for name, data in factory_live_data.items()}
                            
                        for m_id in METER_IDS:
                            m_name = METER_NAMES[m_id - 1]
                            d = data_snapshot[m_name]
                            section = get_section_name(m_id)
                            op1_str = "ON" if d['op1'] else "OFF"
                            op2_str = "ON" if d['op2'] else "OFF"
                            
                            writer.writerow([c_date, c_time, section, m_id, m_name, d['sp'], d['pv'], op1_str, op2_str, d['status']])
                    
                    last_log_time = current_unix_time

        except Exception:
            client.close()
            time.sleep(2)

# --- 2. MODERN CONTROL POPUP ---
def open_control_popup(meter_name, display_name):
    popup = ctk.CTkToplevel(root)
    popup.title(f"Control Override")
    popup.geometry("350x200")
    popup.attributes("-topmost", True) 
    popup.resizable(False, False)
    popup.grab_set() 

    ctk.CTkLabel(popup, text=f"Target Setpoint for:\n{display_name}", font=("Roboto", 16, "bold"), text_color="#29B6F6").pack(pady=15)
    
    temp_var = ctk.StringVar()
    entry = ctk.CTkEntry(popup, textvariable=temp_var, font=("Consolas", 20), width=100, justify="center", fg_color="#2b2b2b") 
    entry.pack(pady=5)
    entry.focus() 

    def execute_write():
        try:
            temp_val = int(temp_var.get())
        except ValueError:
            messagebox.showerror("Format Error", "Please verify temperature value (whole numbers only).", parent=popup)
            return

        meter_id = METER_NAMES.index(meter_name) + 1
        with modbus_lock:
            write_response = client.write_register(address=REGISTER_PRESET_DATA, value=temp_val, device_id=meter_id)
        
        if write_response.isError():
            messagebox.showerror("Network Error", f"Failed to send data to {display_name}. Unit is OFFLINE.", parent=popup)
        else:
            with modbus_lock:
                factory_live_data[meter_name]["sp"] = temp_val
            ui_cache[meter_name]["sp"] = None 
            popup.destroy()

    ctk.CTkButton(popup, text="PUSH NEW TEMP", fg_color="#FFA726", text_color="black", font=("Roboto", 12, "bold"), hover_color="#FB8C00", command=execute_write).pack(pady=15)

# --- 3. LAG-FREE CHUNKED UI ENGINE ---
ui_cards = {} 
ui_cache = {name: {"pv": None, "sp": None, "op1": None, "op2": None, "status": None, "trend": None} for name in METER_NAMES}

def update_ui_chunked(start_idx=0):
    # 🌟 NEW LOGIC: Only process 10 meters at a time, then yield control back to the mouse/keyboard
    chunk_size = 10
    end_idx = min(start_idx + chunk_size, len(METER_NAMES))
    
    for i in range(start_idx, end_idx):
        name = METER_NAMES[i]
        
        with modbus_lock: # Safely read the latest data
            data = dict(factory_live_data[name])
            
        card = ui_cards[name]
        cache = ui_cache[name]
        
        if data["status"] != cache["status"]:
            meter_id = METER_NAMES.index(name) + 1
            if data["status"] == "online":
                card['frame'].configure(fg_color="#2b2b2b", border_color="#4d4d4d")
                card['name'].configure(text_color=COLOR_METER_NAME_DIMMED) 
            else:
                card['frame'].configure(fg_color="#1a0f0f", border_color=COLOR_OFFLINE_BORDER)
                card['name'].configure(text_color=COLOR_METER_NAME_DIMMED) 
                card['pv'].configure(text="OFFLINE", text_color=COLOR_OFFLINE_TEXT) 
                card['sp'].configure(text="SP: --", text_color=COLOR_DATA_LABELS_DIMMED)
                
            cache["status"] = data["status"]
            
        if data["status"] == "online":
            if data["pv"] != cache["pv"] or data["trend"] != cache["trend"] or data["sp"] != cache["sp"]:
                card['pv'].configure(text=f"{data['pv']} °C {data['trend']}", text_color=COLOR_ONLINE_PV_TEXT)
                card['sp'].configure(text=f"SP: {data['sp']} °C", text_color=COLOR_ONLINE_SP_TEXT)
                cache["pv"] = data["pv"]
                cache["sp"] = data["sp"]
                cache["trend"] = data["trend"]
                
            if data["op1"] != cache["op1"]:
                op1_color = COLOR_OP_INDICATOR_ON if data["op1"] else COLOR_OP_INDICATOR_OFF
                card['op1'].configure(text_color=op1_color)
                cache["op1"] = data["op1"]
                
            if data["op2"] != cache["op2"]:
                op2_color = COLOR_OP_INDICATOR_ON if data["op2"] else COLOR_OP_INDICATOR_OFF
                card['op2'].configure(text_color=op2_color)
                cache["op2"] = data["op2"]
                
    if end_idx < len(METER_NAMES):
        # 🌟 Allow Tkinter to process mouse scrolling for 15ms before doing the next 10 meters
        root.after(15, update_ui_chunked, end_idx)
    else:
        # All 42 meters updated. Wait 800ms before doing the next full factory sweep
        root.after(800, update_ui_chunked, 0)

threading.Thread(target=modbus_polling_loop, daemon=True).start()

# --- BUILD MAIN WINDOW ---
root = ctk.CTk()
root.title("Visual Plant SCADA - 42 Units Network Upgrade")
root.state('zoomed') 
root.configure(fg_color="#121212") 

ctk.CTkLabel(root, text="EXTRUDER 5 LAYER OLD", font=("Roboto", 32, "bold"), text_color=COLOR_MAIN_TITLE).pack(pady=(15, 5))
ctk.CTkLabel(root, text="FACTORY FLOOR: LIVE SCADA DASHBOARD (Click any unit to override)", font=("Roboto", 16), text_color="#B0BEC5").pack(pady=(0, 10))

scroll_frame = ctk.CTkScrollableFrame(root, fg_color="#121212") 
scroll_frame.pack(fill="both", expand=True)

center_container = ctk.CTkFrame(scroll_frame, fg_color="transparent")
center_container.pack(anchor="center", pady=20)

def create_panel(parent_frame, meter_name, meter_id):
    card = ctk.CTkFrame(parent_frame, width=220, height=200, corner_radius=12, fg_color="#2b2b2b", border_width=2, border_color="#4d4d4d")
    card.grid_propagate(False) 
    
    display_name = meter_name
    if meter_id in [6, 7]: display_name = "EXTRUDER A"
    elif meter_id in [12, 13]: display_name = "EXTRUDER B"
    elif meter_id in [18, 19]: display_name = "EXTRUDER C"
    elif meter_id in [24, 25]: display_name = "EXTRUDER D"
    elif meter_id in [31, 32]: display_name = "EXTRUDER E"

    lbl_name = ctk.CTkLabel(card, text=display_name, font=("Roboto", 16, "bold"), text_color=COLOR_METER_NAME_DIMMED)
    lbl_name.pack(pady=(18, 5))
    
    lbl_pv = ctk.CTkLabel(card, text="-- °C -", font=("Consolas", 28, "bold"), text_color=COLOR_OFFLINE_TEXT)
    lbl_pv.pack()
    
    lbl_sp = ctk.CTkLabel(card, text="SP: --", font=("Consolas", 18, "bold"), text_color=COLOR_DATA_LABELS_DIMMED)
    lbl_sp.pack(pady=(5, 5))
    
    op_frame = ctk.CTkFrame(card, fg_color="transparent")
    op_frame.pack(side="bottom", pady=10)
    
    lbl_op1 = ctk.CTkLabel(op_frame, text="OP1 ⬤", font=("Roboto", 12, "bold"), text_color=COLOR_OP_INDICATOR_OFF) 
    lbl_op1.pack(side="left", padx=10)
    
    lbl_op2 = ctk.CTkLabel(op_frame, text="OP2 ⬤", font=("Roboto", 12, "bold"), text_color=COLOR_OP_INDICATOR_OFF) 
    lbl_op2.pack(side="left", padx=10)
    
    def on_enter(e): card.configure(border_color="#29B6F6")
    def on_leave(e): card.configure(border_color="#4d4d4d" if factory_live_data[meter_name]["status"] == "online" else COLOR_OFFLINE_BORDER)
    
    def bind_click(widget, meter_n=meter_name, disp_n=display_name):
        widget.bind("<Button-1>", lambda e, n=meter_n, d=disp_n: open_control_popup(n, d))
        widget.bind("<Enter>", on_enter)
        widget.bind("<Leave>", on_leave)
        widget.configure(cursor="hand2")

    bind_click(card._canvas) 
    bind_click(lbl_name)
    bind_click(lbl_pv)
    bind_click(lbl_sp)

    return {'frame': card, 'name': lbl_name, 'pv': lbl_pv, 'sp': lbl_sp, 'op1': lbl_op1, 'op2': lbl_op2}

# =========================================================================
# UI ASSEMBLY: EXTRUDER SECTION
# =========================================================================
extruder_master_frame = ctk.CTkFrame(center_container, fg_color="transparent")
extruder_master_frame.pack(pady=(0, 20)) 

for col_idx, ext_name in enumerate(["EXTRUDER A", "EXTRUDER B", "EXTRUDER C", "EXTRUDER D", "EXTRUDER E"]):
    ctk.CTkLabel(extruder_master_frame, text=ext_name, font=("Roboto", 18, "bold"), text_color=COLOR_COLUMN_HEADERS).grid(row=0, column=col_idx, padx=15, pady=(0, 10))

for col_idx in range(5):
    ctk.CTkLabel(extruder_master_frame, text="SCREEN CHANGER", font=("Roboto", 18, "bold"), text_color=COLOR_COLUMN_HEADERS).grid(row=6, column=col_idx, padx=15, pady=(20, 5))
    ctk.CTkLabel(extruder_master_frame, text="ADAPTOR", font=("Roboto", 18, "bold"), text_color=COLOR_COLUMN_HEADERS).grid(row=8, column=col_idx, padx=15, pady=(20, 5))

for index, name in enumerate(METER_NAMES[:32]):
    meter_id = METER_IDS[index] 
    
    if meter_id <= 7: # Extruder A 
        col_pos = 0
        if meter_id <= 5: row_pos = meter_id
        elif meter_id == 6: row_pos = 7  
        elif meter_id == 7: row_pos = 9  
        
    elif meter_id <= 13: # Extruder B 
        col_pos = 1
        if meter_id <= 11: row_pos = meter_id - 7
        elif meter_id == 12: row_pos = 7 
        elif meter_id == 13: row_pos = 9 
        
    elif meter_id <= 19: # Extruder C 
        col_pos = 2
        if meter_id <= 17: row_pos = meter_id - 13
        elif meter_id == 18: row_pos = 7 
        elif meter_id == 19: row_pos = 9 
        
    elif meter_id <= 25: # Extruder D 
        col_pos = 3
        if meter_id <= 23: row_pos = meter_id - 19
        elif meter_id == 24: row_pos = 7 
        elif meter_id == 25: row_pos = 9 
        
    else: # Extruder E 
        col_pos = 4
        if meter_id <= 30: row_pos = meter_id - 25
        elif meter_id == 31: row_pos = 7 
        elif meter_id == 32: row_pos = 9 

    card_components = create_panel(extruder_master_frame, name, meter_id)
    card_components['frame'].grid(row=row_pos, column=col_pos, padx=15, pady=10)
    ui_cards[name] = card_components

# =========================================================================
# UI ASSEMBLY: DIE AREA SECTION
# =========================================================================
die_area_master_frame = ctk.CTkFrame(center_container, fg_color="transparent")
die_area_master_frame.pack(pady=(10, 80)) 

ctk.CTkLabel(die_area_master_frame, text="DIE", font=("Roboto", 24, "bold"), text_color=COLOR_DIE_TITLE).grid(row=0, column=0, columnspan=5, pady=(0, 15))

for col_idx, ex_name in enumerate(["EXTRUDER A", "EXTRUDER B", "EXTRUDER C", "EXTRUDER D", "EXTRUDER E"]):
    ctk.CTkLabel(die_area_master_frame, text=ex_name, font=("Roboto", 18, "bold"), text_color=COLOR_COLUMN_HEADERS).grid(row=1, column=col_idx, padx=15, pady=(0, 10))

for index, name in enumerate(METER_NAMES[32:]):
    meter_id = METER_IDS[32+index] 
    
    col_pos = (meter_id - 33) % 5 
    row_pos = 2 if meter_id <= 37 else 3

    card_components = create_panel(die_area_master_frame, name, meter_id)
    card_components['frame'].grid(row=row_pos, column=col_pos, padx=15, pady=10)
    ui_cards[name] = card_components

# =========================================================================

# Start the chunked UI engine!
root.after(500, update_ui_chunked, 0)
root.mainloop()