import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
import os
import shutil
import time
import threading
from PIL import Image
from PIL.ExifTags import TAGS
from concurrent.futures import ThreadPoolExecutor, as_completed

# Global flag for stopping the process
STOP_FLAG = threading.Event()

# --- Custom Dialog Class ---
class FileExistsDialog(tk.Toplevel):
    """Custom modal dialog for handling file existence with Skip/Overwrite and Apply to All."""
    def __init__(self, parent, filename):
        super().__init__(parent)
        self.transient(parent)
        self.title("File Exists")
        self.result = None
        self.apply_to_all_var = tk.BooleanVar(self, value=False)
        
        # Make modal and center
        self.update_idletasks()
        w = self.winfo_screenwidth()
        h = self.winfo_screenheight()
        size = tuple(int(_) for _ in self.geometry().split('+')[0].split('x'))
        x = w/2 - size[0]/2
        y = h/2 - size[1]/2
        self.geometry("+%d+%d" % (x, y))
        self.grab_set() 

        # Content
        tk.Label(self, text=f"File '{filename}' already exists in the output folder.\n\nWhat action should be taken?", font=('Arial', 10)).pack(padx=20, pady=10)

        # Checkbox
        tk.Checkbutton(self, text="Apply this action to ALL subsequent duplicate files.", variable=self.apply_to_all_var).pack(pady=5)
        
        # Button Frame
        button_frame = tk.Frame(self)
        button_frame.pack(pady=10)

        # Overwrite Button (Elegant Color)
        tk.Button(button_frame, text="Overwrite", command=lambda: self.on_button_click("overwrite"), width=12, bg="#3498DB", fg="white", font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=5)
        
        # Skip Button (Elegant Color)
        tk.Button(button_frame, text="Skip", command=lambda: self.on_button_click("skip"), width=12, bg="#2ECC71", fg="white", font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=5)

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.wait_window()

    def on_button_click(self, action):
        self.result = action
        self.destroy()

    def on_close(self):
        # Default action if user closes the window (treat as skip)
        self.result = "skip" 
        self.destroy()

