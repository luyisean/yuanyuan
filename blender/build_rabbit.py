"""Plush sitting rabbit: one ear up, one lop ear, long hind feet forward.

    blender -b --factory-startup -P build_rabbit.py
    PET_FULL=1 blender -b --factory-startup -P build_rabbit.py
"""
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# repo 佈局：common.py 與本檔同在 blender/ → 從本資料夾 import（原始工作區是 blender-pets/<物種>/ 往上一層）
sys.path.insert(0, HERE)
import common  # noqa: E402
# 產出（渲染圖、<物種>.glb、<物種>-lite.glb）寫到 blender/out/<物種>/（已 .gitignore）；
# 試玩版要用的 lite 模型確認後再手動複製到 ../assets/
OUT = os.path.join(HERE, "out", "rabbit")
os.makedirs(OUT, exist_ok=True)
importlib.reload(common)

_EAR = dict(x=0.10, y=-0.02, len=0.30, sink=0.05, r0=0.042, r1=0.040,
            bulge=0.022, wide=1.0, thick=0.36, inner=(0.18, 0.92), inner_w=0.55)

CONFIG = {
    "species": "rabbit",
    "seed": 31,
    "colors": {
        "fur": "#E9E2D6", "white": "#FFFFFF", "ear": "#C4B8A8",
        "inner": "#EE8E9E", "nose": "#F29BA6", "mouth": "#7A5A50",
        "blush": "#F3A3A8", "tooth": "#FFFFFF",
    },
    "parts": [
        dict(name="Head", c=(0, -0.06, 0.58), r=(0.29, 0.255, 0.265)),
        dict(name="Jowl", c=(0, -0.155, 0.45), r=(0.265, 0.17, 0.155)),
        dict(name="Cheek", c=(0.145, -0.20, 0.455), r=(0.145, 0.13, 0.125), sym=True),
        dict(name="Muzzle", c=(0, -0.312, 0.46), r=(0.095, 0.055, 0.068)),
        dict(name="Body", c=(0, 0.07, 0.19), r=(0.215, 0.20, 0.19), rot=(-8, 0, 0)),
        dict(name="Chest", c=(0, -0.08, 0.255), r=(0.22, 0.14, 0.15)),
        dict(name="Belly", c=(0, -0.06, 0.13), r=(0.18, 0.13, 0.12)),
        dict(name="Butt", c=(0, 0.13, 0.11), r=(0.25, 0.20, 0.11)),
        dict(name="FrontLeg", c=(0.075, -0.12, 0.09), r=(0.052, 0.055, 0.09), sym=True),
        dict(name="FrontPaw", c=(0.078, -0.175, 0.032), r=(0.056, 0.07, 0.034),
             sym=True, paw="front"),
        dict(name="Haunch", c=(0.17, 0.05, 0.115), r=(0.12, 0.16, 0.115),
             rot=(-15, 0, 0), sym=True),
        # long hind feet pointing forward
        dict(name="HindPaw", c=(0.20, -0.14, 0.03), r=(0.075, 0.17, 0.034),
             rot=(0, 0, 6), sym=True, paw="hind"),
    ],
    "fluff": common.default_fluff(count=1.0, size=0.9),
    "ears": {
        # pet's left (+X, image right): upright, rounded long ear
        "L": dict(_EAR, dir=(0.25, 0.08, 1.0), face=(0.15, -1, 0)),
        # pet's right: lop ear, flops OUTSIDE the head outline and hangs down
        # to cheek height, pink inner facing the front
        "R": dict(_EAR, x=0.15, len=0.32, dir=(1.0, 0.0, 0.3),
                  bend=(-0.2, -0.05, -1.35), face=(0.3, -1.0, 0.0)),
    },
    "tail": dict(type="ball", c=(0, 0.33, 0.13), r=0.075, fluff=30),
    "face": dict(eye_x=0.105, eye_z=0.53, eye_r=0.058, eye_tilt=0.25,
                 nose_z=0.49, nose_scale=0.8, mouth_z=0.463,
                 blush_x=0.185, blush_z=0.462),
    "extras": {"teeth": {"scale": 1.8, "dz": 0.008, "lift": 0.007, "thick": 0.0065}},
    "collar": dict(z_front=0.285, z_back=0.365, axis_y=-0.04, rmax=0.33),
    # ears reach ~1.15-1.2 -> pull back and aim higher
    "camera": dict(dist=4.15, tz=0.56),
}

if __name__ == "__main__":
    common.build_pet(CONFIG, OUT)
