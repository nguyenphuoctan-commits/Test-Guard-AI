import tkinter as tk
from app import App
import cv2
import lap
import gdown
import torch
import torchvision
from ultralytics import YOLO

root = tk.Tk()
root.withdraw()
app = App(root)
root.update_idletasks()
assert root.title() == "Test Guard"
app.on_close()
print("Test Guard OK", torch.__version__, torchvision.__version__, cv2.__version__)
