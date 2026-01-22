import tkinter as tk
from tkinter import messagebox, filedialog, ttk
import requests
import concurrent.futures
import json
import threading
import time
import queue
import sys
import os
from datetime import datetime
import logging
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('fedex_tracker.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class NumberRangeDialog:
    """Dialog for entering tracking number range"""
    def __init__(self, parent):
        self.parent = parent
        self.result = None
        
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Enter Tracking Number Range")
        self.dialog.geometry("600x450")  # Increased height
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        # Make dialog modal
        self.dialog.focus_set()
        self.dialog.protocol("WM_DELETE_WINDOW", self.cancel)
        
        # Center dialog
        self.dialog.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() // 2) - (600 // 2)
        y = parent.winfo_y() + (parent.winfo_height() // 2) - (450 // 2)
        self.dialog.geometry(f"600x450+{x}+{y}")
        
        self.setup_ui()
        
        # Bind Enter key to OK and Escape to Cancel
        self.dialog.bind('<Return>', lambda e: self.ok())
        self.dialog.bind('<Escape>', lambda e: self.cancel())
    
    def setup_ui(self):
        # Main container with scrollbar if needed
        main_container = tk.Frame(self.dialog)
        main_container.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        # Canvas and scrollbar for responsiveness
        canvas = tk.Canvas(main_container)
        scrollbar = tk.Scrollbar(main_container, orient=tk.VERTICAL, command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Title
        tk.Label(scrollable_frame, text="Enter Tracking Number Range", 
                font=("Arial", 14, "bold")).pack(pady=(0, 20))
        
        # Instructions
        instructions = tk.Label(scrollable_frame, 
                               text="Enter a range of tracking numbers. Example: 123456789000-123456789100",
                               font=("Arial", 10), wraplength=550, justify=tk.LEFT)
        instructions.pack(pady=(0, 20))
        
        # Range entry frame
        entry_frame = tk.Frame(scrollable_frame)
        entry_frame.pack(fill=tk.X, pady=(0, 20))
        
        # Start number
        tk.Label(entry_frame, text="Start Number:", 
                font=("Arial", 10, "bold")).grid(row=0, column=0, sticky=tk.W, pady=5)
        self.start_entry = tk.Entry(entry_frame, width=25, font=("Courier", 10))
        self.start_entry.grid(row=0, column=1, sticky=tk.W, padx=(10, 0), pady=5)
        
        # End number
        tk.Label(entry_frame, text="End Number:", 
                font=("Arial", 10, "bold")).grid(row=1, column=0, sticky=tk.W, pady=5)
        self.end_entry = tk.Entry(entry_frame, width=25, font=("Courier", 10))
        self.end_entry.grid(row=1, column=1, sticky=tk.W, padx=(10, 0), pady=5)
        
        # Options frame
        options_frame = tk.LabelFrame(scrollable_frame, text="Options", padx=10, pady=10)
        options_frame.pack(fill=tk.X, pady=(0, 20))
        
        # Prefix (optional)
        tk.Label(options_frame, text="Common Prefix:", 
                font=("Arial", 9)).grid(row=0, column=0, sticky=tk.W, pady=2)
        self.prefix_entry = tk.Entry(options_frame, width=20, font=("Courier", 9))
        self.prefix_entry.grid(row=0, column=1, sticky=tk.W, padx=(5, 0), pady=2)
        
        # Suffix (optional)
        tk.Label(options_frame, text="Common Suffix:", 
                font=("Arial", 9)).grid(row=1, column=0, sticky=tk.W, pady=2)
        self.suffix_entry = tk.Entry(options_frame, width=20, font=("Courier", 9))
        self.suffix_entry.grid(row=1, column=1, sticky=tk.W, padx=(5, 0), pady=2)
        
        # Check digits
        self.add_check_var = tk.BooleanVar(value=False)
        check_checkbox = tk.Checkbutton(options_frame, text="Add FedEx check digit (mod 7)", 
                                       variable=self.add_check_var, font=("Arial", 9))
        check_checkbox.grid(row=0, column=2, sticky=tk.W, padx=(20, 0), pady=2, columnspan=2)
        
        # Example label
        example_label = tk.Label(options_frame, text="Example: Prefix='ABC', Start=1000, End=1002 → ABC1000, ABC1001, ABC1002",
                                font=("Arial", 8), fg="gray", wraplength=400)
        example_label.grid(row=2, column=0, columnspan=4, sticky=tk.W, pady=(10, 0))
        
        # Preview area
        preview_frame = tk.LabelFrame(scrollable_frame, text="Preview", padx=10, pady=10)
        preview_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        # Preview text with scrollbar
        preview_text_frame = tk.Frame(preview_frame)
        preview_text_frame.pack(fill=tk.BOTH, expand=True)
        
        preview_scrollbar = tk.Scrollbar(preview_text_frame)
        preview_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.preview_text = tk.Text(preview_text_frame, height=6, font=("Courier New", 9), 
                                   yscrollcommand=preview_scrollbar.set, state=tk.DISABLED)
        self.preview_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        preview_scrollbar.config(command=self.preview_text.yview)
        
        # Count label
        self.count_label = tk.Label(preview_frame, text="No numbers generated yet", 
                                   font=("Arial", 9), anchor=tk.W)
        self.count_label.pack(fill=tk.X, pady=(5, 0))
        
        # Bind entry updates to preview with delay
        self.start_entry.bind('<KeyRelease>', lambda e: self.dialog.after(300, self.update_preview))
        self.end_entry.bind('<KeyRelease>', lambda e: self.dialog.after(300, self.update_preview))
        self.prefix_entry.bind('<KeyRelease>', lambda e: self.dialog.after(300, self.update_preview))
        self.suffix_entry.bind('<KeyRelease>', lambda e: self.dialog.after(300, self.update_preview))
        
        # Button frame - MOVE TO BOTTOM OF SCROLLABLE FRAME
        button_frame = tk.Frame(scrollable_frame)
        button_frame.pack(fill=tk.X, pady=(20, 0))
        
        # Preview button
        preview_btn = tk.Button(button_frame, text="🔄 Update Preview", 
                               command=self.update_preview, width=15,
                               font=("Arial", 10))
        preview_btn.pack(side=tk.LEFT, padx=(0, 10))
        
        # Cancel button
        cancel_btn = tk.Button(button_frame, text="❌ Cancel", 
                              command=self.cancel, width=15, 
                              bg="#f44336", fg="white",
                              font=("Arial", 10))
        cancel_btn.pack(side=tk.RIGHT, padx=(0, 10))
        
        # OK button
        self.ok_btn = tk.Button(button_frame, text="✅ OK", 
                               command=self.ok, width=15, 
                               bg="#4CAF50", fg="white",
                               font=("Arial", 10, "bold"))
        self.ok_btn.pack(side=tk.RIGHT)
        
        # Pack the canvas and scrollbar
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Set initial focus
        self.start_entry.focus_set()
        
        # Initial preview update
        self.dialog.after(100, self.update_preview)
    
    def calculate_check_digit(self, number):
        """Calculate FedEx check digit (mod 7 of sum of digits)"""
        try:
            digits = [int(d) for d in str(number) if d.isdigit()]
            if not digits:
                return "0"
            total = sum(digits)
            check_digit = total % 7
            return str(check_digit)
        except:
            return "0"
    
    def generate_numbers(self):
        """Generate tracking numbers based on inputs"""
        start_str = self.start_entry.get().strip()
        end_str = self.end_entry.get().strip()
        prefix = self.prefix_entry.get().strip()
        suffix = self.suffix_entry.get().strip()
        add_check = self.add_check_var.get()
        
        if not start_str or not end_str:
            return []
        
        try:
            # Try to parse as integers
            start_num = int(start_str)
            end_num = int(end_str)
            
            if start_num > end_num:
                start_num, end_num = end_num, start_num
            
            # Limit to reasonable range to prevent freezing
            if (end_num - start_num) > 10000:
                if not messagebox.askyesno("Large Range", 
                                          f"This will generate {end_num - start_num + 1:,} numbers. Continue?"):
                    return []
            
            numbers = []
            for i in range(start_num, end_num + 1):
                base_num = str(i)
                
                # Add leading zeros if needed to match length of start
                if len(base_num) < len(start_str):
                    base_num = base_num.zfill(len(start_str))
                
                # Apply prefix and suffix
                full_num = prefix + base_num + suffix
                
                # Add check digit if requested
                if add_check:
                    check_digit = self.calculate_check_digit(full_num)
                    full_num = full_num + check_digit
                
                numbers.append(full_num)
            
            return numbers
            
        except ValueError:
            # If not integers, treat as exact strings
            return [start_str, end_str] if start_str != end_str else [start_str]
    
    def update_preview(self):
        """Update the preview area with generated numbers"""
        try:
            numbers = self.generate_numbers()
            
            self.preview_text.config(state=tk.NORMAL)
            self.preview_text.delete(1.0, tk.END)
            
            if not numbers:
                self.preview_text.insert(tk.END, "Please enter start and end numbers")
                self.count_label.config(text="No numbers generated yet")
                self.ok_btn.config(state=tk.DISABLED)
            elif len(numbers) == 1:
                self.preview_text.insert(tk.END, f"Single number: {numbers[0]}")
                self.count_label.config(text="1 number")
                self.ok_btn.config(state=tk.NORMAL)
            elif len(numbers) <= 10:
                for i, num in enumerate(numbers):
                    self.preview_text.insert(tk.END, f"{i+1:3}. {num}\n")
                self.count_label.config(text=f"{len(numbers)} numbers")
                self.ok_btn.config(state=tk.NORMAL)
            else:
                for i, num in enumerate(numbers[:5]):
                    self.preview_text.insert(tk.END, f"{i+1:3}. {num}\n")
                self.preview_text.insert(tk.END, f"...\n{len(numbers)-5:3}. {numbers[-1]}\n")
                self.count_label.config(text=f"{len(numbers):,} numbers (showing first 5 and last)")
                self.ok_btn.config(state=tk.NORMAL)
            
            self.preview_text.config(state=tk.DISABLED)
            
        except Exception as e:
            logger.error(f"Error updating preview: {e}")
            self.preview_text.config(state=tk.NORMAL)
            self.preview_text.delete(1.0, tk.END)
            self.preview_text.insert(tk.END, f"Error: {str(e)}")
            self.preview_text.config(state=tk.DISABLED)
            self.count_label.config(text="Error generating numbers")
            self.ok_btn.config(state=tk.DISABLED)
    
    def cancel(self):
        """Cancel the dialog"""
        self.result = None
        self.dialog.destroy()
    
    def ok(self):
        """OK button clicked"""
        numbers = self.generate_numbers()
        
        if not numbers:
            messagebox.showwarning("No Numbers", "Please enter valid start and end numbers.")
            self.start_entry.focus_set()
            return
        
        self.result = numbers
        self.dialog.destroy()
    
    def show(self):
        """Show the dialog and wait for result"""
        # Wait for the dialog to be destroyed
        self.dialog.wait_window()
        return self.result

class FedExTrackerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("FedEx Tracker Pro")
        self.root.geometry("1200x800")
        
        # Prevent multiple instances from interfering
        self.instance_id = f"instance_{int(time.time())}_{os.getpid()}"
        logger.info(f"Starting application instance: {self.instance_id}")
        
        # Setup variables
        self.tracking_data_list = []
        self.shipper_data_list = []
        self.all_tracking_numbers = []
        self.selected_tracking_numbers = []
        self.processed_count = 0
        self.total_count = 0
        self.is_tracking = False
        self.executor = None
        self.futures = []
        self.current_file = None
        
        # Queue for thread-safe UI updates
        self.ui_queue = queue.Queue()
        
        # Session for persistent HTTP connections
        self.session = self.create_session()
        
        # Track start time for performance monitoring
        self.start_time = None
        
        # Create UI
        self.setup_ui()
        
        # Start UI update handler
        self.check_ui_queue()
    
    def create_session(self):
        """Create a requests session with retry strategy"""
        session = requests.Session()
        
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS", "POST"]
        )
        
        adapter = HTTPAdapter(
            max_retries=retry_strategy,
            pool_connections=20,
            pool_maxsize=100
        )
        
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        
        return session
    
    def setup_ui(self):
        # Configure grid weights
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)
        
        # Top frame for credentials and number input
        top_frame = tk.Frame(self.root, bg="#f0f0f0", padx=15, pady=10)
        top_frame.grid(row=0, column=0, sticky="ew", padx=5, pady=5)
        
        # Left side - credentials
        cred_frame = tk.LabelFrame(top_frame, text="🔑 API Credentials", 
                                  bg="#f0f0f0", padx=10, pady=10)
        cred_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 20))
        
        # Client ID
        tk.Label(cred_frame, text="Client ID:", 
                font=("Arial", 10), bg="#f0f0f0").pack(anchor=tk.W)
        self.client_id_entry = tk.Entry(cred_frame, width=60, font=("Courier", 9))
        self.client_id_entry.pack(fill=tk.X, pady=(0, 8))
        self.client_id_entry.insert(0, "l78d929c9dbc5f463383676903fd0a3f61")
        
        # Client Secret
        tk.Label(cred_frame, text="Client Secret:", 
                font=("Arial", 10), bg="#f0f0f0").pack(anchor=tk.W)
        self.client_secret_entry = tk.Entry(cred_frame, width=60, font=("Courier", 9), show="*")
        self.client_secret_entry.pack(fill=tk.X, pady=(0, 10))
        self.client_secret_entry.insert(0, "fcce1a1f67c047f59d462e4f17c0d344")
        
        # Number input frame
        number_frame = tk.LabelFrame(top_frame, text="🔢 Tracking Number Input", 
                                    bg="#f0f0f0", padx=10, pady=10)
        number_frame.pack(side=tk.RIGHT)
        
        # File input option
        file_frame = tk.Frame(number_frame, bg="#f0f0f0")
        file_frame.pack(fill=tk.X, pady=(0, 10))
        
        tk.Label(file_frame, text="From File:", 
                font=("Arial", 10), bg="#f0f0f0").pack(side=tk.LEFT)
        
        self.browse_btn = tk.Button(file_frame, text="📂 Browse File", 
                                   command=self.browse_file,
                                   bg="#2196F3", fg="white",
                                   font=("Arial", 10))
        self.browse_btn.pack(side=tk.LEFT, padx=(10, 0))
        
      
        
        
        # Controls frame
        control_frame = tk.LabelFrame(top_frame, text="⚡ Controls", 
                                     bg="#f0f0f0", padx=10, pady=10)
        control_frame.pack(side=tk.RIGHT, padx=(20, 0))
        
        # Start/Stop button
        self.start_button = tk.Button(control_frame, text="▶ Start Tracking", 
                                     command=self.start_tracking_thread,
                                     bg="#4CAF50", fg="white", 
                                     font=("Arial", 12, "bold"),
                                     width=15, height=2,
                                     state=tk.DISABLED)
        self.start_button.pack(pady=5)
        
        # Stop button
        self.stop_button = tk.Button(control_frame, text="⏹ Stop", 
                                    command=self.stop_tracking,
                                    bg="#f44336", fg="white",
                                    font=("Arial", 10),
                                    width=15, height=1,
                                    state=tk.DISABLED)
        self.stop_button.pack(pady=5)
        
        # Save button
        self.save_button = tk.Button(control_frame, text="💾 Save JSON", 
                                    command=self.save_as_json,
                                    bg="#2196F3", fg="white",
                                    font=("Arial", 10),
                                    width=15, height=1)
        self.save_button.pack(pady=5)
        
        # Progress frame
        progress_frame = tk.Frame(self.root)
        progress_frame.grid(row=1, column=0, sticky="ew", padx=15, pady=(0, 10))
        
        # Progress bar with stats
        stats_frame = tk.Frame(progress_frame)
        stats_frame.pack(fill=tk.X)
        
        self.progress_label = tk.Label(stats_frame, text="Ready to track packages", 
                                      font=("Arial", 10, "bold"))
        self.progress_label.pack(anchor=tk.W)
        
        self.stats_label = tk.Label(stats_frame, text="", font=("Arial", 9))
        self.stats_label.pack(anchor=tk.W)
        
        # Progress bar
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var, 
                                           maximum=100, length=1150)
        self.progress_bar.pack(fill=tk.X, pady=(5, 0))
        
        # Progress percentage
        self.percentage_label = tk.Label(progress_frame, text="0%", font=("Arial", 9))
        self.percentage_label.pack(anchor=tk.E)
        
        # Performance stats
        self.performance_label = tk.Label(progress_frame, text="", font=("Arial", 8), fg="gray")
        self.performance_label.pack(anchor=tk.E)
        
        # Input status frame
        input_status_frame = tk.Frame(self.root)
        input_status_frame.grid(row=2, column=0, sticky="ew", padx=15, pady=(0, 10))
        
        self.input_status_label = tk.Label(input_status_frame, text="No tracking numbers loaded", 
                                          font=("Arial", 10), fg="gray")
        self.input_status_label.pack(anchor=tk.W)
        
        # Main content area
        main_container = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, sashrelief=tk.RAISED)
        main_container.grid(row=3, column=0, sticky="nsew", padx=15, pady=(0, 15))
        
        # Left panel - tracking list (30% width)
        left_panel = tk.Frame(main_container)
        main_container.add(left_panel, width=350)
        
        # Tracking list header
        list_header = tk.Frame(left_panel)
        list_header.pack(fill=tk.X, pady=(0, 5))
        
        tk.Label(list_header, text="📦 Tracking Numbers", 
                font=("Arial", 11, "bold")).pack(side=tk.LEFT)
        self.list_count_label = tk.Label(list_header, text="(0 selected)", 
                                        font=("Arial", 10), fg="gray")
        self.list_count_label.pack(side=tk.LEFT, padx=(5, 0))
        
        # Search box
        search_frame = tk.Frame(left_panel)
        search_frame.pack(fill=tk.X, pady=(0, 10))
        
        tk.Label(search_frame, text="🔍 Search:", 
                font=("Arial", 9)).pack(side=tk.LEFT, padx=(0, 5))
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(search_frame, textvariable=self.search_var, width=25)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.search_var.trace("w", lambda *args: self.root.after(100, self.filter_list))
        
        # Listbox with scrollbars
        list_container = tk.Frame(left_panel)
        list_container.pack(fill=tk.BOTH, expand=True)
        
        # Scrollbars
        y_scrollbar = tk.Scrollbar(list_container)
        y_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        x_scrollbar = tk.Scrollbar(list_container, orient=tk.HORIZONTAL)
        x_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # Listbox
        self.tracking_listbox = tk.Listbox(list_container,
                                          yscrollcommand=y_scrollbar.set,
                                          xscrollcommand=x_scrollbar.set,
                                          height=25,
                                          font=("Courier New", 9),
                                          selectbackground="#4CAF50",
                                          selectforeground="white")
        self.tracking_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        y_scrollbar.config(command=self.tracking_listbox.yview)
        x_scrollbar.config(command=self.tracking_listbox.xview)
        self.tracking_listbox.bind('<<ListboxSelect>>', self.display_tracking_info)
        
        # Clear list button
        clear_frame = tk.Frame(left_panel)
        clear_frame.pack(fill=tk.X, pady=(10, 0))
        
        self.clear_list_btn = tk.Button(clear_frame, text="🗑️ Clear List", 
                                       command=self.clear_tracking_list,
                                       bg="#757575", fg="white",
                                       font=("Arial", 9))
        self.clear_list_btn.pack(side=tk.RIGHT)
        
        # Right panel - details (70% width)
        right_panel = tk.Frame(main_container)
        main_container.add(right_panel, width=750)
        
        # Details header
        details_header = tk.Frame(right_panel)
        details_header.pack(fill=tk.X, pady=(0, 5))
        
        tk.Label(details_header, text="📋 Tracking Details", 
                font=("Arial", 11, "bold")).pack(side=tk.LEFT)
        self.details_status = tk.Label(details_header, text="Select a tracking number", 
                                      font=("Arial", 9), fg="gray")
        self.details_status.pack(side=tk.RIGHT)
        
        # Text widget with scrollbars
        text_frame = tk.Frame(right_panel)
        text_frame.pack(fill=tk.BOTH, expand=True)
        
        # Vertical scrollbar
        text_v_scrollbar = tk.Scrollbar(text_frame)
        text_v_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Horizontal scrollbar
        text_h_scrollbar = tk.Scrollbar(text_frame, orient=tk.HORIZONTAL)
        text_h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # Text widget
        self.info_text = tk.Text(text_frame, 
                                wrap=tk.NONE,
                                yscrollcommand=text_v_scrollbar.set,
                                xscrollcommand=text_h_scrollbar.set,
                                font=("Consolas", 9),
                                bg="white",
                                relief=tk.FLAT,
                                borderwidth=2,
                                state=tk.DISABLED)
        self.info_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        text_v_scrollbar.config(command=self.info_text.yview)
        text_h_scrollbar.config(command=self.info_text.xview)
        
        # Clear details button
        clear_details_frame = tk.Frame(right_panel)
        clear_details_frame.pack(fill=tk.X, pady=(10, 0))
        
        self.clear_details_btn = tk.Button(clear_details_frame, text="🗑️ Clear Details", 
                                          command=self.clear_details,
                                          bg="#757575", fg="white",
                                          font=("Arial", 9))
        self.clear_details_btn.pack(side=tk.RIGHT)
        
        # Bottom status bar
        self.status_bar = tk.Label(self.root, text=f"Instance: {self.instance_id} | Ready", 
                                  bd=1, relief=tk.SUNKEN, anchor=tk.W,
                                  font=("Arial", 8))
        self.status_bar.grid(row=4, column=0, sticky="ew", padx=15, pady=(0, 5))
        
        # Configure row weights
        self.root.grid_rowconfigure(3, weight=1)
    
    def check_ui_queue(self):
        """Check for updates from worker threads"""
        try:
            while not self.ui_queue.empty():
                callback, args = self.ui_queue.get_nowait()
                try:
                    if callback:
                        callback(*args)
                except Exception as e:
                    logger.error(f"Error in UI callback: {e}")
        except Exception as e:
            logger.error(f"Error checking UI queue: {e}")
        finally:
            if self.root.winfo_exists():
                self.root.after(100, self.check_ui_queue)
    
    def safe_update_ui(self, callback, *args):
        """Thread-safe UI update with error handling"""
        if self.root.winfo_exists():
            self.ui_queue.put((callback, args))
    
    def browse_file(self):
        """Browse for tracking numbers file"""
        file_path = filedialog.askopenfilename(
            title="Select Tracking Numbers File",
            filetypes=[
                ("Text files", "*.txt"),
                ("CSV files", "*.csv"),
                ("All files", "*.*")
            ]
        )
        
        if file_path:
            try:
                # Load tracking numbers from file
                with open(file_path, 'r') as f:
                    numbers = [line.strip() for line in f if line.strip()]
                
                if not numbers:
                    messagebox.showwarning("Empty File", "No tracking numbers found in the file.")
                    return
                
                self.current_file = file_path
                self.selected_tracking_numbers = numbers
                self.start_button.config(state=tk.NORMAL)
                
                # Update UI
                self.clear_listbox_safe()
                self.clear_details_safe()
                self.safe_update_ui(self.update_list_count_selected, len(numbers))
                self.safe_update_ui(self.update_input_status, 
                                  f"Loaded {len(numbers):,} numbers from: {os.path.basename(file_path)}", "green")
                
                # Show preview in listbox
                for num in numbers[:100]:
                    self.safe_update_ui(self.add_to_listbox_safe, num)
                
                if len(numbers) > 100:
                    self.safe_update_ui(self.add_to_listbox_safe, f"... and {len(numbers) - 100} more")
                
            except Exception as e:
                logger.error(f"Error loading file: {e}")
                messagebox.showerror("Error", f"Failed to load file: {str(e)}")
    
    def enter_number_range(self):
        """Open dialog to enter tracking number range"""
        try:
            # Disable main window buttons while dialog is open
            self.browse_btn.config(state=tk.DISABLED)
            
            dialog = NumberRangeDialog(self.root)
            selected_numbers = dialog.show()
            
            if selected_numbers:
                self.selected_tracking_numbers = selected_numbers
                self.start_button.config(state=tk.NORMAL)
                self.current_file = None
                
                # Update UI
                self.clear_listbox_safe()
                self.clear_details_safe()
                self.safe_update_ui(self.update_list_count_selected, len(selected_numbers))
                self.safe_update_ui(self.update_input_status, 
                                  f"Generated {len(selected_numbers):,} numbers from range", "green")
                
                # Show preview in listbox
                for num in selected_numbers[:100]:
                    self.safe_update_ui(self.add_to_listbox_safe, num)
                
                if len(selected_numbers) > 100:
                    self.safe_update_ui(self.add_to_listbox_safe, f"... and {len(selected_numbers) - 100} more")
        except Exception as e:
            logger.error(f"Error in number range dialog: {e}")
            messagebox.showerror("Error", f"Failed to open range dialog: {str(e)}")
        finally:
            # Re-enable buttons
            self.browse_btn.config(state=tk.NORMAL)
    
    def clear_tracking_list(self):
        """Clear the tracking list and reset"""
        self.selected_tracking_numbers = []
        self.shipper_data_list = []
        self.tracking_data_list = []
        self.processed_count = 0
        self.total_count = 0
        self.start_button.config(state=tk.DISABLED)
        self.save_button.config(state=tk.DISABLED)
        
        self.clear_listbox_safe()
        self.clear_details_safe()
        self.safe_update_ui(self.update_list_count_selected, 0)
        self.safe_update_ui(self.update_input_status, "No tracking numbers loaded", "gray")
        self.safe_update_ui(self.update_progress_safe, 0)
        self.safe_update_ui(self.update_stats_safe, 0, 0)
    
    def clear_details(self):
        """Clear the details text area"""
        self.clear_details_safe()
    
    def start_tracking_thread(self):
        if self.is_tracking:
            return
        
        if not self.selected_tracking_numbers:
            messagebox.showwarning("No Numbers", "Please load tracking numbers first.")
            return
        
        # Disable UI controls
        self.start_button.config(state=tk.DISABLED)
        self.save_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)
        self.browse_btn.config(state=tk.DISABLED)
        self.clear_list_btn.config(state=tk.DISABLED)
        
        # Start tracking in separate thread
        thread = threading.Thread(target=self.start_tracking, daemon=True)
        thread.start()
    
    def stop_tracking(self):
        """Stop ongoing tracking process"""
        self.is_tracking = False
        if self.executor:
            for future in self.futures:
                future.cancel()
            self.executor.shutdown(wait=False)
        
        self.safe_update_ui(self.update_status_safe, "Tracking stopped by user", "orange")
        self.enable_buttons_after_stop()
    
    def start_tracking(self):
        try:
            self.is_tracking = True
            self.start_time = time.time()
            
            # Reset counters but keep selected numbers
            self.processed_count = 0
            self.total_count = len(self.selected_tracking_numbers)
            self.shipper_data_list.clear()
            self.tracking_data_list.clear()
            self.futures.clear()
            
            self.safe_update_ui(self.clear_listbox_safe)
            self.safe_update_ui(self.clear_details_safe)
            self.safe_update_ui(self.update_progress_safe, 0)
            self.safe_update_ui(self.enable_text_widget, False)
            
            # Get OAuth token
            token = self.get_oauth()
            if not token:
                self.safe_update_ui(self.update_status_safe, "Failed to get token", "red")
                self.enable_buttons_after_stop()
                return
            
            self.safe_update_ui(self.update_status_safe, f"Processing {self.total_count:,} tracking numbers...", "blue")
            
            # Create batches (FedEx supports 30 per request)
            batches = []
            chunk_size = 30
            
            for i in range(0, len(self.selected_tracking_numbers), chunk_size):
                chunk = self.selected_tracking_numbers[i:i + chunk_size]
                payload = {
                    "includeDetailedScans": True,
                    "trackingInfo": [{"trackingNumberInfo": {"trackingNumber": num}} for num in chunk]
                }
                batches.append((payload, i // chunk_size + 1))
            
            # Use ThreadPoolExecutor with dynamic thread count
            max_workers = min(100, len(batches))
            self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)
            
            # Submit all batches
            for payload, batch_num in batches:
                if not self.is_tracking:
                    break
                future = self.executor.submit(self.track_package_batch, token, payload, batch_num)
                self.futures.append(future)
            
            # Process results as they complete
            for future in concurrent.futures.as_completed(self.futures):
                if not self.is_tracking:
                    break
                    
                try:
                    batch_results = future.result(timeout=30)
                    if batch_results:
                        self.process_batch_results(batch_results)
                except concurrent.futures.TimeoutError:
                    logger.warning("Batch processing timeout")
                except Exception as e:
                    logger.error(f"Error processing batch: {e}")
            
            # Calculate performance
            if self.is_tracking:
                elapsed_time = time.time() - self.start_time
                packages_per_second = len(self.shipper_data_list) / elapsed_time if elapsed_time > 0 else 0
                
                self.safe_update_ui(self.update_status_safe, 
                                  f"Complete! Tracked {len(self.shipper_data_list):,} packages in {elapsed_time:.1f}s "
                                  f"({packages_per_second:.1f} pkg/s)", "green")
                
                self.safe_update_ui(self.update_performance_safe, 
                                  f"Speed: {packages_per_second:.1f} pkg/s | "
                                  f"Time: {elapsed_time:.1f}s")
                
                self.safe_update_ui(self.enable_text_widget, True)
            
        except Exception as e:
            logger.error(f"Tracking error: {e}", exc_info=True)
            self.safe_update_ui(self.show_error_safe, "Tracking Error", str(e))
        finally:
            self.is_tracking = False
            self.enable_buttons_after_stop()
            
            # Cleanup executor
            if self.executor:
                self.executor.shutdown(wait=False)
                self.executor = None
    
    def process_batch_results(self, batch_results):
        """Process batch results and update UI"""
        for result in batch_results:
            if result and self.is_tracking:
                self.shipper_data_list.append(result)
                self.processed_count += 1
                
                # Add to listbox
                tracking_num = result.get("trackingNumber", "")
                status = result.get("statusByLocale", "Unknown")[:25]
                city = result.get("shipperInformation", {}).get("address", {}).get("city", "Unknown")[:15]
                invoice = result.get("values", [""])[0][:10] if result.get("values") and len(result.get("values", [])) > 0 else ""
                
                display_text = f"{tracking_num} | {status} | {city} | {invoice}"
                
                # Apply current search filter
                search_term = self.search_var.get().lower()
                if not search_term or search_term in display_text.lower():
                    self.safe_update_ui(self.add_to_listbox_safe, display_text)
                
                # Update progress
                progress = (self.processed_count / self.total_count) * 100
                self.safe_update_ui(self.update_progress_safe, progress)
                self.safe_update_ui(self.update_stats_safe, self.processed_count, self.total_count)
                
                # Update status every 10 packages for performance
                if self.processed_count % 10 == 0:
                    self.safe_update_ui(self.update_status_safe, 
                                      f"Processed: {self.processed_count:,}/{self.total_count:,}", "blue")
    
    def track_package_batch(self, token, payload, batch_num):
        """Track a batch of packages"""
        url = "https://apis.fedex.com/track/v1/trackingnumbers"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-locale": "en_CA"
        }
        
        batch_results = []
        
        try:
            response = self.session.post(url, json=payload, headers=headers, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                complete_track_results = data.get("output", {}).get("completeTrackResults", [])
                
                for complete_track_result in complete_track_results:
                    track_results = complete_track_result.get("trackResults", [])
                    
                    for track_result in track_results:
                        try:
                            extracted_data = self.extract_tracking_data(track_result)
                            if extracted_data:
                                batch_results.append(extracted_data)
                        except Exception as e:
                            logger.warning(f"Error extracting data: {e}")
                            continue
                
                logger.info(f"Batch {batch_num}: Extracted {len(batch_results)} packages")
                
            elif response.status_code == 429:
                logger.warning(f"Batch {batch_num}: Rate limited, waiting...")
                time.sleep(2)
                return self.track_package_batch(token, payload, batch_num)
            else:
                logger.error(f"Batch {batch_num}: API error {response.status_code}")
                
        except requests.exceptions.Timeout:
            logger.warning(f"Batch {batch_num}: Timeout")
        except requests.exceptions.ConnectionError:
            logger.warning(f"Batch {batch_num}: Connection error")
        except Exception as e:
            logger.error(f"Batch {batch_num}: Error: {e}")
        
        return batch_results
    
    def extract_tracking_data(self, track_result):
        """Extract tracking data from API response"""
        tracking_number = track_result.get("trackingNumberInfo", {}).get("trackingNumber", "")
        if not tracking_number:
            return None
        
        # Get invoice values
        values = []
        for identifier in track_result.get("additionalTrackingInfo", {}).get("packageIdentifiers", []):
            if identifier.get("type") == "INVOICE":
                values = identifier.get("values", [])
                break
        
        # Latest status
        latest_status = track_result.get("latestStatusDetail", {})
        
        # Shipper info
        shipper_info = track_result.get("shipperInformation", {})
        shipper_address = shipper_info.get("address", {}) if shipper_info else {}
        
        # Recipient info
        recipient_info = track_result.get("recipientInformation", {})
        recipient_address = recipient_info.get("address", {}) if recipient_info else {}
        
        # Build extracted data
        extracted_data = {
            "trackingNumber": tracking_number,
            "values": values,
            "shipperInformation": {
                "contact": shipper_info.get("contact", {}),
                "address": {
                    "city": shipper_address.get("city", ""),
                    "stateOrProvinceCode": shipper_address.get("stateOrProvinceCode", ""),
                    "countryCode": shipper_address.get("countryCode", ""),
                    "residential": shipper_address.get("residential", False),
                    "countryName": shipper_address.get("countryName", "")
                }
            },
            "recipientInformation": {
                "contact": recipient_info.get("contact", {}),
                "address": {
                    "city": recipient_address.get("city", ""),
                    "stateOrProvinceCode": recipient_address.get("stateOrProvinceCode", ""),
                    "countryCode": recipient_address.get("countryCode", ""),
                    "residential": recipient_address.get("residential", False),
                    "countryName": recipient_address.get("countryName", "")
                }
            },
            "statusByLocale": latest_status.get("statusByLocale", ""),
            "description": latest_status.get("description", ""),
            "packageCount": str(track_result.get("packageCount", "1")),
            "weight": track_result.get("packageDetails", {}).get("weightAndDimensions", {}).get("weight", []),
            "specialHandlings": track_result.get("specialHandlings", []),
            "serviceDetail": track_result.get("serviceDetail", {}),
            "timestamp": datetime.now().isoformat()
        }
        
        return extracted_data
    
    def get_oauth(self):
        """Get OAuth token"""
        url = "https://apis.fedex.com/oauth/token"
        client_id = self.client_id_entry.get().strip()
        client_secret = self.client_secret_entry.get().strip()
        
        if not client_id or not client_secret:
            self.safe_update_ui(self.show_warning_safe, "Missing Credentials", "Please enter Client ID and Client Secret")
            return None
        
        data = {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret
        }
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        
        try:
            response = self.session.post(url, data=data, headers=headers, timeout=10)
            if response.status_code == 200:
                token_data = response.json()
                token = token_data.get("access_token")
                if token:
                    logger.info("Successfully obtained OAuth token")
                    return token
            else:
                logger.error(f"OAuth error {response.status_code}: {response.text}")
                self.safe_update_ui(self.show_error_safe, "OAuth Error", f"Failed to get token: {response.status_code}")
        except Exception as e:
            logger.error(f"OAuth request failed: {e}")
            self.safe_update_ui(self.show_error_safe, "Connection Error", f"Failed to connect: {str(e)}")
        
        return None
    
    def filter_list(self):
        """Filter list based on search term"""
        if not self.root.winfo_exists():
            return
        
        search_term = self.search_var.get().lower()
        
        # Clear and repopulate listbox
        self.tracking_listbox.delete(0, tk.END)
        
        for data in self.shipper_data_list:
            tracking_num = data.get("trackingNumber", "")
            status = data.get("statusByLocale", "Unknown")[:25]
            city = data.get("shipperInformation", {}).get("address", {}).get("city", "Unknown")[:15]
            invoice = data.get("values", [""])[0][:10] if data.get("values") and len(data.get("values", [])) > 0 else ""
            
            display_text = f"{tracking_num} | {status} | {city} | {invoice}"
            
            if not search_term or search_term in display_text.lower():
                self.tracking_listbox.insert(tk.END, display_text)
        
        self.update_list_count_safe()
    
    def display_tracking_info(self, event):
        if not self.shipper_data_list:
            return
        
        selection = self.tracking_listbox.curselection()
        if not selection:
            return
        
        try:
            index = selection[0]
            item_text = self.tracking_listbox.get(index)
            tracking_number = item_text.split(" | ")[0]
            
            # Find matching data
            for data in self.shipper_data_list:
                if data.get("trackingNumber") == tracking_number:
                    self.display_data_details(data)
                    break
        except Exception as e:
            logger.error(f"Error displaying tracking info: {e}")
    
    def display_data_details(self, data):
        """Display formatted tracking details"""
        if not self.root.winfo_exists():
            return
        
        self.info_text.config(state=tk.NORMAL)
        self.info_text.delete(1.0, tk.END)
        
        info = f"{'='*80}\n"
        info += "TRACKING INFORMATION\n"
        info += f"{'='*80}\n\n"
        
        info += f"Tracking Number: {data.get('trackingNumber', 'N/A')}\n"
        info += f"Status: {data.get('statusByLocale', 'N/A')}\n"
        info += f"Description: {data.get('description', 'N/A')}\n"
        info += f"Package Count: {data.get('packageCount', 'N/A')}\n"
        
        # Invoice numbers
        values = data.get("values", [])
        if values:
            info += f"Invoice Numbers: {', '.join(values)}\n"
        
        info += f"\n{'-'*80}\n"
        
        # Shipper info
        shipper = data.get("shipperInformation", {}).get("address", {})
        info += "SHIPPER INFORMATION\n"
        info += f"{'-'*40}\n"
        info += f"City: {shipper.get('city', 'N/A')}\n"
        info += f"State: {shipper.get('stateOrProvinceCode', 'N/A')}\n"
        info += f"Country: {shipper.get('countryCode', 'N/A')} ({shipper.get('countryName', 'N/A')})\n"
        info += f"Residential: {'Yes' if shipper.get('residential') else 'No'}\n\n"
        
        # Recipient info
        recipient = data.get("recipientInformation", {}).get("address", {})
        info += "RECIPIENT INFORMATION\n"
        info += f"{'-'*40}\n"
        info += f"City: {recipient.get('city', 'N/A')}\n"
        info += f"State: {recipient.get('stateOrProvinceCode', 'N/A')}\n"
        info += f"Country: {recipient.get('countryCode', 'N/A')} ({recipient.get('countryName', 'N/A')})\n"
        info += f"Residential: {'Yes' if recipient.get('residential') else 'No'}\n\n"
        
        # JSON preview
        info += f"{'='*80}\n"
        info += "JSON DATA\n"
        info += f"{'='*80}\n"
        info += json.dumps(data, indent=2, ensure_ascii=False)
        
        self.info_text.insert(tk.END, info)
        self.info_text.config(state=tk.DISABLED)
        self.details_status.config(text=f"Showing: {data.get('trackingNumber')}")
    
    # Safe UI update methods
    def update_progress_safe(self, value):
        if self.root.winfo_exists():
            self.progress_var.set(value)
            self.percentage_label.config(text=f"{int(value)}%")
    
    def update_status_safe(self, text, color="black"):
        if self.root.winfo_exists():
            self.progress_label.config(text=text, fg=color)
            self.status_bar.config(text=f"Instance: {self.instance_id} | {text}")
    
    def update_input_status(self, text, color="black"):
        if self.root.winfo_exists():
            self.input_status_label.config(text=text, fg=color)
    
    def update_stats_safe(self, processed, total):
        if self.root.winfo_exists():
            self.stats_label.config(
                text=f"Processed: {processed:,}/{total:,} | "
                     f"Success: {len(self.shipper_data_list):,} | "
                     f"Remaining: {total - processed:,}"
            )
    
    def update_performance_safe(self, text):
        if self.root.winfo_exists():
            self.performance_label.config(text=text)
    
    def update_list_count_safe(self):
        if self.root.winfo_exists():
            count = self.tracking_listbox.size()
            self.list_count_label.config(text=f"({count} tracked)")
    
    def update_list_count_selected(self, count):
        if self.root.winfo_exists():
            self.list_count_label.config(text=f"({count:,} selected)")
    
    def clear_listbox_safe(self):
        if self.root.winfo_exists():
            self.tracking_listbox.delete(0, tk.END)
            self.update_list_count_safe()
    
    def clear_details_safe(self):
        if self.root.winfo_exists():
            self.info_text.config(state=tk.NORMAL)
            self.info_text.delete(1.0, tk.END)
            self.info_text.config(state=tk.DISABLED)
            self.details_status.config(text="Select a tracking number")
    
    def add_to_listbox_safe(self, text):
        if self.root.winfo_exists():
            self.tracking_listbox.insert(tk.END, text)
            self.update_list_count_safe()
    
    def enable_text_widget(self, enable=True):
        if self.root.winfo_exists():
            state = tk.NORMAL if enable else tk.DISABLED
            self.info_text.config(state=state)
    
    def show_error_safe(self, title, message):
        if self.root.winfo_exists():
            messagebox.showerror(title, message)
    
    def show_warning_safe(self, title, message):
        if self.root.winfo_exists():
            messagebox.showwarning(title, message)
    
    def enable_buttons_after_stop(self):
        if not self.root.winfo_exists():
            return
            
        self.start_button.config(state=tk.NORMAL if self.selected_tracking_numbers else tk.DISABLED)
        self.save_button.config(state=tk.NORMAL if self.shipper_data_list else tk.DISABLED)
        self.stop_button.config(state=tk.DISABLED)
        self.browse_btn.config(state=tk.NORMAL)
        self.clear_list_btn.config(state=tk.NORMAL)
    
    def save_as_json(self):
        if not self.shipper_data_list:
            messagebox.showwarning("No Data", "No tracking data to save. Please run tracking first.")
            return
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_filename = f"fedex_tracking_{timestamp}_{len(self.shipper_data_list)}_packages.json"
        
        file_path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[
                ("JSON files", "*.json"),
                ("All files", "*.*")
            ],
            initialfile=default_filename
        )
        
        if file_path:
            try:
                data_to_save = {
                    "metadata": {
                        "export_date": datetime.now().isoformat(),
                        "total_tracked": len(self.shipper_data_list),
                        "processing_time": time.time() - self.start_time if self.start_time else 0,
                        "source_file": self.current_file or "Manual range input"
                    },
                    "packages": self.shipper_data_list
                }
                
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(data_to_save, f, indent=2, ensure_ascii=False)
                
                messagebox.showinfo("Save Successful", 
                                  f"Successfully saved {len(self.shipper_data_list):,} packages to:\n{file_path}")
                
            except Exception as e:
                logger.error(f"Save error: {e}")
                messagebox.showerror("Save Error", f"Failed to save file: {str(e)}")
    
    def on_closing(self):
        """Clean shutdown"""
        self.is_tracking = False
        if self.executor:
            self.executor.shutdown(wait=False)
        if self.session:
            self.session.close()
        self.root.destroy()

def main():
    # Set DPI awareness for better scaling on Windows
    if sys.platform == "win32":
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    
    root = tk.Tk()
    app = FedExTrackerApp(root)
    
    # Handle window closing
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    
    # Center window
    root.update_idletasks()
    width = root.winfo_width()
    height = root.winfo_height()
    x = (root.winfo_screenwidth() // 2) - (width // 2)
    y = (root.winfo_screenheight() // 2) - (height // 2)
    root.geometry(f'{width}x{height}+{x}+{y}')
    
    root.mainloop()

if __name__ == "__main__":
    main()