#!/usr/bin/env python3
"""
Compresor MP3 por Lotes
Permite comprimir múltiples carpetas de archivos MP3 manteniendo la estructura
"""

import sys
import os

# Agregar el directorio actual al path para importar los módulos
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def main():
    """Función principal"""
    print("=" * 60)
    print("COMPRESOR MP3 POR LOTES")
    print("=" * 60)
    print("\nOpciones:")
    print("  1. Ejecutar interfaz gráfica")
    print("  2. Usar como módulo (para desarrolladores)")
    print("  3. Salir")
    
    choice = input("\nSelecciona una opción (1-3): ").strip()
    
    if choice == "1":
        # Ejecutar interfaz gráfica
        try:
            from interfaz import main as gui_main
            gui_main()
        except ImportError as e:
            print(f"Error: No se pudo importar la interfaz gráfica: {e}")
            print("Asegúrate de tener tkinter instalado:")
            print("  En Ubuntu/Debian: sudo apt-get install python3-tk")
            print("  En Windows: Debería estar incluido con Python")
            input("\nPresiona Enter para salir...")
    
    elif choice == "2":
        # Mostrar ejemplo de uso como módulo
        print("\n" + "=" * 60)
        print("EJEMPLO DE USO COMO MÓDULO")
        print("=" * 60)
        
        example_code = '''
# Ejemplo de uso programático:
from logica import create_compressor

# Crear compresor
compressor = create_compressor()

# Configurar opciones
options = {
    'bitrate': '128k',
    'channels': 2,
    'copy_metadata': True,
    'keep_cover': True
}

# Procesar una carpeta
processed, failed = compressor.process_folder(
    source_folder='/ruta/a/tu/musica',
    dest_base='/ruta/destino',
    recursive=True,
    options=options
)

print(f"Archivos procesados: {len(processed)}")
print(f"Archivos fallados: {len(failed)}")
        '''
        
        print(example_code)
        input("\nPresiona Enter para continuar...")
    
    elif choice == "3":
        print("¡Hasta luego!")
    
    else:
        print("Opción no válida")

if __name__ == "__main__":
    main()