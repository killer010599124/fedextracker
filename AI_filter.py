import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext, messagebox
import json
import os
import glob
from datetime import datetime
import re
import openai
from typing import List, Dict, Any, Optional
import threading
from queue import Queue
import requests
import httpx
from urllib.parse import urlparse

class FedExTrackingViewer:
    def __init__(self, root, openai_api_key: Optional[str] = None):
        self.root = root
        self.root.title("FedEx Tracking Viewer with AI Filters (GPT)")
        self.root.geometry("1400x800")
        
        self.tracking_data = {}
        self.merged_data = {}
        self.filtered_data = {}
        self.current_filter = None
        self.ai_filter_criteria = None
        
        # Hardcoded proxy for Russia
        self.PROXY_URL = "http://RyyRW8:e2Z6KQ@186.65.123.202:8000"
        print(f"🔗 Using proxy: {self.PROXY_URL}")
        
        # Set proxy environment variables
        os.environ['HTTP_PROXY'] = self.PROXY_URL
        os.environ['HTTPS_PROXY'] = self.PROXY_URL
        
        # OpenAI setup with proxy
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        self.openai_client = None
        self.setup_openai_client_with_proxy()
        
        self.setup_ui()
        
        # Queue for async operations
        self.queue = Queue()
        self.check_queue()
    
    def setup_openai_client_with_proxy(self):
        """Setup OpenAI client with hardcoded proxy"""
        if not self.openai_api_key:
            print("⚠️ No OpenAI API key provided")
            return
        
        try:
            print(f"🔗 Configuring OpenAI client with proxy...")
            
            # Test proxy connection first
            self.test_proxy_connection()
            
            # Create HTTP client with proxy for OpenAI
            proxies = {
                "http://": self.PROXY_URL,
                "https://": self.PROXY_URL,
            }
            
            # Create custom HTTP client with proxy
            http_client = httpx.Client(
                proxies=proxies,
                timeout=30.0
            )
            
            # Initialize OpenAI client with proxy
            self.openai_client = openai.OpenAI(
                api_key=self.openai_api_key,
                http_client=http_client
            )
            
            print("✅ OpenAI client created with proxy")
            
        except Exception as e:
            print(f"❌ Failed to create OpenAI client with proxy: {type(e).__name__}: {str(e)}")
            print("🔄 Trying to create client without proxy...")
            
            # Fallback: try without proxy
            try:
                self.openai_client = openai.OpenAI(api_key=self.openai_api_key)
                print("✅ OpenAI client created (no proxy)")
            except Exception as e2:
                print(f"❌ Failed to create OpenAI client: {type(e2).__name__}: {str(e2)}")
                self.openai_client = None
    
    def test_proxy_connection(self):
        """Test the proxy connection"""
        try:
            print(f"🔗 Testing proxy connection: {self.PROXY_URL}")
            
            # Create a session with proxy
            session = requests.Session()
            session.proxies = {
                'http': self.PROXY_URL,
                'https': self.PROXY_URL
            }
            
            # Test connection
            response = session.get('http://httpbin.org/ip', timeout=10)
            
            if response.status_code == 200:
                ip_info = response.json()
                print(f"✅ Proxy connection successful")
                print(f"📡 Proxy IP: {ip_info.get('origin', 'Unknown')}")
                return True
            else:
                print(f"❌ Proxy test failed: Status {response.status_code}")
                return False
                
        except Exception as e:
            print(f"❌ Proxy test error: {type(e).__name__}: {str(e)}")
            return False
    
    def setup_ui(self):
        # Configure styles
        style = ttk.Style()
        style.configure("Title.TLabel", font=('Arial', 12, 'bold'))
        
        # Main container
        main_container = ttk.Frame(self.root)
        main_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Left panel - Filters and Settings
        left_panel = ttk.Frame(main_container, width=300)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, padx=(0, 10))
        left_panel.pack_propagate(False)
        
        # Upload section
        upload_frame = ttk.LabelFrame(left_panel, text="Data Management", padding=10)
        upload_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Button(upload_frame, text="📁 Upload JSON Files", 
                  command=self.upload_and_merge_files, width=25).pack(pady=5)
        
        # API Settings section
        settings_frame = ttk.LabelFrame(left_panel, text="API Settings", padding=10)
        settings_frame.pack(fill=tk.X, pady=(0, 10))
        
        # API Key
        ttk.Label(settings_frame, text="OpenAI API Key:", 
                 font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(0, 5))
        
        self.api_key_var = tk.StringVar(value=self.openai_api_key or "")
        api_key_entry = ttk.Entry(settings_frame, textvariable=self.api_key_var, 
                                 width=30, show="•")
        api_key_entry.pack(fill=tk.X, pady=(0, 10))
        
        # Proxy status (read-only)
        proxy_status_text = f"🌐 Proxy: {'Enabled' if self.PROXY_URL else 'Disabled'}"
        if self.PROXY_URL:
            # Show masked proxy URL
            masked_url = self.PROXY_URL.replace("e2Z6KQ", "******").replace("RyyRW8", "******")
            proxy_status_text += f"\n{masked_url}"
        
        # proxy_label = ttk.Label(settings_frame, text=proxy_status_text,
        #                        font=('Arial', 9), justify=tk.LEFT)
        # proxy_label.pack(anchor=tk.W, pady=(0, 10))
        
        # Save API key button
        ttk.Button(settings_frame, text="💾 Save API Key", 
                  command=self.save_api_key, width=25).pack(pady=5)
        
        # AI Filter section
        filter_frame = ttk.LabelFrame(left_panel, text="AI Filter (Natural Language)", padding=10)
        filter_frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(filter_frame, text="Type your filter in plain English:", 
                 font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(0, 5))
        
        # Simple Listbox for examples
        examples_frame = ttk.LabelFrame(filter_frame, text="Example Filters", padding=5)
        examples_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        # Create Listbox with scrollbar
        examples_listbox_frame = ttk.Frame(examples_frame)
        examples_listbox_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        
        self.examples_listbox = tk.Listbox(
            examples_listbox_frame,
            font=('Arial', 9),
            height=8,
            selectbackground="lightblue",
            selectmode=tk.SINGLE
        )
        
        scrollbar = ttk.Scrollbar(examples_listbox_frame, orient=tk.VERTICAL, command=self.examples_listbox.yview)
        self.examples_listbox.configure(yscrollcommand=scrollbar.set)
        
        self.examples_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Define examples
        # In the setup_ui method, update the examples list:
        # In the setup_ui method, update the examples list:
        examples = [
    "Show all packages that have multiple count",
    "Show all package with hidden shipper city",
    "Show all package with 2 days shipping or priority",
    "Show all packages that require a signature",
    "Show heavy packages over 15 pounds that require signature",
    "Show heavy packages over 15 pounds",
    "Show residential deliveries only",
    "Show packages going to Texas or California",
    "Show shipments from Las Vegas with multiple items",
    "Show priority overnight shipments to residential addresses",
    "Show international shipments over 5 pounds",
    "Show ground shipping packages under 10 pounds",
    "Show packages in transit requiring signature",
    "Show non-standard packaging shipments that are delivered",
    "Show 2-day shipping packages from Nevada",
    "Show commercial address deliveries with weekday delivery",
    "Show smartpost deliveries or ground home delivery",
    "Show weekday delivery and signature required packages",
    "Show light packages under 3 pounds from commercial shippers",
    "Show packages with ORD order numbers delivered",
    "Show packages out for delivery or in transit",
    "Show heavy packages over 20 lbs that require residential delivery",
    "Show priority shipments to Texas and California",
    "Show international economy and ground shipping combined",
    "Show delivered packages with non-standard packaging or signature",
    "Show packages from Las Vegas to Texas with 2-day shipping"
]
        
        # Add examples to listbox
        for example in examples:
            self.examples_listbox.insert(tk.END, example)
        
        # Bind selection event
        self.examples_listbox.bind('<<ListboxSelect>>', self.on_example_select)
        
        # Filter input
        ttk.Label(filter_frame, text="Your Filter:", 
                 font=('Arial', 9, 'bold')).pack(anchor=tk.W, pady=(10, 5))
        
        self.filter_text = tk.Text(filter_frame, height=4, width=30, 
                                  font=('Arial', 10), wrap=tk.WORD)
        self.filter_text.pack(fill=tk.BOTH, expand=True, pady=5)
        
        # Filter buttons
        btn_frame = ttk.Frame(filter_frame)
        btn_frame.pack(fill=tk.X, pady=(10, 0))
        
        ttk.Button(btn_frame, text="🧠 AI Analyze & Filter", 
                  command=self.analyze_and_filter, width=18).pack(side=tk.LEFT, padx=(0, 5))
        
        ttk.Button(btn_frame, text="🔄 Clear Filter", 
                  command=self.clear_filter, width=15).pack(side=tk.LEFT)
        
        # Right panel - Main display
        right_panel = ttk.Frame(main_container)
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        # Top status bar
        status_bar = ttk.Frame(right_panel)
        status_bar.pack(fill=tk.X, pady=(0, 10))
        
        self.total_label = ttk.Label(status_bar, text="📦 Total: 0 packages", 
                                    font=('Arial', 10, 'bold'))
        self.total_label.pack(side=tk.LEFT, padx=(0, 20))
        
        self.filtered_label = ttk.Label(status_bar, text="🔍 Filtered: 0 packages", 
                                       font=('Arial', 10, 'bold'))
        self.filtered_label.pack(side=tk.LEFT, padx=(0, 20))
        
        self.ai_status = ttk.Label(status_bar, text="🤖 AI: Ready", 
                                  font=('Arial', 10))
        self.ai_status.pack(side=tk.LEFT)
        
        # Proxy status indicator
        proxy_indicator = "🟢" if self.PROXY_URL else "🔴"
        self.proxy_status = ttk.Label(status_bar, text=f"{proxy_indicator} Proxy", 
                                     font=('Arial', 10))
        self.proxy_status.pack(side=tk.LEFT, padx=(20, 0))
        
        # Save button
        ttk.Button(status_bar, text="💾 Save Filtered Data", 
                  command=self.save_filtered_data, width=18).pack(side=tk.RIGHT)
        
        # Notebook for different views
        self.notebook = ttk.Notebook(right_panel)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        
        # Tab 1: Tracking List
        tracking_frame = ttk.Frame(self.notebook)
        self.notebook.add(tracking_frame, text="📋 Tracking List")
        
        # Treeview for packages
        self.tree = ttk.Treeview(tracking_frame, columns=('Tracking', 'Order', 'Destination', 'Weight', 'Service', 'Status'), 
                                show='headings', height=20)
        
        columns = [
            ('Tracking', 150, 'center'),
            ('Order', 120, 'center'),
            ('Destination', 150, 'center'),
            ('Weight', 100, 'center'),
            ('Service', 120, 'center'),
            ('Status', 100, 'center')
        ]
        
        for col, width, anchor in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=width, anchor=anchor)
        
        scrollbar = ttk.Scrollbar(tracking_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.tree.bind('<<TreeviewSelect>>', self.on_package_select)
        
        # Tab 2: JSON View
        json_frame = ttk.Frame(self.notebook)
        self.notebook.add(json_frame, text="📄 JSON Data")
        
        self.json_text = scrolledtext.ScrolledText(json_frame, wrap=tk.NONE, 
                                                  font=('Consolas', 10))
        self.json_text.pack(fill=tk.BOTH, expand=True)
        
        # Tab 3: AI Analysis
        ai_frame = ttk.Frame(self.notebook)
        self.notebook.add(ai_frame, text="🧠 AI Analysis")
        
        self.ai_text = scrolledtext.ScrolledText(ai_frame, wrap=tk.WORD,
                                                font=('Arial', 10))
        self.ai_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Bottom panel for current filter
        bottom_frame = ttk.LabelFrame(right_panel, text="Current Filter Criteria", padding=10)
        bottom_frame.pack(fill=tk.X, pady=(10, 0))
        
        self.filter_criteria_text = tk.Text(bottom_frame, height=3, wrap=tk.WORD,
                                           font=('Arial', 9), state=tk.DISABLED)
        self.filter_criteria_text.pack(fill=tk.BOTH, expand=True)
    
    def on_example_select(self, event):
        """When an example is selected from the listbox"""
        selection = self.examples_listbox.curselection()
        if selection:
            example = self.examples_listbox.get(selection[0])
            self.set_filter_example(example)
    
    def set_filter_example(self, example: str):
        """Set an example filter in the text box"""
        self.filter_text.delete(1.0, tk.END)
        self.filter_text.insert(1.0, example)
    
    def save_api_key(self):
        """Save API key and reconfigure OpenAI client with proxy"""
        api_key = self.api_key_var.get().strip()
        
        if not api_key:
            messagebox.showwarning("Warning", "Please enter an OpenAI API key")
            return
        
        if api_key != self.openai_api_key:
            self.openai_api_key = api_key
            print(f"💾 API key updated: {api_key[:10]}...")
            
            # Reconfigure OpenAI client with new API key and proxy
            self.setup_openai_client_with_proxy()
            
            if self.openai_client:
                messagebox.showinfo("Success", "API Key saved and OpenAI client configured!")
            else:
                messagebox.showerror("Error", "Failed to configure OpenAI client with proxy")
    
    def upload_and_merge_files(self):
        """Upload multiple JSON files and merge them automatically"""
        files = filedialog.askopenfilenames(
            title="Select FedEx JSON files",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        
        if not files:
            return
        
        # Clear previous data
        self.tracking_data.clear()
        self.merged_data.clear()
        self.filtered_data.clear()
        self.current_filter = None
        self.ai_filter_criteria = None
        
        self.tree.delete(*self.tree.get_children())
        self.json_text.delete(1.0, tk.END)
        self.ai_text.delete(1.0, tk.END)
        self.update_filter_criteria("")
        
        # Load and merge files
        total_packages = 0
        all_packages = []
        
        self.ai_status.config(text="📥 Loading files...")
        
        for file_path in files:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                packages = self.extract_packages(data)
                
                for package in packages:
                    tracking_num = package.get('trackingNumber')
                    if tracking_num and tracking_num not in self.tracking_data:
                        self.tracking_data[tracking_num] = package
                        all_packages.append(package)
                        total_packages += 1
                        
            except Exception as e:
                self.ai_status.config(text=f"⚠️ Error loading {os.path.basename(file_path)}")
                continue
        
        if total_packages == 0:
            self.ai_status.config(text="❌ No valid packages found")
            return
        
        # Create merged data
        self.merged_data = {
            "metadata": {
                "merge_date": datetime.now().isoformat(),
                "total_tracked": total_packages,
                "source_files": [os.path.basename(f) for f in files],
                "files_count": len(files)
            },
            "packages": all_packages
        }
        
        # Update UI
        self.update_tracking_tree(self.tracking_data)
        self.display_merged_json()
        self.update_counters()
        
        # Auto-save
        self.auto_save_merged_file()
        
        self.ai_status.config(text=f"✅ Loaded {total_packages} packages from {len(files)} files")
        
        # Auto-analyze the data
        self.auto_analyze_data()
    
    def extract_packages(self, data):
        """Extract packages from JSON data"""
        packages = []
        
        if isinstance(data, dict) and 'packages' in data:
            packages = data['packages']
        elif isinstance(data, list):
            packages = data
        elif isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, list) and len(value) > 0:
                    if isinstance(value[0], dict) and 'trackingNumber' in value[0]:
                        packages.extend(value)
                        break
        
        return packages if isinstance(packages, list) else []
    
    def update_tracking_tree(self, data_dict):
        """Update the treeview with package data"""
        self.tree.delete(*self.tree.get_children())
        
        if not data_dict:
            return
        
        # Sort by tracking number
        sorted_packages = sorted(data_dict.values(), 
                                key=lambda x: x.get('trackingNumber', ''))
        
        for package in sorted_packages:
            tracking = package.get('trackingNumber', 'N/A')
            
            # Order ID
            order_id = package.get('values', ['N/A'])[0] if package.get('values') else 'N/A'
            
            # Destination
            recipient = package.get('recipientInformation', {})
            city = state = "N/A"
            if isinstance(recipient, dict):
                address = recipient.get('address', {})
                if isinstance(address, dict):
                    city = address.get('city', 'N/A')
                    state = address.get('stateOrProvinceCode', 'N/A')
            destination = f"{city}, {state}"
            
            # Weight
            weight = "N/A"
            weight_data = package.get('weight', [])
            if isinstance(weight_data, list):
                for w in weight_data:
                    if isinstance(w, dict) and w.get('unit') == 'LB':
                        weight = f"{w.get('value', 'N/A')} LB"
                        break
            
            # Service
            service = "N/A"
            service_detail = package.get('serviceDetail', {})
            if isinstance(service_detail, dict):
                service = service_detail.get('description', 'N/A')
            
            # Status
            status = package.get('statusByLocale', 'N/A')
            
            # Insert into tree
            self.tree.insert('', 'end', iid=tracking,
                           values=(tracking, order_id, destination, weight, service, status))
    
    def display_merged_json(self):
        """Display the complete merged JSON"""
        self.json_text.delete(1.0, tk.END)
        
        if not self.merged_data:
            self.json_text.insert(1.0, "No data to display")
            return
        
        formatted_json = json.dumps(self.merged_data, indent=2)
        self.json_text.insert(1.0, formatted_json)
    
    def update_counters(self):
        """Update the counter labels"""
        total_count = len(self.tracking_data)
        
        if self.filtered_data:
            filtered_count = len(self.filtered_data)
            self.filtered_label.config(text=f"🔍 Filtered: {filtered_count} packages", 
                                      foreground="blue")
        else:
            self.filtered_label.config(text=f"📦 Showing: {total_count} packages",
                                      foreground="black")
        
        self.total_label.config(text=f"📦 Total: {total_count} packages")
    
    def analyze_and_filter(self):
        """Analyze natural language filter using OpenAI"""
        filter_text = self.filter_text.get(1.0, tk.END).strip()
        
        if not filter_text:
            messagebox.showinfo("No Filter", "Please enter a filter command")
            return
        
        if not self.tracking_data:
            messagebox.showinfo("No Data", "Please upload files first")
            return
        
        if not self.openai_client:
            messagebox.showwarning("API Key Required", 
                                 "Please enter your OpenAI API key first.")
            return
        
        print(f"\n{'='*60}")
        print(f"🔗 Using proxy for AI request: {self.PROXY_URL}")
        
        self.current_filter = filter_text
        self.ai_status.config(text="🧠 AI is thinking...")
        
        # Run AI analysis in a separate thread
        threading.Thread(target=self.process_ai_filter, 
                        args=(filter_text,), daemon=True).start()
    
    def process_ai_filter(self, filter_text: str):
        """Process filter using OpenAI (runs in background thread)"""
        try:
            print(f"\n{'='*60}")
            print(f"🤖 Starting AI filter processing")
            print(f"📝 Filter text: {filter_text}")
            print(f"🔗 Proxy: {self.PROXY_URL}")
            
            # Step 1: Analyze the filter and create criteria
            print("🔍 Analyzing filter with GPT...")
            criteria = self.analyze_filter_with_gpt(filter_text)
            
            # Put result in queue for main thread
            self.queue.put(("criteria", criteria))
            print("✅ Criteria generated and queued")
            
            # Step 2: Apply the criteria
            print("🎯 Applying criteria to packages...")
            filtered_packages = self.apply_ai_criteria(criteria)
            
            # Put filtered data in queue
            self.queue.put(("filtered", filtered_packages))
            print(f"✅ Found {len(filtered_packages)} matching packages")
            print(f"{'='*60}\n")
            
        except openai.APIConnectionError as e:
            error_msg = f"Connection error. Proxy: {self.PROXY_URL}\nDetails: {str(e)}"
            print(f"❌ Connection error: {error_msg}")
            self.queue.put(("error", error_msg))
            
        except openai.RateLimitError as e:
            error_msg = f"Rate limit exceeded. Please try again later.\nDetails: {str(e)}"
            print(f"❌ Rate limit error: {error_msg}")
            self.queue.put(("error", error_msg))
            
        except Exception as e:
            error_msg = f"AI processing failed: {type(e).__name__}: {str(e)}"
            print(f"❌ Unexpected error: {error_msg}")
            self.queue.put(("error", error_msg))
 
    def get_nested_value(self, obj: Dict, path: str) -> Any:
        """Get value from nested dictionary using dot notation"""
        if not path:
            return None
        
        # Handle array notation
        if '[0]' in path:
            base_path, rest = path.split('[0]', 1)
            rest = rest.lstrip('.')
            
            # Get the array
            current = obj
            for key in base_path.split('.'):
                if key:
                    current = current.get(key, {}) if isinstance(current, dict) else None
                    if current is None:
                        return None
            
            # Get first element if it's an array
            if isinstance(current, list) and len(current) > 0:
                if rest:
                    # Continue with the first element
                    return self.get_nested_value(current[0], rest)
                else:
                    return current[0]
            else:
                return None
        
        # Handle array wildcard notation
        if '[]' in path:
            # This is handled specially in evaluate_field
            return None
        
        # Regular dot notation
        keys = path.split('.')
        current = obj
        
        for key in keys:
            if isinstance(current, dict):
                current = current.get(key)
            elif isinstance(current, list) and len(current) > 0 and isinstance(current[0], dict):
                # Try first element of array
                current = current[0].get(key) if key in current[0] else None
            else:
                return None
            
            if current is None:
                break
        
        return current
    
    def check_queue(self):
        """Check for results from background threads"""
        try:
            while True:
                msg_type, data = self.queue.get_nowait()
                
                print(f"\n📥 DEBUG: Processing queue message - Type: {msg_type}")
                
                if msg_type == "criteria":
                    print(f"📋 DEBUG: Received AI filter criteria")
                    self.ai_filter_criteria = data
                    self.show_ai_analysis(data)
                    
                elif msg_type == "filtered":
                    print(f"✅ DEBUG: Received filtered data - {len(data)} packages")
                    self.filtered_data = data
                    self.update_tracking_tree(data)
                    self.update_counters()
                    self.ai_status.config(text=f"✅ Found {len(data)} packages")
                    
                elif msg_type == "error":
                    print(f"❌ DEBUG: Received error from background thread: {data}")
                    self.ai_status.config(text=f"❌ Error: {data}")
                    messagebox.showerror("AI Error", f"Error processing filter: {data}")
                    
                elif msg_type == "auto_analysis":
                    print(f"🧠 DEBUG: Received auto-analysis results")
                    self.ai_text.delete(1.0, tk.END)
                    self.ai_text.insert(1.0, f"🤖 AUTO-ANALYSIS RESULTS:\n{'='*50}\n\n{data}")
                    self.ai_status.config(text="🤖 Auto-analysis completed")
                    
                elif msg_type == "auto_analysis_error":
                    print(f"⚠️ DEBUG: Auto-analysis failed: {data}")
                    self.ai_status.config(text=f"⚠️ Auto-analysis failed: {data}")
                    
        except:
            # Empty queue
            pass
        
        self.root.after(100, self.check_queue)
    
    def auto_analyze_data(self):
        """Automatically analyze the loaded data with AI"""
        print("\n" + "="*60)
        print("🔍 DEBUG: Starting auto_analyze_data()")
        print(f"🔍 DEBUG: openai_client exists: {self.openai_client is not None}")
        print(f"🔍 DEBUG: tracking_data count: {len(self.tracking_data)}")
        print(f"🔍 DEBUG: Using proxy: {self.PROXY_URL}")
        
        if not self.openai_client:
            print("❌ DEBUG: OpenAI client not initialized. Skipping auto-analysis.")
            print("💡 DEBUG: Make sure API key is entered and saved.")
            return
        
        if not self.tracking_data:
            print("❌ DEBUG: No tracking data loaded. Skipping auto-analysis.")
            return
        
        print("✅ DEBUG: Conditions met. Starting auto-analysis in background thread...")
        print("="*60 + "\n")
        
        # Run auto-analysis in background
        threading.Thread(target=self.perform_auto_analysis, daemon=True).start()
    
    def perform_auto_analysis(self):
        """Perform automatic data analysis"""
        print("\n" + "="*60)
        print("🧠 DEBUG: Starting perform_auto_analysis() in background thread")
        print(f"🔗 DEBUG: Using proxy: {self.PROXY_URL}")
        
        try:
            # Sample some packages for analysis
            sample_packages = list(self.tracking_data.values())[:5]
            print(f"🔍 DEBUG: Sampled {len(sample_packages)} packages for analysis")
            
            sample_json = json.dumps(sample_packages, indent=2)
            print(f"📏 DEBUG: Sample data size: {len(sample_json)} characters")
            
            prompt = f"""Analyze this FedEx package data and provide insights:
            
            Data sample:
            {sample_json[:2000]}... (truncated)
            
            Provide a summary of:
            1. Common shipping patterns
            2. Notable characteristics
            3. Data quality issues
            4. Suggestions for useful filters"""
            
            print("🤖 DEBUG: Sending request to OpenAI API...")
            print(f"🤖 DEBUG: Using model: gpt-3.5-turbo")
            
            response = self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a logistics data analyst."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.5
            )
            
            print("✅ DEBUG: Received response from OpenAI API")
            print(f"📊 DEBUG: Response tokens used: {response.usage.total_tokens if response.usage else 'N/A'}")
            
            analysis = response.choices[0].message.content
            print(f"📝 DEBUG: Analysis length: {len(analysis)} characters")
            
            # Put analysis in queue for main thread
            self.queue.put(("auto_analysis", analysis))
            print("📨 DEBUG: Analysis placed in queue for main thread")
            
        except Exception as e:
            print(f"❌ DEBUG: Error in auto-analysis: {type(e).__name__}: {str(e)}")
            print(f"❌ DEBUG: Full error traceback:", exc_info=True)
            
            # Put error in queue
            self.queue.put(("auto_analysis_error", str(e)))
        
        print("🏁 DEBUG: Background auto-analysis thread completed")
        print("="*60 + "\n")
    
    def show_ai_analysis(self, criteria: Dict):
        """Display AI analysis results"""
        self.ai_text.delete(1.0, tk.END)
        
        analysis = "🤖 AI ANALYSIS RESULTS\n"
        analysis += "=" * 50 + "\n\n"
        
        analysis += f"📝 Original Query: {criteria.get('original_query', 'N/A')}\n\n"
        analysis += f"💭 Interpretation: {criteria.get('interpretation', 'N/A')}\n\n"
        
        analysis += "🎯 Filter Criteria:\n"
        filters = criteria.get('criteria', {}).get('field_filters', [])
        for i, filter_rule in enumerate(filters, 1):
            analysis += f"  {i}. {filter_rule.get('field', 'N/A')} "
            analysis += f"{filter_rule.get('operator', 'N/A')} "
            analysis += f"'{filter_rule.get('value', 'N/A')}'\n"
        
        if not filters:
            analysis += "  (General text search)\n"
        
        analysis += f"\n📊 Confidence: {criteria.get('confidence', 0) * 100:.1f}%\n"
        
        self.ai_text.insert(1.0, analysis)
        
        # Update filter criteria display
        criteria_text = f"Query: {criteria.get('original_query', 'N/A')}\n"
        criteria_text += f"Interpretation: {criteria.get('interpretation', 'N/A')}"
        self.update_filter_criteria(criteria_text)
    
    def update_filter_criteria(self, text: str):
        """Update the filter criteria display"""
        self.filter_criteria_text.config(state=tk.NORMAL)
        self.filter_criteria_text.delete(1.0, tk.END)
        self.filter_criteria_text.insert(1.0, text)
        self.filter_criteria_text.config(state=tk.DISABLED)
    
    def on_package_select(self, event):
        """When a package is selected in the treeview"""
        selection = self.tree.selection()
        if not selection:
            return
        
        tracking_num = selection[0]
        
        # Get package from appropriate source
        if self.filtered_data:
            package = self.filtered_data.get(tracking_num)
        else:
            package = self.tracking_data.get(tracking_num)
        
        if package:
            self.display_package_json(package)
    
    def display_package_json(self, package: Dict):
        """Display JSON for a single package"""
        self.json_text.delete(1.0, tk.END)
        
        formatted_json = json.dumps(package, indent=2)
        self.json_text.insert(1.0, formatted_json)
        
        # Switch to JSON tab
        self.notebook.select(1)  # Index of JSON tab
    
    def clear_filter(self):
        """Clear the current filter"""
        self.filtered_data.clear()
        self.current_filter = None
        self.ai_filter_criteria = None
        
        self.filter_text.delete(1.0, tk.END)
        self.update_tracking_tree(self.tracking_data)
        self.update_counters()
        self.ai_text.delete(1.0, tk.END)
        self.update_filter_criteria("No filter applied")
        self.ai_status.config(text="🤖 Ready")
        
        # Clear listbox selection
        self.examples_listbox.selection_clear(0, tk.END)
    
    def save_filtered_data(self):
        """Save filtered data as JSON file"""
        if not self.filtered_data:
            messagebox.showinfo("No Data", "No filtered data to save. Apply a filter first.")
            return
        
        # Prepare data for saving
        filtered_packages = list(self.filtered_data.values())
        
        save_data = {
            "metadata": {
                "save_date": datetime.now().isoformat(),
                "original_filter": self.current_filter or "All packages",
                "ai_interpretation": self.ai_filter_criteria.get('interpretation', 'N/A') if self.ai_filter_criteria else 'N/A',
                "total_filtered": len(filtered_packages),
                "total_original": len(self.tracking_data),
                "filter_criteria": self.ai_filter_criteria.get('criteria', {}) if self.ai_filter_criteria else {}
            },
            "packages": filtered_packages
        }
        
        # Generate filename
        if self.current_filter:
            # Create safe filename
            safe_name = re.sub(r'[^\w\s-]', '', self.current_filter[:50])
            safe_name = re.sub(r'[-\s]+', '_', safe_name)
            filter_name = safe_name.lower()
        else:
            filter_name = "all_packages"
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_filename = f"fedex_ai_filtered_{filter_name}_{timestamp}.json"
        
        save_path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialfile=default_filename
        )
        
        if save_path:
            try:
                with open(save_path, 'w', encoding='utf-8') as f:
                    json.dump(save_data, f, indent=2)
                
                messagebox.showinfo("Success", 
                                  f"✅ Saved {len(filtered_packages)} filtered packages\n"
                                  f"📁 File: {os.path.basename(save_path)}")
                
                self.ai_status.config(text=f"💾 Saved to {os.path.basename(save_path)}")
                
            except Exception as e:
                messagebox.showerror("Error", f"❌ Error saving file: {str(e)}")
    
    def auto_save_merged_file(self):
        """Automatically save the merged file"""
        if not self.merged_data:
            return
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_filename = f"fedex_merged_{timestamp}.json"
        
        save_dir = os.path.expanduser("~/Desktop/FedEx_Data")
        os.makedirs(save_dir, exist_ok=True)
        
        save_path = os.path.join(save_dir, default_filename)
        
        try:
            with open(save_path, 'w', encoding='utf-8') as f:
                json.dump(self.merged_data, f, indent=2)
            
            self.ai_status.config(text=f"{self.ai_status.cget('text')} | 💾 Auto-saved merged data")
            
        except Exception:
            pass
    
    def analyze_filter_with_gpt(self, filter_text: str) -> Dict:
        """Use OpenAI to analyze natural language filter"""
        
        # Create system prompt for analysis based on EXACT JSON structure
        system_prompt = """You are a FedEx package data analysis assistant. 
        Analyze the user's natural language filter and create specific criteria for filtering FedEx package data.

        Return a JSON object with the following structure:
        {
            "original_query": "the original user query",
            "interpretation": "your interpretation of what the user wants",
            "criteria": {
                "field_filters": [
                    {"field": "field_path", "operator": "equals/contains/greater_than/less_than/exists/not_equals/not_exists", "value": "target_value"}
                ],
                "logical_operators": ["AND", "OR"],
                "special_conditions": ["description of any special logic"]
            },
            "confidence": 0.95,
            "suggested_alternative_queries": ["alternative ways to phrase this"]
        }

        CRITICAL: You MUST use EXACT field paths from the ACTUAL JSON structure below:

        ----------------------------
        ACTUAL JSON FIELD PATHS:
        ----------------------------
        
        ROOT LEVEL FIELDS (may be missing in some packages):
        - trackingNumber (string): e.g., "394494442151"
        - values (array): Usually contains order ID like ["ORD-6539346"] or ["No"] or []
        - statusByLocale (string): "Delivered", "On the way", "Out for delivery", "Label created"
        - description (string): Detailed status like "Delivered", "Arrived at FedEx location", etc.
        - shipperCity (string): **MAY BE MISSING OR EMPTY** - e.g., "Las Vegas", "Oklahoma City" or ""
        - packageCount (string): Number of packages as string, e.g., "1", "2"
        - timestamp (string): ISO timestamp

        NESTED OBJECTS (access with dot notation):
        
        SHIPPER INFORMATION:
        - shipperInformation.address.city (string): Shipper city from address - ALWAYS PRESENT
        - shipperInformation.address.stateOrProvinceCode (string): Shipper state code
        - shipperInformation.address.countryCode (string): Shipper country code
        - shipperInformation.address.residential (boolean): Usually false for shipper
        - shipperInformation.address.countryName (string): Shipper country name

        RECIPIENT INFORMATION:
        - recipientInformation.address.city (string): Recipient city (uppercase in your data)
        - recipientInformation.address.stateOrProvinceCode (string): Recipient state code
        - recipientInformation.address.countryCode (string): Recipient country code
        - recipientInformation.address.residential (boolean): false for commercial, true for residential
        - recipientInformation.address.countryName (string): Recipient country name

        WEIGHT INFORMATION (CRITICAL: This is an ARRAY):
        - weight (array): Contains 2 objects with LB and KG values
        Example: [{"value": "25.0", "unit": "LB"}, {"value": "11.34", "unit": "KG"}]
        For weight filtering: ALWAYS check objects where unit = "LB" and use float comparison


        "SPECIAL HANDLINGS (array of objects - may be empty []):
        - specialHandlings[].type (string): Types in your data:
        * \"DELIVER_WEEKDAY\" = Deliver Weekday
        * \"RESIDENTIAL_DELIVERY\" = Residential Delivery  
        * \"DIRECT_SIGNATURE_REQUIRED\" = Direct Signature Required (THIS IS WHAT TO LOOK FOR)
        * \"NON_STANDARD_CONTAINER\" = Non Standard Packaging
        - specialHandlings[].description (string): Human readable description
        - specialHandlings[].paymentType (string): Usually \"OTHER\"

        IMPORTANT: For signature queries, look for \"DIRECT_SIGNATURE_REQUIRED\" type in specialHandlings[]."

        SERVICE DETAILS:
        - serviceDetail.type (string): Service types in your data:
        * "FEDEX_2_DAY" = FedEx 2Day (2-day shipping)
        * "PRIORITY_OVERNIGHT" = FedEx Priority Overnight (priority shipping)
        * "SMART_POST" = FedEx SmartPost
        * "INTERNATIONAL_PRIORITY_DISTRIBUTION" = FedEx International Priority
        * "INTERNATIONAL_ECONOMY" = FedEx International Economy
        * "FEDEX_PRIORITY_EXPRESS" = FedEx Priority Express
        * "STANDARD_OVERNIGHT" = FedEx Standard Overnight
        * "GROUND_HOME_DELIVERY" = FedEx Home Delivery
        * "FEDEX_GROUND" = FedEx Ground
        - serviceDetail.description (string): Full service name
        - serviceDetail.shortDescription (string): Code like "P-2", "P-1", "SP"

        ----------------------------
        NATURAL LANGUAGE LOGIC DETECTION:
        ----------------------------
        
        IMPLICIT AND (multiple conditions must ALL be true):
        - "heavy packages delivered to Texas" → weight > 15 AND state = "TX"
        - "priority shipping to residential addresses" → service contains "PRIORITY" AND residential = true
        - "international shipments over 5 pounds" → service contains "INTERNATIONAL" AND weight > 5
        - "packages from Las Vegas with multiple items" → city = "Las Vegas" AND packageCount > 1
        
        IMPLICIT OR (any condition can be true):
        - "priority or overnight shipping" → service contains "PRIORITY" OR service contains "OVERNIGHT"
        - "Texas or California" → state = "TX" OR state = "CA"
        - "delivered or in transit" → status = "Delivered" OR status = "On the way"
        - "2 day or priority shipping" → service = "FEDEX_2_DAY" OR service contains "PRIORITY"
        
        KEYWORDS FOR AND LOGIC (implicit):
        - "that", "which", "with", "and", "also", "both", "plus"
        Example: "packages that require signature" → AND logic
        
        KEYWORDS FOR OR LOGIC (explicit or implicit):
        - "or", "either", "/", "|"
        Example: "priority or express" → OR logic
        
        MIXED LOGIC:
        - "priority shipping to Texas or California" → service contains "PRIORITY" AND (state = "TX" OR state = "CA")
        - "heavy packages delivered or in transit" → weight > 15 AND (status = "Delivered" OR status = "On the way")

        ----------------------------
        SPECIFIC QUERY EXAMPLES:
        ----------------------------
        1. "Show heavy packages over 15 pounds" → 
        field_filters: [{"field": "weight_lb", "operator": "greater_than", "value": "15"}]
        
        2. "Packages delivered to Texas or California" → 
        field_filters: [
            {"field": "recipientInformation.address.stateOrProvinceCode", "operator": "equals", "value": "TX"},
            {"field": "recipientInformation.address.stateOrProvinceCode", "operator": "equals", "value": "CA"}
        ],
        logical_operators: ["OR"]
        
        3. "Heavy packages that require signature" → 
        field_filters: [
            {"field": "weight_lb", "operator": "greater_than", "value": "15"},
            {"field": "specialHandlings[].type", "operator": "contains", "value": "SIGNATURE"}
        ],
        logical_operators: ["AND"]
        
        4. "Priority shipping to residential addresses" → 
        field_filters: [
            {"field": "serviceDetail.type", "operator": "contains", "value": "PRIORITY"},
            {"field": "recipientInformation.address.residential", "operator": "equals", "value": "true"}
        ],
        logical_operators: ["AND"]
        
        5. "International shipments over 5 pounds" → 
        field_filters: [
            {"field": "serviceDetail.type", "operator": "contains", "value": "INTERNATIONAL"},
            {"field": "weight_lb", "operator": "greater_than", "value": "5"}
        ],
        logical_operators: ["AND"]

        Return valid JSON only. Detect logical operators from natural language.
        """
        
        try:
            print(f"🤖 Sending request to OpenAI API...")
            
            response = self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Filter: {filter_text}"}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            print(f"✅ Received response from OpenAI API")
            
            criteria = json.loads(response.choices[0].message.content)
            
            # Validate and clean up the criteria
            criteria = self.validate_criteria(criteria)
            
            return criteria
            
        except Exception as e:
            print(f"❌ GPT analysis failed: {type(e).__name__}: {str(e)}")
            # Fallback to basic parsing with natural language logic detection
            return self.parse_filter_with_natural_logic(filter_text)

    def parse_filter_with_natural_logic(self, filter_text: str) -> Dict:
        """Parse filter with natural language logic detection"""
        filter_lower = filter_text.lower()
        
        criteria = {
            "original_query": filter_text,
            "interpretation": "Basic parsing with natural language logic detection",
            "criteria": {
                "field_filters": [],
                "logical_operators": ["AND"],  # Default to AND
                "special_conditions": []
            },
            "confidence": 0.7
        }
        
        # Detect logical operators from natural language
        has_explicit_or = any(word in filter_lower for word in [" or ", "/", "|", "either"])
        has_explicit_and = any(word in filter_lower for word in [" and ", " & ", "plus", "also"])
        
        # Implicit AND detection: multiple conditions without "or"
        words = filter_lower.split()
        condition_count = sum(1 for word in words if word in [
            "heavy", "light", "over", "under", "pounds", "lbs",
            "delivered", "transit", "pending", "out",
            "priority", "express", "ground", "2-day", "overnight",
            "texas", "california", "nevada", "vegas",
            "signature", "residential", "commercial", "weekday",
            "international", "smartpost", "multiple", "single"
        ])
        
        # Set logical operators based on detection
        if has_explicit_or:
            criteria["criteria"]["logical_operators"] = ["OR"]
        elif condition_count > 1 and not has_explicit_or:
            # Multiple conditions without "or" implies AND
            criteria["criteria"]["logical_operators"] = ["AND"]
        
        # Extract numeric values for weight comparisons
        import re
        numbers = re.findall(r'\d+\.?\d*', filter_lower)
        
        # Define all possible conditions with their triggers
        conditions = []
        
        # Weight conditions
        if any(word in filter_lower for word in ["heavy", "over", "above", "more than"]):
            value = numbers[0] if numbers else "15"
            conditions.append({"field": "weight_lb", "operator": "greater_than", "value": value})
        
        if any(word in filter_lower for word in ["light", "under", "below", "less than"]):
            value = numbers[0] if numbers else "5"
            conditions.append({"field": "weight_lb", "operator": "less_than", "value": value})
        
        if "between" in filter_lower and len(numbers) >= 2:
            conditions.append({"field": "weight_lb", "operator": "between", "value": f"{numbers[0]} and {numbers[1]}"})
        
        # Location conditions
        if "texas" in filter_lower or "tx" in filter_lower:
            conditions.append({"field": "recipientInformation.address.stateOrProvinceCode", "operator": "equals", "value": "TX"})
        
        if "california" in filter_lower or "ca" in filter_lower:
            conditions.append({"field": "recipientInformation.address.stateOrProvinceCode", "operator": "equals", "value": "CA"})
        
        if "nevada" in filter_lower or "nv" in filter_lower:
            conditions.append({"field": "recipientInformation.address.stateOrProvinceCode", "operator": "equals", "value": "NV"})
        
        if "georgia" in filter_lower or "ga" in filter_lower:
            conditions.append({"field": "recipientInformation.address.stateOrProvinceCode", "operator": "equals", "value": "GA"})
        
        # Shipper conditions
        if "las vegas" in filter_lower or "vegas" in filter_lower:
            conditions.append({"field": "shipperInformation.address.city", "operator": "equals", "value": "Las Vegas"})
        
        if "hidden shipper" in filter_lower or "missing shipper" in filter_lower:
            conditions.append({"field": "shipperCity", "operator": "not_exists", "value": ""})
        
        # Status conditions
        if "delivered" in filter_lower:
            conditions.append({"field": "statusByLocale", "operator": "equals", "value": "Delivered"})
        
        if any(word in filter_lower for word in ["transit", "on the way", "in transit"]):
            conditions.append({"field": "statusByLocale", "operator": "equals", "value": "On the way"})
        
        if any(word in filter_lower for word in ["pending", "label created"]):
            conditions.append({"field": "statusByLocale", "operator": "equals", "value": "Label created"})
        
        if "out for delivery" in filter_lower:
            conditions.append({"field": "statusByLocale", "operator": "equals", "value": "Out for delivery"})
        
        # Service conditions
        if "priority" in filter_lower:
            conditions.append({"field": "serviceDetail.type", "operator": "contains", "value": "PRIORITY"})
        
        if "2-day" in filter_lower or "2 day" in filter_lower or "two day" in filter_lower:
            conditions.append({"field": "serviceDetail.type", "operator": "equals", "value": "FEDEX_2_DAY"})
        
        if "express" in filter_lower:
            conditions.append({"field": "serviceDetail.type", "operator": "contains", "value": "EXPRESS"})
        
        if "ground" in filter_lower:
            conditions.append({"field": "serviceDetail.type", "operator": "contains", "value": "GROUND"})
        
        if "international" in filter_lower:
            conditions.append({"field": "serviceDetail.type", "operator": "contains", "value": "INTERNATIONAL"})
        
        if "smartpost" in filter_lower or "smart post" in filter_lower:
            conditions.append({"field": "serviceDetail.type", "operator": "equals", "value": "SMART_POST"})
        
        if "overnight" in filter_lower:
            conditions.append({"field": "serviceDetail.type", "operator": "contains", "value": "OVERNIGHT"})
        
        # Special handling conditions

        if "signature" in filter_lower or "sign" in filter_lower or "signatures" in filter_lower:
            # Use exact match for DIRECT_SIGNATURE_REQUIRED
            conditions.append({"field": "specialHandlings[].type", "operator": "equals", "value": "DIRECT_SIGNATURE_REQUIRED"})
        
        if "residential" in filter_lower:
            conditions.append({"field": "specialHandlings[].type", "operator": "contains", "value": "RESIDENTIAL"})
        
        if "weekday" in filter_lower:
            conditions.append({"field": "specialHandlings[].type", "operator": "contains", "value": "WEEKDAY"})
        
        if "non-standard" in filter_lower or "non standard" in filter_lower:
            conditions.append({"field": "specialHandlings[].type", "operator": "contains", "value": "NON_STANDARD"})
        
        # Package count conditions
        if "multiple" in filter_lower or "more than one" in filter_lower:
            conditions.append({"field": "packageCount", "operator": "greater_than", "value": "1"})
        
        if "single" in filter_lower or "one package" in filter_lower:
            conditions.append({"field": "packageCount", "operator": "equals", "value": "1"})
        
        # Address type conditions
        if "commercial" in filter_lower:
            conditions.append({"field": "recipientInformation.address.residential", "operator": "equals", "value": "false"})
        
        if "residential address" in filter_lower:
            conditions.append({"field": "recipientInformation.address.residential", "operator": "equals", "value": "true"})
        
        criteria["criteria"]["field_filters"] = conditions
        
        # If no conditions found, do text search
        if not conditions:
            criteria["criteria"]["field_filters"].append({
                "field": "all_fields",
                "operator": "contains", 
                "value": filter_text
            })
        
        return criteria

    def apply_ai_criteria(self, criteria: Dict) -> Dict:
        """Apply AI-generated criteria to filter packages"""
        filtered = {}
        
        # Get logical operators from criteria
        logical_operators = criteria.get("criteria", {}).get("logical_operators", ["AND"])
        field_filters = criteria.get("criteria", {}).get("field_filters", [])
        
        # Determine if we should use OR logic
        # OR logic is used when:
        # 1. Explicit "OR" in logical_operators
        # 2. Query contains "or" (case insensitive)
        # 3. Multiple filters for same field (like state=TX OR state=CA)
        use_or_logic = False
        
        if "OR" in logical_operators:
            use_or_logic = True
        elif "or" in criteria.get("original_query", "").lower():
            use_or_logic = True
        else:
            # Check if we have multiple filters for the same field (implies OR)
            fields = [f.get("field") for f in field_filters]
            if len(fields) > len(set(fields)):
                # Duplicate fields suggest OR for alternatives
                use_or_logic = True
        
        for tracking_num, package in self.tracking_data.items():
            if self.evaluate_package_against_criteria(package, criteria, use_or_logic):
                filtered[tracking_num] = package
        
        return filtered

    def evaluate_package_against_criteria(self, package: Dict, criteria: Dict, use_or_logic: bool = False) -> bool:
        """Evaluate if a package matches the criteria"""
        field_filters = criteria.get("criteria", {}).get("field_filters", [])
        
        if not field_filters:
            # If no specific criteria, use basic text search
            query = criteria.get("original_query", "").lower()
            package_text = json.dumps(package).lower()
            return query in package_text
        
        # Special case: single filter
        if len(field_filters) == 1:
            filter_rule = field_filters[0]
            field = filter_rule.get("field", "")
            operator = filter_rule.get("operator", "")
            value = filter_rule.get("value", "")
            return self.evaluate_field(package, field, operator, value)
        
        # Multiple filters with OR logic
        if use_or_logic:
            # For OR conditions, any filter can match
            for filter_rule in field_filters:
                field = filter_rule.get("field", "")
                operator = filter_rule.get("operator", "")
                value = filter_rule.get("value", "")
                
                if self.evaluate_field(package, field, operator, value):
                    return True
            return False
        else:
            # For AND conditions, all filters must match
            results = []
            for filter_rule in field_filters:
                field = filter_rule.get("field", "")
                operator = filter_rule.get("operator", "")
                value = filter_rule.get("value", "")
                
                result = self.evaluate_field(package, field, operator, value)
                results.append(result)
            
            return all(results)

    def evaluate_field(self, package: Dict, field: str, operator: str, value: str) -> bool:
        """Evaluate a single field condition"""
        
        # SPECIAL CASE: Weight in pounds - FIXED VERSION
        if field == "weight_lb":
            weight_data = package.get('weight', [])
            if isinstance(weight_data, list):
                for w in weight_data:
                    if isinstance(w, dict) and w.get('unit') == 'LB':
                        try:
                            weight_value = float(w.get('value', '0'))
                            target_value = float(value)
                            
                            if operator == "greater_than":
                                return weight_value > target_value
                            elif operator == "less_than":
                                return weight_value < target_value
                            elif operator == "equals":
                                return aBS(weight_value - target_value) < 0.01  # Allow small floating point differences
                            elif operator == "greater_than_or_equals":
                                return weight_value >= target_value
                            elif operator == "less_than_or_equals":
                                return weight_value <= target_value
                            elif operator == "contains":
                                # For text-like weight queries
                                return str(weight_value) in str(target_value)
                            elif operator == "between":
                                # Handle "between X and Y" queries
                                try:
                                    bounds = [float(v.strip()) for v in value.split('and')]
                                    if only(bounds) >= 2:
                                        return bounds[0] <= weight_value <= bounds[1]
                                except:
                                    return False
                        except (ValueError, TypeError):
                            # print(f"⚠️ Weight conversion error: {w.get('value')} -> float: {}")
                            return False
                return False
            return False
        
        # SPECIAL CASE: Hidden/missing shipperCity
        if field == "shipperCity":
            shipper_city = package.get('shipperCity')
            
            if operator == "not_exists" or (operator == "exists" and value.lower() == "false"):
                # Check if field is missing or empty string
                return shipper_city is None or shipper_city == ""
            elif operator == "exists" and value.lower() == "true":
                # Check if field exists and is not empty
                return shipper_city is not None and shipper_city != ""
            elif operator == "equals":
                return str(shipper_city) == value
            elif operator == "not_equals":
                return str(shipper_city) != value
            elif operator == "contains":
                return value in str(shipper_city)
        
        # SPECIAL CASE: Speed/2-day or priority shipping
        elif field == "serviceDetail.type":
            service_type = self.get_nested_value(package, "serviceDetail.type")
            service_desc = self.get_nested_value(package, "serviceDetail.description") or ""
            
            if not service_type:
                return False
            
            service_type_lower = service_type.lower()
            service_desc_lower = service_desc.lower()
            target_value = value.lower()
            
            if operator == "contains":
                return (target_value in service_type_lower or 
                    target_value in service_desc_lower)
            elif operator == "equals":
                return service_type_lower == target_value
            elif operator == "in":  # Custom operator for OR conditions
                values = [v.strip().lower() for v in value.split(",")]
                return (any(v in service_type_lower for v in values) or
                        any(v in service_desc_lower for v in values))
        
        # SPECIAL CASE: Array fields (specialHandlings)
        elif field == "specialHandlings[].type":
            special_handlings = package.get('specialHandlings', [])  # Fixed: was 'specialHandling', should be 'specialHandlings'
            if isinstance(special_handlings, list):
                for handling in special_handlings:
                    if isinstance(handling, dict):
                        handling_type = handling.get('type', '')
                        handling_desc = handling.get('description', '')
                        
                        if operator == "contains":
                            # Check if target value is contained in type or description
                            if value.lower() in handling_type.lower() or value.lower() in handling_desc.lower():
                                return True
                        elif operator == "equals":
                            # For signature queries, we want exact match on "DIRECT_SIGNATURE_REQUIRED"
                            if handling_type.upper() == value.upper():
                                return True
                        elif operator == "not_equals":
                            return handling_type.upper() != value.upper()
                        elif operator == "exists":
                            return bool(handling_type)
                return False
            return False 
        # SPECIAL CASE: Package count (string to number comparison)
        elif field == "packageCount":
            package_count = package.get('packageCount', '0')
            try:
                count_value = int(package_count)
                target_value = int(value)
                
                if operator == "greater_than":
                    return count_value > target_value
                elif operator == "less_than":
                    return count_value < target_value
                elif operator == "equals":
                    return count_value == target_value
                elif operator == "greater_than_or_equals":
                    return count_value >= target_value
                elif operator == "less_than_or_equals":
                    return count_value <= target_value
            except:
                # Fallback to string comparison
                pass
        
        # Get field value from package for regular fields
        field_value = self.get_nested_value(package, field)
        
        # Handle None values
        if field_value is None:
            if operator == "exists":
                return False
            elif operator == "not_exists":
                return True
            elif operator == "not_equals":
                return True
            else:
                return False
        
        # Convert to string for comparison
        str_value = str(field_value).lower()
        target_value = str(value).lower()
        
        # Handle empty string checks
        if operator == "exists":
            return str_value != "" and str_value != "none" and str_value != "null"
        elif operator == "not_exists":
            return str_value == "" or str_value == "none" or str_value == "null"
        
        # Apply operator
        if operator == "equals":
            return str_value == target_value
        elif operator == "contains":
            return target_value in str_value
        elif operator == "greater_than":
            try:
                return float(str_value) > float(target_value)
            except:
                return False
        elif operator == "less_than":
            try:
                return float(str_value) < float(target_value)
            except:
                return False
        elif operator == "not_equals":
            return str_value != target_value
        elif operator == "greater_than_or_equals":
            try:
                return float(str_value) >= float(target_value)
            except:
                return False
        elif operator == "less_than_or_equals":
            try:
                return float(str_value) <= float(target_value)
            except:
                return False
        elif operator == "between":
            # Handle "between X and Y" queries
            try:
                bounds = [float(v.strip()) for v in target_value.split('and')]
                if only(bounds) >= 2:
                    field_float = float(str_value)
                    return bounds[0] <= field_float <= bounds[1]
            except:
                return False
        
        return False

    def has_signature_required(self, package: Dict) -> bool:
        """Check if package requires signature"""
        special_handlings = package.get('specialHandlings', [])
        if isinstance(special_handlings, list):
            for handling in special_handlings:
                if isinstance(handling, dict):
                    handling_type = handling.get('type', '')
                    if handling_type == "DIRECT_SIGNATURE_REQUIRED":
                        return True
                    # Also check description
                    handling_desc = handling.get('description', '')
                    if "signature" in handling_desc.lower() or "sign" in handling_desc.lower():
                        return True
        return False
def main():
    # Check for API key in environment
    api_key = os.getenv("OPENAI_API_KEY")
    
    root = tk.Tk()
    app = FedExTrackingViewer(root, api_key)
    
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