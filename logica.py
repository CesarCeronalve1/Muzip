import os
import subprocess
import shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import tempfile
from PIL import Image
import logging
import threading
from collections import Counter  # <-- Agregar esta importación

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class MP3BatchCompressor:
    def __init__(self):
        self.ffmpeg_path = self._find_ffmpeg()
        self.cancel_event = threading.Event()
        self.is_cancelled = False
        
    def cancel_processing(self):
        """Marca el procesamiento para cancelación"""
        self.is_cancelled = True
        self.cancel_event.set()
        logger.info("Cancelación solicitada")
    
    def reset_cancel(self):
        """Resetea el estado de cancelación"""
        self.is_cancelled = False
        self.cancel_event.clear()
    
    def _find_ffmpeg(self):
        """Busca ffmpeg en el sistema"""
        if shutil.which("ffmpeg"):
            return "ffmpeg"
        possible_paths = [
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            "/usr/bin/ffmpeg",
            "/usr/local/bin/ffmpeg"
        ]
        for path in possible_paths:
            if os.path.exists(path):
                return path
        raise FileNotFoundError("FFmpeg no encontrado. Por favor instálalo primero.")
    
    def _ensure_dir(self, path):
        """Asegura que el directorio existe"""
        os.makedirs(path, exist_ok=True)
    
    def _resize_cover_simple(self, cover_path, output_path, size=(300, 300)):
        """Versión simple: fondo blanco para todas las imágenes"""
        try:
            with Image.open(cover_path) as img:
                # Si tiene transparencia, manejarla
                if img.mode in ('RGBA', 'LA'):
                    # Convertir a RGBA
                    img = img.convert('RGBA')
                    
                    # Redimensionar manteniendo aspecto
                    img.thumbnail(size, Image.Resampling.LANCZOS)
                    
                    # Crear fondo blanco
                    new_img = Image.new('RGBA', size, (255, 255, 255, 255))
                    
                    # Centrar
                    x_offset = (size[0] - img.size[0]) // 2
                    y_offset = (size[1] - img.size[1]) // 2
                    
                    # Pegar manteniendo transparencia
                    new_img.paste(img, (x_offset, y_offset), img)
                    
                    # Convertir a RGB para JPEG
                    final_img = Image.new('RGB', size, (255, 255, 255))
                    final_img.paste(new_img, (0, 0), new_img)
                    
                else:
                    # Sin transparencia
                    if img.mode != 'RGB':
                        img = img.convert('RGB')
                    
                    img.thumbnail(size, Image.Resampling.LANCZOS)
                    
                    # Crear fondo blanco
                    final_img = Image.new('RGB', size, (255, 255, 255))
                    x_offset = (size[0] - img.size[0]) // 2
                    y_offset = (size[1] - img.size[1]) // 2
                    final_img.paste(img, (x_offset, y_offset))
                
                # Guardar con alta calidad
                final_img.save(output_path, "JPEG", quality=95, optimize=True)
                logger.info(f"Portada procesada (simple): {cover_path}")
                return True
                
        except Exception as e:
            logger.error(f"Error redimensionando portada {cover_path}: {e}")
            return False
    
    def _resize_cover_smart(self, cover_path, output_path, size=(300, 300)):
        """Versión inteligente: detecta el mejor fondo"""
        try:
            with Image.open(cover_path) as img:
                original_mode = img.mode
                
                # Para PNG con transparencia
                if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
                    # Convertir a RGBA
                    if img.mode != 'RGBA':
                        img = img.convert('RGBA')
                    
                    # Redimensionar primero
                    img.thumbnail(size, Image.Resampling.LANCZOS)
                    
                    # Analizar colores para encontrar el mejor fondo
                    pixels = list(img.getdata())
                    
                    # Filtrar pixeles no transparentes
                    opaque_pixels = []
                    for p in pixels:
                        if len(p) == 4:  # RGBA
                            if p[3] > 128:  # Alpha > 128 (semi-opaco a opaco)
                                opaque_pixels.append(p[:3])  # Solo RGB
                    
                    if opaque_pixels:
                        # Encontrar color promedio
                        avg_r = sum(p[0] for p in opaque_pixels) // len(opaque_pixels)
                        avg_g = sum(p[1] for p in opaque_pixels) // len(opaque_pixels)
                        avg_b = sum(p[2] for p in opaque_pixels) // len(opaque_pixels)
                        
                        # Asegurar que no sea muy oscuro
                        if avg_r + avg_g + avg_b < 150:  # Si es oscuro
                            bg_color = (240, 240, 240)  # Usar gris claro
                        else:
                            bg_color = (avg_r, avg_g, avg_b)
                    else:
                        # Si no hay pixeles opacos, usar gris claro
                        bg_color = (240, 240, 240)
                    
                    # Crear imagen con el fondo elegido
                    new_img = Image.new('RGBA', size, (*bg_color, 255))
                    x_offset = (size[0] - img.size[0]) // 2
                    y_offset = (size[1] - img.size[1]) // 2
                    new_img.paste(img, (x_offset, y_offset), img)
                    
                    # Convertir a RGB
                    final_img = Image.new('RGB', size, bg_color)
                    final_img.paste(new_img, (0, 0), new_img)
                    
                else:
                    # Sin transparencia
                    if img.mode != 'RGB':
                        img = img.convert('RGB')
                    
                    img.thumbnail(size, Image.Resampling.LANCZOS)
                    
                    # Usar fondo blanco
                    final_img = Image.new('RGB', size, (255, 255, 255))
                    x_offset = (size[0] - img.size[0]) // 2
                    y_offset = (size[1] - img.size[1]) // 2
                    final_img.paste(img, (x_offset, y_offset))
                
                # Guardar
                final_img.save(output_path, "JPEG", quality=95, optimize=True, subsampling=0)
                logger.info(f"Portada procesada (smart): {cover_path}, modo original: {original_mode}")
                return True
                
        except Exception as e:
            logger.error(f"Error en resize smart {cover_path}: {e}")
            return False
    
    def _resize_cover(self, cover_path, output_path, size=(300, 300)):
        """Redimensiona una imagen - usa versión simple por defecto"""
        # Usar la versión simple que siempre funciona bien
        return self._resize_cover_simple(cover_path, output_path, size)
    
    def compress_mp3(self, input_file, output_file, options):
        """
        Comprime un archivo MP3 con las opciones especificadas
        """
        if self.cancel_event.is_set():
            logger.info(f"Cancelado antes de procesar: {input_file}")
            return False, "Cancelado por el usuario"
        
        temp_cover = None
        try:
            # Preparar comando base de ffmpeg
            cmd = [self.ffmpeg_path, "-y", "-i", input_file]
            
            # Manejar portada personalizada
            if options.get("custom_cover"):
                if self.cancel_event.is_set():
                    return False, "Cancelado por el usuario"
                    
                # Crear portada temporal redimensionada
                temp_cover = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
                temp_cover.close()
                
                # Usar el método de redimensionado
                if self._resize_cover(options["custom_cover"], temp_cover.name):
                    # Agregar la portada como segunda entrada
                    cmd.extend(["-i", temp_cover.name])
                    # Mapear streams
                    cmd.extend(["-map", "0:a", "-map", "1:v"])
                    # Configurar codecs
                    cmd.extend(["-c:v", "mjpeg", "-disposition:v:0", "attached_pic"])
                else:
                    # Si falla el redimensionado
                    if options.get("keep_cover", True):
                        cmd.extend(["-c:v", "copy"])
                    else:
                        cmd.extend(["-vn"])
            elif options.get("keep_cover", True):
                cmd.extend(["-c:v", "copy"])
            else:
                cmd.extend(["-vn"])
            
            if self.cancel_event.is_set():
                if temp_cover and os.path.exists(temp_cover.name):
                    os.unlink(temp_cover.name)
                return False, "Cancelado por el usuario"
            
            # Opciones de audio
            cmd.extend([
                "-codec:a", "libmp3lame",
                "-b:a", options["bitrate"],
                "-ac", str(options["channels"]),
                "-ar", "44100",
                "-id3v2_version", "3"
            ])
            
            # Metadatos
            if options.get("copy_metadata", True):
                cmd.extend(["-map_metadata", "0"])
            else:
                cmd.extend(["-map_metadata", "-1"])
            
            cmd.append(output_file)
            
            # Ejecutar ffmpeg
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            
            if result.returncode == 0:
                logger.info(f"✓ Comprimido: {Path(input_file).name}")
                return True, output_file
            else:
                logger.error(f"✗ Error comprimiendo {input_file}")
                logger.error(f"Error FFmpeg: {result.stderr[:200]}")
                return False, f"FFmpeg error: {result.stderr[:200]}"
                
        except subprocess.TimeoutExpired:
            logger.error(f"✗ Timeout procesando {input_file}")
            return False, "Timeout"
        except Exception as e:
            logger.error(f"✗ Error procesando {input_file}: {e}")
            return False, str(e)
        finally:
            if temp_cover and os.path.exists(temp_cover.name):
                try:
                    os.unlink(temp_cover.name)
                except:
                    pass
    
    def process_folder(self, source_folder, dest_base, recursive=True, options=None, 
                      progress_callback=None):
        """Procesa una carpeta completa"""
        source_path = Path(source_folder)
        folder_name = source_path.name
        dest_folder = os.path.join(dest_base, folder_name)
        
        pattern = "**/*.mp3" if recursive else "*.mp3"
        mp3_files = list(source_path.glob(pattern))
        
        if not mp3_files:
            logger.warning(f"No se encontraron archivos MP3 en {source_folder}")
            return [], [], False
        
        total = len(mp3_files)
        processed = []
        failed = []
        
        # Limitar workers para no saturar el sistema
        max_workers = min(4, os.cpu_count() or 2)
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_file = {}
            
            for i, mp3_file in enumerate(mp3_files):
                if self.cancel_event.is_set():
                    logger.info("Cancelación detectada, deteniendo nuevos procesamientos")
                    break
                
                rel_path = mp3_file.relative_to(source_path)
                output_path = os.path.join(dest_folder, str(rel_path))
                self._ensure_dir(os.path.dirname(output_path))
                
                future = executor.submit(
                    self.compress_mp3,
                    str(mp3_file),
                    output_path,
                    options
                )
                future_to_file[future] = (str(mp3_file), i)
            
            for future in as_completed(future_to_file):
                if self.cancel_event.is_set():
                    logger.info("Cancelando tareas pendientes...")
                    for f in future_to_file.keys():
                        if not f.done():
                            f.cancel()
                    break
                
                input_file, index = future_to_file[future]
                try:
                    success, result = future.result(timeout=2)
                    if success:
                        processed.append((input_file, result))
                    else:
                        failed.append((input_file, result))
                except Exception as e:
                    failed.append((input_file, str(e)))
                
                if progress_callback:
                    current = len(processed) + len(failed)
                    progress_callback(total, current, input_file)
        
        was_cancelled = self.cancel_event.is_set()
        if was_cancelled:
            logger.info(f"Procesamiento de carpeta cancelado: {source_folder}")
        
        return processed, failed, was_cancelled
    
    def process_multiple_folders(self, folders_config, dest_base, options=None,
                                progress_callback=None, overall_callback=None):
        """Procesa múltiples carpetas"""
        results = {}
        total_folders = len(folders_config)
        was_cancelled = False
        
        for i, (folder, recursive) in enumerate(folders_config):
            if self.cancel_event.is_set():
                logger.info(f"Cancelación detectada, omitiendo carpeta {i+1}/{total_folders}")
                was_cancelled = True
                break
            
            if overall_callback:
                overall_callback(total_folders, i + 1, folder)
            
            logger.info(f"Procesando carpeta: {folder} (recursive: {recursive})")
            processed, failed, folder_cancelled = self.process_folder(
                folder, dest_base, recursive, options, progress_callback
            )
            
            results[folder] = {
                'processed': len(processed),
                'failed': len(failed),
                'was_cancelled': folder_cancelled,
                'details': {
                    'processed_files': processed,
                    'failed_files': failed
                }
            }
            
            if folder_cancelled:
                was_cancelled = True
                break
        
        return {
            'results': results,
            'was_cancelled': was_cancelled,
            'total_folders_processed': len(results)
        }


def create_compressor():
    return MP3BatchCompressor()


PRESET_OPTIONS = {
    'high_quality': {'bitrate': '320k', 'channels': 2, 'copy_metadata': True, 'keep_cover': True},
    'medium_quality': {'bitrate': '128k', 'channels': 2, 'copy_metadata': True, 'keep_cover': True},
    'low_quality': {'bitrate': '64k', 'channels': 1, 'copy_metadata': False, 'keep_cover': False},
    'podcast': {'bitrate': '96k', 'channels': 1, 'copy_metadata': True, 'keep_cover': True}
}