import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
import threading
from datetime import datetime
import os
import subprocess
import logica

class MP3CompressorGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Compresor MP3 por Lotes")
        self.root.geometry("900x700")
        
        # Inicializar compresor
        try:
            self.compressor = logica.create_compressor()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo inicializar FFmpeg: {e}")
            self.root.destroy()
            return
        
        # Variables
        self.folders = []  # Lista de (carpeta, recursive)
        self.custom_cover = None
        self.dest_folder = None
        self.processing = False
        self.processing_thread = None
        
        self.setup_ui()
        
    def setup_ui(self):
        # Frame principal
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Título
        title_label = ttk.Label(main_frame, text="Compresor MP3 por Lotes", 
                               font=('Arial', 16, 'bold'))
        title_label.pack(pady=(0, 15))
        
        # Notebook (pestañas)
        notebook = ttk.Notebook(main_frame)
        notebook.pack(fill='both', expand=True)
        
        # Pestaña principal
        main_tab = ttk.Frame(notebook)
        notebook.add(main_tab, text="Compresión")
        self.setup_main_tab(main_tab)
        
        # Pestaña de log
        log_tab = ttk.Frame(notebook)
        notebook.add(log_tab, text="Log")
        self.setup_log_tab(log_tab)
        
        # Barra de estado
        self.status_var = tk.StringVar()
        self.status_var.set("Listo")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, 
                              relief=tk.SUNKEN, anchor=tk.W, padding=3)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
    def setup_main_tab(self, parent):
        # Frame contenedor con scroll
        container = ttk.Frame(parent)
        container.pack(fill='both', expand=True)
        
        # Canvas y scrollbar
        canvas = tk.Canvas(container)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # ===== SECCIÓN CARPETAS =====
        folders_frame = ttk.LabelFrame(scrollable_frame, text="Carpetas a Procesar", padding=10)
        folders_frame.pack(fill='x', pady=(0, 10))
        
        # Treeview para carpetas
        tree_frame = ttk.Frame(folders_frame)
        tree_frame.pack(fill='x', pady=(0, 10))
        
        self.folders_tree = ttk.Treeview(tree_frame, columns=('Recursivo'), 
                                        height=5, show='tree headings')
        self.folders_tree.heading('#0', text='Carpeta')
        self.folders_tree.heading('Recursivo', text='Recursivo')
        self.folders_tree.column('#0', width=400)
        self.folders_tree.column('Recursivo', width=80, anchor='center')
        
        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.folders_tree.yview)
        self.folders_tree.configure(yscrollcommand=tree_scroll.set)
        
        self.folders_tree.pack(side='left', fill='both', expand=True)
        tree_scroll.pack(side='right', fill='y')
        
        # Botones para carpetas (en una sola línea)
        btn_frame = ttk.Frame(folders_frame)
        btn_frame.pack(fill='x')
        
        ttk.Button(btn_frame, text="Agregar Carpeta", 
                  command=lambda: self.add_folder(True)).pack(side='left', padx=2)
        ttk.Button(btn_frame, text="Agregar (No Recursivo)", 
                  command=lambda: self.add_folder(False)).pack(side='left', padx=2)
        ttk.Button(btn_frame, text="Eliminar", 
                  command=self.remove_folder).pack(side='left', padx=2)
        ttk.Button(btn_frame, text="Limpiar", 
                  command=self.clear_folders).pack(side='left', padx=2)
        
        # ===== SECCIÓN OPCIONES =====
        options_frame = ttk.LabelFrame(scrollable_frame, text="Opciones de Compresión", padding=10)
        options_frame.pack(fill='x', pady=(0, 10))
        
        # Fila 1: Bitrate y Canales
        row1_frame = ttk.Frame(options_frame)
        row1_frame.pack(fill='x', pady=5)
        
        ttk.Label(row1_frame, text="Bitrate:").pack(side='left', padx=(0, 5))
        self.bitrate_var = tk.StringVar(value='128k')
        bitrates = ['320k', '256k', '192k', '128k', '96k', '64k', '32k']
        self.bitrate_combo = ttk.Combobox(row1_frame, textvariable=self.bitrate_var,
                                         values=bitrates, state='readonly', width=10)
        self.bitrate_combo.pack(side='left', padx=(0, 20))
        
        ttk.Label(row1_frame, text="Canales:").pack(side='left', padx=(0, 5))
        self.channels_var = tk.IntVar(value=2)
        ttk.Radiobutton(row1_frame, text="Estéreo", 
                       variable=self.channels_var, value=2).pack(side='left', padx=(0, 10))
        ttk.Radiobutton(row1_frame, text="Mono", 
                       variable=self.channels_var, value=1).pack(side='left')
        
        # Fila 2: Metadatos y Portada
        row2_frame = ttk.Frame(options_frame)
        row2_frame.pack(fill='x', pady=5)
        
        self.metadata_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row2_frame, text="Copiar Metadatos", 
                       variable=self.metadata_var).pack(side='left', padx=(0, 20))
        
        ttk.Label(row2_frame, text="Portada:").pack(side='left', padx=(0, 5))
        self.cover_var = tk.StringVar(value='keep')
        ttk.Radiobutton(row2_frame, text="Mantener", 
                       variable=self.cover_var, value='keep').pack(side='left', padx=(0, 10))
        ttk.Radiobutton(row2_frame, text="Quitar", 
                       variable=self.cover_var, value='remove').pack(side='left', padx=(0, 10))
        ttk.Radiobutton(row2_frame, text="Personalizada", 
                       variable=self.cover_var, value='custom').pack(side='left')
        
        # Botón para portada personalizada
        self.cover_btn = ttk.Button(row2_frame, text="Seleccionar",
                                   command=self.select_custom_cover, state='disabled', width=12)
        self.cover_btn.pack(side='left', padx=10)
        self.cover_var.trace('w', self.on_cover_option_change)
        
        # ===== SECCIÓN DESTINO =====
        dest_frame = ttk.LabelFrame(scrollable_frame, text="Carpeta de Destino", padding=10)
        dest_frame.pack(fill='x', pady=(0, 10))
        
        dest_btn_frame = ttk.Frame(dest_frame)
        dest_btn_frame.pack(fill='x')
        
        ttk.Button(dest_btn_frame, text="Seleccionar Carpeta Destino",
                  command=self.select_dest_folder).pack(side='left')
        
        self.dest_label_var = tk.StringVar(value="No seleccionada")
        ttk.Label(dest_btn_frame, textvariable=self.dest_label_var, 
                 font=('Arial', 9)).pack(side='left', padx=20)
        
        # ===== SECCIÓN PRESETS =====
        preset_frame = ttk.LabelFrame(scrollable_frame, text="Configuraciones Rápidas", padding=10)
        preset_frame.pack(fill='x', pady=(0, 10))
        
        preset_btn_frame = ttk.Frame(preset_frame)
        preset_btn_frame.pack()
        
        presets = [
            ("Alta Calidad", self.set_high_quality),
            ("Calidad Media", self.set_medium_quality),
            ("Baja Calidad", self.set_low_quality),
            ("Podcast", self.set_podcast_preset),
        ]
        
        for text, command in presets:
            ttk.Button(preset_btn_frame, text=text, 
                      command=command, width=15).pack(side='left', padx=2)
        
        # ===== SECCIÓN PROGRESO =====
        progress_frame = ttk.LabelFrame(scrollable_frame, text="Progreso", padding=10)
        progress_frame.pack(fill='x', pady=(0, 10))
        
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, 
                                           variable=self.progress_var,
                                           maximum=100, mode='determinate')
        self.progress_bar.pack(fill='x', pady=5)
        
        self.progress_label = ttk.Label(progress_frame, text="Esperando para iniciar")
        self.progress_label.pack()
        
        # ===== BOTONES PRINCIPALES =====
        action_frame = ttk.Frame(scrollable_frame)
        action_frame.pack(fill='x', pady=10)
        
        # Botón INICIAR (GRANDE Y VISIBLE)
        self.process_btn = tk.Button(
            action_frame, 
            text="🚀 INICIAR COMPRESIÓN", 
            command=self.start_processing,
            bg="#4CAF50",
            fg="white",
            font=('Arial', 12, 'bold'),
            height=2,
            width=20
        )
        self.process_btn.pack(side='left', padx=(0, 10))
        
        # Botón CANCELAR
        self.cancel_btn = tk.Button(
            action_frame,
            text="⏹️ CANCELAR",
            command=self.cancel_processing,
            bg="#f44336",
            fg="white",
            font=('Arial', 12),
            height=2,
            width=15,
            state='disabled'
        )
        self.cancel_btn.pack(side='left', padx=(0, 10))
        
        # Botón ABRIR DESTINO
        ttk.Button(action_frame, text="📂 Abrir Destino",
                  command=self.open_dest_folder).pack(side='right')
        
    def setup_log_tab(self, parent):
        # Área de texto para log
        self.log_text = scrolledtext.ScrolledText(parent, wrap=tk.WORD, 
                                                 font=('Consolas', 9))
        self.log_text.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Botones para log
        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill='x', padx=10, pady=(0, 10))
        
        ttk.Button(btn_frame, text="Limpiar Log", 
                  command=self.clear_log).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Guardar Log", 
                  command=self.save_log).pack(side='left', padx=5)
    
    def add_folder(self, recursive=True):
        folder = filedialog.askdirectory(title="Seleccionar Carpeta")
        if folder:
            # Contar archivos MP3
            pattern = "**/*.mp3" if recursive else "*.mp3"
            mp3_files = list(Path(folder).glob(pattern))
            
            self.folders.append((folder, recursive))
            self.update_folders_list()
            
            self.append_log(f"Carpeta agregada: {Path(folder).name} ({len(mp3_files)} archivos)\n")
    
    def update_folders_list(self):
        # Limpiar árbol
        for item in self.folders_tree.get_children():
            self.folders_tree.delete(item)
        
        # Agregar carpetas
        for i, (folder, recursive) in enumerate(self.folders, 1):
            self.folders_tree.insert('', 'end', iid=f'I{i}', 
                                    text=folder, 
                                    values=('Sí' if recursive else 'No'))
    
    def remove_folder(self):
        selection = self.folders_tree.selection()
        if selection:
            index = int(selection[0].split('I')[-1]) - 1
            if 0 <= index < len(self.folders):
                del self.folders[index]
                self.update_folders_list()
    
    def clear_folders(self):
        self.folders.clear()
        self.update_folders_list()
    
    def select_custom_cover(self):
        filetypes = [("Imágenes", "*.jpg *.jpeg *.png *.bmp")]
        filename = filedialog.askopenfilename(title="Seleccionar Portada", 
                                             filetypes=filetypes)
        if filename:
            self.custom_cover = filename
            self.append_log(f"Portada seleccionada: {Path(filename).name}\n")
    
    def on_cover_option_change(self, *args):
        if self.cover_var.get() == 'custom':
            self.cover_btn.config(state='normal')
        else:
            self.cover_btn.config(state='disabled')
    
    def select_dest_folder(self):
        folder = filedialog.askdirectory(title="Seleccionar Carpeta de Destino")
        if folder:
            self.dest_folder = folder
            self.dest_label_var.set(folder)
            self.append_log(f"Carpeta destino: {folder}\n")
    
    def set_high_quality(self):
        self.bitrate_var.set('320k')
        self.channels_var.set(2)
        self.metadata_var.set(True)
        self.cover_var.set('keep')
        self.append_log("Preset: Alta Calidad seleccionado\n")
    
    def set_medium_quality(self):
        self.bitrate_var.set('128k')
        self.channels_var.set(2)
        self.metadata_var.set(True)
        self.cover_var.set('keep')
        self.append_log("Preset: Calidad Media seleccionado\n")
    
    def set_low_quality(self):
        self.bitrate_var.set('64k')
        self.channels_var.set(1)
        self.metadata_var.set(False)
        self.cover_var.set('remove')
        self.append_log("Preset: Baja Calidad seleccionado\n")
    
    def set_podcast_preset(self):
        self.bitrate_var.set('96k')
        self.channels_var.set(1)
        self.metadata_var.set(True)
        self.cover_var.set('keep')
        self.append_log("Preset: Podcast seleccionado\n")
    
    def start_processing(self):
        # Validaciones
        if not self.folders:
            messagebox.showwarning("Advertencia", "Agrega al menos una carpeta")
            return
        
        if not self.dest_folder:
            messagebox.showwarning("Advertencia", "Selecciona una carpeta de destino")
            return
        
        if self.cover_var.get() == 'custom' and not self.custom_cover:
            messagebox.showwarning("Advertencia", "Selecciona una portada personalizada")
            return
        
        # Preparar opciones
        options = {
            'bitrate': self.bitrate_var.get(),
            'channels': self.channels_var.get(),
            'copy_metadata': self.metadata_var.get(),
            'keep_cover': self.cover_var.get() != 'remove'
        }
        
        if self.cover_var.get() == 'custom' and self.custom_cover:
            options['custom_cover'] = self.custom_cover
        
        # Resetear cancelación
        self.compressor.reset_cancel()
        
        # Configurar interfaz
        self.processing = True
        self.process_btn.config(state='disabled', bg="#9E9E9E")
        self.cancel_btn.config(state='normal')
        self.progress_var.set(0)
        self.progress_label.config(text="Iniciando...")
        self.update_status("Procesando...")
        
        # Iniciar procesamiento
        self.processing_thread = threading.Thread(
            target=self.process_thread,
            args=(options,),
            daemon=True
        )
        self.processing_thread.start()
    
    def process_thread(self, options):
        try:
            def progress_callback(total, current, filename):
                percent = (current / total) * 100 if total > 0 else 0
                self.root.after(0, self.update_progress, percent, 
                               f"{current}/{total} - {Path(filename).name}")
            
            def overall_callback(total_folders, current_folder, folder_name):
                self.root.after(0, self.update_status, 
                              f"Procesando carpeta {current_folder}/{total_folders}")
                self.root.after(0, self.append_log, 
                              f"\nCarpeta: {Path(folder_name).name}\n")
            
            # Procesar
            self.root.after(0, self.append_log, "\n" + "="*50 + "\nINICIANDO PROCESAMIENTO\n" + "="*50 + "\n")
            
            result = self.compressor.process_multiple_folders(
                self.folders,
                self.dest_folder,
                options,
                progress_callback,
                overall_callback
            )
            
            # Mostrar resultados
            self.root.after(0, self.show_summary, result)
            
        except Exception as e:
            self.root.after(0, self.append_log, f"\nERROR: {str(e)}\n")
            self.root.after(0, messagebox.showerror, "Error", f"Error: {str(e)}")
        finally:
            self.root.after(0, self.processing_complete)
    
    def cancel_processing(self):
        if self.processing:
            if messagebox.askyesno("Cancelar", "¿Cancelar el procesamiento?"):
                self.compressor.cancel_processing()
                self.append_log("\nCancelación solicitada...\n")
                self.update_status("Cancelando...")
                self.cancel_btn.config(state='disabled')
    
    def show_summary(self, result):
        total_processed = 0
        total_failed = 0
        
        summary = "\n" + "="*50 + "\nRESUMEN\n" + "="*50 + "\n"
        
        for folder, data in result['results'].items():
            folder_name = Path(folder).name
            summary += f"\n{folder_name}:\n"
            summary += f"  Procesados: {data['processed']}\n"
            summary += f"  Fallados: {data['failed']}\n"
            
            total_processed += data['processed']
            total_failed += data['failed']
        
        if result['was_cancelled']:
            summary += f"\n⚠️ PROCESAMIENTO CANCELADO\n"
        
        summary += f"\nTOTAL: {total_processed} procesados, {total_failed} fallados\n"
        
        self.append_log(summary)
        
        if result['was_cancelled']:
            messagebox.showinfo("Cancelado", f"Procesamiento cancelado.\nArchivos procesados: {total_processed}")
        else:
            messagebox.showinfo("Completado", f"¡Procesamiento completado!\nArchivos procesados: {total_processed}")
    
    def processing_complete(self):
        self.processing = False
        self.process_btn.config(state='normal', bg="#4CAF50")
        self.cancel_btn.config(state='disabled')
        self.update_status("Listo")
        self.progress_label.config(text="Completado")
        self.progress_var.set(100)
    
    def update_progress(self, percent, text):
        self.progress_var.set(percent)
        self.progress_label.config(text=text)
    
    def update_status(self, text):
        self.status_var.set(text)
    
    def append_log(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] {message}")
        self.log_text.see(tk.END)
    
    def open_dest_folder(self):
        if self.dest_folder and os.path.exists(self.dest_folder):
            try:
                if os.name == 'nt':
                    os.startfile(self.dest_folder)
                else:
                    subprocess.run(['xdg-open', self.dest_folder])
            except:
                pass
    
    def clear_log(self):
        self.log_text.delete(1.0, tk.END)
    
    def save_log(self):
        filename = filedialog.asksaveasfilename(
            title="Guardar Log",
            defaultextension=".txt",
            filetypes=[("Archivos de texto", "*.txt")]
        )
        if filename:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(self.log_text.get(1.0, tk.END))


def main():
    root = tk.Tk()
    
    # Centrar ventana
    window_width = 900
    window_height = 700
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    center_x = int(screen_width/2 - window_width/2)
    center_y = int(screen_height/2 - window_height/2)
    root.geometry(f'{window_width}x{window_height}+{center_x}+{center_y}')
    
    # Crear aplicación
    app = MP3CompressorGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()