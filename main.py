import customtkinter as ctk 
from tkinter import messagebox
import pygame
import json
import os
import threading
import time
import math
import platform 
from pynput import mouse, keyboard
from pynput.keyboard import Key, Controller as KeyboardController
from pynput.mouse import Button, Controller as MouseController

# --- RILEVAMENTO SISTEMA OPERATIVO ---
SYSTEM_OS = platform.system()
IS_WINDOWS = SYSTEM_OS == "Windows"
IS_MAC = SYSTEM_OS == "Darwin"

print(f"Sistema rilevato: {SYSTEM_OS}")

if IS_WINDOWS:
    import ctypes

# --- CONFIGURAZIONE ---
CONFIG_FILE = "minecraft_mapping.json"
DEFAULT_CONFIG = {
    "deadzone": 0.1,
    "sensitivity_x": 25,
    "sensitivity_y": 25,
    "buttons": {}, 
    "curve_response": 2.0
}

STR_TO_KEY = {
    "Button.left": Button.left,
    "Button.right": Button.right,
    "Button.middle": Button.middle,
    "SCROLL_UP": "SCROLL_UP",
    "SCROLL_DOWN": "SCROLL_DOWN"
}
for k in Key:
    STR_TO_KEY[str(k)] = k

ctk.set_appearance_mode("System") 
ctk.set_default_color_theme("blue")

