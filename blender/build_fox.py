"""Plush sitting fox (cute-first: blunt short muzzle, big round eyes).

    blender -b --factory-startup -P build_fox.py              # preview
    PET_FULL=1 blender -b --factory-startup -P build_fox.py   # final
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
OUT = os.path.join(HERE, "out", "fox")
os.makedirs(OUT, exist_ok=True)
importlib.reload(common)

CONFIG = {
    "species": "fox",
    "seed": 11,
    "colors": {
        "fur": "#D96A1E", "white": "#FBF3E6", "ear": "#D0631C",
        "ear_tip": "#5A3524", "inner": "#F1DDB8", "tail_tip": "#FBF3E6",
        "nose": "#3A2418", "mouth": "#5B3A30", "blush": "#F3A3A8",
    },
    # orange head/body/legs; white (Fur_White) = wide lower face, cheeks,
    # short blunt muzzle, chest, belly -> all slightly proud of the orange
    "parts": [
        dict(name="Head", c=(0, -0.06, 0.60), r=(0.31, 0.265, 0.28)),
        dict(name="Body", c=(0, 0.06, 0.18), r=(0.21, 0.19, 0.18), rot=(-8, 0, 0)),
        dict(name="Butt", c=(0, 0.11, 0.105), r=(0.24, 0.18, 0.105)),
        dict(name="FrontLeg", c=(0.085, -0.11, 0.09), r=(0.064, 0.062, 0.09), sym=True),
        dict(name="FrontPaw", c=(0.088, -0.17, 0.036), r=(0.07, 0.078, 0.042),
             sym=True, paw="front"),
        dict(name="Haunch", c=(0.16, 0.04, 0.10), r=(0.115, 0.15, 0.10),
             rot=(-15, 0, 0), sym=True),
        dict(name="HindPaw", c=(0.20, -0.085, 0.032), r=(0.06, 0.08, 0.034),
             rot=(0, 0, 12), sym=True, paw="hind"),
        # white lower face kept below the eyes (round boundary, no mask line)
        dict(name="Jowl", c=(0, -0.165, 0.415), r=(0.25, 0.175, 0.12), mat="white"),
        dict(name="Cheek", c=(0.15, -0.205, 0.42), r=(0.145, 0.13, 0.11),
             mat="white", sym=True),
        dict(name="Muzzle", c=(0, -0.322, 0.458), r=(0.10, 0.056, 0.068), mat="white"),
        dict(name="Chest", c=(0, -0.095, 0.25), r=(0.20, 0.14, 0.16), mat="white"),
        dict(name="Belly", c=(0, -0.07, 0.14), r=(0.17, 0.12, 0.11), mat="white"),
    ],
    "fluff": common.default_fluff(count=1.0, size=1.0),
    # pointy-but-rounded ears: wide base, blunt round tip, dark brown tip
    "ears": dict(x=0.165, y=-0.03, dir=(0.42, -0.06, 1.0), len=0.14, sink=0.06,
                 r0=0.09, r1=0.042, taper=1.2, wide=1.3, thick=0.42,
                 face=(0.15, -1, 0), tip_frac=0.28, inner=(0.25, 0.6),
                 inner_w=0.42),
    # brush tail: rump -> round the fox's left side -> curls UP against the
    # flank (tip points up, stays behind the +X hind paw)
    "tail": dict(type="chain", side=1, steps=24, fluff=18, tip_frac=0.2,
                 pts=[(0.05, 0.25, 0.10), (0.22, 0.30, 0.12), (0.34, 0.14, 0.15),
                      (0.38, 0.02, 0.20), (0.39, -0.03, 0.25)],
                 radii=[0.06, 0.10, 0.11, 0.10, 0.08]),
    "face": dict(eye_x=0.108, eye_z=0.545, eye_r=0.058, eye_tilt=0.25,
                 nose_z=0.492, nose_scale=0.95, mouth_z=0.465,
                 blush_x=0.19, blush_z=0.47),
    "extras": {},
    "collar": dict(z_front=0.29, z_back=0.37, axis_y=-0.04, rmax=0.33),
    "camera": dict(dist=3.8, tz=0.47),
}

if __name__ == "__main__":
    common.build_pet(CONFIG, OUT)
