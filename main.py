import os
import sys
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import concurrent.futures
import tempfile
import shutil
from PIL import Image, ImageOps

class MP3ConverterFFmpeg:
    def __init__(self):
        self.supported_formats = ['.mp3', '.wav', '.flac', '.m4a', '.aac', '.ogg', '.wma', '.opus', '.m4b']
        self.total_files = 0
        self.processed_files = 0
        
    def scan_audio_files(self, folders, recursive=True):
        """Escanea archivos de audio en las carpetas especificadas"""
        audio_files = []
        for folder in folders:
            folder_path = Path(folder)
            if recursive:
                for ext in self.supported_formats:
                    audio_files.extend(folder_path.rglob(f'*{ext}'))
            else:
                for ext in self.supported_formats:
                    audio_files.extend(folder_path.glob(f'*{ext}'))
        
        audio_files = [f for f in audio_files if f.is_file()]
        return audio_files
    
    def get_relative_path(self, file_path, input_folders):
        """Obtiene la ruta relativa del archivo respecto a la carpeta de origen"""
        file_path = Path(file_path)
        
        for folder in input_folders:
            folder_path = Path(folder)
            try:
                relative = file_path.relative_to(folder_path)
                return relative
            except ValueError:
                continue
        
        return Path(file_path.name)
    
    def optimize_cover_image(self, cover_image_path, max_size=300, quality=85):
        """
        Optimiza la imagen de portada reduciendo tamaño y comprimiéndola.
        Devuelve la ruta temporal de la imagen optimizada.
        """
        try:
            if not cover_image_path or not os.path.exists(cover_image_path):
                return None
            
            # Crear archivo temporal para la imagen optimizada
            temp_dir = tempfile.mkdtemp()
            original_path = Path(cover_image_path)
            
            # Generar nombre único para el archivo temporal
            temp_filename = f"cover_optimized_{original_path.stem}.jpg"
            temp_path = Path(temp_dir) / temp_filename
            
            # Abrir y optimizar la imagen
            with Image.open(cover_image_path) as img:
                # Convertir a RGB si es necesario
                if img.mode in ('RGBA', 'LA', 'P'):
                    # Crear fondo blanco para imágenes con transparencia
                    background = Image.new('RGB', img.size, (255, 255, 255))
                    if img.mode == 'P':
                        img = img.convert('RGBA')
                    background.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
                    img = background
                elif img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # Redimensionar manteniendo proporción
                img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
                
                # Guardar optimizada con compresión
                img.save(
                    temp_path,
                    'JPEG',
                    quality=quality,
                    optimize=True,
                    progressive=True
                )
            
            return str(temp_path), temp_dir  # Devuelve ruta y directorio temporal
            
        except Exception as e:
            print(f"Error optimizando imagen: {e}")
            # En caso de error, usar la original
            return cover_image_path, None
    
    def cleanup_temp_files(self, temp_dir):
        """Limpia archivos temporales"""
        if temp_dir and os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except:
                pass
    
    def add_cover_to_mp3_with_eyed3(self, mp3_file, cover_image_path):
        """Añade imagen de portada optimizada a un archivo MP3 usando eyed3"""
        temp_image_path = None
        temp_dir = None
        
        try:
            import eyed3
            
            # Optimizar imagen primero
            if cover_image_path and os.path.exists(cover_image_path):
                optimized_result = self.optimize_cover_image(cover_image_path)
                if optimized_result:
                    temp_image_path, temp_dir = optimized_result
                    cover_image_to_use = temp_image_path
                else:
                    cover_image_to_use = cover_image_path
            else:
                cover_image_to_use = None
            
            if not cover_image_to_use:
                return False
            
            # Cargar el archivo MP3
            audiofile = eyed3.load(mp3_file)
            if audiofile is None:
                self.cleanup_temp_files(temp_dir)
                return False
            
            # Inicializar tag si no existe
            if audiofile.tag is None:
                audiofile.initTag()
            
            # Leer la imagen optimizada
            with open(cover_image_to_use, 'rb') as img_file:
                img_data = img_file.read()
            
            # Determinar tipo MIME
            if cover_image_to_use.lower().endswith('.jpg') or cover_image_to_use.lower().endswith('.jpeg'):
                mime_type = 'image/jpeg'
            elif cover_image_to_use.lower().endswith('.png'):
                mime_type = 'image/png'
            else:
                mime_type = 'image/jpeg'
            
            # Añadir la imagen como portada frontal
            audiofile.tag.images.set(3, img_data, mime_type, u'Cover')
            
            # Guardar los cambios
            audiofile.tag.save(version=eyed3.id3.ID3_V2_3)
            
            return True
            
        except ImportError:
            print("eyed3 no está instalado. Para portadas en MP3, ejecuta: pip install eyed3")
            return False
        except Exception as e:
            print(f"Error añadiendo portada con eyed3: {e}")
            return False
        finally:
            # Limpiar archivo temporal si existe
            self.cleanup_temp_files(temp_dir)
    
    def convert_to_mp3_ffmpeg(self, input_file, output_file, config):
        """Convierte cualquier audio a MP3 usando FFmpeg"""
        try:
            input_file = Path(input_file)
            output_file = Path(output_file)
            
            # Crear directorio de salida si no existe
            output_file.parent.mkdir(parents=True, exist_ok=True)
            
            # Comando base de FFmpeg para MP3
            cmd = [
                'ffmpeg',
                '-i', str(input_file),
                '-y',
                '-vn',  # Solo audio
                '-c:a', 'libmp3lame',  # Usar LAME encoder para MP3
            ]
            
            # Configurar bitrate
            if config['bitrate'].isdigit():
                cmd.extend(['-b:a', f"{config['bitrate']}k"])
            elif config['bitrate'] == 'vbr':
                cmd.extend(['-q:a', '2'])  # Calidad VBR (0-9, 0=mejor)
            
            # Configurar canales
            if config['channels'] == 'mono':
                cmd.extend(['-ac', '1'])
            else:
                cmd.extend(['-ac', '2'])
            
            # Frecuencia de muestreo estándar
            cmd.extend(['-ar', '44100'])
            
            # Metadatos
            if config['include_metadata']:
                cmd.extend(['-map_metadata', '0', '-id3v2_version', '3'])
            else:
                cmd.extend(['-map_metadata', '-1'])
            
            # Optimización para velocidad
            cmd.extend([
                '-threads', '0',
            ])
            
            # Archivo de salida (siempre MP3)
            cmd.append(str(output_file))
            
            # Ejecutar FFmpeg
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            
            return result.returncode == 0, result.stderr if result.returncode != 0 else None
            
        except Exception as e:
            return False, str(e)
    
    def process_single_file(self, input_file, output_file, config, progress_callback=None):
        """Procesa un solo archivo: convierte a MP3 y añade portada si es necesario"""
        try:
            # Paso 1: Convertir a MP3 básico
            success, error = self.convert_to_mp3_ffmpeg(input_file, output_file, config)
            
            if not success:
                if progress_callback:
                    progress_callback(False, f"Error conversión: {error}")
                return False
            
            # Paso 2: Añadir portada optimizada si se especificó
            if config.get('cover_image') and os.path.exists(config['cover_image']):
                cover_added = False
                
                # Intentar con eyed3 primero
                if self.is_eyed3_available():
                    cover_added = self.add_cover_to_mp3_with_eyed3(output_file, config['cover_image'])
                
                if cover_added and progress_callback:
                    progress_callback(True, f"{input_file} ✓ (con portada optimizada)")
                elif not cover_added and progress_callback:
                    progress_callback(True, f"{input_file} ✓ (sin portada)")
            else:
                if progress_callback:
                    progress_callback(True, f"{input_file} ✓")
            
            return True
            
        except Exception as e:
            if progress_callback:
                progress_callback(False, f"Error: {str(e)}")
            return False
    
    def is_eyed3_available(self):
        """Verifica si eyed3 está disponible"""
        try:
            import eyed3
            return True
        except ImportError:
            return False
    
    def process_batch(self, input_folders, output_folder, config, 
                      progress_callback=None, status_callback=None):
        """Procesa un lote de archivos manteniendo estructura de carpetas"""
        try:
            if status_callback:
                status_callback("Escaneando archivos...")
            
            # Escanear archivos
            audio_files = self.scan_audio_files(input_folders, recursive=config.get('recursive_scan', True))
            self.total_files = len(audio_files)
            self.processed_files = 0
            
            if self.total_files == 0:
                if status_callback:
                    status_callback("No se encontraron archivos de audio")
                return False
            
            if status_callback:
                status_callback(f"Encontrados {self.total_files} archivos. Convirtiendo a MP3...")
            
            output_folder = Path(output_folder)
            output_folder.mkdir(parents=True, exist_ok=True)
            
            # Verificar eyed3 para portadas
            if config.get('cover_image'):
                if not self.is_eyed3_available():
                    if status_callback:
                        status_callback("Advertencia: eyed3 no instalado. No se añadirán portadas.")
                else:
                    if status_callback:
                        status_callback("eyed3 disponible. Portadas serán optimizadas a 300x300px.")
            
            success_count = 0
            failed_files = []
            
            # Configurar procesamiento paralelo
            max_workers = min(4, (os.cpu_count() or 2))
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_file = {}
                
                for input_file in audio_files:
                    # Determinar ruta de salida (siempre .mp3)
                    if config.get('preserve_structure', True):
                        rel_path = self.get_relative_path(input_file, input_folders)
                        output_file = output_folder / rel_path.with_suffix('.mp3')
                    else:
                        base_name = input_file.stem
                        counter = 1
                        output_file = output_folder / f"{base_name}.mp3"
                        
                        while output_file.exists():
                            output_file = output_folder / f"{base_name}_{counter}.mp3"
                            counter += 1
                    
                    # Crear directorio padre si no existe
                    output_file.parent.mkdir(parents=True, exist_ok=True)
                    
                    # Enviar tarea al executor
                    future = executor.submit(
                        self.process_single_file,
                        input_file,
                        output_file,
                        config,
                        progress_callback
                    )
                    future_to_file[future] = (input_file, output_file)
                
                # Monitorear progreso
                for future in concurrent.futures.as_completed(future_to_file):
                    input_file, output_file = future_to_file[future]
                    try:
                        success = future.result(timeout=300)  # 5 minutos timeout
                        if success:
                            success_count += 1
                        else:
                            failed_files.append(str(input_file))
                        
                        # Actualizar contador y progreso
                        self.processed_files += 1
                        if status_callback:
                            progress = (self.processed_files / self.total_files) * 100
                            remaining = self.total_files - self.processed_files
                            status_callback(
                                f"Procesando: {self.processed_files}/{self.total_files} "
                                f"({progress:.1f}%) - {remaining} restantes"
                            )
                            
                    except concurrent.futures.TimeoutError:
                        failed_files.append(f"{input_file} (timeout)")
                    except Exception as e:
                        failed_files.append(f"{input_file} ({str(e)})")
            
            # Resultado final
            if status_callback:
                if failed_files:
                    status_callback(
                        f"Completado: {success_count}/{self.total_files} MP3 creados. "
                        f"{len(failed_files)} fallos."
                    )
                else:
                    status_callback(
                        f"¡Conversión completada! {success_count} archivos MP3 creados."
                    )
            
            if failed_files:
                # Mostrar solo primeros 5 errores
                error_sample = "\n".join(failed_files[:5])
                if len(failed_files) > 5:
                    error_sample += f"\n... y {len(failed_files) - 5} más"
                
                messagebox.showwarning(
                    "Algunos archivos fallaron",
                    f"{len(failed_files)} archivos no pudieron convertirse.\n\n"
                    f"Errores:\n{error_sample}"
                )
            
            return success_count > 0
            
        except Exception as e:
            if status_callback:
                status_callback(f"Error: {str(e)}")
            return False