# --- Main Application Class ---
class JpegMatcherApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Multi-threaded JPEG EXIF Matcher")
        self.max_threads = os.cpu_count() if os.cpu_count() else 4
        self.root.geometry("650x880")

        self.paths = {
            "Cam1": tk.StringVar(), "Cam2": tk.StringVar(), "Cam3": tk.StringVar(),
            "Final": tk.StringVar(), "Output": tk.StringVar()
        }
        self.thread_count = tk.IntVar(value=min(4, self.max_threads)) # Default to 4 or max cores
        
        self.missing_files = [] 
        self.duplicate_files = []
        self.apply_action = None # Stores 'overwrite' or 'skip' if apply_to_all is checked
        self.total_files_to_process = 0
        self.files_processed = 0
        self.start_time = 0

        # --- Folder Input Setup ---
        self.create_folder_input("Cam 1 Folder:", "Cam1")
        self.create_folder_input("Cam 2 Folder:", "Cam2")
        self.create_folder_input("Cam 3 Folder:", "Cam3")
        self.create_separator()
        self.create_folder_input("Final Folder (Reference):", "Final")
        self.create_folder_input("Output Folder (Save Location):", "Output")
        
        self.create_thread_config()
        self.create_separator()
        
        # --- Control Buttons ---
        button_frame = tk.Frame(root)
        button_frame.pack(pady=10, padx=20, fill='x')
        
        # Updated elegant button colors
        self.run_btn = tk.Button(button_frame, text="START MATCHING", bg="#1ABC9C", fg="white", font=("Arial", 11, "bold"), command=self.start_threaded_process)
        self.run_btn.pack(side='left', expand=True, fill='x', padx=5)

        self.stop_btn = tk.Button(button_frame, text="STOP", bg="#E74C3C", fg="white", font=("Arial", 11, "bold"), command=self.stop_process, state=tk.DISABLED)
        self.stop_btn.pack(side='right', expand=True, fill='x', padx=5)

        # --- Progress & Estimation ---
        progress_container = tk.Frame(root)
        progress_container.pack(pady=10, padx=20, fill='x')

        # Thread Status Label (Top of Progress)
        self.thread_status_label = tk.Label(progress_container, text="Threads: 0 Active (0 Worker)", anchor='w', font=('Arial', 10))
        self.thread_status_label.pack(side='top', fill='x', pady=(0, 5))

        progress_frame = tk.Frame(progress_container)
        progress_frame.pack(side='top', fill='x')

        tk.Label(progress_frame, text="Progress:").pack(side='left')
        self.progress_bar = ttk.Progressbar(progress_frame, orient='horizontal', mode='determinate', length=400)
        self.progress_bar.pack(side='left', fill='x', expand=True, padx=10)

        # Combined File/Time Label
        self.time_label = tk.Label(progress_container, text="Files: -- processed | Remaining: -- | ETR: --:--", font=('Arial', 10))
        self.time_label.pack(side='top', pady=5)

        # Log Area
        self.log_area = scrolledtext.ScrolledText(root, width=70, height=15)
        self.log_area.pack(pady=10, padx=10)
        
        STOP_FLAG.clear()

    # --- GUI Creation Helpers ---
    def create_folder_input(self, label_text, key):
        frame = tk.Frame(self.root)
        frame.pack(fill='x', padx=10, pady=5)
        lbl = tk.Label(frame, text=label_text, width=25, anchor='w')
        lbl.pack(side='left')
        entry = tk.Entry(frame, textvariable=self.paths[key])
        entry.pack(side='left', fill='x', expand=True, padx=5)
        btn = tk.Button(frame, text="Browse", command=lambda: self.browse_folder(key))
        btn.pack(side='right')

    def create_separator(self):
        line = tk.Frame(self.root, height=2, bd=1, relief="sunken")
        line.pack(fill='x', padx=5, pady=10)

    def browse_folder(self, key):
        folder_selected = filedialog.askdirectory()
        if folder_selected:
            self.paths[key].set(folder_selected)

    def create_thread_config(self):
        frame = tk.Frame(self.root)
        frame.pack(fill='x', padx=10, pady=5)
        
        tk.Label(frame, text="Worker Threads:", width=25, anchor='w').pack(side='left')
        
        spin = tk.Spinbox(frame, from_=1, to=self.max_threads, textvariable=self.thread_count, width=5)
        spin.pack(side='left', padx=5)
        
        tk.Label(frame, text=f"(Max recommended: {self.max_threads} cores)").pack(side='left')

    # --- Real-time Updates ---
    def log(self, message):
        self.root.after(0, lambda: self.log_area.insert(tk.END, message + "\n"))
        self.root.after(0, lambda: self.log_area.see(tk.END))

    def update_thread_status(self, worker_thread_count):
        total_active = threading.active_count()
        status_text = f"Threads: {total_active} Active ({worker_thread_count} Worker)"
        self.thread_status_label.config(text=status_text)
    
    def update_progress(self, current_processed):
        if self.total_files_to_process == 0:
            return

        percentage = (current_processed / self.total_files_to_process) * 100
        self.progress_bar['value'] = percentage
        self.files_processed = current_processed

        elapsed_time = time.time() - self.start_time
        remaining_files = self.total_files_to_process - current_processed
        
        if current_processed > 0:
            time_per_file = elapsed_time / current_processed
            time_remaining = time_per_file * remaining_files
            
            m, s = divmod(int(time_remaining), 60)
            h, m = divmod(m, 60)
            
            display_text = (
                f"Files: {current_processed} of {self.total_files_to_process} processed "
                f"| Remaining: {remaining_files} | ETR: {h:02d}:{m:02d}:{s:02d}"
            )
        else:
            display_text = f"Files: 0 of {self.total_files_to_process} processed | Remaining: {self.total_files_to_process} | ETR: Calculating..."

        self.time_label.config(text=display_text)

    # --- EXIF and Scanning Logic ---
    def get_exif_datetime(self, file_path):
        """Extracts the internal 'DateTimeOriginal' EXIF tag."""
        try:
            if not file_path.lower().endswith(('.jpg', '.jpeg')):
                return None
            
            img = Image.open(file_path)
            exif_data = img._getexif()

            if exif_data is not None:
                for tag_id, value in exif_data.items():
                    tag_name = TAGS.get(tag_id, tag_id)
                    if tag_name == 'DateTimeOriginal':
                        return value
            
            return None
        except Exception as e:
            return None

    def scan_source_folder(self, folder_path, source_name):
        """Scans a source folder only if the path is provided and exists."""
        database = {}
        
        if not folder_path or not os.path.exists(folder_path):
            self.log(f"Skipping {source_name}: Path not found or empty.")
            return database

        self.log(f"Scanning {source_name} for JPEG EXIF data...")
        for root, _, files in os.walk(folder_path):
            for file in files:
                full_path = os.path.join(root, file)
                sig = self.get_exif_datetime(full_path)
                
                if sig and sig not in database:
                    database[sig] = full_path
                        
        self.log(f"Found {len(database)} unique JPEG signatures in {source_name}")
        return database

    # --- THREADING CONTROL ---
    def start_threaded_process(self):
        # 1. Thread Count Validation
        try:
            num_threads = self.thread_count.get()
            if num_threads < 1:
                messagebox.showerror("Error", "Please select at least 1 worker thread.")
                return
            if num_threads > self.max_threads * 2:
                messagebox.showwarning("Thread Warning", f"The requested thread count ({num_threads}) is high. Using more than your CPU cores ({self.max_threads}) is generally counterproductive.")
        except:
             messagebox.showerror("Error", "Invalid thread count provided. Please enter a number.")
             return

        # 2. General Setup
        self.run_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.log_area.delete('1.0', tk.END)
        self.progress_bar['value'] = 0
        self.time_label.config(text="Files: 0 processed | Remaining: -- | ETR: Starting...")
        
        self.missing_files.clear()
        self.duplicate_files.clear()
        self.apply_action = None 
        STOP_FLAG.clear()

        final_dir = self.paths["Final"].get()
        output_dir = self.paths["Output"].get()
        if not final_dir or not output_dir or not os.path.exists(final_dir):
            messagebox.showerror("Error", "Please select valid Final and Output folders.")
            self.stop_process()
            return
        
        self.start_time = time.time()
        self.log(f"Configured Worker Threads: {num_threads}")
        
        # Initial Thread Status Update (Main thread + new orchestrator thread)
        self.update_thread_status(worker_thread_count=0) 
        
        threading.Thread(target=self.run_matching_process, daemon=True).start()

    def stop_process(self):
        STOP_FLAG.set()
        self.log("STOP command issued. Finishing current file...")
        self.run_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.time_label.config(text="Time Remaining: STOPPED")
        # Final status update when stopped
        self.update_thread_status(worker_thread_count=0)
        
    def show_final_report(self, matches, failures):
        report = []
        report.append("-" * 30)
        report.append("  FINAL MATCHING REPORT  ")
        report.append("-" * 30)
        report.append(f"Successful Matches: {matches}")
        report.append(f"Files Not Found/Failed: {failures}")
        report.append(f"Files Skipped (Duplicate): {len(self.duplicate_files)}")
        report.append("-" * 30)
        
        if self.missing_files:
            report.append("\n❌ MISSING FILES (No EXIF Match Found/Copy Failed):")
            for i, file in enumerate(self.missing_files[:10]):
                report.append(f"  - {file}")
            if len(self.missing_files) > 10:
                report.append(f"  ... and {len(self.missing_files) - 10} more.")
        else:
            report.append("\n✅ All files successfully matched!")

        messagebox.showinfo("Process Complete", "\n".join(report))
        self.log("\n".join(report))

    # --- PARALLEL WORKER FUNCTION ---
    def process_single_file(self, file, source_db, output_dir):
        """The work function executed by each thread in the pool."""
        final_dir = self.paths["Final"].get()
        final_file_path = os.path.join(final_dir, file)
        dest_path = os.path.join(output_dir, file)

        # 1. METADATA MATCHING
        target_sig = self.get_exif_datetime(final_file_path)

        if target_sig and target_sig in source_db:
            original_source_path = source_db.get(target_sig)
            
            if not original_source_path:
                 return "missing_exif" 

            try:
                # 2. FILE COPY
                shutil.copy2(original_source_path, dest_path)
                # self.log(f"[MATCH] {file} copied by thread {threading.current_thread().name}.") # Optional detailed log
                return "matched"
            except Exception as e:
                self.log(f"[ERROR] Could not copy {file} (Thread {threading.current_thread().name}): {e}")
                return "copy_failed"
        else:
            return "missing_exif"

    # --- ORCHESTRATOR THREAD ---
    def run_matching_process(self):
        try:
            num_threads = self.thread_count.get()
            self.log(f"Initial Active Threads (Orchestrator started): {threading.active_count()}")
            self.log("-" * 30)

            # --- 1. SETUP AND INDEXING (Sequential) ---
            cam1, cam2, cam3, final_dir, output_dir = (self.paths[k].get() for k in ["Cam1", "Cam2", "Cam3", "Final", "Output"])
            source_db = {}
            source_db.update(self.scan_source_folder(cam1, "Cam 1"))
            source_db.update(self.scan_source_folder(cam2, "Cam 2"))
            source_db.update(self.scan_source_folder(cam3, "Cam 3"))

            if not source_db:
                # ... (Handle empty database) ...
                return

            all_final_files = [f for r, d, files in os.walk(final_dir) for f in files if f.lower().endswith(('.jpg', '.jpeg'))]
            self.total_files_to_process = len(all_final_files)
            
            matches = 0
            failures = 0
            processed_count = 0
            
            if not os.path.exists(output_dir):
                os.makedirs(output_dir)

            self.log(f"Files to Process: {self.total_files_to_process}")
            self.log("-" * 30)

            # --- 2. PARALLEL EXECUTION ---
            
            jobs_to_submit = []
            
            # First pass: Pre-filter files to handle existence checks sequentially
            # The existence check must happen here, in the orchestrator thread.
            for file in all_final_files:
                if STOP_FLAG.is_set():
                    break

                dest_path = os.path.join(output_dir, file)

                if os.path.exists(dest_path):
                    action = None
                    if self.apply_action:
                        action = self.apply_action
                    else:
                        # Show dialog and block orchestrator until decision is made
                        dialog = FileExistsDialog(self.root, file)
                        action = dialog.result
                        
                        if dialog.apply_to_all_var.get():
                            self.apply_action = action
                            self.log(f"[DUPLICATE] Action '{action}' applied to all subsequent files.")
                    
                    if action == "skip" or action is None:
                        self.log(f"[DUPLICATE] Skipping {file}.")
                        self.duplicate_files.append(file)
                        processed_count += 1
                        self.root.after(0, lambda p=processed_count: self.update_progress(p))
                        continue # Skip to next file
                    elif action == "overwrite":
                        self.log(f"[DUPLICATE] Overwriting {file}...")
                
                # If file doesn't exist or action is 'overwrite', add to submission list
                jobs_to_submit.append(file)

            # Now, submit all required jobs to the thread pool
            with ThreadPoolExecutor(max_workers=num_threads) as executor:
                
                future_to_file = {}
                for file in jobs_to_submit:
                    if STOP_FLAG.is_set():
                        break
                    
                    future = executor.submit(self.process_single_file, file, source_db, output_dir)
                    future_to_file[future] = file
                    
                    # Update thread status
                    self.root.after(0, lambda: self.update_thread_status(executor._max_workers))

                # Process results as they complete
                for future in as_completed(future_to_file):
                    if STOP_FLAG.is_set():
                        break

                    file = future_to_file[future]
                    result = future.result() 

                    if result == "matched":
                        matches += 1
                    elif result in ["missing_exif", "copy_failed"]:
                        self.missing_files.append(file)
                        failures += 1
                    
                    # NOTE: We only update processed_count for jobs submitted to the pool
                    # Pre-skipped files were counted during the first pass.
                    processed_count += 1
                    self.root.after(0, lambda p=processed_count: self.update_progress(p))
            
            # Ensure the remaining files that were not submitted (due to STOP) are accounted for
            if processed_count < self.total_files_to_process:
                processed_count = self.total_files_to_process # Force 100% progress display

        except Exception as e:
            self.log(f"\nFATAL ERROR in orchestrator: {e}")
            
        finally:
            # Final actions in the GUI thread
            self.root.after(0, lambda: self.update_thread_status(worker_thread_count=0))
            self.root.after(0, lambda: self.progress_bar.config(value=100))
            self.root.after(0, lambda: self.stop_btn.config(state=tk.DISABLED))
            self.root.after(0, lambda: self.run_btn.config(state=tk.NORMAL))
            
            self.root.after(0, lambda: self.show_final_report(matches, failures))


if __name__ == "__main__":
    root = tk.Tk()
    app = JpegMatcherApp(root)
    root.mainloop()