class ControllerMapperApp:
    def __init__(self, root):
        self.root = root
        self.root.title(f"Minecraft Controller - {SYSTEM_OS} Edition")
        self.root.geometry("700x900")
        
        # FIX 1: Salva il colore predefinito della finestra root all'inizializzazione
        self.default_fg_color = self.root.cget("fg_color")
        
        # Init Hardware
        pygame.init()
        pygame.joystick.init()
        self.keyboard_ctrl = KeyboardController()
        self.mouse_ctrl = MouseController()
        self.joystick = None
        self.connect_controller()

        self.config = DEFAULT_CONFIG.copy()
        
        self.deadzone_var = ctk.DoubleVar()
        self.sens_x_var = ctk.IntVar()
        self.sens_y_var = ctk.IntVar()
        self.active_control_var = ctk.BooleanVar(value=False)
        self.auto_detect_var = ctk.BooleanVar(value=False)
        
        self.load_config()

        self.button_vars = {}
        self.row_widgets = {}
        
        self.mapping_active = False
        self.button_being_mapped = None
        self.listeners = [] 

        self.held_keys = {}
        
        # STATI AVANZATI (SMART REPEAT & DEBOUNCE)
        self.smart_repeat_state = {}
        self.last_tap_time = {} 
        
        self.residue_x = 0.0
        self.residue_y = 0.0
        self.last_scroll_time = 0
        self.scroll_delay = 0.12
        
        self.running = True 

        self.create_ui()
        
        self.thread = threading.Thread(target=self.controller_loop, daemon=True)
        self.thread.start()

    def connect_controller(self):
        if pygame.joystick.get_count() > 0:
            self.joystick = pygame.joystick.Joystick(0)
            self.joystick.init()
            print(f"Controller connesso: {self.joystick.get_name()}")
        else:
            messagebox.showwarning("Errore", "Nessun controller trovato! Collegalo e riavvia.")

    def load_config(self):
        loaded_data = DEFAULT_CONFIG.copy()
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    file_data = json.load(f)
                    loaded_data.update(file_data)
            except:
                pass
        self.config = loaded_data
        self.deadzone_var.set(self.config.get("deadzone", 0.1))
        self.sens_x_var.set(self.config.get("sensitivity_x", 25))
        self.sens_y_var.set(self.config.get("sensitivity_y", 25))

    def save_config(self):
        self.config["deadzone"] = round(self.deadzone_var.get(), 2)
        self.config["sensitivity_x"] = self.sens_x_var.get()
        self.config["sensitivity_y"] = self.sens_y_var.get()
        with open(CONFIG_FILE, "w") as f:
            json.dump(self.config, f, indent=4)
        print("Salvato!")
        
        # Feedback visivo temporaneo
        self.root.configure(fg_color=("#d4edda", "#1e3c1e")) 
        
        # FIX 2: Ripristina il colore salvato all'inizio
        self.root.after(200, lambda: self.root.configure(fg_color=self.default_fg_color)) 

    def reset_all_defaults(self):
        if messagebox.askyesno("Reset Totale", "Vuoi resettare TUTTO?"):
            self.config = DEFAULT_CONFIG.copy()
            self.deadzone_var.set(0.1)
            self.sens_x_var.set(25)
            self.sens_y_var.set(25)
            for key, var in self.button_vars.items():
                var.set("---")
                self.reset_row_color(key) 
            self.save_config()

    def create_ui(self):
        header = ctk.CTkFrame(self.root, fg_color=("gray80", "gray20")) 
        header.pack(fill="x", pady=(10, 0), padx=10)
        
        os_icon = "🍎" if IS_MAC else "🪟"
        ctk.CTkLabel(header, text=f"{os_icon} Controller Attivo", font=ctk.CTkFont(weight="bold")).pack(pady=5)

        self.chk_active = ctk.CTkSwitch(header, text="ATTIVA CONTROLLO (GIOCA)", 
                                        variable=self.active_control_var, 
                                        font=ctk.CTkFont("Segoe UI", 16, "bold"), 
                                        command=self.toggle_mode,
                                        onvalue=True, offvalue=False)
        self.chk_active.pack(pady=10, padx=20)
        ctk.CTkCheckBox(header, text="Auto-Rilevamento Controller", variable=self.auto_detect_var).pack(pady=5)

        settings_frame = ctk.CTkFrame(self.root)
        settings_frame.pack(fill="x", padx=10, pady=(10, 5))
        ctk.CTkLabel(settings_frame, text="⚙️ Precisione", font=ctk.CTkFont(weight="bold")).pack(pady=(5, 0))

        ctk.CTkSlider(settings_frame, from_=1, to=100, orientation="horizontal", 
                      variable=self.sens_x_var, command=lambda v: self.update_slider_label(self.sens_x_var, self.sens_x_label, "Sensibilità X")).pack(fill="x", padx=15, pady=5)
        self.sens_x_label = ctk.CTkLabel(settings_frame, text=f"Sensibilità X: {self.sens_x_var.get()}", justify="left", anchor="w")
        self.sens_x_label.pack(fill="x", padx=15)
        
        ctk.CTkSlider(settings_frame, from_=1, to=100, orientation="horizontal", 
                      variable=self.sens_y_var, command=lambda v: self.update_slider_label(self.sens_y_var, self.sens_y_label, "Sensibilità Y")).pack(fill="x", padx=15, pady=5)
        self.sens_y_label = ctk.CTkLabel(settings_frame, text=f"Sensibilità Y: {self.sens_y_var.get()}", justify="left", anchor="w")
        self.sens_y_label.pack(fill="x", padx=15)

        ctk.CTkSlider(settings_frame, from_=0.0, to=0.4, number_of_steps=41, orientation="horizontal", 
                      variable=self.deadzone_var, command=lambda v: self.update_slider_label(self.deadzone_var, self.deadzone_label, "Deadzone", 2)).pack(fill="x", padx=15, pady=5)
        self.deadzone_label = ctk.CTkLabel(settings_frame, text=f"Deadzone: {self.deadzone_var.get():.2f}", justify="left", anchor="w")
        self.deadzone_label.pack(fill="x", padx=15, pady=(0, 10))

        buttons_frame = ctk.CTkFrame(self.root)
        buttons_frame.pack(fill="both", expand=True, padx=10, pady=5)
        ctk.CTkLabel(buttons_frame, text="🎮 Mappatura", font=ctk.CTkFont(weight="bold")).pack(pady=(5, 0))

        self.scrollable_frame = ctk.CTkScrollableFrame(buttons_frame)
        self.scrollable_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        if self.joystick:
            self.add_separator("PULSANTI")
            for i in range(self.joystick.get_numbuttons()):
                self.create_button_row(str(i), f"Pulsante {i}")
            self.add_separator("TRIGGER (solo Xbox)")
            self.create_button_row("TRIGGER_L", "Trigger SX")
            self.create_button_row("TRIGGER_R", "Trigger DX")
            self.add_separator("D-PAD")
            self.create_button_row("DPAD_UP", "Su")
            self.create_button_row("DPAD_DOWN", "Giù")
            self.create_button_row("DPAD_LEFT", "Sx")
            self.create_button_row("DPAD_RIGHT", "Dx")

        footer_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        footer_frame.pack(fill="x", padx=10, pady=10)
        ctk.CTkButton(footer_frame, text="SALVA", fg_color="#28a745", hover_color="#1e7e34", command=self.save_config).pack(side="left", fill="x", expand=True, padx=5)
        ctk.CTkButton(footer_frame, text="RESET", fg_color="#dc3545", hover_color="#bd2130", command=self.reset_all_defaults).pack(side="right", fill="x", expand=True, padx=5)

    def update_slider_label(self, var, label_widget, base_text, precision=0):
        if isinstance(var.get(), float):
             label_widget.configure(text=f"{base_text}: {var.get():.{precision}f}")
        else:
             label_widget.configure(text=f"{base_text}: {var.get()}")

    def add_separator(self, text):
        ctk.CTkLabel(self.scrollable_frame, text=f"--- {text} ---", font=ctk.CTkFont("Arial", 11, "bold"), text_color="#666").pack(fill="x", pady=5)

    def toggle_mode(self):
        if self.active_control_var.get():
            self.chk_active.configure(text_color="#55ff55", text="CONTROLLO ATTIVO")
            self.save_config()
        else:
            self.chk_active.configure(text_color="#ff5555", text="ATTIVA CONTROLLO")
            for key_str in list(self.held_keys.keys()):
                if self.held_keys[key_str]:
                    target = STR_TO_KEY.get(key_str)
                    if not target: 
                        target = key_str
                    if "Button." in key_str:
                        self.mouse_ctrl.release(target)
                    else:
                        self.keyboard_ctrl.release(target)
                    self.held_keys[key_str] = False
            self.smart_repeat_state.clear()


    def create_button_row(self, map_key, display_name):
        row = ctk.CTkFrame(self.scrollable_frame, fg_color="transparent")
        row.pack(fill="x", pady=2, padx=5)
        self.row_widgets[map_key] = row
        
        ctk.CTkLabel(row, text=f"{display_name}:", width=100, anchor="w").pack(side="left", padx=5)
        
        val = str(self.config["buttons"].get(map_key, "---")).replace("Key.", "").replace("Button.", "Mouse ")
        self.button_vars[map_key] = ctk.StringVar(value=val)
        
        ctk.CTkLabel(row, textvariable=self.button_vars[map_key], width=120, anchor="center", 
                     fg_color="gray90", text_color="black", corner_radius=5).pack(side="left", padx=5)
        
        ctk.CTkButton(row, text="Set", width=50, command=lambda k=map_key: self.start_mapping_sequence(k)).pack(side="left", padx=2)
        ctk.CTkButton(row, text="X", width=30, fg_color="#dc3545", hover_color="#bd2130", command=lambda k=map_key: self.reset_single_key(k)).pack(side="left", padx=2)


    def reset_single_key(self, map_key):
        if map_key in self.config["buttons"]: del self.config["buttons"][map_key]
        self.button_vars[map_key].set("---")
        self.reset_row_color(map_key)

    def start_mapping_sequence(self, map_key):
        if self.mapping_active: return
        self.mapping_active = True
        self.button_being_mapped = map_key
        self.button_vars[map_key].set("Premi...")
        self.highlight_row(map_key, ("#fff3cd", "#4a412a"))
        
        self.kb_listener = keyboard.Listener(on_press=self.on_input_press)
        self.ms_listener = mouse.Listener(on_click=self.on_input_click, on_scroll=self.on_input_scroll)
        self.kb_listener.start()
        self.ms_listener.start()

    def stop_mapping_listeners(self):
        if hasattr(self, 'kb_listener'): self.kb_listener.stop()
        if hasattr(self, 'ms_listener'): self.ms_listener.stop()
        self.mapping_active = False

    def reset_mapping_state(self, map_key):
        """Ripristina lo stato UI dopo che un tasto bloccato è stato premuto."""
        val = str(self.config["buttons"].get(map_key, "---")).replace("Key.", "").replace("Button.", "Mouse ")
        self.button_vars[map_key].set(val)
        self.reset_row_color(map_key)
        self.button_being_mapped = None

    def apply_mapping(self, value_str):
        key = self.button_being_mapped
        self.config["buttons"][key] = value_str
        self.button_vars[key].set(str(value_str).replace("Key.", "").replace("Button.", "Mouse "))
        self.reset_row_color(key)
        self.button_being_mapped = None

    def on_input_press(self, key):
        if not self.mapping_active: return False
        try: val = key.char
        except: val = str(key)
        self.stop_mapping_listeners()
        self.root.after(0, lambda: self.apply_mapping(val))
        return False

    def on_input_click(self, x, y, button, pressed):
        if not self.mapping_active: return
        
        # BLOCCO ESPLICITO di X1 e X2
        if button in (Button.x1, Button.x2):
            if pressed:
                self.stop_mapping_listeners()
                self.root.after(0, lambda: self.reset_mapping_state(self.button_being_mapped)) 
            return 

        if pressed:
            self.stop_mapping_listeners()
            self.root.after(0, lambda: self.apply_mapping(str(button)))
            return False

    def on_input_scroll(self, x, y, dx, dy):
        if not self.mapping_active: return
        if dy != 0:
            val = "SCROLL_UP" if dy > 0 else "SCROLL_DOWN"
            self.stop_mapping_listeners()
            self.root.after(0, lambda: self.apply_mapping(val))
            return False

    def highlight_row(self, key, color):
        row = self.row_widgets.get(key)
        if row:
            row.configure(fg_color=color)
            for child in row.winfo_children(): 
                if isinstance(child, ctk.CTkLabel):
                    child.configure(fg_color=color)

    def reset_row_color(self, key):
        row = self.row_widgets.get(key)
        if row:
            # Ripristina il frame della riga a trasparente
            row.configure(fg_color="transparent")
            for child in row.winfo_children():
                # Se è l'etichetta del tasto mappato (quella con fg_color != transparent)
                if isinstance(child, ctk.CTkLabel) and child.cget("fg_color") != "transparent":
                    # FIX: Imposta il colore di sfondo come la tupla Light/Dark predefinita 
                    # di CustomTkinter per i campi di input o etichette.
                    child.configure(fg_color=("gray90", "gray20"), text_color=("black", "white")) 
                elif isinstance(child, ctk.CTkLabel):
                    # Gli altri Label tornano a transparent
                    child.configure(fg_color="transparent")

    def simulate_action(self, action_str, pressed):
        if not action_str or action_str == "---": return
        
        current_time = time.time()
        
        # Gestione Scroll
        if "SCROLL" in action_str:
            if pressed:
                if current_time - self.last_scroll_time > self.scroll_delay:
                    amount = 1 if action_str == "SCROLL_UP" else -1
                    self.mouse_ctrl.scroll(0, amount)
                    self.last_scroll_time = current_time
            return

        # Preparazione Target
        target = None
        is_mouse = False
        if "Button." in action_str:
            target = STR_TO_KEY.get(action_str)
            is_mouse = True
        elif "Key." in action_str:
            target = STR_TO_KEY.get(action_str)
        else:
            target = action_str
            
        if not target: return 

        # --- SMART REPEAT "Q" (UNIVERSALE) ---
        if target == 'q':
            if pressed:
                if action_str not in self.smart_repeat_state:
                    last_press = self.last_tap_time.get(action_str, 0)
                    if current_time - last_press < 0.15: return 

                    self.keyboard_ctrl.press(target)
                    self.keyboard_ctrl.release(target)
                    
                    self.last_tap_time[action_str] = current_time
                    self.smart_repeat_state[action_str] = {
                        'start_time': current_time,
                        'last_repeat': current_time
                    }
                else:
                    data = self.smart_repeat_state[action_str]
                    if current_time - data['start_time'] > 1.0:
                        if current_time - data['last_repeat'] > 0.2:
                            self.keyboard_ctrl.press(target)
                            self.keyboard_ctrl.release(target)
                            data['last_repeat'] = current_time
            else:
                if action_str in self.smart_repeat_state:
                    del self.smart_repeat_state[action_str]
            return

        # --- ESECUZIONE STANDARD ---
        is_held = self.held_keys.get(action_str, False)
        
        if is_mouse:
            if pressed and not is_held:
                self.mouse_ctrl.press(target)
                self.held_keys[action_str] = True
            elif not pressed and is_held:
                self.mouse_ctrl.release(target)
                self.held_keys[action_str] = False
        else:
            if pressed and not is_held:
                self.keyboard_ctrl.press(target)
                self.held_keys[action_str] = True
            elif not pressed and is_held:
                self.keyboard_ctrl.release(target)
                self.held_keys[action_str] = False

    # --- LOOP CONTROLLER (logica immutata) ---
    def controller_loop(self):
        while self.running:
            if not self.joystick:
                if self.auto_detect_var.get() and pygame.joystick.get_count() > 0:
                     self.root.after(0, self.connect_controller)
                time.sleep(1)
                continue
            
            if self.joystick.get_init() == False or not pygame.joystick.get_count() > 0:
                self.joystick = None
                print("Controller disconnesso.")
                self.root.after(0, lambda: self.chk_active.configure(text_color="#ff5555", text="ATTIVA CONTROLLO"))
                self.active_control_var.set(False)
                continue

            pygame.event.pump()
            is_active = self.active_control_var.get()
            auto = self.auto_detect_var.get() and not self.mapping_active and not is_active

            # Pulsanti
            for i in range(self.joystick.get_numbuttons()):
                state = self.joystick.get_button(i)
                if state and auto: self.root.after(0, lambda idx=str(i): self.start_mapping_sequence(idx))
                if is_active: self.simulate_action(self.config["buttons"].get(str(i)), state)
            
            # Trigger
            if self.joystick.get_numaxes() >= 5:
                trig_l = self.joystick.get_axis(4) > 0.5
                trig_r = self.joystick.get_axis(5) > 0.5
                if (trig_l or trig_r) and auto:
                    self.root.after(0, lambda k=("TRIGGER_L" if trig_l else "TRIGGER_R"): self.start_mapping_sequence(k))
                if is_active:
                    self.simulate_action(self.config["buttons"].get("TRIGGER_L"), trig_l)
                    self.simulate_action(self.config["buttons"].get("TRIGGER_R"), trig_r)

            # D-Pad
            if self.joystick.get_numhats() > 0:
                hat = self.joystick.get_hat(0)
                d_dirs = [("DPAD_LEFT", hat[0]==-1), ("DPAD_RIGHT", hat[0]==1), ("DPAD_DOWN", hat[1]==-1), ("DPAD_UP", hat[1]==1)]
                for k, state in d_dirs:
                    if state and auto: self.root.after(0, lambda key=k: self.start_mapping_sequence(key))
                    if is_active: self.simulate_action(self.config["buttons"].get(k), state)

            # Analogici (Movimento Mouse Ibrido)
            deadzone = self.deadzone_var.get()
            if is_active:
                ax0, ax1 = self.joystick.get_axis(0), self.joystick.get_axis(1)
                self.simulate_action('w', ax1 < -deadzone)
                self.simulate_action('s', ax1 > deadzone)
                self.simulate_action('a', ax0 < -deadzone)
                self.simulate_action('d', ax0 > deadzone)

                raw_x, raw_y = self.joystick.get_axis(2), self.joystick.get_axis(3)
                
                if math.sqrt(raw_x**2 + raw_y**2) > deadzone:
                    cx = raw_x * abs(raw_x)
                    cy = raw_y * abs(raw_y)
                    
                    self.residue_x += cx * self.sens_x_var.get()
                    self.residue_y += cy * self.sens_y_var.get()
                    
                    mx, my = int(self.residue_x), int(self.residue_y)
                    self.residue_x -= mx
                    self.residue_y -= my
                    
                    if mx != 0 or my != 0:
                        if IS_WINDOWS:
                            ctypes.windll.user32.mouse_event(0x0001, mx, my, 0, 0)
                        else:
                            self.mouse_ctrl.move(mx, my)
                else:
                    self.residue_x = 0.0
                    self.residue_y = 0.0
            time.sleep(0.002)

if __name__ == "__main__":
    root = ctk.CTk()
    app = ControllerMapperApp(root)
    try: 
        root.mainloop()
    except KeyboardInterrupt: 
        app.running = False