class MP3ConverterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Conversor a MP3 con Portadas Optimizadas")
        self.root.geometry("850x680")
        self.root.resizable(True, True)
        
        self.converter = MP3ConverterFFmpeg()
        
        # Variables para configuración
        self.input_folders = []
        self.output_folder = tk.StringVar(value=str(Path.home() / "Audio_MP3"))
        self.bitrate = tk.StringVar(value="192")
        self.channels = tk.StringVar(value="stereo")
        self.include_metadata = tk.BooleanVar(value=True)
        self.cover_image_path = tk.StringVar()
        self.preserve_structure = tk.BooleanVar(value=True)
        self.recursive_scan = tk.BooleanVar(value=True)
        self.optimize_covers = tk.BooleanVar(value=True)  # Nueva opción
        self.cover_size = tk.StringVar(value="300")  # Nueva opción
        
        # Variables para progreso
        self.progress = tk.DoubleVar(value=0)
        self.status_text = tk.StringVar(value="Listo para comenzar")
        self.is_processing = False
        self.eyed3_installed = False
        
        self.setup_styles()
        self.create_widgets()
        self.check_ffmpeg()
        self.check_eyed3()
    
    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        self.bg_color = "#f0f0f0"
        self.accent_color = "#2c5282"
        self.success_color = "#38a169"
        self.warning_color = "#d69e2e"
        
        self.root.configure(bg=self.bg_color)
        
        style.configure('Title.TLabel', font=('Arial', 16, 'bold'), 
                       foreground=self.accent_color)
        style.configure('Warning.TLabel', foreground=self.warning_color)
        style.configure('Success.TLabel', foreground=self.success_color)
        style.configure('Section.TLabelframe', background=self.bg_color)
    
    def check_ffmpeg(self):
        """Verifica si FFmpeg está instalado"""
        try:
            result = subprocess.run(['ffmpeg', '-version'], 
                                  capture_output=True, 
                                  text=True,
                                  creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            if result.returncode != 0:
                messagebox.showwarning(
                    "FFmpeg no encontrado",
                    "FFmpeg no está en el PATH.\n\n"
                    "Descárgalo de: https://ffmpeg.org/download.html\n"
                    "Para Windows: ffmpeg-git-essentials.7z"
                )
                return False
            return True
        except FileNotFoundError:
            messagebox.showerror(
                "FFmpeg no instalado",
                "FFmpeg no está instalado en el sistema.\n\n"
                "Es necesario para la conversión de audio."
            )
            return False
    
    def check_eyed3(self):
        """Verifica si eyed3 está instalado"""
        self.eyed3_installed = self.converter.is_eyed3_available()
        return self.eyed3_installed
    
    def install_eyed3(self):
        """Instala eyed3 desde la aplicación"""
        response = messagebox.askyesno(
            "Instalar eyed3",
            "eyed3 es necesario para añadir portadas a archivos MP3.\n\n"
            "¿Desea instalarlo ahora? (Requiere conexión a Internet)"
        )
        
        if response:
            self.update_status("Instalando eyed3...")
            try:
                # Mostrar ventana de consola
                install_window = tk.Toplevel(self.root)
                install_window.title("Instalando eyed3")
                install_window.geometry("500x300")
                
                text_widget = tk.Text(install_window, wrap=tk.WORD)
                text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
                
                scrollbar = ttk.Scrollbar(text_widget)
                scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
                text_widget.config(yscrollcommand=scrollbar.set)
                scrollbar.config(command=text_widget.yview)
                
                def run_installation():
                    try:
                        process = subprocess.Popen(
                            [sys.executable, "-m", "pip", "install", "eyed3"],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            text=True,
                            bufsize=1,
                            universal_newlines=True
                        )
                        
                        for line in process.stdout:
                            text_widget.insert(tk.END, line)
                            text_widget.see(tk.END)
                            install_window.update()
                        
                        process.wait()
                        
                        if process.returncode == 0:
                            text_widget.insert(tk.END, "\n\n¡eyed3 instalado correctamente!")
                            self.eyed3_installed = True
                            self.eyed3_label.config(
                                text=f"eyed3 para portadas: ✓ Instalado",
                                foreground=self.success_color
                            )
                            self.root.after(2000, install_window.destroy)
                            self.update_status("eyed3 instalado correctamente")
                            messagebox.showinfo("Éxito", "eyed3 se instaló correctamente.")
                        else:
                            text_widget.insert(tk.END, "\n\nError en la instalación.")
                    
                    except Exception as e:
                        text_widget.insert(tk.END, f"\n\nError: {str(e)}")
                
                # Ejecutar en hilo separado
                threading.Thread(target=run_installation, daemon=True).start()
                
            except Exception as e:
                self.update_status(f"Error: {str(e)}")
                messagebox.showerror("Error", f"No se pudo instalar eyed3: {e}")
    
    def create_widgets(self):
        # Frame principal
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        # Canvas con scrollbar
        canvas = tk.Canvas(main_frame)
        scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=canvas.yview)
        self.scrollable_frame = ttk.Frame(canvas)
        
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.scrollable_frame.columnconfigure(1, weight=1)
        
        # Título
        title_label = ttk.Label(self.scrollable_frame, text="Conversor a MP3 con Portadas Optimizadas", 
                                style='Title.TLabel')
        title_label.grid(row=0, column=0, columnspan=3, pady=(0, 15))
        
        # Sección 1: Carpetas de entrada
        input_frame = ttk.LabelFrame(self.scrollable_frame, text="📁 Carpetas de entrada", padding="10")
        input_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 15))
        input_frame.columnconfigure(1, weight=1)
        
        ttk.Button(input_frame, text="Agregar carpeta(s)", 
                  command=self.add_input_folders).grid(row=0, column=0, padx=(0, 10))
        
        self.input_listbox = tk.Listbox(input_frame, height=4, selectmode=tk.EXTENDED)
        self.input_listbox.grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(0, 10))
        
        scrollbar_input = ttk.Scrollbar(input_frame, orient=tk.VERTICAL, command=self.input_listbox.yview)
        scrollbar_input.grid(row=0, column=2, sticky=(tk.N, tk.S))
        self.input_listbox.configure(yscrollcommand=scrollbar_input.set)
        
        ttk.Button(input_frame, text="Eliminar seleccionado(s)", 
                  command=self.remove_selected_folders).grid(row=0, column=3)
        
        ttk.Checkbutton(input_frame, text="Escaneo recursivo (subcarpetas)", 
                       variable=self.recursive_scan).grid(row=1, column=0, columnspan=4, 
                                                        sticky=tk.W, pady=(10, 0))
        
        # Sección 2: Configuración de MP3
        config_frame = ttk.LabelFrame(self.scrollable_frame, text="⚙️ Configuración MP3", padding="10")
        config_frame.grid(row=2, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 15))
        config_frame.columnconfigure(1, weight=1)
        
        # Bitrate
        ttk.Label(config_frame, text="Bitrate:").grid(row=0, column=0, sticky=tk.W, pady=5)
        bitrate_frame = ttk.Frame(config_frame)
        bitrate_frame.grid(row=0, column=1, sticky=(tk.W, tk.E), pady=5)
        
        bitrates = [("64 kbps", "64"), ("128 kbps", "128"), ("192 kbps", "192"), 
                   ("256 kbps", "256"), ("320 kbps", "320"), ("VBR (Calidad 2)", "vbr")]
        
        for i, (text, value) in enumerate(bitrates):
            ttk.Radiobutton(bitrate_frame, text=text, variable=self.bitrate, 
                           value=value).grid(row=i//3, column=i%3, padx=5, pady=2, sticky=tk.W)
        
        # Canales
        ttk.Label(config_frame, text="Canales:").grid(row=1, column=0, sticky=tk.W, pady=5)
        ttk.Radiobutton(config_frame, text="Mono", variable=self.channels, 
                       value="mono").grid(row=1, column=1, sticky=tk.W, pady=5)
        ttk.Radiobutton(config_frame, text="Stereo", variable=self.channels, 
                       value="stereo").grid(row=1, column=2, sticky=tk.W, pady=5)
        
        # Estructura
        ttk.Label(config_frame, text="Estructura:").grid(row=2, column=0, sticky=tk.W, pady=5)
        ttk.Radiobutton(config_frame, text="Mantener estructura de carpetas", 
                       variable=self.preserve_structure, value=True).grid(row=2, column=1, 
                                                                         columnspan=2, sticky=tk.W, pady=5)
        ttk.Radiobutton(config_frame, text="Todos en una carpeta", 
                       variable=self.preserve_structure, value=False).grid(row=3, column=1, 
                                                                          columnspan=2, sticky=tk.W, pady=5)
        
        # Metadatos
        ttk.Checkbutton(config_frame, text="Incluir metadatos", 
                       variable=self.include_metadata).grid(row=4, column=0, columnspan=3, 
                                                           sticky=tk.W, pady=5)
        
        # Sección 3: Configuración de Portadas (NUEVA)
        cover_frame = ttk.LabelFrame(self.scrollable_frame, text="🖼️ Configuración de Portadas", padding="10")
        cover_frame.grid(row=3, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 15))
        cover_frame.columnconfigure(1, weight=1)
        
        # Imagen de portada
        ttk.Label(cover_frame, text="Portada (opcional):").grid(row=0, column=0, 
                                                               sticky=tk.W, pady=5)
        cover_sel_frame = ttk.Frame(cover_frame)
        cover_sel_frame.grid(row=0, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        cover_sel_frame.columnconfigure(0, weight=1)
        
        self.cover_entry = ttk.Entry(cover_sel_frame, textvariable=self.cover_image_path)
        self.cover_entry.grid(row=0, column=0, sticky=(tk.W, tk.E), padx=(0, 5))
        
        ttk.Button(cover_sel_frame, text="Examinar", 
                  command=self.browse_cover_image).grid(row=0, column=1)
        
        # Optimización automática de portadas
        ttk.Checkbutton(cover_frame, text="Optimizar portadas automáticamente", 
                       variable=self.optimize_covers,
                       command=self.toggle_cover_options).grid(row=1, column=0, columnspan=3, 
                                                              sticky=tk.W, pady=(10, 5))
        
        # Tamaño de portada (solo visible si optimización está activada)
        self.size_label = ttk.Label(cover_frame, text="Tamaño máximo (px):")
        self.size_label.grid(row=2, column=0, sticky=tk.W, pady=5)
        
        size_frame = ttk.Frame(cover_frame)
        size_frame.grid(row=2, column=1, columnspan=2, sticky=tk.W, pady=5)
        
        sizes = [("300x300", "300"), ("500x500", "500"), ("800x800", "800"), ("Original", "0")]
        
        for i, (text, value) in enumerate(sizes):
            ttk.Radiobutton(size_frame, text=text, variable=self.cover_size, 
                          value=value).grid(row=0, column=i, padx=5)
        
        # Indicador de eyed3
        eyed3_status = "✓ Instalado" if self.eyed3_installed else "✗ No instalado"
        eyed3_color = self.success_color if self.eyed3_installed else self.warning_color
        
        self.eyed3_label = ttk.Label(cover_frame, 
                                     text=f"eyed3 para portadas: {eyed3_status}",
                                     foreground=eyed3_color)
        self.eyed3_label.grid(row=3, column=0, columnspan=3, sticky=tk.W, pady=(10, 0))
        
        # Nota sobre optimización
        note_text = ("Las imágenes grandes se reducirán automáticamente para minimizar\n"
                    "el tamaño del archivo MP3 final. Se crean archivos temporales que\n"
                    "se eliminan automáticamente después del proceso.")
        
        note_label = ttk.Label(cover_frame, text=note_text,
                              font=('Arial', 9), foreground='#666')
        note_label.grid(row=4, column=0, columnspan=3, sticky=tk.W, pady=(5, 0))
        
        # Carpeta de salida
        output_frame = ttk.LabelFrame(self.scrollable_frame, text="📂 Carpeta de salida MP3", padding="10")
        output_frame.grid(row=4, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 15))
        output_frame.columnconfigure(1, weight=1)
        
        ttk.Label(output_frame, text="Guardar MP3 en:").grid(row=0, column=0, sticky=tk.W, pady=5)
        
        self.output_entry = ttk.Entry(output_frame, textvariable=self.output_folder)
        self.output_entry.grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(0, 5))
        
        ttk.Button(output_frame, text="Examinar", 
                  command=self.browse_output_folder).grid(row=0, column=2)
        
        # Progreso
        progress_frame = ttk.LabelFrame(self.scrollable_frame, text="📊 Progreso de conversión", padding="10")
        progress_frame.grid(row=5, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 15))
        progress_frame.columnconfigure(0, weight=1)
        
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress, 
                                           maximum=100, mode='determinate')
        self.progress_bar.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 5))
        
        self.status_label = ttk.Label(progress_frame, textvariable=self.status_text)
        self.status_label.grid(row=1, column=0, sticky=tk.W)
        
        # Botones
        button_frame = ttk.Frame(self.scrollable_frame)
        button_frame.grid(row=6, column=0, columnspan=3, pady=(10, 0))
        
        self.convert_btn = ttk.Button(button_frame, text="🎵 Convertir a MP3", 
                                     command=self.start_conversion, width=20)
        self.convert_btn.grid(row=0, column=0, padx=5)
        
        self.stop_btn = ttk.Button(button_frame, text="⏹️ Detener", 
                                  command=self.stop_conversion, width=20, state=tk.DISABLED)
        self.stop_btn.grid(row=0, column=1, padx=5)
        
        ttk.Button(button_frame, text="📦 Instalar eyed3", 
                  command=self.install_eyed3, width=20).grid(row=0, column=2, padx=5)
        
        # Info y seguridad
        security_frame = ttk.Frame(self.scrollable_frame)
        security_frame.grid(row=7, column=0, columnspan=3, pady=(15, 0), sticky=(tk.W, tk.E))
        
        security_text = ("🔒 Seguridad: Los archivos originales nunca se eliminan.\n"
                        "🎯 Portadas: Se optimizan automáticamente para reducir tamaño.\n"
                        "⚡ Formatos: MP3, WAV, FLAC, M4A, AAC, OGG, WMA, OPUS")
        
        security_label = ttk.Label(security_frame, text=security_text,
                                  font=('Arial', 9), justify=tk.LEFT, foreground='#555')
        security_label.grid(row=0, column=0, sticky=tk.W)
    
    def toggle_cover_options(self):
        """Activa/desactiva las opciones de tamaño de portada"""
        state = tk.NORMAL if self.optimize_covers.get() else tk.DISABLED
        self.size_label.config(state=state)
        for widget in self.size_label.master.grid_slaves():
            if int(widget.grid_info()["row"]) == 2:  # La fila del tamaño
                widget.config(state=state)
    
    def add_input_folders(self):
        folders = filedialog.askdirectory(
            title="Seleccionar carpetas con archivos de audio",
            mustexist=True
        )
        
        if folders:
            if isinstance(folders, tuple):
                for folder in folders:
                    if folder not in self.input_folders:
                        self.input_folders.append(folder)
                        self.input_listbox.insert(tk.END, folder)
            else:
                if folders not in self.input_folders:
                    self.input_folders.append(folders)
                    self.input_listbox.insert(tk.END, folders)
    
    def remove_selected_folders(self):
        selected = self.input_listbox.curselection()
        for index in reversed(selected):
            folder = self.input_listbox.get(index)
            if folder in self.input_folders:
                self.input_folders.remove(folder)
            self.input_listbox.delete(index)
    
    def browse_output_folder(self):
        folder = filedialog.askdirectory(
            title="Seleccionar carpeta para guardar MP3",
            mustexist=True
        )
        
        if folder:
            self.output_folder.set(folder)
    
    def browse_cover_image(self):
        filetypes = [
            ("Imágenes", "*.jpg *.jpeg *.png *.bmp"),
            ("Todos los archivos", "*.*")
        ]
        
        file_path = filedialog.askopenfilename(
            title="Seleccionar imagen de portada",
            filetypes=filetypes
        )
        
        if file_path:
            self.cover_image_path.set(file_path)
            
            # Mostrar vista previa del tamaño original
            try:
                img = Image.open(file_path)
                width, height = img.size
                size_mb = os.path.getsize(file_path) / (1024 * 1024)
                
                info_msg = (f"Imagen seleccionada:\n"
                           f"Tamaño: {width} x {height} px\n"
                           f"Peso: {size_mb:.2f} MB\n\n")
                
                if self.optimize_covers.get():
                    max_size = int(self.cover_size.get()) if self.cover_size.get() != "0" else "original"
                    info_msg += f"Se optimizará a: {max_size} px (max)"
                else:
                    info_msg += "⚠️ Optimización desactivada"
                
                messagebox.showinfo("Información de portada", info_msg)
                
            except Exception as e:
                print(f"Error leyendo imagen: {e}")
            
            # Advertencia si no hay eyed3
            if not self.eyed3_installed:
                response = messagebox.askyesno(
                    "eyed3 no instalado",
                    "Para añadir portadas a MP3 se necesita eyed3.\n\n"
                    "¿Desea instalarlo ahora?"
                )
                if response:
                    self.install_eyed3()
    
    def update_progress(self, success, message):
        if not success:
            print(f"Error: {message}")
    
    def update_status(self, message):
        self.status_text.set(message)
        self.root.update_idletasks()
    
    def start_conversion(self):
        # Validaciones
        if not self.input_folders:
            messagebox.showwarning("Advertencia", "Debe seleccionar al menos una carpeta de entrada")
            return
        
        if not self.output_folder.get():
            messagebox.showwarning("Advertencia", "Debe seleccionar una carpeta de salida")
            return
        
        # Advertencia sobre portadas sin eyed3
        if self.cover_image_path.get() and not self.eyed3_installed:
            response = messagebox.askyesno(
                "Portadas sin eyed3",
                "eyed3 no está instalado. No se añadirán portadas a los MP3.\n\n"
                "¿Desea continuar de todos modos?\n"
                "(Sí = Continuar sin portadas, No = Cancelar)"
            )
            if not response:
                return
        
        # Configurar tamaño de portada
        max_size = 300  # Valor por defecto
        if self.optimize_covers.get():
            try:
                max_size = int(self.cover_size.get()) if self.cover_size.get() != "0" else 0
            except:
                max_size = 300
        
        # Confirmar con detalles de optimización
        files_count = "varios archivos"
        confirm_msg = (f"¿Convertir archivos de audio a MP3?\n\n"
                      f"📁 Carpetas de entrada: {len(self.input_folders)}\n"
                      f"📂 Carpeta de salida: {self.output_folder.get()}\n"
                      f"🎵 Bitrate: {self.bitrate.get()} kbps\n"
                      f"🔊 Canales: {self.channels.get()}\n"
                      f"📂 Estructura: {'Mantener' if self.preserve_structure.get() else 'Una carpeta'}")
        
        if self.cover_image_path.get():
            if self.optimize_covers.get():
                size_info = f"{max_size}px (max)" if max_size > 0 else "original"
                confirm_msg += f"\n🖼️ Portada: {Path(self.cover_image_path.get()).name}"
                confirm_msg += f"\n   ⚡ Optimización: {size_info}"
            else:
                confirm_msg += f"\n🖼️ Portada: {Path(self.cover_image_path.get()).name} (sin optimizar)"
        
        confirm_msg += "\n\n🔒 Los archivos originales NO serán eliminados."
        
        if not messagebox.askyesno("Confirmar conversión a MP3", confirm_msg):
            return
        
        # Configurar
        config = {
            'bitrate': self.bitrate.get(),
            'channels': self.channels.get(),
            'include_metadata': self.include_metadata.get(),
            'cover_image': self.cover_image_path.get() if self.cover_image_path.get() else None,
            'preserve_structure': self.preserve_structure.get(),
            'recursive_scan': self.recursive_scan.get(),
            'optimize_covers': self.optimize_covers.get(),
            'max_cover_size': max_size
        }
        
        # Actualizar UI
        self.is_processing = True
        self.convert_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.progress.set(0)
        
        # Ejecutar en hilo
        thread = threading.Thread(
            target=self.run_conversion,
            args=(config,),
            daemon=True
        )
        thread.start()
    
    def run_conversion(self, config):
        try:
            output_path = Path(self.output_folder.get())
            output_path.mkdir(parents=True, exist_ok=True)
            
            success = self.converter.process_batch(
                input_folders=self.input_folders,
                output_folder=self.output_folder.get(),
                config=config,
                progress_callback=self.update_progress,
                status_callback=self.update_status
            )
            
            if success:
                self.update_status("¡Conversión a MP3 completada!")
                messagebox.showinfo("Completado", 
                                  "✅ La conversión a MP3 se ha completado exitosamente.\n\n"
                                  "📁 Los archivos originales se mantienen intactos.\n"
                                  "🎵 Los nuevos archivos MP3 están listos.")
            else:
                self.update_status("Conversión completada con algunos errores")
            
        except Exception as e:
            self.update_status(f"Error: {str(e)}")
            messagebox.showerror("Error", f"Ocurrió un error:\n{str(e)}")
        
        finally:
            self.is_processing = False
            self.root.after(0, self.restore_ui)
    
    def stop_conversion(self):
        if self.is_processing:
            if messagebox.askyesno("Detener", "¿Está seguro de detener la conversión?"):
                self.is_processing = False
                self.update_status("Conversión detenida por el usuario")
                self.restore_ui()
    
    def restore_ui(self):
        self.convert_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)


def main():
    root = tk.Tk()
    
    # Configurar icono
    try:
        root.iconbitmap('icon.ico')
    except:
        pass
    
    app = MP3ConverterApp(root)
    
    # Centrar ventana
    root.update_idletasks()
    width = root.winfo_width()
    height = root.winfo_height()
    x = (root.winfo_screenwidth() // 2) - (width // 2)
    y = (root.winfo_screenheight() // 2) - (height // 2)
    root.geometry(f'{width}x{height}+{x}+{y}')
    
    root.mainloop()


if __name__ == "__main__":
    main()