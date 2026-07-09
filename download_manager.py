import customtkinter as ctk
import requests
import threading
import os
from urllib.parse import urlparse
import time
from tkinter import filedialog, messagebox

class DownloadManager:
    def __init__(self):
        self.root = ctk.CTk()
        self.root.title("Fast Download Manager")
        self.root.geometry("650x500")
        self.root.minsize(650, 500)
        
        self.downloading = False
        self.download_threads = []
        self.progress_lock = threading.Lock()
        self.downloaded_bytes = 0
        self.total_size = 0
        self.last_update_time = 0
        self.last_bytes = 0
        self.session = requests.Session()
        # Enhanced adapter for large file downloads
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
        
        retry_strategy = Retry(
            total=5,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        
        adapter = HTTPAdapter(
            pool_connections=50,
            pool_maxsize=50,
            max_retries=retry_strategy,
            pool_block=False
        )
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
        
        self.setup_ui()
        
    def setup_ui(self):
        # Create scrollable frame
        self.scrollable_frame = ctk.CTkScrollableFrame(self.root, width=600, height=450)
        self.scrollable_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        # URL input
        ctk.CTkLabel(self.scrollable_frame, text="Download URL:", font=("Arial", 14, "bold")).pack(pady=(10,5))
        url_frame = ctk.CTkFrame(self.scrollable_frame)
        url_frame.pack(pady=10, padx=20, fill="x")
        
        self.url_entry = ctk.CTkEntry(url_frame, height=35, font=("Arial", 12))
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(10,5))
        
        ctk.CTkButton(url_frame, text="Clear", command=self.clear_url, width=100, height=35, font=("Arial", 12)).pack(side="right", padx=(5,10))
        
        # Thread count
        ctk.CTkLabel(self.scrollable_frame, text="Download Threads:", font=("Arial", 14, "bold")).pack(pady=(30,5))
        thread_frame = ctk.CTkFrame(self.scrollable_frame)
        thread_frame.pack(pady=10, padx=20, fill="x")
        
        ctk.CTkLabel(thread_frame, text="Threads (1-8):", font=("Arial", 12)).pack(pady=(10,5))
        self.thread_count = ctk.CTkSlider(thread_frame, from_=1, to=8, number_of_steps=7, width=400, height=20)
        self.thread_count.set(4)
        self.thread_count.pack(pady=10)
        
        self.thread_label = ctk.CTkLabel(thread_frame, text="4 threads", font=("Arial", 12))
        self.thread_label.pack(pady=(0,10))
        self.thread_count.configure(command=self.update_thread_label)
        
        # Download path
        ctk.CTkLabel(self.scrollable_frame, text="Download Location:", font=("Arial", 14, "bold")).pack(pady=(30,5))
        path_frame = ctk.CTkFrame(self.scrollable_frame)
        path_frame.pack(pady=10, padx=20, fill="x")
        
        self.path_entry = ctk.CTkEntry(path_frame, height=35, font=("Arial", 12))
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(10,5))
        self.path_entry.insert(0, os.path.expanduser("~/Downloads"))
        
        ctk.CTkButton(path_frame, text="Browse", command=self.browse_path, width=100, height=35, font=("Arial", 12)).pack(side="right", padx=(5,10))
        
        # Progress section
        ctk.CTkLabel(self.scrollable_frame, text="Download Progress:", font=("Arial", 14, "bold")).pack(pady=(30,5))
        progress_frame = ctk.CTkFrame(self.scrollable_frame)
        progress_frame.pack(pady=10, padx=20, fill="x")
        
        self.progress_bar = ctk.CTkProgressBar(progress_frame, width=500, height=20)
        self.progress_bar.pack(pady=20, padx=20)
        self.progress_bar.set(0)
        
        self.status_label = ctk.CTkLabel(progress_frame, text="Ready to download", font=("Arial", 12))
        self.status_label.pack(pady=(0,20))
        
        # Control buttons
        button_frame = ctk.CTkFrame(self.scrollable_frame)
        button_frame.pack(pady=30, padx=20, fill="x")
        
        button_container = ctk.CTkFrame(button_frame, fg_color="transparent")
        button_container.pack(expand=True)
        
        self.download_btn = ctk.CTkButton(button_container, text="Start Download", command=self.start_download, 
                                        width=150, height=45, font=("Arial", 14, "bold"))
        self.download_btn.pack(side="left", padx=15)
        
        self.pause_btn = ctk.CTkButton(button_container, text="Stop Download", command=self.stop_download, 
                                     state="disabled", width=150, height=45, font=("Arial", 14, "bold"))
        self.pause_btn.pack(side="left", padx=15)
        
    def update_thread_label(self, value):
        self.thread_label.configure(text=f"{int(value)} threads")
        
    def clear_url(self):
        self.url_entry.delete(0, "end")
        
    def browse_path(self):
        folder = filedialog.askdirectory()
        if folder:
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, folder)
            
    def get_file_info(self, url):
        try:
            response = self.session.head(url, allow_redirects=True, timeout=(5, 30))
            if response.status_code == 200:
                size = int(response.headers.get('content-length', 0))
                supports_ranges = 'bytes' in response.headers.get('accept-ranges', '')
                filename = os.path.basename(urlparse(url).path) or "download"
                return size, supports_ranges, filename
        except:
            pass
        return 0, False, "download"
        
    def download_chunk(self, url, start, end, filepath, chunk_id):
        max_retries = 5
        retry_count = 0
        current_pos = start
        
        while retry_count < max_retries and current_pos <= end and self.downloading:
            try:
                headers = {
                    'Range': f'bytes={current_pos}-{end}',
                    'Connection': 'keep-alive',
                    'Accept-Encoding': 'identity',
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                }
                response = self.session.get(url, headers=headers, stream=True, timeout=(10, 60))
                
                if response.status_code not in [200, 206]:
                    raise Exception(f"HTTP {response.status_code}")
                
                local_bytes = 0
                batch_size = 5 * 1048576  # Update every 5MB for instant feedback
                chunk_size = 4 * 1048576 if self.total_size > 1073741824 else 2 * 1048576  # 4MB for large files
                
                with open(filepath, 'r+b', buffering=4194304) as f:  # 4MB buffer
                    f.seek(current_pos)
                    
                    for chunk in response.iter_content(chunk_size=chunk_size):
                        if not self.downloading:
                            return
                        if chunk:
                            f.write(chunk)
                            f.flush()  # Force write to disk
                            chunk_len = len(chunk)
                            current_pos += chunk_len
                            local_bytes += chunk_len
                            
                            # Instant progress updates
                            if local_bytes >= batch_size:
                                with self.progress_lock:
                                    self.downloaded_bytes += local_bytes
                                local_bytes = 0
                
                # Final update for remaining bytes
                if local_bytes > 0:
                    with self.progress_lock:
                        self.downloaded_bytes += local_bytes
                        
                # Successfully completed this chunk
                return
                
            except Exception as e:
                retry_count += 1
                print(f"Thread {chunk_id} error (attempt {retry_count}): {e}")
                if retry_count < max_retries:
                    time.sleep(min(2 ** retry_count, 10))  # Exponential backoff
                    continue
                else:
                    print(f"Thread {chunk_id} failed after {max_retries} attempts")
                    return
            
    def update_progress(self):
        while self.downloading:
            if self.total_size > 0:
                current_time = time.time()
                with self.progress_lock:
                    current_bytes = self.downloaded_bytes
                    
                progress = current_bytes / self.total_size
                self.progress_bar.set(progress)
                
                # Calculate instant speed (last 1 second)
                time_diff = current_time - self.last_update_time
                if time_diff >= 1.0:  # Update speed every second
                    bytes_diff = current_bytes - self.last_bytes
                    instant_speed = bytes_diff / time_diff / (1024 * 1024)  # MB/s
                    self.last_update_time = current_time
                    self.last_bytes = current_bytes
                else:
                    # Use average speed if less than 1 second
                    elapsed_time = current_time - self.start_time
                    instant_speed = current_bytes / max(1, elapsed_time) / (1024 * 1024)
                
                # Format file sizes in GB for large files
                if self.total_size >= 1073741824:  # >= 1GB
                    total_gb = self.total_size / (1024 * 1024 * 1024)
                    current_gb = current_bytes / (1024 * 1024 * 1024)
                    self.status_label.configure(text=f"Downloading... {progress*100:.1f}% ({current_gb:.2f}/{total_gb:.2f} GB) - {instant_speed:.2f} MB/s")
                else:
                    total_mb = self.total_size / (1024 * 1024)
                    current_mb = current_bytes / (1024 * 1024)
                    self.status_label.configure(text=f"Downloading... {progress*100:.1f}% ({current_mb:.1f}/{total_mb:.1f} MB) - {instant_speed:.2f} MB/s")
            time.sleep(0.1)  # Faster updates for instant feedback
            
    def start_download(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showerror("Error", "Please enter a URL")
            return
            
        download_path = self.path_entry.get().strip()
        if not os.path.exists(download_path):
            messagebox.showerror("Error", "Download path doesn't exist")
            return
            
        # Get file info
        self.status_label.configure(text="Getting file info...")
        file_size, supports_ranges, filename = self.get_file_info(url)
        
        if file_size == 0:
            messagebox.showerror("Error", "Could not get file information")
            return
            
        filepath = os.path.join(download_path, filename)
        
        # Check if file exists
        if os.path.exists(filepath):
            if not messagebox.askyesno("File exists", f"File {filename} already exists. Overwrite?"):
                return
                
        self.total_size = file_size
        self.downloaded_bytes = 0
        self.downloading = True
        self.start_time = time.time()
        self.last_update_time = self.start_time
        self.last_bytes = 0
        
        # UI updates
        self.download_btn.configure(state="disabled")
        self.pause_btn.configure(state="normal")
        
        # Pre-allocate file (sparse file creation)
        try:
            with open(filepath, 'wb') as f:
                f.seek(file_size - 1)
                f.write(b'\0')
        except Exception as e:
            messagebox.showerror("Error", f"Could not create file: {e}")
            self.stop_download()
            return
            
        # Optimize thread count based on file size
        requested_threads = int(self.thread_count.get())
        if file_size < 52428800:  # <50MB
            optimal_threads = min(requested_threads, 4)
        elif file_size < 524288000:  # <500MB
            optimal_threads = min(requested_threads, 6)
        else:  # >=500MB
            optimal_threads = min(requested_threads, 8)
            
        if supports_ranges and optimal_threads > 1:
            chunk_size = file_size // optimal_threads
            
            for i in range(optimal_threads):
                start = i * chunk_size
                end = start + chunk_size - 1 if i < optimal_threads - 1 else file_size - 1
                
                thread = threading.Thread(
                    target=self.download_chunk,
                    args=(url, start, end, filepath, i)
                )
                self.download_threads.append(thread)
                thread.start()
        else:
            # Single thread download
            thread = threading.Thread(
                target=self.download_chunk,
                args=(url, 0, file_size - 1, filepath, 0)
            )
            self.download_threads.append(thread)
            thread.start()
            
        # Start progress updater
        threading.Thread(target=self.update_progress, daemon=True).start()
        
        # Monitor completion
        threading.Thread(target=self.monitor_completion, daemon=True).start()
        
    def monitor_completion(self):
        for thread in self.download_threads:
            thread.join()
            
        if self.downloading:
            self.downloading = False
            self.progress_bar.set(1.0)
            self.status_label.configure(text="Download completed!")
            messagebox.showinfo("Success", "Download completed successfully!")
            
        self.download_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.download_threads.clear()
        
    def stop_download(self):
        self.downloading = False
        self.status_label.configure(text="Download stopped")
        self.download_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        
    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    app = DownloadManager()
    app.run()