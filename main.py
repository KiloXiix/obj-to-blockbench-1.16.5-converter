from PySide6.QtWidgets import *
from PySide6.QtCore import QFile, Slot
from PySide6.QtUiTools import QUiLoader
import sys
import os
from converter import BlockbenchConverter

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.loader = QUiLoader()
        self.ui_file_path = resource_path("guis/gui.ui")
        self.file = QFile(self.ui_file_path)
        if not self.file.open(QFile.ReadOnly):
            print(f"Cannot open {self.ui_file_path}: {self.file.errorString()}")
            sys.exit(-1)

        self.window = self.loader.load(self.file)
        self.file.close()

        if not self.window:
            print(self.loader.errorString())
            sys.exit(-1)

        self.window.setWindowTitle("OBJ to Blockbench 1.16.5 Converter")
        
        # Find widgets
        self.upload_obj_btn = self.window.findChild(QPushButton, "pushButton")
        self.upload_mlt_btn = self.window.findChild(QPushButton, "pushButton_2")
        self.convert_btn = self.window.findChild(QPushButton, "pushButton_3")
        self.result_text = self.window.findChild(QTextEdit, "modelTextEdit")
        self.progress_bar = self.window.findChild(QProgressBar, "progressBar")
        
        # Connect signals
        self.upload_obj_btn.clicked.connect(self.upload_obj)
        self.upload_mlt_btn.clicked.connect(self.upload_mlt)
        self.convert_btn.clicked.connect(self.convert)
        
        self.obj_path = None
        self.mlt_path = None
        self.converter = BlockbenchConverter()

    def show(self):
        self.window.show()

    def upload_obj(self):
        file_name, _ = QFileDialog.getOpenFileName(self.window, "Open OBJ File", "", "OBJ Files (*.obj)")
        if file_name:
            self.obj_path = file_name
            self.result_text.append(f"Selected OBJ: {file_name}")

    def upload_mlt(self):
        file_name, _ = QFileDialog.getOpenFileName(self.window, "Open MTL File", "", "MTL Files (*.mtl)")
        if file_name:
            self.mlt_path = file_name
            self.result_text.append(f"Selected MTL: {file_name}")

    def convert(self):
        if not self.obj_path:
            self.result_text.append("Error: Please select an OBJ file first.")
            return

        # Determine texture path from MTL if possible
        texture_path = None
        if self.mlt_path:
            pass

        # Ask user where to save the JSON
        save_path, _ = QFileDialog.getSaveFileName(self.window, "Save Blockbench File", "", "JSON Files (*.json)")
        if not save_path:
            return

        self.progress_bar.setValue(10)
        try:
            self.result_text.append("Starting conversion...")
            
            resolved_texture_path = None
            if self.mlt_path:
                # Quick parse to find texture name to resolve path
                with open(self.mlt_path, 'r') as f:
                    for line in f:
                        if "map_Kd" in line:
                            parts = line.strip().split()
                            if len(parts) > 1:
                                tex_name = os.path.basename(parts[1])
                                mtl_dir = os.path.dirname(self.mlt_path)
                                candidate = os.path.join(mtl_dir, tex_name)
                                if os.path.exists(candidate):
                                    resolved_texture_path = candidate
                                break
            
            json_output = self.converter.convert(self.obj_path, self.mlt_path, resolved_texture_path)
            
            with open(save_path, 'w') as f:
                f.write(json_output)
                
            self.progress_bar.setValue(100)
            self.result_text.setText(json_output)
            self.result_text.append(f"\n\n# Conversion Complete! Saved to: {save_path}")
            
        except Exception as e:
            self.result_text.append(f"Error during conversion: {str(e)}")
            self.progress_bar.setValue(0)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    main_win = MainWindow()
    main_win.show()
    sys.exit(app.exec())